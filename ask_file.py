"""一次性启动只获准导入指定文件的本地 MCP 客户端。"""
import argparse
import asyncio
import json
import sys
from mcp_files import PORT
import time
from pathlib import Path
import mcp_server
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp_files import local_path


async def ask(path,question,profile="auto",limit=3,timeout=900):
    file=str(local_path(path).resolve(strict=True))
    config=StdioServerParameters(env={"ZHIYU_PORT":str(PORT)},command=sys.executable,args=["-X","utf8",str(Path(mcp_server.__file__).resolve()),"--allow-file",file])
    async with stdio_client(config) as (reader,writer):
        async with ClientSession(reader,writer) as session:
            await session.initialize()
            async def call(name,params):
                response=await session.call_tool(name,params)
                if response.isError:
                    raise ValueError(response.content[0].text)
                return response.structuredContent
            deadline=time.monotonic()+timeout
            result=await call("search_file",dict(path=file,question=question,profile=profile,limit=limit,wait_seconds=min(timeout,5)))
            while result["stage"] not in ("ready","failed","cancelled"):
                if time.monotonic()>=deadline:
                    return result
                print(result["stage"],result.get("done"),"/",result.get("total"),file=sys.stderr)
                result=await call("import_status",dict(task_id=result["task_id"],wait_seconds=min(15,max(1,int(deadline-time.monotonic())))))
            if result["stage"]=="ready" and "sources" not in result:
                result.update(await call("search_knowledge",dict(doc=result["doc"],question=question,limit=limit)))
            return result


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("path")
    parser.add_argument("question")
    parser.add_argument("--profile",choices=["auto","novel","markdown","general"],default="auto")
    parser.add_argument("--limit",type=int,choices=range(1,7),default=3)
    parser.add_argument("--timeout",type=int,default=900)
    args=parser.parse_args()
    result=asyncio.run(ask(**vars(args)))
    print(json.dumps(result,ensure_ascii=False,indent=2))
    sys.exit(0 if result["stage"]=="ready" else 1 if result["stage"]=="failed" else 2)

