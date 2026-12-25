"""仅获取公开的模型权重，按校验值确认下载完整后才启用。"""
from pathlib import Path
from hashlib import sha256
from urllib.request import urlopen
import shutil

dest = Path(__file__).resolve().parents[1] / "models"
dest.mkdir(exist_ok=True)
files = [
    ("bge.onnx","Xenova/bge-small-zh-v1.5/resolve/master/onnx/model_quantized.onnx",
     "15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc"),
    ("tokenizer.json","Xenova/bge-small-zh-v1.5/resolve/master/tokenizer.json",
     "48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26"),
    ("qwen.gguf","Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/master/qwen2.5-0.5b-instruct-q4_k_m.gguf",
     "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db")
]
import sys
from urllib.error import URLError

def digest(path):
    h=sha256()
    with path.open("rb") as f:
        for buf in iter(lambda:f.read(1048576),b""):
            h.update(buf)
    return h.hexdigest()

for name,url,expected in files:
    if name=="qwen.gguf" and "--with-chat" not in sys.argv:
        continue
    path=dest/name
    if path.exists():
        if digest(path)!=expected:
            raise SystemExit(f"Checksum mismatch: {name}. Move this file aside and retry.")
        continue
    tmp=dest/(name+".partial")
    for source in ("https://huggingface.co/"+url.replace("/master/","/main/"),
                   "https://www.modelscope.cn/models/"+url):
        try:
            with urlopen(source,timeout=90) as response,tmp.open("wb") as out:
                shutil.copyfileobj(response,out)
            if digest(tmp)!=expected:
                raise ValueError("checksum mismatch")
            tmp.replace(path)
            print(name,"OK")
            break
        except (OSError,URLError,ValueError) as exc:
            print(name,exc,file=sys.stderr)
        finally:
            tmp.unlink(missing_ok=True)
    else:
        raise SystemExit(f"Failed to download {name}")
