"""离线评测。项目 README 和仓库示例为真实文本，商品编号使用固定合成对照组。"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from api import rag
from api.main import Question, retrieve

# 提前指定应命中的原文关键词。空值表示资料未覆盖，预期拒答。
cases = [
    ("文件最大能上传多大？","200 MB"),
    ("扫描版 PDF 怎样处理？","自动识别"),
    ("每段默认多少字符？","320"),
    ("怎样逐段查看切分结果？","点击文档名称"),
    ("对话记录存在哪？","当前浏览器"),
    ("检索测试的相似度等于答案正确率吗？","不能代表答案正确率"),
    ("商品跨版本对比用什么定位？","供应商和货号"),
    ("重复规格的商品要如何处理？","暂停整款"),
    ("零售价最多保留几位小数？","两位小数"),
    ("提交权限申请需要填写哪些材料？","业务用途"),
    ("用户列表查看权限允许看哪些数据？","授权范围"),
    ("商品回传后改价怎么办？","重新确认"),
    ("明天伦敦天气如何？",None),
    ("公司年假有几天？",None),
    ("商品运输的运费是多少？",None),
    ("如何找回忘记的登录密码？",None),
    ("用户数据导出权限最长可以申请几天？","3 个连续自然日"),
    ("临时报表查看权限最长几天？","7 个连续自然日"),
    ("有 user:view 可以直接导出吗？","不能凭借查看权限"),
    ("能从供货价推算零售价吗？","不能从供货价推算"),
]



manual = [
    ("FastAPI 接口说明在哪个地址？", "8766/docs"),
    ("开发时哪个端口代理后端？", "5186"),
    ("本地数据库存在哪里？", "data/library.sqlite3"),
    ("怎样运行浏览器验收？", "pnpm test:browser"),
    ("如何启动本地服务？", "pnpm start"),
    ("重新切片要保留哪种文件？", "源文件"),
    ("浏览器刷新能恢复任务吗？", "刷新网页可恢复"),
    ("如何运行大文件导入测试？", "tests/large.mjs"),
    ("默认片段重叠多少字符？", "重叠 40"),
    ("怎样检查模型文件的校验值？", "校验值"),
]


def prepare(width):
    rag.init()
    for file in sorted((rag.BASE/"examples").glob("*")):
        rag.ingest(file.name,file.read_bytes(),width,40)
    examples = [("示例",None,q,answer) for q,answer in cases]
    # 示例保持原有三份文档的检索范围，其他两组固定到各自文档。
    yield examples
    path=Path(__file__).with_name("manual_fixture.md")
    doc=rag.ingest(path.name,path.read_bytes(),width,40)["id"]
    yield [("项目手册",doc,q,answer) for q,answer in manual]
    text="\n\n".join(f"货号 AX-{1080+i} 的售后换货期限为 {i+1} 天。" for i in range(20))
    doc=rag.ingest("商品.md",text.encode(),width,40)["id"]
    yield [("近似货号",doc,f"货号 AX-{n} 的换货期限是几天？",
            f"AX-{n} 的售后换货期限为 {n-1079} 天" if n<1100 else None)
           for n in range(1080,1106)]


def run(width):
    previous=rag.DB
    report=[]
    try:
        with TemporaryDirectory() as tmp:
            rag.DB=Path(tmp)/"benchmark.db"
            for group in prepare(width):
                for label,doc,q,expected in group:
                    baseline=rag.search(q,doc,3)
                    result=retrieve(Question(question=q,doc=doc))
                    for mode,rows in [("vector",baseline),("hybrid",result["refs"])]:
                        chosen=[r for r in rows if (r["score"]>=.55 if mode=="vector" else r["decision"]=="入选")]
                        rank=next((i for i,r in enumerate(rows,1) if expected and expected in r["text"]),None)
                        ok=any(expected in r["text"] for r in chosen) if expected else not chosen
                        report.append(dict(group=label,mode=mode,question=q,expected=expected,rank=rank,
                                           passed=ok,selected=[r["idx"] for r in chosen]))
    finally:
        rag.DB=previous
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--json",type=Path,help="保存逐题结果")
    args=parser.parse_args()
    reports={}
    for width in (320,100):
        reports[width]=run(width)
        for name in ["示例","项目手册","近似货号"]:
            for mode in ["vector","hybrid"]:
                rows=[r for r in reports[width] if r["group"]==name and r["mode"]==mode]
                yes=[r for r in rows if r["expected"]]
                no=[r for r in rows if not r["expected"]]
                print(width,name,mode,"top1",sum(r["rank"]==1 for r in yes),"top3",sum(bool(r["rank"]) for r in yes),
                      f'入选 {sum(r["passed"] for r in yes)}/{len(yes)}',
                      f'拒答 {sum(r["passed"] for r in no)}/{len(no)}' if no else "")
                if mode=="hybrid":
                    for r in rows:
                        if not r["passed"]:
                            print("  未通过",r["question"])
    if args.json:
        args.json.write_text(json.dumps(reports,ensure_ascii=False,indent=2),encoding="utf-8")

