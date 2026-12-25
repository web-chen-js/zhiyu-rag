"""原文位置统一使用解析后文本中的字符偏移 [start,end)。"""
import re
from bisect import bisect_right
from functools import lru_cache

HEAD=re.compile(r'(?m)^[ \t　]*(?:第[零〇一二三四五六七八九十百千万两壹贰叁肆伍陆柒捌玖拾\d]+[章回节卷]|序章|尾声|番外|#{1,6}[ \t]+)[^\r\n]{0,110}(?=\r?$)')
END=re.compile(r'[。！？!?…]+[”’」』】）"]*|(?<!\d)\.(?=\s|$)|\n+')
PARA=re.compile(r'\n+')
SCHEMA="""
CREATE TABLE IF NOT EXISTS versions(
 doc INTEGER PRIMARY KEY REFERENCES docs(id) ON DELETE CASCADE,
 source TEXT, settings TEXT, stats TEXT);
CREATE INDEX IF NOT EXISTS version_source ON versions(source);
CREATE TABLE IF NOT EXISTS originals(
 doc INTEGER REFERENCES docs(id) ON DELETE CASCADE, seq INTEGER, raw BLOB, PRIMARY KEY(doc,seq));
CREATE TABLE IF NOT EXISTS parents(
 doc INTEGER REFERENCES docs(id) ON DELETE CASCADE, pid INTEGER, text TEXT, PRIMARY KEY(doc,pid));
CREATE TABLE IF NOT EXISTS locations(
 doc INTEGER,idx INTEGER,chapter INTEGER,chapter_title TEXT,parent_id INTEGER,
 char_start INTEGER,char_end INTEGER,tokens INTEGER,
 PRIMARY KEY(doc,idx), FOREIGN KEY(doc,idx) REFERENCES chunks(doc,idx) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS active_version(source TEXT PRIMARY KEY,doc INTEGER UNIQUE REFERENCES docs(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS imports(id TEXT PRIMARY KEY,payload TEXT NOT NULL,file TEXT NOT NULL,committed INTEGER REFERENCES docs(id) ON DELETE CASCADE);
CREATE VIEW IF NOT EXISTS selected_docs AS
 SELECT coalesce((SELECT av.doc FROM active_version av WHERE av.source=coalesce(v.source,d.digest)),max(d.id)) AS id FROM docs d LEFT JOIN versions v ON v.doc=d.id GROUP BY coalesce(v.source,d.digest);
"""


def windows(text, width, overlap, ends, aggregate=True):
    """尽量在完整句尾结束。优先重叠整句，超长句才退回字符窗口。"""
    start=0
    while start<len(text):
        while start<len(text) and text[start].isspace():
            start+=1
        if start>=len(text):
            break
        cap=min(start+width,len(text))
        first=bisect_right(ends,start)
        last=bisect_right(ends,cap)
        end=ends[last-1 if aggregate else first] if last>first else cap
        yield start,end
        if not overlap or end>=len(text):
            start=end
            continue
        j=bisect_right(ends,max(start,end-overlap-1))
        nxt=ends[j] if j<len(ends) else end
        if nxt==end and (last==first or end-start>width-overlap):
            nxt=end-overlap
        # 下一块必须容纳至少一个新句子，避免短尾被反复输出。
        if last<len(ends) and ends[last]-nxt>width and last>first:
            nxt=end
        start=max(start+1,nxt)


def parts(pages, cfg, split, tokenizer, progress, embed):
    if cfg["splitter"]=="markdown":
        from .markdown_blocks import markdown
        yield from markdown(pages,cfg,tokenizer,progress)
        return
    offset=chapter=pid=0
    title=""
    w,o=cfg["width"],cfg["overlap"]
    mode=cfg["splitter"]
    @lru_cache(maxsize=512)
    def tokens(text):
        return len(tokenizer.encode(text).ids)
    for page,content in pages:
        progress(chars=offset+len(content))
        headers=list(HEAD.finditer(content)) if cfg["chapters"] else []
        cuts=[0]+[m.start() for m in headers]+[len(content)]
        for section,(a,b) in enumerate(zip(cuts,cuts[1:])):
            if section:
                chapter+=1
                title=headers[section-1].group().strip()
            text=content[a:b]
            if not text.strip():
                continue
            ends=[m.end() for m in END.finditer(text)]+[len(text)]
            parent_ranges=windows(text,cfg["parent"],0,ends) if cfg["parent"] else [(0,len(text))]
            for left,right in parent_ranges:
                block=text[left:right]
                if cfg["parent"]:
                    pid+=1
                if mode=="semantic":
                    from .semantic import semantic_spans
                    spans=semantic_spans(block,w,o,embed,progress)
                elif mode=="sentence" or (mode=="paragraph" and cfg["aggregate"]):
                    pattern=END if mode=="sentence" else PARA
                    edges=[m.end() for m in pattern.finditer(block)]+[len(block)]
                    spans=windows(block,w,o if cfg["aggregate"] else 0,edges,cfg["aggregate"])
                else:
                    spans=legacy(block,w,o,mode,split)
                for i,j in spans:
                    chunk=block[i:j].strip()
                    if not chunk:
                        continue
                    start=offset+a+left+i+len(block[i:j])-len(block[i:j].lstrip())
                    n=tokens(chunk)
                    if n>512:
                        raise ValueError("片段超过 512 token，请降低切片长度")
                    yield page,chunk,chapter,title,pid or None,start,start+len(chunk),n,block if pid else None
        offset+=len(content)


def legacy(block,w,o,mode,split):
    # 传统段落切分会规范空行，定位时仍以原始解析文本为准。
    pos=0
    prior=-1
    for part in split(block,w,o,mode):
        i=block.find(part,max(prior+1,pos-o))
        if i<0:
            raise ValueError("切片无法映射到原文")
        prior=i
        pos=i+len(part)
        yield i,pos

