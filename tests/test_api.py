"""所有写入指向临时库。模型替身可捕获实际发送的证据。"""
import json
from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient
from api import main, rag


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(rag, "DB", tmp_path/"library.sqlite3")
    with TestClient(main.app) as c:
        yield c


def put(c, text, name="制度.txt"):
    return c.post("/api/docs", files={"file": (name,text.encode())})


def events(c, **kwargs):
    response = c.post("/api/chat",json={"question":"授权期限",**kwargs})
    assert response.status_code == 200
    return {entry.splitlines()[0][7:]:json.loads(entry.splitlines()[1][6:])
            for entry in response.text.strip().split("\n\n")}


def test_empty_examples(client):
    assert not client.get("/api/docs").json()["items"]
    assert client.post("/api/examples").json()["added"] == 3
    assert client.post("/api/examples").json()["added"] == 0
    assert client.post("/api/search",json={"question":"   "}).status_code == 422


def test_b01_race(client):
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda name:put(client,"重复测试",name),["A.txt","B.txt"]))
    assert sorted(r.status_code for r in results)==[200,409]
    assert len(client.get("/api/docs").json()["items"])==1


def test_b02_retry(client,monkeypatch):
    text = "\n\n".join([f"入库测试{i}" for i in range(79)])
    real = rag.encoder
    class Fault:
        calls = 0
        get_inputs = real.get_inputs
        def run(self,*args):
            self.calls += 1
            if self.calls == 7:
                raise RuntimeError("batch 7")
            return real.run(*args)
    with monkeypatch.context() as m:
        m.setattr(rag,"encoder",Fault())
        with pytest.raises(RuntimeError,match="batch 7"):
            rag.ingest("测试.txt",text.encode(),320,40)
    with rag.db() as con:
        for table in ["docs","chunks"]:
            assert con.execute("SELECT COUNT(*) FROM "+table).fetchone()[0]==0
    assert put(client,text).json()["count"] == 79


def test_b03_b04_b05(client,monkeypatch):
    sent = []
    async def stream(question,evidence):
        sent.append(evidence)
        yield "delta","测试"
    monkeypatch.setattr(main.inference.local,"stream",stream)
    doc = put(client,"\n\n".join(["授权期限3天。"*50]*6)).json()["id"]
    put(client,"授权期限7天。","另一份.txt")
    assert events(client,threshold=1)["done"]=="no_match"
    assert not sent
    data = events(client,doc=doc,limit=6,threshold=0)
    refs = data["sources"]["refs"]
    assert data["sources"]["candidates"]==6
    assert 0<len(refs)<6 and all(r["doc"]==doc for r in refs)
    assert sent == ["\n".join(r["text"] for r in refs)]
    assert len(sent[0])<=1350 and "7天" not in sent[0]


def test_b07_b08(client,monkeypatch):
    doc=put(client,"授权期限为三天").json()["id"]
    put(client,"授权期限为七天")
    monkeypatch.setattr(main.inference.local,"available",lambda:False)
    data=events(client,doc=doc,threshold=0)
    assert "failed" in data and "done" not in data
    payload={"question":"授权期限","doc":doc}
    assert client.post("/api/search",json=payload).json()["refs"]
    path=f"/api/docs/{doc}"
    assert client.delete(path).status_code==200
    assert client.get(path).status_code==404
    for url in ["/api/search","/api/chat"]:
        assert client.post(url,json=payload).status_code==404
    assert not rag.search("授权期限",doc,3)


def test_background_cancel_retry(client,monkeypatch):
    import threading
    import time
    entered, release=threading.Event(),threading.Event()
    original=rag.embed

    def hold(batch):
        entered.set()
        release.wait(5)
        return original(batch)

    def upload():
        return client.post("/api/imports",files={"file":("原始资料.text","资料内容".encode())}).json()["id"]

    def wait(key,stage):
        for _ in range(150):
            rows=client.get("/api/imports").json()
            if any(j["id"]==key and j["stage"]==stage for j in rows):
                return
            time.sleep(.03)
        pytest.fail(stage)

    with monkeypatch.context() as m:
        m.setattr(rag,"embed",hold)
        key=upload()
        assert entered.wait(4)
        client.delete("/api/imports/"+key)
        release.set()
        wait(key,"cancelled")
    assert client.get("/api/docs").json()["items"]==[]
    second=upload()
    wait(second,"ready")
    assert client.get("/api/docs").json()["items"][0]["count"]==1
    for k in [key,second]:
        client.delete("/api/imports/"+k)


