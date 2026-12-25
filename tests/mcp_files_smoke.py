"""本机临时文档验证。只清理本次生成且内容唯一的测试记录。"""
import asyncio
import sys
from mcp_files import PORT
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
import hashlib
import httpx
import mcp_server
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp_files import BASE,find
from ask_file import ask


async def run():
    with TemporaryDirectory() as folder:
        root=Path(folder)
        tag=uuid4().hex
        file=root/("临时 测试-"+tag+".md")
        file.write_text("# 出行安排\n雨天集合地点为蓝莓大厅。\n\n"+tag,encoding="utf8")
        digest=hashlib.sha256(file.read_bytes()).hexdigest()
        assert not find(digest)
        question="雨天集合地点在哪里？"
        cfg=StdioServerParameters(env={"ZHIYU_PORT":str(PORT)},command=sys.executable,args=["-X","utf8",str(Path(mcp_server.__file__).resolve()),"--allow-root",str(root)])
        try:
            async with stdio_client(cfg) as pipes:
                async with ClientSession(*pipes) as session:
                    await session.initialize()
                    names={t.name for t in (await session.list_tools()).tools}
                    assert names=={"search_file","import_file","import_status","list_documents","search_knowledge"}
                    denied=await session.call_tool("import_file",{"path":str(Path("README.md").resolve())})
                    assert denied.isError
                    result=await session.call_tool("import_file",{"path":str(file),"wait_seconds":0})
                    assert not result.isError,result.content
                    state=result.structuredContent
                    for _ in range(10):
                        status=await session.call_tool("import_status",dict(task_id=state["task_id"],wait_seconds=3))
                        state=status.structuredContent
                        if state["stage"] in ("ready","failed"):
                            break
                    assert state["stage"]=="ready",state
                    ready=await session.call_tool("search_knowledge",dict(doc=state["doc"],question=question))
                    hits=ready.structuredContent["sources"]
                    assert hits and all(r["doc"]==state["doc"] for r in hits)
                    assert any("蓝莓大厅" in r["text"] for r in hits)
            reused=await ask(str(file),question)
            assert reused["reused"] and reused["doc"]==state["doc"] and reused["sources"]
            print("5 tools, deny outside folder, import, poll, scoped search and single-file reuse OK")
        finally:
            record=find(digest)
            if record and record["name"]==file.name:
                httpx.delete(BASE+"docs/"+str(record["doc"]),trust_env=False).raise_for_status()
                assert not find(digest)


if __name__=="__main__":
    asyncio.run(run())

