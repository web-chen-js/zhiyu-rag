# Zhiyu RAG · 知屿

[中文安装与使用](README.zh-CN.md) · [功能详解](docs/features.md) · [Agent setup (main)](docs/agents.md) · [Releases](https://github.com/web-chen-js/zhiyu-rag/releases)

Search a local document from the command line, a browser or an MCP client. Zhiyu indexes text on your machine and returns passages with their source. Chinese documents are the primary target. The web interface is in Chinese.

## Quick start

The commands below use the stable release, v0.1.0.

Use Git and 64-bit Python 3.10 or 3.11 with pip and venv. On Linux/macOS substitute `python3` for `python` if needed. On headless Linux, OpenCV may need libGL and libglib. The first setup downloads Python packages and the Chinese BGE encoder from Hugging Face or ModelScope. No API key, Node.js or GPU is required for search.

```sh
git clone --branch v0.1.0 --depth 1 https://github.com/web-chen-js/zhiyu-rag.git
cd zhiyu-rag
python zhiyu.py setup
python zhiyu.py start
```

Keep this terminal open. In a second terminal in the same checkout run:

```sh
python zhiyu.py search "examples/员工权限申请制度.txt" "用户数据导出权限最长可以申请几天？"
```

Look for `stage: ready` and **3 个连续自然日** in `sources`. Replace the filename and question to search your own document. This persists the file and index in the library. It returns evidence, not generated prose. Stop the service with Ctrl+C.

## Use with an agent

### Stable release (v0.1.0)

If you followed the quick start above, choose one command in the second terminal in the same checkout:

```sh
python zhiyu.py install codex       # Codex (requires the Codex CLI)
python zhiyu.py install workbuddy   # WorkBuddy (MCP registration only)
```

Restart the client after registration. Keep the API running separately. For optional skills, other MCP clients and file import permissions, see the [v0.1.0 Agent guide](https://github.com/web-chen-js/zhiyu-rag/blob/v0.1.0/docs/agents.md). The plugin installer commands below are not available in v0.1.0.

### Development version (main)

To try the newer Agent installers, use a separate checkout of `main`. Stop the stable service first if it is running on the same port. From the parent directory of the stable checkout, run:

```sh
git clone --branch main --depth 1 https://github.com/web-chen-js/zhiyu-rag.git zhiyu-rag-main
cd zhiyu-rag-main
python zhiyu.py setup
python zhiyu.py start
```

Keep this terminal open. In a second terminal in `zhiyu-rag-main`, rerun the sample search from the quick start if you want to test with it (this checkout has its own library), then choose the command for your agent. Each `*-plugin` command registers the MCP server and installs the skill, icon and display metadata where supported. `agents-skill` installs only the shared skill.

```sh
python zhiyu.py install workbuddy-plugin   # WorkBuddy
python zhiyu.py install claude-plugin      # Claude Code
python zhiyu.py install gemini-plugin      # Gemini CLI
python zhiyu.py install cursor-plugin      # Cursor
python zhiyu.py install dsh-plugin         # DeepSeek Harness (DSH)
python zhiyu.py install agents-skill       # ~/.agents/skills (Agent Skills standard)
python zhiyu.py install all-plugins        # every target above
```

For Codex on main, use `python zhiyu.py install codex` and add the skill from the GitHub marketplace. `python zhiyu.py config` prints JSON for other MCP clients. To enable file imports, create a dedicated directory (for example `mkdir inbox`) and add `--allow-root ./inbox` to the MCP registration command. Restart the client after installation. When switching checkouts, inspect and remove any conflicting existing registration before re-registering. See the [main Agent guide](docs/agents.md) for the full command, icon and metadata matrix per agent.

## Optional browser application

Use Node.js 24 and pnpm 12.15.0. Stop the server before rebuilding. Skip the first line if you only need search or intend to configure an external model.

```sh
python zhiyu.py setup --with-chat
pnpm install --frozen-lockfile
pnpm build
python zhiyu.py start
```

Open [the UI](http://127.0.0.1:8766/) or [FastAPI Swagger UI](http://127.0.0.1:8766/docs). Local chat needs a platform supported by the prebuilt node-llama-cpp binaries. Small models can misread numbers. Check the original passage.

## What it does

- Parse TXT, TEXT, Markdown, PDF (including OCR) and DOCX up to 200 MiB. Track queued imports and inspect versions.
- Split by sentence, paragraph, fixed windows, headings, token boundaries or experimental semantic breaks. Retrieve small passages and optionally expand to their parent or neighbors.
- Combine BGE vector search with SQLite FTS5 keyword ranking using reciprocal rank fusion. Inspect candidates in the retrieval lab. Optional cross-encoder reranking requires `python scripts/download_reranker.py` and curl.
- Stream chat answers with citations, ask follow-up questions and recall recent turns. The CLI and MCP return evidence directly.

## Privacy and limitations

Single user, loopback only. No account isolation. Never expose this API to the internet. Only connect trusted clients. **Read-only clients can search the entire library.** Import permissions limit new files only. Agent providers may receive retrieved text. Remote chat sends prompts and selected context to the chosen provider. Keep credentials out of Git and bug reports.

Back up the entire `data/` directory with the server stopped. Browser history and citation snapshots are separate. Deleting a document does not erase copies in chats, other agents or backups. Keep the checkout in place after registration. Re-register after moving it.

## Development

Run `.venv/Scripts/python.exe -m pytest -q` on Windows or `.venv/bin/python -m pytest -q` on Unix after setup. Optional reranker and font tests may skip. With a disposable service running, use the same interpreter with `-m tests.mcp_files_smoke` for end-to-end import and search.

[MIT](LICENSE) covers project code. External packages and model weights retain their own licenses. No weights are bundled. See [BGE](https://huggingface.co/Xenova/bge-small-zh-v1.5), [Qwen](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) and [reranker](https://huggingface.co/Xenova/bge-reranker-base).