def test_scan_path(tmp_path):
    from PIL import Image,ImageDraw,ImageFont
    from api.parsers import pdf
    from pathlib import Path
    font=Path("C:/Windows/Fonts/msyh.ttc")
    if not font.exists():
        pytest.skip("需要中文测试字体")
    im=Image.new("RGB",(800,400),"white")
    ImageDraw.Draw(im).text((65,110),"原始扫描资料 8362",font=ImageFont.truetype(str(font),54),fill="black")
    path=tmp_path/"scan.upload"
    im.save(path,format="PDF")
    result=list(pdf(path,lambda **kw:None))
    assert result[0][0]==1 and "8362" in result[0][1]


def test_exact_scope_and_missing(client,monkeypatch):
    a=put(client,"货号 AX-1095 的换货期限是 16 天。\n\n货号 AX-10950 可退货。").json()["id"]
    put(client,"货号 AX-1104 可退货。","其他.txt")
    r=client.post("/api/search",json={"doc":a,"question":"货号 ａｘ－１０９５ 的换货期限","threshold":0}).json()
    assert len(r["refs"])==1 and r["refs"][0]["matched_ids"]==["ax-1095"]
    hit=r["refs"][0]
    assert hit["rrf"]==pytest.approx(1/(12+hit["vector_rank"])+1.15/(12+hit["bm25_rank"]),abs=1e-6)
    monkeypatch.setattr(main.inference.local,"stream",lambda *_:pytest.fail("缺证时不能调用模型"))
    for q in ("AX-109","AX-1104","AX-1095 和 AX-1104 比较"):
        result=events(client,doc=a,question=q,threshold=0)
        assert result["done"]=="no_match" and not result["sources"]["refs"]
    assert events(client,question="AX-1095 和 AX-1104",threshold=0,limit=1)["done"]=="no_match"


def test_index_upgrade_and_delete(client):
    doc=put(client,"第12条 工单号 12345 处理流程").json()["id"]
    with rag.db() as con:
        con.execute("DELETE FROM chunk_fts")
        con.execute("DELETE FROM config WHERE k='fts_v1'")
    rag.init()
    rag.init()
    with rag.db() as con:
        assert con.execute("SELECT count(*) FROM chunk_fts").fetchone()[0]==1
    assert not main.retrieve(main.Question(question="第12条 工单号 12345",threshold=0))["missing"]
    assert events(client,question="第1条",threshold=0)["done"]=="no_match"
    client.delete(f"/api/docs/{doc}").raise_for_status()
    with rag.db() as con:
        assert con.execute("SELECT count(*) FROM chunk_fts").fetchone()[0]==0


def mock_cloud(monkeypatch,handler):
    import httpx
    from api.deepseek import DeepSeek
    monkeypatch.setenv("DEEPSEEK_API_KEY","test-only")
    monkeypatch.setitem(main.inference.providers,"deepseek",DeepSeek(httpx.MockTransport(handler)))


