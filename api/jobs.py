"""持久化单进程任务。崩溃后从原文件重跑，提交标志与文档入库共用事务。"""
import json
import sqlite3
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, File, Form, UploadFile, HTTPException
from . import rag
from .parsers import PARSERS

router=APIRouter(prefix="/api/imports")
worker=ThreadPoolExecutor(max_workers=1,thread_name_prefix="rag-import")
lock=threading.Lock()
jobs={}
terminal={"preview","ready","failed","cancelled"}


def persist(job,path):
    with rag.db() as con:
        con.execute("""INSERT INTO imports(id,payload,file) VALUES(?,?,?)
            ON CONFLICT(id) DO UPDATE SET payload=excluded.payload""",
            (job["id"],json.dumps(job,ensure_ascii=False),path.name))


def restore():
    pending=[]
    with lock,rag.db() as con:
        jobs.clear()
        for row in con.execute("SELECT * FROM imports ORDER BY rowid"):
            job=json.loads(row["payload"])
            path=rag.DB.parent/row["file"]
            if not path.name.endswith(".upload") or path.parent!=rag.DB.parent:
                continue
            if row["committed"]:
                job.update(stage="ready",doc=row["committed"],done=job["total"])
                stat=con.execute("SELECT stats FROM versions WHERE doc=?",(job["doc"],)).fetchone()
                if stat:
                    job["stats"]=json.loads(stat[0])
            elif job["stage"] not in terminal:
                if job["cancel"]:
                    job.update(stage="cancelled")
                elif not path.is_file():
                    job.update(stage="failed",error="原始临时文件缺失，请重新选择")
                else:
                    job.update(stage="queued",done=0,total=0,preview=[],recovered=True)
                    pending.append((job,path))
            if job["stage"] in terminal:
                path.unlink(missing_ok=True)
            jobs[job["id"]]=job
    for job,path in pending:
        worker.submit(run,job,path)


def run(job,path):
    def update(**fields):
        with lock:
            if job["cancel"]:
                raise InterruptedError()
            stage=job["stage"]
            job.update(fields)
            if stage!=job["stage"]:
                persist(job,path)
    try:
        update(stage="check")
        result=rag.ingest(job["name"],path,job["width"],job["overlap"],progress=update,splitter=job["splitter"],
                          aggregate=job["aggregate"],chapters=job["chapters"],parent=job["parent"],
                          preview_only=job["preview_only"],version=job["version"],job_id=job["id"])
        update(stage="preview" if job["preview_only"] else "ready",doc=result.get("id"),
               stats=result["stats"],duration=round(time.time()-job["created"],3))
    except InterruptedError:
        with lock:
            job.update(stage="cancelled")
    except (FileExistsError,sqlite3.IntegrityError):
        update_error(job,"这份内容已收录，无需重复上传")
    except ValueError as exc:
        update_error(job,str(exc))
    except Exception:
        import logging
        logging.getLogger("uvicorn.error").exception("import %s failed",job["id"])
        update_error(job,"处理失败，请检查剩余磁盘空间或内存后重试")
    finally:
        with lock:
            if job["id"] in jobs:
                persist(job,path)
        path.unlink(missing_ok=True)


def update_error(job,message):
    with lock:
        job.update(stage="failed",error=message)


@router.post("",status_code=202)
def submit(file:UploadFile|None=File(None),width:int=Form(320),overlap:int=Form(40),splitter:str=Form("paragraph"),
           aggregate:bool=Form(False),chapters:bool=Form(False),parent:int=Form(0),
           preview_only:bool=Form(False),version:bool=Form(False),source_doc:int|None=Form(None)):
    if source_doc is not None:
        with rag.db() as db:
            row=db.execute("SELECT name FROM docs WHERE id=? AND EXISTS(SELECT 1 FROM originals WHERE doc=?)",(source_doc,source_doc)).fetchone()
        if not row:
            raise HTTPException(404,"旧版没有保留源文件，请重新选择原文件")
        name=row[0]
        version=True
    elif not file:
        raise HTTPException(422,"请选择文件")
    else:
        name=Path((file.filename or "").replace(chr(92),"/")).name
    if Path(name).suffix.lower() not in PARSERS:
        raise HTTPException(422,"请上传 TXT、TEXT、MD、PDF 或 DOCX 原文件")
    if splitter not in rag.SPLITTERS or not 100<=width<=450 or not 0<=overlap<width//2:
        raise HTTPException(422,"请检查切片长度和重叠字符数")
    with tempfile.NamedTemporaryFile(dir=rag.DB.parent,delete=False,suffix=".upload") as dest:
        path=Path(dest.name)
        try:
            if source_doc is not None:
                with rag.db() as db:
                    for row in db.execute("SELECT raw FROM originals WHERE doc=? ORDER BY seq",(source_doc,)):
                        dest.write(row[0])
            while source_doc is None and (block:=file.file.read(1048576)):
                dest.write(block)
                if dest.tell()>rag.LIMIT:
                    raise HTTPException(413,"单份原文件不能超过 200 MB")
            if not dest.tell():
                raise HTTPException(422,"文件为空")
        except Exception:
            dest.close()
            path.unlink(missing_ok=True)
            raise
    job=dict(aggregate=aggregate,chapters=chapters,parent=parent,preview_only=preview_only,version=version,source_doc=source_doc,splitter=splitter,id=uuid4().hex,name=name,width=width,overlap=overlap,stage="queued",
             done=0,total=0,chars=0,preview=[],cancel=False,created=time.time())
    with lock:
        persist(job,path)
        jobs[job["id"]]=job
        for old in list(jobs)[:-30]:
            if jobs[old]["stage"] in terminal:
                with rag.db() as con:
                    con.execute("DELETE FROM imports WHERE id=?",(old,))
                del jobs[old]
    worker.submit(run,job,path)
    return {"id":job["id"]}


@router.get("")
def status():
    with lock:
        return [dict(j) for j in reversed(list(jobs.values()))]


@router.delete("/{key}")
def dismiss(key:str):
    with lock:
        job=jobs.get(key)
        if job and job["stage"] in terminal:
            with rag.db() as con:
                con.execute("DELETE FROM imports WHERE id=?",(key,))
            del jobs[key]
        elif job and job["stage"]!="save":
            job["cancel"]=True
            with rag.db() as con:
                con.execute("UPDATE imports SET payload=? WHERE id=?",(json.dumps(job),key))
    return {"ok":True}
