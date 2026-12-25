"""按行解析常用 ATX 标题、围栏代码、管道表格和列表。保留解析文本偏移。"""
import re
from .structure import windows

HEADING=re.compile(r'^ {0,3}(#{1,6})[ \t]+(.+)$')
FENCE=re.compile(r'^ {0,3}(\x60{3,}|~{3,})')
LIST=re.compile(r'^\s*(?:[-+*]|\d+[.)])\s+')


def markdown(pages,cfg,tokenizer,progress):
    stack={}
    offset=chapter=pid=0
    fence=""
    for page,text in pages:
        progress(chars=offset+len(text))
        blocks=[]
        start=pos=0
        kind=""
        def flush():
            if pos>start and text[start:pos].strip():
                blocks.append((start,pos,chapter," › ".join(stack.values()),kind))
        for line in text.splitlines(keepends=True):
            mark=FENCE.match(line)
            heading=HEADING.match(line)
            if fence:
                pos+=len(line)
                if mark and mark[1].startswith(fence) and not line[mark.end():].strip():
                    flush()
                    fence=kind=""
                    start=pos
                continue
            next_kind=("code" if mark else "header" if heading else "table" if "|" in line
                       else "list" if LIST.match(line) else "prose")
            if heading or mark or next_kind!=kind or not line.strip():
                flush()
                start=pos
            if heading:
                chapter+=1
                level=len(heading[1])
                stack={k:v for k,v in stack.items() if k<level}
                stack[level]=heading[2].strip()[:150]
            if mark:
                fence=mark[1]
            kind=next_kind
            pos+=len(line)
        flush()
        # 标题与紧跟正文在能放下时合并；代码和表格保持独立。
        groups=[]
        for a,b,num,path,kind in blocks:
            if groups and groups[-1][2]==num and kind in ("prose","list") and groups[-1][4] in ("prose","list","header") and b-groups[-1][0]<=cfg["width"]:
                groups[-1]=(groups[-1][0],b,num,path,kind)
            else:
                groups.append((a,b,num,path,kind))
        end_parent=-1
        for i,(a,b,num,path,kind) in enumerate(groups):
            if cfg["parent"] and i>end_parent:
                end_parent=i
                while end_parent+1<len(groups) and groups[end_parent+1][2]==num and groups[end_parent+1][1]-a<=cfg["parent"]:
                    end_parent+=1
                pid+=1
                parent=text[a:groups[end_parent][1]]
            block=text[a:b]
            edges=[m.end() for m in re.finditer(r'\n',block)]+[len(block)]
            for j,k in windows(block,cfg["width"],0 if kind in ("code","table") else cfg["overlap"],edges):
                raw=block[j:k]
                part=raw.strip()
                if not part:
                    continue
                start=offset+a+j+len(raw)-len(raw.lstrip())
                count=len(tokenizer.encode(part).ids)
                if count>512:
                    raise ValueError("片段超过模型限制，请降低切片长度")
                if cfg["parent"] and len(parent)>cfg["parent"]:
                    if j:
                        pid+=1
                    big=part
                else:
                    big=parent if cfg["parent"] else None
                yield page,part,num,path,pid or None,start,start+len(part),count,big
        offset+=len(text)

