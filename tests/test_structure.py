import time
from api import main, rag
from tests.test_api import client

text="第1章 山城\n"+("“什么时候出发？”\n明天清晨出发，乘坐火车。\n"*34)+"\n第2章 码头\n渡轮在晚上抵达。"
cfg=dict(width=120,overlap=25,aggregate=True,chapters=True,parent=500,splitter="sentence")


def test_structure(client):
    doc=rag.ingest("测试.txt",text.encode(),**cfg)["id"]
    rows=client.get(f"/api/docs/{doc}?limit=100").json()
    assert rows[-1]["chapter"]==2
    assert all(r["text"]==text[r["char_start"]:r["char_end"]] and r["tokens"]<=512 for r in rows)
    for mode in ("parent","neighbors"):
        q=main.Question(question="明天出发",context=mode,doc=doc,threshold=0,limit=4,rerank=True)
        result=main.retrieve(q)
        refs=[r for r in result["refs"] if r["decision"]=="入选"]
        assert 0<result["used"]<=1350 and refs[0]["original_rank"]
        if mode=="parent":
            assert len(refs)==len({r["parent_id"] for r in refs})
        for r in refs:
            assert r["text"] in r.get("context_text",r["text"])
            if r["chapter"]==1:
                assert "渡轮" not in r.get("context_text","")


def test_preview_and_versions(client,monkeypatch):
    def job(**data):
        files={} if "source_doc" in data else {"file":("test.txt",text.encode())}
        key=client.post("/api/imports",data={**cfg,**data},files=files).json()["id"]
        for _ in range(500):
            j=next(r for r in client.get("/api/imports").json() if r["id"]==key)
            if j["stage"] in main.jobs.terminal:
                return j
            time.sleep(.02)
        raise AssertionError("timeout")
    with monkeypatch.context() as m:
        m.setattr(rag,"embed",lambda _:1/0)
        preview=job(preview_only=True)
        assert preview["stage"]=="preview" and preview["stats"]["chapters"]==2
        assert not client.get("/api/docs").json()["items"]
    first=job()
    assert first["stage"]=="ready" and first["total"]==preview["total"]
    second=job(source_doc=first["doc"],width=150)
    assert second["stage"]=="ready"
    assert job(source_doc=first["doc"],width=150)["stage"]=="failed"
    assert {r["doc"] for r in rag.search("出发",None,5,hybrid=True)[0]}=={second["doc"]}
    client.delete("/api/docs/"+str(second["doc"]))
    assert client.get("/api/docs").json()["items"][0]["latest"]
    with rag.db() as con:
        for table in ["parents","locations","versions","originals"]:
            assert not con.execute(f"SELECT 1 FROM {table} WHERE doc=?",(second["doc"],)).fetchone()


def test_semantic(client):
    result=rag.ingest("章节.txt",text.encode(),**{**cfg,"splitter":"semantic"})
    assert result["stats"]["longest"]<=120
    assert result["stats"]["parents"]>1

