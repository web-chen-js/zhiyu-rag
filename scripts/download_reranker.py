"""下载数据文件并核对固定摘要，不执行模型仓库代码。"""
import hashlib
from pathlib import Path
import subprocess

target=Path(__file__).resolve().parents[1]/"models"/"rerank"
target.mkdir(exist_ok=True)
for name,digest in [('tokenizer.json','48564c5c7d3fa64d85d95e65414a542385f88b0f128fd8d4163fd7a57f2be05c'),
                    ('onnx/model_quantized.onnx','dd98f3e67837d23210a6b7550c08cced4f61845b940ac45be3565840a10f3244')]:
    dest=target/Path(name).name
    if dest.exists() and hashlib.sha256(dest.read_bytes()).hexdigest()==digest:
        continue
    tmp=dest.with_suffix('.part')
    for domain in ('modelscope.cn/models','hf-mirror.com','huggingface.co'):
        url=f'https://{domain}/Xenova/bge-reranker-base/resolve/master/{name}' if 'modelscope' in domain else f'https://{domain}/Xenova/bge-reranker-base/resolve/main/{name}'
        if subprocess.call(['curl','-fsSL','--connect-timeout','12','--max-time','240',url,'-o',str(tmp)])==0 and hashlib.sha256(tmp.read_bytes()).hexdigest()==digest:
            tmp.replace(dest)
            print(dest,flush=True)
            break
    else:
        raise RuntimeError('未能获取校验通过的文件 '+name)
