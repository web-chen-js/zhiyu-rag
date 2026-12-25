"""复用本机 BGE。切分时比较相邻句组，重排时比较候选中的局部语义。"""
from .structure import windows, END


def groups(text,width):
    ends=[m.end() for m in END.finditer(text)]+[len(text)]
    return [(a,b) for a,b in windows(text,width,0,ends) if text[a:b].strip()]


def semantic_spans(text,width,overlap,embed,progress):
    # 先将极短的句子合成小组，再选择相似度较低的位置分开话题。
    units=groups(text,max(40,width//3))
    previous=None
    start=0
    for batch in range(0,len(units),48):
        progress()
        spans=units[batch:batch+48]
        vectors=embed([text[i:j] for i,j in spans])
        for k,((a,b),vector) in enumerate(zip(spans,vectors),batch):
            if previous is not None and (b-start>width or
                    (a-start>=width//2 and float(previous@vector)<.52)):
                yield start,units[k-1][1]
                start=a
                for j in range(k-1,-1,-1):
                    if a-units[j][0]>overlap or b-units[j][0]>width:
                        break
                    start=units[j][0]
            previous=vector
    if units:
        yield start,units[-1][1]


def rerank(question,refs,embed):
    if not refs:
        return
    passages=[]
    slices=[]
    for r in refs:
        start=len(passages)
        text=r["text"]
        passages.extend(text[a:b] for a,b in groups(text,140))
        slices.append(slice(start,len(passages)))
    vectors=embed(["为这个句子生成表示以用于检索相关文章："+question,*passages])
    scores=vectors[1:]@vectors[0]
    for rank,(r,span) in enumerate(zip(refs,slices),1):
        r["original_rank"]=rank
        r["local_score"]=round(float(max(scores[span],default=r["score"])),4)
    refs.sort(key=lambda r:-(r["local_score"]*.6+r["score"]*.25+min(1,r["rrf"]*6)*.15))

