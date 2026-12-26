# 知屿 RAG ｜ 本地文档检索

[English](README.md) · [功能与使用场景](docs/features.md) · [Agent 接入（main）](docs/agents.md)

把一份 PDF、Word 或小说放进知屿，问一个问题，拿到相关原文和位置。你可以自己核对，也可以让 Agent 根据原文回答。检索不需要 API Key。第一次安装需要联网下载依赖和向量模型。

## 第一步，安装并启动

以下快速入门使用稳定版 v0.1.0。

准备好 Git 和 64 位 Python 3.10 或 3.11，需带 pip、venv。Windows 可用 PowerShell。macOS、Linux 如果只有 python3 命令，请把下文的 python 换成 python3。

```sh
git clone --branch v0.1.0 --depth 1 https://github.com/web-chen-js/zhiyu-rag.git
cd zhiyu-rag
python zhiyu.py setup
python zhiyu.py start
```

最后一条命令启动本机服务。看到 Uvicorn 在 127.0.0.1:8766 运行后，保留这个窗口。下次进入该目录只需运行最后一行。按 Ctrl+C 停止。

## 第二步，验证检索

在 zhiyu-rag 文件夹再打开一个终端，复制这条命令。

```sh
python zhiyu.py search "examples/员工权限申请制度.txt" "用户数据导出权限最长可以申请几天？"
```

如果看到 ready，展开 sources 就能找到“每次最长 3 个连续自然日”。同一份文件还有“7 个连续自然日”，那是报表查看权限。这个例子可以检查 Agent 是否真的读对了条款。

换成自己的文件时，两个引号里分别写路径和问题。文件会持久化导入，重复查询优先复用。大文件首次处理需要等待。只想自己查文件，到这里就能用了。

## 第三步，按需接入 Agent

### 稳定版（v0.1.0）

如果按第一步检出了 v0.1.0，在同一目录的第二个终端里，选自己用的 Agent 执行其中一条：

```sh
python zhiyu.py install codex       # Codex（需安装 Codex CLI）
python zhiyu.py install workbuddy   # WorkBuddy（仅注册 MCP）
```

注册后重启客户端，并保持本机服务运行。可选技能、其他 MCP 客户端及文件导入授权方式请看 [v0.1.0 接入文档](https://github.com/web-chen-js/zhiyu-rag/blob/v0.1.0/docs/agents.md)。下方的新插件安装命令不适用于 v0.1.0。

### 开发版（main）

想体验新版 Agent 安装器，请单独检出 `main` 分支。如果稳定版服务还在占用同一端口，先停止它。从稳定版目录的上一级执行：

```sh
git clone --branch main --depth 1 https://github.com/web-chen-js/zhiyu-rag.git zhiyu-rag-main
cd zhiyu-rag-main
python zhiyu.py setup
python zhiyu.py start
```

保留这个窗口，在 `zhiyu-rag-main` 目录再开一个终端。如果要用第二步的示例测试，请先在新目录重新运行示例检索（两个检出目录的资料库独立），再按需选择一条命令。每条 `*-plugin` 命令都会同时注册 MCP，并在客户端支持的情况下装好技能与图标/展示信息。`agents-skill` 仅安装通用技能。

```sh
python zhiyu.py install workbuddy-plugin   # WorkBuddy
python zhiyu.py install claude-plugin      # Claude Code
python zhiyu.py install gemini-plugin      # Gemini CLI
python zhiyu.py install cursor-plugin      # Cursor
python zhiyu.py install dsh-plugin         # DeepSeek Harness (DSH)
python zhiyu.py install agents-skill       # ~/.agents/skills 通用技能目录
python zhiyu.py install all-plugins        # 一次装齐以上全部
```

用 Codex 时执行 `python zhiyu.py install codex`，再按[接入文档](docs/agents.md)从 GitHub 市场添加技能。默认仅查询已入库资料；如需让 Agent 导入新文件，先创建专用目录（如 `mkdir inbox`），再为 MCP 注册命令添加 `--allow-root ./inbox`。切换检出目录时，先检查并移除冲突的旧注册，再重新注册。各 Agent 的具体安装位置、图标与市场命令见 [main 分支接入文档](docs/agents.md)。

装完重启客户端，新开对话问“用知屿检索员工权限申请制度，用户数据导出最长几天？请给出文件名和原文。” 每次使用前确保对应检出目录的本机服务在运行。

## 第四步，可选的网页和本地问答

再装 Node.js 24、pnpm 12.15.0。先停掉正在运行的服务，按顺序执行。仅用网页检索或接远程模型时可以跳过第一行。

```sh
python zhiyu.py setup --with-chat
pnpm install --frozen-lockfile
pnpm build
python zhiyu.py start
```

打开[文档管理](http://127.0.0.1:8766/)。[接口说明](http://127.0.0.1:8766/docs)由 FastAPI 提供，使用 Swagger UI 展示。没有构建前端时请先用命令行或接口说明页。

## 使用边界

这是单机、单用户版本。不要开放公网端口。只接入可信客户端，所有已连接的 Agent 都可查询全库。使用云端 Agent 时，检索到的片段可能进入云端上下文。选择远程问答模型也会发送提问和相关上下文。

停服后备份整个 data 目录，同时保留源文件。删除资料后请单独清理浏览器会话、Agent 历史和备份。代码使用 [MIT](LICENSE) 许可证，模型及依赖遵循各自许可。
