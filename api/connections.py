"""单用户本机服务。只允许向预设地址提交对应供应商的 Key。"""
import json
import os
from pathlib import Path
from uuid import uuid4
from contextlib import aclosing
import httpx
from fastapi import APIRouter, HTTPException, Request
from .deepseek import Compatible, ProviderError

router=APIRouter(prefix="/api/models")
presets={p["id"]:p for p in json.loads(Path(__file__).with_name("presets.json").read_text("utf8"))}
# 允许本机管理员指定一个自有兼容服务，浏览器不能覆盖密钥目的地。
custom=os.getenv("RAG_COMPAT_URL","").rstrip("/")
if custom.startswith(("https://","http://127.0.0.1:","http://localhost:")):
    presets["custom"]=dict(id="custom",label="自定义兼容接口",endpoint=custom,models=[],defaultModel="")
profiles={}


def resolve(connection):
    for ident,engine in list(profiles.values()):
        if ident==connection:
            return engine
    raise ProviderError("配置已更改，请刷新页面并重新选择模型。")


@router.get("")
def catalog():
    return {"presets":list(presets.values()),"saved":[
        dict(id=k,connection=i,model=e.model,label=presets[k]["label"])
        for k,(i,e) in list(profiles.items())]}


@router.post("/{action}")
async def configure(action:str,request:Request):
    if request.headers.get("x-rag-config")!="1":
        raise HTTPException(403,"请从本机模型页面操作")
    # 不将密钥包含在参数校验错误或响应里。
    try:
        data=await request.json()
        name=data["id"]
        preset=presets[name]
        key=data.get("key","").strip()
        model=data.get("model","").strip()
    except (ValueError,TypeError,KeyError,AttributeError):
        raise HTTPException(400,"请检查供应商与输入格式") from None
    if action=="remove":
        profiles.pop(name,None)
        return catalog()
    if not key and name in profiles:
        key=profiles[name][1].key
    if not key or len(key)>4096 or not key.isascii() or not key.isprintable() or " " in key:
        raise HTTPException(400,"请检查 API Key")
    if action=="list":
        try:
            async with httpx.AsyncClient(timeout=15,trust_env=False) as c:
                response=await c.get(preset["endpoint"]+"/models",headers={"Authorization":"Bearer "+key})
                response.raise_for_status()
                models=list(dict.fromkeys(r["id"] for r in response.json()["data"]
                    if isinstance(r.get("id"),str) and r["id"] and len(r["id"])<=200))
                if models:
                    return {"models":models}
        except (httpx.HTTPError,ValueError,KeyError,TypeError,AttributeError):
            pass
        raise HTTPException(400,"拉取失败，请检查密钥，或手动填写模型 ID。")
    if not model or len(model)>200 or not model.isprintable() or model==key:
        raise HTTPException(400,"请填写模型 ID")
    engine=Compatible(endpoint=preset["endpoint"],model=model,key=key)
    if action=="save":
        profiles[name]=(uuid4().hex,engine)
        return catalog()
    if action=="test":
        try:
            async with aclosing(engine.stream("请只回复 OK","OK")) as stream:
                async for _ in stream:
                    pass
        except ProviderError as exc:
            raise HTTPException(400,str(exc)) from None
        return {"ok":True}
    raise HTTPException(404,"未知操作")
