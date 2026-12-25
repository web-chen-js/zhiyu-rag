"""本机文件授权、内容复用和导入队列。路径只在本地使用。"""
import hashlib
import json
import os
import re
import sqlite3
import tempfile
import time
from contextlib import closing
from pathlib import Path
from typing import Literal

import httpx

DB=Path(__file__).resolve().parent/"data"/"library.sqlite3"
PORT=int(os.getenv("ZHIYU_PORT", "8766"))
BASE=f"http://127.0.0.1:{PORT}/api/"
LIMIT=200*1024*1024
Profile=Literal["auto","novel","markdown","general"]


def request(route,body=None,**options):
    try:
        with httpx.Client(base_url=BASE,trust_env=False,timeout=60) as client:
            identity=client.get("instance")
            if identity.status_code!=200 or identity.json().get("library")!=hashlib.sha256(str(DB.resolve()).encode()).hexdigest():
                raise ValueError(f"Wrong server on port {PORT}. Start Zhiyu from this checkout.")
            if options:
                response=client.post(route,**options)
            elif body is None:
                response=client.get(route)
            else:
                response=client.post(route,json=body)
            if not response.is_success:
                raise ValueError(f"知屿返回 {response.status_code}，请检查文档编号、文件格式或参数。")
            return response.json()
    except httpx.HTTPError:
        raise ValueError(f"Start python zhiyu.py start on port {PORT}.") from None


def local_path(raw):
    path=Path(raw)
    if not path.is_absolute() or str(path).startswith(("//",chr(92)*2)) or ":" in str(path)[len(path.drive):]:
        raise ValueError("需要本地绝对路径，不接受网络位置或数据流。")
    if os.name=="nt":
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(path.anchor)!=3:
            raise ValueError("仅允许本机固定磁盘。")
    return path


def authorize(raw,roots,files):
    path=local_path(raw)
    if not (any(path.is_relative_to(root) for root in roots) or path in files):
        raise ValueError("该路径未获授权，请指定授权目录内的文件，或使用单文件命令。")
    try:
        dest=path.resolve(strict=True)
        if not (any(dest.is_relative_to(root) for root in roots) or dest in files):
            raise ValueError("目标超出授权范围。")
        if not dest.is_file() or dest.suffix.lower() not in {".txt",".text",".md",".docx",".pdf"}:
            raise ValueError("仅支持 TXT、TEXT、Markdown、DOCX、PDF 普通文件。")
        if not 0<dest.stat().st_size<=LIMIT:
            raise ValueError("文件大小必须在 1 字节到 200 MB 之间。")
    except OSError:
        raise ValueError("文件不存在或无权读取。") from None
    return dest


def connect():
    return sqlite3.connect(DB.as_uri()+"?mode=ro",uri=True,timeout=10)


def settings(profile,suffix):
    if profile=="auto":
        profile="markdown" if suffix==".md" else "novel" if suffix in (".txt",".text") else "general"
    return dict(splitter={"markdown":"markdown","general":"paragraph","novel":"sentence"}[profile],
                width=350 if profile=="novel" else 320,overlap=80 if profile=="novel" else 40,
                parent=1200 if profile!="general" else 0,chapters=True,aggregate=True)


def find(digest,cfg=None):
    with closing(connect()) as db:
        row=db.execute("""SELECT d.id,d.name,(SELECT count(*) FROM chunks WHERE doc=d.id)
          FROM docs d LEFT JOIN versions v ON v.doc=d.id WHERE coalesce(v.source,d.digest)=?
          AND (? IS NULL OR v.settings=?) ORDER BY d.id IN (SELECT id FROM selected_docs) DESC,d.id DESC LIMIT 1""",
          (digest,cfg,cfg)).fetchone()
    return dict(stage="ready",doc=row[0],name=row[1],total=row[2],reused=True) if row else None


def status(task_id,wait_seconds=0):
    if not re.fullmatch("[a-f0-9]{32}",task_id):
        raise ValueError("任务编号格式无效")
    deadline=time.monotonic()+wait_seconds
    while True:
        with closing(connect()) as db:
            row=db.execute("SELECT payload,committed FROM imports WHERE id=?",(task_id,)).fetchone()
        if not row:
            raise ValueError("任务已收起或不存在，请用原文件再次查找。")
        item=json.loads(row[0])
        if row[1]:
            item.update(stage="ready",doc=row[1],done=item["total"])
        elif item["stage"] not in ("failed","cancelled","preview"):
            live=next((x for x in request("imports") if x["id"]==task_id),None)
            if live:
                item=live
        result={k:item[k] for k in ("stage","doc","name","done","total","error","duration") if k in item}
        result["task_id"]=task_id
        if item["stage"] in ("ready","failed","cancelled","preview") or time.monotonic()>=deadline:
            return result
        time.sleep(min(1,max(0,deadline-time.monotonic())))


def ingest(path,profile,wait_seconds):
    request("docs")
    cfg=settings(profile,path.suffix.lower())
    exact=None if profile=="auto" else json.dumps(cfg,sort_keys=True)
    # 哈希和上传均使用同一份快照，路径不写入任务或协议返回值。
    h=hashlib.sha256()
    with tempfile.SpooledTemporaryFile(max_size=4*1024*1024) as tmp:
        with path.open("rb") as source:
            for block in iter(lambda:source.read(1024*1024),b""):
                if tmp.tell()+len(block)>LIMIT:
                    raise ValueError("文件超过 200 MB")
                h.update(block)
                tmp.write(block)
        previous=find(h.hexdigest(),exact)
        if previous:
            return previous
        tmp.seek(0)
        job=request("imports",files={"file":(path.name,tmp,"application/octet-stream")},
                    data={**cfg,"version":profile!="auto"})
    result=status(job["id"],wait_seconds)
    if result["stage"]=="failed":
        return find(h.hexdigest(),exact) or result
    return result

