"""文件解析、分段和中文语义检索。第一版直接比较全部片段向量，便于看懂排名。"""
import hashlib
import tempfile
import re
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
import os
os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer
from .parsers import pages
from . import retrieval, structure
import json

BASE = Path(__file__).resolve().parent.parent
DB = BASE / "data" / "library.sqlite3"
MODEL = BASE / "models"
LIMIT = 200 * 1024 * 1024
vector_lock = threading.Lock()
options = ort.SessionOptions()
options.enable_cpu_mem_arena = False
options.enable_mem_pattern = False
options.intra_op_num_threads = 3
encoder = ort.InferenceSession(str(MODEL / "bge.onnx"), options, providers=["CPUExecutionProvider"])
tokenizer = Tokenizer.from_file(str(MODEL / "tokenizer.json"))
tokenizer.enable_padding()
tokenizer.enable_truncation(max_length=512)


@contextmanager
def db():
    con = sqlite3.connect(DB, timeout=15)
    con.create_function("rag_terms",1,retrieval.index_text,deterministic=True)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        with con:
            yield con
    finally:
        con.close()


def init():
    DB.parent.mkdir(exist_ok=True)
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS docs (
          id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, size INTEGER, digest TEXT UNIQUE,
          created INTEGER, width INTEGER, overlap INTEGER, sample INTEGER);
        CREATE TABLE IF NOT EXISTS chunks (
          doc INTEGER REFERENCES docs(id) ON DELETE CASCADE, idx INTEGER, page INTEGER,
          text TEXT, vector BLOB, PRIMARY KEY(doc,idx));
        CREATE TABLE IF NOT EXISTS config (k TEXT PRIMARY KEY);
        """)



        con.executescript(structure.SCHEMA)
        retrieval.ensure_index(con)

    # 只更新旧版本的内置说明，保留编号和用户上传的资料。
    with db() as con:
        old = con.execute("SELECT id FROM docs WHERE sample=1 AND digest=?",
            ("0a44ce848cb708999a758deb09ce1e124c17cae6b7eaaea50fe12fffa2cd628c",)).fetchone()
        if old:
            path = BASE/"examples"/"知识库使用指南.md"
            raw = path.read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            if not con.execute("SELECT 1 FROM docs WHERE digest=?", (digest,)).fetchone():
                texts = list(split(raw.decode("utf-8-sig"),320,40))
                vectors = embed(texts)
                con.execute("UPDATE docs SET digest=?,size=? WHERE id=?",(digest,len(raw),old["id"]))
                con.execute("DELETE FROM chunks WHERE doc=?",(old["id"],))
                con.executemany("INSERT INTO chunks VALUES(?,?,?,?,?)",(
                    (old["id"],i+1,0,t,vectors[i].tobytes()) for i,t in enumerate(texts)))


def import_examples():
    added = 0
    for file in sorted((BASE / "examples").glob("*")):
        try:
            ingest(file.name, file.read_bytes(), 320, 40, 1)
            added += 1
        except (FileExistsError, sqlite3.IntegrityError):
            continue
    return {"added": added}


SPLITTERS = ("paragraph","fixed","bge","sentence","semantic","markdown")
boundary = Tokenizer.from_file(str(MODEL / "tokenizer.json"))
boundary.no_padding()
boundary.no_truncation()


def split(text, width, overlap, splitter="paragraph"):
    if splitter=="sentence":
        for i,j in structure.windows(text,width,overlap,[m.end() for m in structure.END.finditer(text)]+[len(text)]):
            yield text[i:j].strip()
        return
    if splitter=="paragraph":
        yield from paragraphs(text,width,overlap)
        return
    start=0
    while start<len(text):
        end=min(start+width,len(text))
        if splitter=="bge" and end<len(text):
            # 只对小窗口分词，避免将整本书一次性传给 tokenizer。
            offsets=boundary.encode(text[start:end+64],add_special_tokens=False).offsets
            end=start+max((b for _,b in offsets if width//2<=b<=width),default=width)
        part=text[start:end].strip()
        if part:
            yield part
        if end==len(text):
            break
        start=end-overlap


def paragraphs(text, width, overlap):
    """优先沿自然段切。超长段落在标点处切开，保留部分前文。"""
    text = re.sub(r"\n{3,}", "\n\n", text.replace("\r\n", "\n")).strip()
    for para in re.split(r"\n\s*\n", text):
        start = 0
        while start < len(para):
            end = min(len(para), start + width)
            if end < len(para):
                point = max(para.rfind(mark, start + width // 2, end) for mark in "。！？；\n，. ")
                if point != -1:
                    end = point + 1
            part = para[start:end].strip()
            if part:
                yield part
            if end == len(para):
                break
            start = max(start + 1, end - overlap)


def embed(texts):
    result = []
    for offset in range(0, len(texts), 12):
        with vector_lock:
            tokens = tokenizer.encode_batch(texts[offset:offset+12])
            data = {"input_ids": [t.ids for t in tokens],
                    "attention_mask": [t.attention_mask for t in tokens],
                    "token_type_ids": [t.type_ids for t in tokens]}
            inputs = {x.name: np.asarray(data[x.name], dtype=np.int64) for x in encoder.get_inputs()}
            # 取首位 CLS 向量并做单位化，后续点积就等价于余弦相似度。
            vec = encoder.run(None, inputs)[0][:, 0, :]
            result.append(vec / np.maximum(np.linalg.norm(vec, axis=1, keepdims=True), 1e-9))
    return np.vstack(result).astype("float32")


def ingest(name, raw, width, overlap, sample=0, progress=lambda **kw:None, splitter="paragraph",
           aggregate=False, chapters=False, parent=0, preview_only=False, version=False, job_id=None):
    """上传任务使用磁盘路径，兼容小文件接口传入的 bytes。"""
    started=time.perf_counter()
    if parent and not max(500,width*2)<=parent<=2400:
        raise ValueError("父块长度应为子块的两倍以上，范围 500～2400")
    cfg=dict(splitter=splitter,width=width,overlap=overlap,aggregate=aggregate,
             chapters=chapters,parent=parent)
    settings=json.dumps(cfg,sort_keys=True)
    if splitter not in SPLITTERS:
        raise ValueError("未知的切分策略")
    if not 100 <= width <= 450 or not 0 <= overlap < width // 2:
        raise ValueError("切片长度需为 100～450，重叠需小于长度的一半")
    size = raw.stat().st_size if isinstance(raw, Path) else len(raw)
    if not size or size > LIMIT:
        raise ValueError("文档为空或超过 200 MB")
    if isinstance(raw, Path):
        h = hashlib.sha256()
        with raw.open("rb") as src:
            for block in iter(lambda:src.read(1048576), b""):
                h.update(block)
        digest = h.hexdigest()
    else:
        digest = hashlib.sha256(raw).hexdigest()
    source=digest
    if version:
        digest=source+":"+hashlib.sha256(settings.encode()).hexdigest()
    with db() as con:
        if not preview_only and con.execute("""SELECT 1 FROM docs d LEFT JOIN versions v ON v.doc=d.id
           WHERE (coalesce(v.source,d.digest)=? AND (?=0 OR v.settings=?)) OR d.digest=?""",
           (source,version,settings,digest)).fetchone():
            raise FileExistsError("相同内容已经收录")

    # 中间数据放到独立临时库。解析或计算中断时，正式库始终看不到半份文档。
    with tempfile.TemporaryDirectory(dir=DB.parent) as tmp, db() as con:
        con.execute("ATTACH DATABASE ? AS stage", (str(Path(tmp)/"parts.db"),))
        con.execute("CREATE TABLE stage.parts(idx INTEGER PRIMARY KEY,page INTEGER,text TEXT,vector BLOB)")
        con.execute("CREATE TABLE stage.meta(idx INTEGER PRIMARY KEY,chapter,title,pid,start,end,tokens)")
        con.execute("CREATE TABLE stage.big(pid INTEGER PRIMARY KEY,text)")
        count=chars=length=largest=max_tokens=parents=chapters_count=0
        smallest=width
        hist=[0]*4
        preview=[]
        progress(stage="split")
        def report(**fields):
            nonlocal chars
            chars=fields.get("chars",chars)
            progress(**fields)
        try:
            stream=structure.parts(pages(name,raw,progress),cfg,split,boundary,report,embed)
            for page,part,ch,title,pid,start,end,n,block in stream:
                count+=1
                length+=len(part)
                smallest=min(smallest,len(part))
                largest=max(largest,len(part))
                max_tokens=max(max_tokens,n)
                chapters_count=max(chapters_count,ch)
                hist[sum(len(part)>=k for k in (50,150,300))]+=1
                if count<=3:
                    preview.append(dict(idx=count,page=page,text=part,chapter_title=title,
                                        parent_id=pid,char_start=start,char_end=end,tokens=n))
                if count%256==0:
                    progress(total=count,chars=chars,preview=preview[:])
                if pid and pid!=parents:
                    parents=pid
                    if not preview_only:
                        con.execute("INSERT INTO stage.big VALUES(?,?)",(pid,block))
                if not preview_only:
                    con.execute("INSERT INTO stage.parts VALUES(?,?,?,NULL)",(count,page,part))
                    con.execute("INSERT INTO stage.meta VALUES(?,?,?,?,?,?,?)",(count,ch,title,pid,start,end,n))
        except (ValueError, InterruptedError):
            raise
        except Exception as exc:
            raise ValueError("解析失败，请检查文件是否损坏或加密") from exc
        if not count:
            raise ValueError("未提取到文字，请检查文档是否为空或扫描件是否清晰")
        con.commit()
        split_end=time.perf_counter()
        stats=dict(chars=chars,total=count,chapters=chapters_count,parents=parents,avg=round(length/count,1),
                   shortest=smallest,longest=largest,hist=hist,max_tokens=max_tokens,
                   split_s=round(split_end-started,3))
        progress(total=count,chars=chars,preview=preview,stats=stats.copy())
        if preview_only:
            return {"count":count,"stats":stats}
        progress(stage="embed")
        cache = {}
        for start in range(0,count,48):
            rows = con.execute("SELECT idx,text FROM stage.parts WHERE idx>? ORDER BY idx LIMIT 48",(start,)).fetchall()
            missing = list(dict.fromkeys(r["text"] for r in rows if r["text"] not in cache))
            for i in range(0,len(missing),12):
                batch = missing[i:i+12]
                for text, vec in zip(batch,embed(batch)):
                    cache[text] = vec.tobytes()
                progress(done=start+i+len(batch))
            con.executemany("UPDATE stage.parts SET vector=? WHERE idx=?",
                            ((cache[r["text"]],r["idx"]) for r in rows))
            con.commit()
            progress(done=start+len(rows))
            if len(cache)>1024:
                cache.clear()
        save_start=time.perf_counter()
        stats["embed_s"]=round(save_start-split_end,3)
        progress(stage="save")
        cursor = con.execute("INSERT INTO docs(name,size,digest,created,width,overlap,sample) VALUES(?,?,?,?,?,?,?)",
                             (name,size,digest,int(time.time()*1000),width,overlap,sample))
        doc = cursor.lastrowid
        con.execute("INSERT INTO chunks SELECT ?,idx,page,text,vector FROM stage.parts",(doc,))
        con.execute("INSERT INTO locations SELECT ?,* FROM stage.meta",(doc,))
        con.execute("INSERT INTO parents SELECT ?,* FROM stage.big",(doc,))
        if not sample:
            import io
            with (raw.open("rb") if isinstance(raw,Path) else io.BytesIO(raw)) as src:
                for seq,blob in enumerate(iter(lambda:src.read(1048576),b"")):
                    con.execute("INSERT INTO originals VALUES(?,?,?)",(doc,seq,blob))
        stats["save_s"]=round(time.perf_counter()-save_start,3)
        stats["elapsed_s"]=round(time.perf_counter()-started,3)
        con.execute("INSERT INTO versions VALUES(?,?,?,?)",(doc,source,settings,json.dumps(stats)))
        if job_id:
            con.execute("UPDATE imports SET committed=? WHERE id=?",(doc,job_id))
    return {"id":doc, "count":count,"stats":stats}


def search(question, doc, limit, *, hybrid=False):
    """默认保留旧向量基线供评测，业务入口显式选择混合检索。"""
    query = embed(["为这个句子生成表示以用于检索相关文章：" + question])[0]
    best = []
    depth = max(20,limit*5) if hybrid else limit
    with db() as con:
        con.execute("BEGIN")
        cursor = con.execute("SELECT rowid,vector FROM chunks " +
            ("WHERE doc=? " if doc is not None else "WHERE doc IN (SELECT id FROM selected_docs) ")+"ORDER BY doc,idx",
            (doc,) if doc is not None else ())
        while rows := cursor.fetchmany(512):
            scores = np.vstack([np.frombuffer(r["vector"],dtype="float32") for r in rows]) @ query
            best.extend((float(scores[i]),rows[i][0]) for i in np.argsort(-scores,kind="stable")[:depth])
            best = sorted(best,key=lambda x:-x[0])[:depth]
        if hybrid:
            return retrieval.hybrid(con,question,doc,limit,query,best)
        refs = []
        for score,rid in best:
            row = con.execute("SELECT doc,idx,page,text,name FROM chunks JOIN docs ON docs.id=chunks.doc WHERE chunks.rowid=?",(rid,)).fetchone()
            refs.append({**dict(row),"score":round(score,4)})
        return refs
