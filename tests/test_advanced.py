from api import main,rag,jobs,conversation
from tests.test_api import client,events,put
import pytest


def test_recall_no_retrieval(client,monkeypatch):
    monkeypatch.setattr(main,"retrieve",lambda q:pytest.fail("回忆不应触发检索"))
    result=events(client,question="我刚才问了什么？",history=[dict(q="什么是父子分块？")],provider="configured")
    assert result["done"]=="recall" and "父子分块" in result["delta"]
    assert "没有" in events(client,question="我刚才问了什么")["delta"]


def test_rewrite_summary_and_cloud_boundary(client,monkeypatch):
    put(client,"用户数据导出权限最长可以申请三天。")
    history=[dict(q=f"问题{i}",answer="旧回答。更多说明") for i in range(10)]
    history.append(dict(q="用户数据导出权限怎么办理？",answer="可以提交申请"))
    sent=[]
    async def stream(question,evidence):
        sent.append(question)
        yield "delta","ok"
    monkeypatch.setattr(main.inference.providers["deepseek"],"stream",stream)
    for share in [False,True]:
        r=events(client,question="那最长呢？",history=history,threshold=0,provider="deepseek",share_memory=share)
        assert r["memory"]["follow"] and "用户数据导出权限" in r["memory"]["query"]
        assert 0<len(r["memory"]["summary"])<=240
    assert sent[0]=="那最长呢？" and "旧回答" in sent[1]
    assert not conversation.plan(main.Question(question="货号 AX-9999 呢",history=history))[0]["follow"]


def test_md_and_active(client):
    raw="# 部署\n## 启动\n~~~sh\n# 不是标题\npnpm start\n~~~\n|参数|值|\n|---|---|\n|端口|8766|\n## 结束\n停止服务"
    a=rag.ingest("README.md",raw.encode(),100,20)["id"]
    b=rag.ingest("README.md",raw.encode(),100,20,splitter="markdown",version=True)["id"]
    data=client.get(f"/api/docs/{b}").json()
    code=next(x for x in data if "pnpm" in x["text"])
    assert code["chapter_title"]=="部署 › 启动" and "不是标题" in code["text"]
    assert all(raw[r["char_start"]:r["char_end"]]==r["text"] for r in data)
    client.post(f"/api/docs/{a}/activate").raise_for_status()
    assert {r["doc"] for r in rag.search("pnpm",None,5,hybrid=True)[0]}=={a}
    client.delete(f"/api/docs/{a}").raise_for_status()
    assert client.get("/api/docs").json()["items"][0]["latest"]


def test_recover_and_no_double_commit(client,monkeypatch):
    queue=[]
    monkeypatch.setattr(jobs.worker,"submit",lambda *args:queue.append(args))
    key=client.post("/api/imports",files={"file":("恢复.txt","重启后重建".encode())}).json()["id"]
    queue.clear()
    jobs.restore()
    fn,j,path=queue.pop()
    assert j["recovered"]
    fn(j,path)
    assert j["stage"]=="ready"
    jobs.restore()
    assert not queue and jobs.jobs[key]["stage"]=="ready"
    assert len(client.get("/api/docs").json()["items"])==1
    client.delete("/api/imports/"+key)
    jobs.restore()
    assert not jobs.jobs


def test_cross(client):
    if not (rag.MODEL/"rerank/model_quantized.onnx").exists():
        pytest.skip("未安装重排模型")
    put(client,"明天天气晴朗。\n\n小猫最喜欢吃鱼。")
    response=client.post("/api/search",json=dict(question="猫爱吃什么",cross=True,threshold=0)).json()
    assert "鱼" in response["refs"][0]["text"] and "cross_score" in response["refs"][0]

