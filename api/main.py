import asyncio
import json
import sqlite3
import time
from contextlib import asynccontextmanager, aclosing
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from . import rag

from . import inference, jobs
from .parsers import PARSERS
import logging
from uuid import uuid4
from typing import Literal
from .deepseek import ProviderError

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_):
    rag.init()
    jobs.restore()
    try:
        yield
    finally:
        for provider in inference.providers.values():
            await provider.close()


app = FastAPI(title="知屿本地知识库", lifespan=lifespan)


from . import connections, context, semantic, conversation, cross_encoder
app.include_router(connections.router)
app.include_router(jobs.router)

@app.middleware("http")
async def local_only(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.url.hostname not in ("localhost","127.0.0.1","testserver") or (
        origin and urlsplit(origin).netloc not in (request.headers["host"],"127.0.0.1:5186","localhost:5186")
    ):
        return JSONResponse({"detail":"只允许本机页面访问"}, status_code=403)
    result = await call_next(request)
    if request.url.path.startswith("/api"):
        result.headers["Cache-Control"] = "no-store"
    return result


@app.get("/api/instance")
def instance():
    import hashlib
    return {"library": hashlib.sha256(str(rag.DB.resolve()).encode()).hexdigest()}


@app.get("/api/docs")
def documents():
    with rag.db() as con:
        rows=con.execute("""SELECT d.id,d.name,size,created,sample,width,overlap,
          (SELECT count(*) FROM chunks WHERE doc=d.id) as count,
          EXISTS(SELECT 1 FROM originals o WHERE o.doc=d.id) AS reusable,
          d.id IN (SELECT id FROM selected_docs) AS latest,
          (SELECT min(d2.id) FROM docs d2 LEFT JOIN versions v2 ON v2.doc=d2.id
           WHERE coalesce(v2.source,d2.digest)=coalesce(v.source,d.digest)) AS family,
          v.stats,v.settings FROM docs d LEFT JOIN versions v ON v.doc=d.id
          ORDER BY sample ASC,d.id DESC""")
        items=[]
        for row in rows:
            data=dict(row)
            for k in ("settings","stats"):
                data[k]=json.loads(data[k]) if data[k] else None
            items.append(data)
        return {"items":items,"formats":list(PARSERS), "model":inference.local.available(),
                "providers":{k:v.available() for k,v in inference.providers.items()}}


@app.post("/api/examples")
def examples():
    return rag.import_examples()


@app.post("/api/docs")
def upload(file: UploadFile = File(), width:int=Form(320), overlap:int=Form(40),splitter:str=Form("paragraph")):
    try:
        name = Path((file.filename or "").replace("\\","/")).name
        return rag.ingest(name, file.file.read(rag.LIMIT + 1), width, overlap,splitter=splitter)
    except (FileExistsError,sqlite3.IntegrityError):
        raise HTTPException(409,"这份内容已收录，无需重复上传")
    except ValueError as exc:
        raise HTTPException(422,str(exc))


@app.get("/api/docs/{doc}")
def detail(doc:int, offset:int=0, limit:int=50):
    with rag.db() as con:
        ensure_doc(con,doc)
        return [dict(row) for row in con.execute(
            "SELECT idx,page,text,chapter,chapter_title,parent_id,char_start,char_end,tokens FROM chunks LEFT JOIN locations USING(doc,idx) WHERE doc=? ORDER BY idx LIMIT ? OFFSET ?",(doc,min(100,max(limit,1)),max(0,offset)))]


@app.post("/api/docs/{doc}/activate")
def activate(doc:int):
    with rag.db() as con:
        ensure_doc(con,doc)
        con.execute("""INSERT OR REPLACE INTO active_version(source,doc)
            SELECT coalesce(v.source,d.digest),d.id FROM docs d LEFT JOIN versions v ON d.id=v.doc WHERE d.id=?""",(doc,))
    return {"active":doc}


@app.delete("/api/docs/{doc}")
def remove(doc:int):
    with rag.db() as con:
        ensure_doc(con,doc)
        con.execute("DELETE FROM docs WHERE id=?",(doc,))
    with jobs.lock:
        for key in list(jobs.jobs):
            if jobs.jobs[key].get("doc")==doc:
                del jobs.jobs[key]
    return {"deleted":doc}


def ensure_doc(con, doc):
    if doc is not None and not con.execute("SELECT 1 FROM docs WHERE id=?", (doc,)).fetchone():
        raise HTTPException(404, "文档已删除，请重新选择范围")


class Question(BaseModel):
    model_config = {"str_strip_whitespace": True}
    question:str = Field(min_length=1,max_length=400)
    doc:int|None = None
    limit:int = Field(3,ge=1,le=6)
    provider:Literal["local","deepseek","configured"]="local"
    connection:str = ""
    context:Literal["hit","neighbors","parent"]="hit"
    history:list[conversation.Turn]=Field(default_factory=list,max_length=24)
    share_memory:bool=False
    rewrite:bool=True
    radius:int=Field(1,ge=1,le=3)
    cross:bool=False
    rerank:bool=False
    candidates:int=Field(10,ge=1,le=30)
    cloud_budget:int=Field(3600,ge=1350,le=10000)
    threshold:float = Field(0.55,ge=0,le=1)


@app.post("/api/search")
def retrieve(q:Question):
    start = time.perf_counter()
    with rag.db() as con:
        ensure_doc(con,q.doc)
    depth=q.limit if q.context=="hit" and not (q.rerank or q.cross) else max(q.candidates,q.limit)
    refs,keys = rag.search(q.question,q.doc,depth,hybrid=True)
    if q.cross and not keys:
        refs=[r for r in refs if not r.get("context_of")]
        cross_encoder.rank(q.question,refs)
    elif q.rerank and not keys:
        refs=[r for r in refs if not r.get("context_of")]
        semantic.rerank(q.question,refs,rag.embed)
    # 直接粘贴原句时，优先保留全文命中，避免低预算被近似句的父块抢占。
    if not keys and len(q.question)>=8 and not any(r.get("context_of") for r in refs):
        refs.sort(key=lambda r:q.question not in r["text"])
    with rag.db() as con:
        budget,used=context.expand(con,refs,q,keys)
    covered = {k for r in refs if r["decision"]=="入选" for k in r["matched_ids"]}
    missing = [k for k in keys if k not in covered]
    if missing:
        for ref in refs:
            if ref["decision"]=="入选":
                ref["decision"]="编号证据不全"
    return {"budget":budget,"used":0 if missing else used,"refs":refs,"identifiers":keys,"missing":missing,"ms":round(1000*(time.perf_counter()-start)), "threshold":q.threshold}


def event(name,data):
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.post("/api/chat")
async def ask(q:Question, request:Request):
    with rag.db() as con:
        ensure_doc(con,q.doc)

    async def generate():
        run = uuid4().hex[:12]
        start = time.perf_counter()
        outcome = "disconnected"
        try:
            memory,answer,prompt=conversation.plan(q)
            if q.provider!="local" and not q.share_memory:
                prompt=q.question
            if q.history or answer:
                yield event("memory",memory)
            if answer:
                outcome="recall"
                yield event("delta",answer)
                yield event("done",outcome)
                return
            yield event("status","正在检索知识库")
            query=q.model_copy(update={"question":memory["query"]})
            got = await asyncio.to_thread(retrieve,query)
            refs = [r for r in got["refs"] if r["decision"] == "入选"]
            yield event("sources",{"refs":refs, "ms":got["ms"], "candidates":len(got["refs"]), "run":run})
            if not refs:
                outcome = "no_match"
                message="没有找到足够相关的资料。请检查所选文档，或换一种问法。"
                if got["missing"]:
                    message="没有找到足够的编号证据（"+"、".join(got["missing"]).upper()+"）。请核对编号、检索范围或阈值。"
                yield event("delta",message)
            else:
                evidence = "\n".join(r.get("context_text",r["text"]) for r in refs)
                engine = connections.resolve(q.connection) if q.provider=="configured" else inference.providers[q.provider]
                async with aclosing(engine.stream(prompt, evidence)) as stream:
                    async for kind, value in stream:
                        yield event(kind,value)
                outcome = "complete"
            yield event("done",outcome)
        except ProviderError as exc:
            outcome = "failed"
            yield event("failed",str(exc))
        except Exception as exc:
            outcome = "failed"
            logger.warning("run=%s error=%s",run,type(exc).__name__)
            yield event("failed",exc.detail if isinstance(exc,HTTPException) else
                        "检索或生成失败，请核对来源并重试。记录号 " + run)
        finally:
            logger.info("run=%s state=%s elapsed_ms=%d",run,outcome,(time.perf_counter()-start)*1000)
    return StreamingResponse(generate(),media_type="text/event-stream",
                             headers={"X-Accel-Buffering":"no"})


app.mount("/",StaticFiles(directory=rag.BASE/"dist",html=True,check_dir=False))
