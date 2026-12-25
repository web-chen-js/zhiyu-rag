"""会话由浏览器隔离。只使用当前请求提供的历史，不在服务端缓存聊天。"""
import re
from pydantic import BaseModel, Field
from .retrieval import identifiers


class Turn(BaseModel):
    q:str=Field(max_length=400)
    answer:str=Field("",max_length=600)
    recall:bool=False


FOLLOW=re.compile(r"^(那|那么|还有|然后|他|她|它|他们|这个|这位|上述|其中|为什么|具体|再说|继续|展开|后来|最后|如果|最长|最短|多久|多少|如何申请|怎么办)|呢[？?]?$")
ASK=re.compile(r"^(?:请问|告诉我|你还记得|还记得)?我?(?:刚才|刚刚|刚|之前|上次|上一轮|前面|上一个|上一条)?(?:我)?(?:都)?(?:问过|问的|问了|问)(?:你)?(?:的)?(?:问题)?(?:是|有)?(?:什么|哪些|啥)(?:问题|内容)?(?:吗|来着)?$")
ANSWER=re.compile(r"^(?:你)?(?:刚才|刚刚|之前|上一轮|上次)(?:你)?(?:说|答|回答)了?(?:什么|啥)$")


def plan(q):
    history=q.history
    text=re.sub(r"[\s，,？?。！!]+","",q.question)
    old=history[:-3]
    # 抽取较早轮次的问题和答案首句，保留最近的有效信息。
    brief=[]
    for t in old:
        if not t.recall:
            first=re.split(r"[。！？\n]",t.answer)[0][:45]
            brief.append(t.q[:42]+(" → "+first if first else ""))
    summary="；".join(brief[-5:])[-240:]
    result=dict(query=q.question,turns=len(history),compressed=min(5,len(old)),summary=summary,follow=False)
    if ASK.fullmatch(text) or re.fullmatch(r"我?(刚才|刚刚|之前)?(问了?|说了?)(你)?(什么|啥)(问题)?(啊|呀|吗)?",text) or ANSWER.fullmatch(text) or text in ("我上一个问题是什么","上一个问题是什么","我上一条消息是什么","总结一下我们的对话","总结一下之前的对话","我都问过什么","我之前问过哪些问题"):
        if not history:
            answer="当前没有可回顾的对话。请确认会话记忆已开启。"
        elif text.startswith("总结") or "哪些" in text or "都问" in text:
            answer="\n".join(f"{i}. {t.q}"+(" — "+t.answer[:80] if t.answer else "") for i,t in enumerate(history,1) if not t.recall) or "暂无其他问题。"
        elif ANSWER.fullmatch(text):
            answer=history[-1].answer or "上一轮没有可用的回答。"
        else:
            answer="你上一条问的是：“"+history[-1].q+"”"
        return result,answer,""
    meaningful=[t for t in history if not t.recall]
    if meaningful and q.rewrite and len(q.question)<=90 and FOLLOW.search(q.question) and not identifiers(q.question):
        anchor=next((t for t in reversed(meaningful) if not FOLLOW.search(t.q) or identifiers(t.q)),meaningful[-1])
        subject=anchor.q[:220].rstrip("？?。 ")
        result.update(query=subject+" "+q.question,follow=True)
    if not result["follow"]:
        return result,None,q.question
    # 历史仅辅助理解，不作为资料引用。生成上下文有独立的长度限制。
    last=meaningful[-1]
    prompt=("对话背景（仅用于理解指代，事实请核对原文）："+summary[-120:]+
            "\n上轮问题："+last.q[:100]+"\n上轮回答摘录："+last.answer[:120]+
            "\n当前问题："+result["query"])
    return result,None,prompt

