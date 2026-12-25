"""测试只写临时 SQLite，不改用户文档。"""
import io
import pytest
import numpy as np
from docx import Document
from pypdf import PdfWriter
from api import rag


@pytest.fixture
def db(tmp_path,monkeypatch):
    monkeypatch.setattr(rag,'DB', tmp_path/'test.db')
    rag.init()
    rag.import_examples()


def test_paragraph_and_overlap():
    assert list(rag.split("第一条\n\n第二条",100,20)) == ["第一条","第二条"]
    original="".join(chr(i) for i in range(20000,20321))
    chunks=list(rag.split(original,100,20))
    assert chunks[0][-20:]==chunks[1][:20]
    assert chunks[0]+''.join(c[20:] for c in chunks[1:])==original


def test_embedding():
    vectors=rag.embed(["中文语义检索","文档"])
    assert vectors.shape==(2,512)
    assert np.allclose(np.linalg.norm(vectors,axis=1),1)


def test_search(db):
    top=rag.search("用户数据导出权限最长可以申请几天？",None,3)
    assert "3 个连续自然日" in top[0]['text']
    assert top[0]['score']>0.55
    assert rag.search("明天伦敦天气如何？",None,1)[0]['score']<0.55


def test_isolation_duplicate_and_delete(db):
    content="草莓汽水配方里的冰块重量为九克。".encode()
    doc=rag.ingest('配方.md',content,320,40)['id']
    assert [s['doc'] for s in rag.search("汽水配方",doc,5)]==[doc]
    with pytest.raises(FileExistsError):
        rag.ingest('改名.txt',content,320,40)
    with rag.db() as c:
        c.execute("DELETE FROM docs WHERE id=?",(doc,))
    assert rag.search("汽水配方",doc,5)==[]


def test_word(db):
    word=Document()
    word.add_paragraph('青石桥于一九八六年重建。')
    word.add_table(1,1).cell(0,0).text='工程组'
    buf=io.BytesIO()
    word.save(buf)
    assert rag.ingest("bridge.docx",buf.getvalue(),320,40)['count']==1


def test_blank_pdf(db):
    doc=PdfWriter()
    doc.add_blank_page(width=300,height=400)
    buf=io.BytesIO()
    doc.write(buf)
    with pytest.raises(ValueError,match="未提取"):
        rag.ingest('blank.pdf',buf.getvalue(),320,40)


@pytest.mark.parametrize('name,data',[('a.html',b'<b>'),('a.txt',b''),('b.pdf',b'bad pdf'),('c.txt',b'x'*(rag.LIMIT+1))])
def test_invalid(db,name,data):
    with pytest.raises(ValueError):
        rag.ingest(name,data,320,40)

