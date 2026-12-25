"""扩展发生在排序和阈值判断之后，命中的子块依然可供引用。"""


def expand(con, refs, q, keys):
    budget=(1000 if q.history and q.rewrite else 1350) if q.provider=="local" else q.cloud_budget
    remaining=budget
    seen=set()
    used=0
    for r in refs:
        doc,idx=r["doc"],r["idx"]
        meta=con.execute("SELECT chapter,chapter_title,parent_id,char_start,char_end,tokens FROM locations WHERE doc=? AND idx=?",(doc,idx)).fetchone()
        if meta:
            r.update(dict(meta))
        accepted=(r["score"]>=q.threshold or
                  (q.threshold<=.55 and r["score"]+r["support"]>=q.threshold))
        if r.get("context_of"):
            accepted=refs[0]["decision"]=="入选" and refs[0].get("chapter")==r.get("chapter")
        if not accepted:
            r["decision"]="低于阈值"
            continue
        pid=r.get("parent_id")
        identity=(doc,"child",idx)
        text=r["text"]
        # 精确编号不扩大上下文，避免重新引入相似货号。
        if not keys and q.context=="parent" and pid:
            identity=(doc,"parent",pid)
            text=con.execute("SELECT text FROM parents WHERE doc=? AND pid=?",(doc,pid)).fetchone()[0]
        elif not keys and q.context=="neighbors" and meta:
            rows=con.execute("""SELECT c.idx,c.text,l.char_start,l.char_end FROM chunks c
                JOIN locations l USING(doc,idx) WHERE c.doc=? AND c.idx BETWEEN ? AND ?
                AND c.page=? AND l.chapter=? ORDER BY c.idx""",(doc,idx-q.radius,idx+q.radius,r["page"],meta["chapter"])).fetchall()
            fresh=[x for x in rows if (doc,"child",x["idx"]) not in seen]
            if identity not in seen:
                end=0
                parts=[]
                for x in fresh:
                    if parts and end<x["char_start"]:
                        parts.append("\n")
                    parts.append(x["text"][max(0,end-x["char_start"]):])
                    end=x["char_end"]
                text="".join(parts)
        if identity in seen:
            r["decision"]="上下文已包含"
            continue
        if used>=q.limit:
            r["decision"]="超过返回数量"
            continue
        title=r.get("chapter_title")
        prefix=title+"\n" if title and not text.startswith(title) else ""
        if len(prefix+text)+1>remaining:
            if (identity[1]=="parent" or q.context=="neighbors") and len(prefix+text)+1>budget and len(r["text"])+1<=remaining:
                text=r["text"]
                identity=(doc,"child",idx)
                r["fallback"]=True
            else:
                r["decision"]="超出上下文额度"
                continue
        if len(prefix+text)+1>remaining:
            prefix=""
        if not keys and q.context=="neighbors" and meta and not r.get("fallback"):
            seen.update((doc,"child",x["idx"]) for x in fresh)
        seen.add(identity)
        if prefix+text!=r["text"]:
            r["context_text"]=prefix+text
        r["decision"]="入选"
        remaining-=len(prefix+text)+1
        used+=1
    return budget,budget-remaining
