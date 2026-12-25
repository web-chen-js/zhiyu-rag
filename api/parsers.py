"""各解析器统一产出 (页码, 原文)，无页码时使用 0。"""
import io
import zipfile
from pathlib import Path
from docx import Document
from threading import Lock
pdf_lock=Lock()


def text(raw, progress):
    """以块读取，优先保留自然段。无换行的超长文本也不会整本读入。"""
    import codecs
    from contextlib import closing
    with closing(raw.open("rb") if isinstance(raw,Path) else io.BytesIO(raw)) as src:
        head=src.read(4)
        encoding="utf-16" if head.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-8-sig"
        src.seek(0)
        try:
            decoder=codecs.getincrementaldecoder(encoding)()
            for block in iter(lambda:src.read(1048576), b""):
                decoder.decode(block)
            decoder.decode(b"",final=True)
        except UnicodeDecodeError:
            encoding="gb18030"
        src.seek(0)
        with io.TextIOWrapper(src,encoding=encoding) as stream:
            carry=""
            while block := stream.read(262144):
                content=carry+block
                if "\0" in content:
                    raise ValueError("请上传纯文本或 Markdown")
                cut=content.rfind("\n\n")
                if cut<1 and len(content)>524288:
                    cut=max(content.rfind("\n"),content.rfind("。"),len(content)-1024)+1
                if cut>0:
                    yield 0,content[:cut]
                    carry=content[cut:]
                else:
                    carry=content
            if carry:
                yield 0,carry


def pdf(raw, progress):
    import pypdfium2 as pdfium
    import numpy as np
    # PDFium 的操作串行执行，遇到无文字层页面再启动本地 OCR。
    from contextlib import closing
    with pdf_lock, closing(pdfium.PdfDocument(raw)) as document:
        ocr=None
        scanned=0
        for i in range(len(document)):
            progress(page=i+1,pages=len(document))
            page=document[i]
            try:
                layer=page.get_textpage()
                content=layer.get_text_bounded()
                layer.close()
                if not content.strip():
                    scanned+=1
                    progress(ocr=scanned,stage="ocr")
                    if ocr is None:
                        from rapidocr_onnxruntime import RapidOCR
                        ocr=RapidOCR(intra_op_num_threads=2,inter_op_num_threads=1)
                    scale=1800/max(page.get_size())
                    bitmap=page.render(scale=scale)
                    try:
                        lines,_=ocr(np.ascontiguousarray(bitmap.to_numpy()[:,:,:3]))
                        content="\n".join(line[1] for line in (lines or []))
                    finally:
                        bitmap.close()
                    progress(stage="split")
                yield i+1,content
            finally:
                page.close()


def word(raw, progress):
    with zipfile.ZipFile(raw if isinstance(raw,Path) else io.BytesIO(raw)) as z:
        if sum(f.file_size for f in z.infolist()) > 400 * 1024**2:
            raise ValueError("Word 文档解压后过大")
    doc = Document(raw if isinstance(raw,Path) else io.BytesIO(raw))
    parts = [p.text for p in doc.paragraphs]
    parts.extend(" | ".join(c.text for c in row.cells) for t in doc.tables for row in t.rows)
    yield 0, "\n".join(parts)


PARSERS = {".txt": text, ".text": text, ".md": text, ".pdf": pdf, ".docx": word}


def pages(name, raw, progress):
    parse = PARSERS.get(Path(name).suffix.lower())
    if not parse:
        raise ValueError("仅支持 PDF、DOCX、TXT 和 Markdown")
    yield from parse(raw, progress)
