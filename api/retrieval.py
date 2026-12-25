"""精确标识符约束 + SQLite FTS5/BM25 + 向量检索。"""
import re
import unicodedata
import numpy as np

DASHES = str.maketrans("‐‑‒–—−", "------")
# 只提取完整标识，不将普通天数、价格当作编号。
CODE = re.compile(r"(?<![a-z0-9_-])(?=[a-z0-9_-]*\d)[a-z][a-z0-9]*(?:[-_][a-z0-9]+)+(?![a-z0-9_-])|"
                  r"(?<![a-z0-9_-])[a-z]{1,10}\d{3,}[a-z0-9]*(?![a-z0-9_-])|"
                  r"第\s*[零〇一二三四五六七八九十百千\d]+\s*条")
NUMBER = re.compile(r"(?:货号|订单号|工单号|编号|单号|错误码)\s*[:#]?\s*(\d+)(?![a-z0-9_-])")
WORD = re.compile(r"[a-z0-9]+|[\u3400-\u9fff]+")


def normalize(text):
    return unicodedata.normalize("NFKC",text).translate(DASHES).lower()


def identifiers(text):
    text = normalize(text)
    keys = [re.sub(r"\s+","",m.group()) for m in CODE.finditer(text)]
    return list(dict.fromkeys(keys+NUMBER.findall(text)))


def id_term(key):
    # 独立词项避免 FTS 把 AX-1095 拆成 AX 和数字。
    return "id"+key.encode().hex()


def tokens(text):
    for word in WORD.findall(normalize(text)):
        if word.isascii():
            yield word
        elif len(word)>1:
            for i in range(len(word)-1):
                yield word[i:i+2]


def index_text(text):
    return " ".join([*tokens(text),*map(id_term, identifiers(text))])


def ensure_index(con):
    """旧数据库只在首次升级时回填。触发器与切片写入、级联删除共用事务。"""
    con.executescript("""
    CREATE VIRTUAL TABLE IF NOT EXISTS chunk_fts USING fts5(terms);
    CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
      INSERT INTO chunk_fts(rowid,terms) VALUES (new.rowid,rag_terms(new.text));
    END;
    CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
      DELETE FROM chunk_fts WHERE rowid=old.rowid;
    END;
    CREATE TRIGGER IF NOT EXISTS chunks_au AFTER UPDATE OF text ON chunks BEGIN
      DELETE FROM chunk_fts WHERE rowid=old.rowid;
      INSERT INTO chunk_fts(rowid,terms) VALUES (new.rowid,rag_terms(new.text));
    END;
    """)
    if not con.execute("SELECT 1 FROM config WHERE k='fts_v1'").fetchone():
        con.execute("DELETE FROM chunk_fts")
        con.execute("INSERT INTO chunk_fts(rowid,terms) SELECT rowid,rag_terms(text) FROM chunks")
        con.execute("INSERT INTO config VALUES('fts_v1')")


def keywords(con, terms, doc, limit):
    if not terms:
        return []
    # 词由受限分词器产生，用户的 FTS 运算符不会被直接执行。
    expr=" OR ".join('"'+t+'"' for t in terms)
    return [r[0] for r in con.execute("""
        SELECT c.rowid FROM chunk_fts JOIN chunks c ON c.rowid=chunk_fts.rowid
        WHERE chunk_fts MATCH ? AND ((? IS NULL AND c.doc IN (SELECT id FROM selected_docs)) OR c.doc=?)
        ORDER BY bm25(chunk_fts),c.doc,c.idx LIMIT ?""",(expr,doc,doc,limit))]


def hybrid(con, question, doc, limit, query, vector_rows):
    depth=max(20,limit*5)
    keys=identifiers(question)
    vector={row[1]:rank for rank,row in enumerate(vector_rows,1)}
    terms=list(dict.fromkeys(tokens(question)))[:96]
    lexical={rid:rank for rank,rid in enumerate(keywords(con,terms,doc,depth),1)}
    ids=dict.fromkeys([*vector,*lexical])
    # 单独查询每个完整编号，即使相似度排名在候选池之外也能召回。
    for key in keys:
        ids.update(dict.fromkeys(keywords(con,[id_term(key)],doc,depth)))
    ranked=[]
    for rid in ids:
        row=con.execute("""SELECT doc,idx,page,text,name,vector FROM chunks
                           JOIN docs ON docs.id=chunks.doc WHERE chunks.rowid=?""",(rid,)).fetchone()
        matches=[k for k in keys if k in identifiers(row["text"])] if keys else []
        if keys and not matches:
            continue
        v,b=vector.get(rid),lexical.get(rid)
        # 两种分数的尺度不同，只融合名次。相似度仍独立用于证据门槛。
        rrf=(1/(12+v) if v else 0)+(1.15/(12+b) if b else 0)
        score=float(np.frombuffer(row["vector"],dtype="float32")@query)
        overlap=len(set(terms).intersection(tokens(row["text"])))
        # 只允许关键词强命中时补足有限的语义分差，保留原始余弦值供核对。
        support = 0.0
        if b and b<=3 and overlap>=3:
            support = min(.08,overlap*.015)
        ranked.append({"support":support,**{k:row[k] for k in ("doc","idx","page","text","name")},
                       "score":round(score,4),"vector_rank":v,"bm25_rank":b,
                       "rrf":round(rrf,7),"matched_ids":matches})
    ranked.sort(key=lambda r:(-r["rrf"],-r["score"],r["doc"],r["idx"]))
    # 多编号比较时每个编号先保留一份证据。
    chosen=[]
    for key in keys:
        if any(key in r["matched_ids"] for r in chosen):
            continue
        hit=next((r for r in ranked if key in r["matched_ids"]),None)
        if hit:
            chosen.append(hit)
    result=(chosen+[r for r in ranked if r not in chosen])[:limit]
    # Markdown 手册常把命令放在说明前后独立的代码块中。只扩展最相关的说明。
    if not keys and limit>=2 and result and result[0]["name"].lower().endswith(".md"):
        first=result[0]
        if first["bm25_rank"]==1 and not first["text"].startswith(("~~~","```")):
            for offset in (1,-1):
                neighbor=con.execute("""SELECT idx,page,text,vector FROM chunks
                    WHERE doc=? AND idx=?""",(first["doc"],first["idx"]+offset)).fetchone()
                if neighbor and neighbor["text"].startswith(("~~~","```")):
                    if not any(r["doc"]==first["doc"] and r["idx"]==neighbor["idx"] for r in result):
                        result[-1]={"doc":first["doc"],"name":first["name"],"idx":neighbor["idx"],
                                    "page":neighbor["page"],"text":neighbor["text"],"context_of":first["idx"],
                                    "score":round(float(np.frombuffer(neighbor["vector"],dtype="float32")@query),4),
                                    "matched_ids":[],"vector_rank":None,"bm25_rank":None,"rrf":0,"support":0}
                    break
    return result,keys

