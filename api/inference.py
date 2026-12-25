"""本地推理适配器。所有模型进程操作都受同一把锁保护。"""
import asyncio
import os
import secrets
import subprocess
import httpx
from . import rag
from .deepseek import DeepSeek


class LocalModel:
    def __init__(self):
        self.engine = self.port = None
        self.key = secrets.token_urlsafe()
        self.lock = asyncio.Lock()

    def available(self):
        return (rag.MODEL / "qwen.gguf").is_file()

    async def close(self):
        proc = self.engine
        self.engine = self.port = None
        if proc:
            if proc.poll() is None:
                proc.kill()
            await asyncio.to_thread(proc.wait, 5)
            proc.stdin.close()
            proc.stdout.close()

    async def boot(self):
        await self.close()
        self.engine = subprocess.Popen(
            ["node", "api/engine.mjs"], cwd=rag.BASE, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, env={**{k:v for k,v in os.environ.items() if k!="DEEPSEEK_API_KEY"}, "RAG_INTERNAL":self.key})
        line = await asyncio.wait_for(asyncio.to_thread(self.engine.stdout.readline), 45)
        if not line.startswith(b"PORT="):
            raise RuntimeError("模型加载失败")
        self.port = int(line[5:])

    async def stream(self, question, evidence):
        if not self.available():
            raise FileNotFoundError("缺少模型")
        if self.lock.locked():
            yield "status", "正在等待本地模型"
        await asyncio.wait_for(self.lock.acquire(), 90)
        complete = False
        try:
            if not self.port or self.engine.poll() is not None:
                yield "status", "正在加载本地模型"
                await self.boot()
            yield "status", "正在生成回答"
            async with httpx.AsyncClient(timeout=75,trust_env=False) as client:
                async with client.stream("POST", f"http://127.0.0.1:{self.port}/",
                        json={"question":question,"context":evidence},
                        headers={"Authorization":self.key}) as response:
                    response.raise_for_status()
                    async for delta in response.aiter_text():
                        if delta:
                            complete = True
                            yield "delta", delta
                    if not complete:
                        raise RuntimeError("生成结果为空")
        except BaseException:
            # 断开或超时后终止本轮独占的推理进程，下一轮自动重启。
            await self.close()
            raise
        finally:
            self.lock.release()


local = LocalModel()

providers = {"local":local, "deepseek":DeepSeek()}