def test_cloud_stream(client,monkeypatch):
    import httpx
    doc=put(client,"授权期限 7 天。").json()["id"]
    put(client,"其他文档 15 天。","其他.txt")
    requests=[]
    class Parts(httpx.AsyncByteStream):
        async def __aiter__(self):
            for part in ('{"choices":[{"delta":{"reasoning_content":"ignore"}}]}',
                         '{"choices":[{"delta":{"content":"7"}}]}',
                         '{"choices":[{"delta":{"content":"天"},"finish_reason":"stop"}]}',
                         '{"choices":[],"usage":{"total_tokens":46}}','[DONE]'):
                raw=f"data: {part}\r\n\r\n".encode()
                for i in range(0,len(raw),3):
                    yield raw[i:i+3]
    def handler(req):
        requests.append(json.loads(req.content))
        assert req.headers["authorization"]=="Bearer test-only"
        return httpx.Response(200,stream=Parts())
    mock_cloud(monkeypatch,handler)
    assert client.get("/api/docs").json()["providers"]["deepseek"]
    assert events(client,question="AX-9999",provider="deepseek")["done"]=="no_match" and not requests
    response=client.post("/api/chat",json={"question":"授权期限","doc":doc,"provider":"deepseek","threshold":0})
    assert 'data: "7"' in response.text and 'data: "天"' in response.text and "ignore" not in response.text
    assert '"total_tokens": 46' in response.text and 'data: "complete"' in response.text
    body,=requests
    assert body["model"]=="deepseek-flash" and body["stream"] and body["thinking"]["type"]=="disabled"
    assert json.loads(body["messages"][-1]["content"])=={"问题":"授权期限","原文":"授权期限 7 天。"}


@pytest.mark.parametrize("status,body",[(401,"private"),(429,"private"),(200,"data: [DONE]\n"),
    (200,'data: {"choices":[{"delta":{"content":"partial"}}]}\n'),
    (200,'data: {"choices":[{"delta":{},"finish_reason":"length"}]}\n')])
def test_cloud_errors(client,monkeypatch,status,body):
    import httpx
    put(client,"授权期限 7 天。")
    mock_cloud(monkeypatch,lambda req:httpx.Response(status,text=body))
    res=events(client,provider="deepseek",threshold=0)
    assert "done" not in res and "private" not in res["failed"] and "test-only" not in res["failed"]


def test_cloud_unconfigured(client,monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY",raising=False)
    put(client,"授权期限 7 天。")
    assert "未配置" in events(client,provider="deepseek",threshold=0)["failed"]
    assert client.post("/api/chat",json={"question":"授权期限","provider":"other"}).status_code==422


def test_retrieval_regression():
    from tests.evaluate import run
    rows=[r for r in run(320) if r["mode"]=="hybrid"]
    assert len(rows)==56
    assert all(r["passed"] for r in rows if r["group"]!="项目手册")
    assert sum(r["passed"] for r in rows if r["group"]=="项目手册")>=6


def test_profile_chat(client,monkeypatch):
    from api import connections
    import httpx
    monkeypatch.setattr(connections,"profiles",{})
    headers={"X-Rag-Config":"1"}
    profile=dict(id="dashscope",model="qwen-plus",key="dummy-local-only")
    def post(action):
        return client.post("/api/models/"+action,json=profile,headers=headers)
    assert client.post("/api/models/save",json=profile).status_code==403
    response=post("save")
    assert profile["key"] not in response.text
    ident=response.json()["saved"][0]["connection"]
    def handler(req):
        assert req.url.host=="dashscope.aliyuncs.com"
        data=json.loads(req.content)
        assert data["model"]=="qwen-plus" and "thinking" not in data
        return httpx.Response(200,text='data: {"choices":[{"delta":{"content":"OK"},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n')
    connections.resolve(ident).transport=httpx.MockTransport(handler)
    put(client,"授权期限 7 天。")
    assert events(client,provider="configured",connection=ident,threshold=0)["delta"]=="OK"
    profile.update(key="",id="openai")
    assert post("save").status_code==400
    profile["id"]="dashscope"
    assert not post("remove").json()["saved"]
    assert "failed" in events(client,provider="configured",connection=ident,threshold=0)


def test_splitter_options(client):
    for mode in ("fixed","bge"):
        text=mode+"知识库测试"*100
        chunks=list(rag.split(text,100,0,mode))
        assert "".join(chunks)==text and max(map(len,chunks))<=100
        assert client.post("/api/docs",files={"file":("a.txt",text.encode())},data={"splitter":mode}).is_success
    assert client.post("/api/imports",files={"file":("a.txt",b"text")},data={"splitter":"unknown"}).status_code==422
