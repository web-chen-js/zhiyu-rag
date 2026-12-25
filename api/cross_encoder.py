"""对少量候选的 (问题, 片段) 联合编码，首次使用再加载 CPU 模型。"""
from functools import lru_cache
from threading import Lock
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer
from fastapi import HTTPException
from .rag import MODEL

lock=Lock()


@lru_cache(maxsize=1)
def model():
    root=MODEL/"rerank"
    if not (root/"model_quantized.onnx").exists() or not (root/"tokenizer.json").exists():
        raise HTTPException(503,"请先运行 scripts/download_reranker.py 下载重排模型")
    tokenizer=Tokenizer.from_file(str(root/"tokenizer.json"))
    tokenizer.enable_padding(pad_id=1,pad_token="<pad>")
    tokenizer.enable_truncation(max_length=512)
    opts=ort.SessionOptions()
    opts.intra_op_num_threads=3
    engine=ort.InferenceSession(str(root/"model_quantized.onnx"),opts,providers=["CPUExecutionProvider"])
    return tokenizer,engine


def rank(question,refs):
    if not refs:
        return
    with lock:
        tokenizer,engine=model()
        for offset in range(0,len(refs),4):
            batch=refs[offset:offset+4]
            encoded=tokenizer.encode_batch([(question,r["text"]) for r in batch])
            inputs={"input_ids":np.array([t.ids for t in encoded],dtype=np.int64),
                    "attention_mask":np.array([t.attention_mask for t in encoded],dtype=np.int64)}
            values=engine.run(None,inputs)[0].reshape(-1)
            for i,(r,value) in enumerate(zip(batch,values),offset+1):
                r.update(original_rank=i,cross_score=round(float(value),4))
    refs.sort(key=lambda r:-r["cross_score"])

