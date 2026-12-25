> Historical test fixture only. For current instructions see README.md. 历史评测语料，启动请看仓库首页。

# 知屿 · 本地 RAG 知识库

在文档管理页上传资料，点文件名核对切片，再点该行的对话按钮提问。RAG 指先从资料中找出与问题相关的片段，再让模型根据片段生成答案。想看检索为什么选中某段，打开「检索测试」并选同一份文件。

## 本机启动

已安装的项目在 PowerShell 7 中执行下列命令。若 8766 已在运行，直接打开 [文档管理](http://127.0.0.1:8766/) 即可。关闭服务可在启动终端按 Ctrl+C。

~~~powershell
Set-Location ./zhiyu-rag
pnpm start
~~~

首次在空环境搭建时先安装 Node.js 24、pnpm 12.15.0 和 Python 3.10。本机使用 Windows x64 的预编译推理包，未开启本地编译。以下命令在仓库根目录执行，下载模型需要联网。已有模型会按校验值核对。

~~~powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe scripts/download_models.py
pnpm install --frozen-lockfile
pnpm build
pnpm start
~~~

开发时保持 8766 运行，另开终端执行 pnpm dev，访问 http://127.0.0.1:5186/ 。Vite 会代理 /api 请求。两个端口的浏览器历史各自独立。改完前端执行 pnpm build 后刷新 8766 页面，改 Python 需重启服务。接口说明在 [FastAPI 文档](http://127.0.0.1:8766/docs)。

## 第一次体验

1. 新库为空，可点「导入示例资料」。现有库继续使用原数据。选择「员工权限申请制度.txt」，提问“用户数据导出权限最长可以申请几天？”。
2. 展开检索来源，核对 3 个连续自然日和报表查看的 7 天分别对应哪种权限。每次问题独立检索，需要写明主体。首次问答会加载本地模型，空闲约一分钟释放。
3. 上传自己的文字版 PDF、DOCX、TXT 或 Markdown。单份原文件最多 200 MB，支持 .text 扩展名。PDF 无文字层的页面自动用 RapidOCR 本地识别，含文字层的混合页面优先提取现有文字。识别速度和质量受扫描清晰度影响。在偏好设置里调整切片参数仅对新上传生效。相同文件改名仍会去重。
4. 检索测试只查原文。相似度衡量问题与片段的接近程度，无法证明回答正确。默认找回 3 条，阈值 0.55，按分数依次选取能放入 1350 字符预算的完整片段。小模型可能读错数字，请核对原文。

## 从界面追到后端

| 想修改的地方 | 从这里读起 |
| --- | --- |
| 上传、切片抽屉与搜索 | web/Library.vue 组合 UploadZone.vue，上传队列在页面切换时保留 |
| 问答与来源 | web/Workspace.vue、EvidenceCard.vue、state.ts，web/client.ts 处理普通请求和 SSE 流式事件 |
| 主题与布局 | web/ui.css、workspace.css 提供主题变量，utilities.css 接入 Tailwind 工具类，Element Plus 提供弹窗等控件 |
| HTTP 接口 | api/main.py 负责参数校验、文档范围检查、入选原因和流式响应。先发 status 和 sources，正文分多次 delta，最后 done 或 failed |
| 文本处理 | api/parsers.py 注册扩展名，解析器依次产出页码与文字。api/rag.py 切片，BGE 生成向量，SQLite 事务保存文档与向量 |
| 答案生成 | api/inference.py 排队并管理本机进程，api/engine.mjs 运行 Qwen2.5 0.5B。停止后可能需要再次加载模型 |

资料保存在 data/library.sqlite3，包含提取文字与向量。自行保留源文件。停服后再复制数据库备份。聊天及引用快照在浏览器本地，删文档后仍需单独删除相应对话。仅限本机单用户使用，不要把端口直接开放到公网。

## 如何复测

~~~powershell
pnpm check
pnpm test
.venv/Scripts/python.exe -m tests.evaluate
# 以下测试需要 Chrome、运行中的 8766 服务和三份原始示例
node tests/cancel.mjs
pnpm test:browser
~~~

后端测试和检索评测使用临时库。浏览器验收会向运行中的库添加一份临时资料，完成后清理，截图保存在 data。建议使用只有示例的测试库，其他文件可能影响全文检索与截图。

本机验收通过 17 项 Python 测试，另实测首段输出后断开并立即提问、桌面和手机尺寸布局、上传去重、流式问答、拒答、历史和删除。20 道检索题中，320 与 100 字符两组都是 16/16 前三命中且入选、4/4 拦截。样本以短段落为主，两组没有拉开差距。这个结果无法推断长文表现或生成答案准确率。手机测试为浏览器模拟尺寸。

## 导入长文档

打开文档管理，先在上传框下方的「切分设置」选择参数，或直接拖入原文件。默认每段最多 320 字符、相邻长段重叠 40 字符。服务会自动校验内容、抽取文本、分段、分批计算向量、写入本地数据库。导入时可以继续查询其他已就绪的资料。任务卡显示切片总量、已计算数量和前三段预览。点击文档名，按每组 50 条查看全部切片。

上传到服务后，刷新网页可恢复任务卡。服务进程重启不会继续未完成的任务，需要重新选择原文件。取消在处理批次之间生效，最终写入阶段不可取消。任务完成、失败或取消后移除临时上传文件。收起任务移除任务记录，已入库的文档保留。切片和向量保存在本机，建议留足临时磁盘空间。

前端 UploadZone.vue 请求 POST /api/imports，由 api/jobs.py 串行处理，GET /api/imports 返回状态，DELETE /api/imports/{id} 取消或收起。api/parsers.py 处理文本、Word 和 PDF，api/rag.py 使用临时库分批计算，最后事务写入。可用 node tests/large.mjs 在运行中的服务上复测重复段落的大文件导入和末尾检索。重复内容会复用向量，耗时不代表同体积的真实书籍。
