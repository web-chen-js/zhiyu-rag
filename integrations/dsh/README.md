# zhiyu-rag-dsh · 知屿 DSH 插件

DeepSeek Harness (DSH) 的 Cordis bundle：通过 `mcpManager.register` 注册本机 `zhiyu-rag` stdio MCP 服务器，并随包提供图标、中英文展示信息和检索技能。

## 安装

在知屿检出目录运行一条命令：

```sh
python zhiyu.py install dsh-plugin
# 或允许从专用目录导入文件
python zhiyu.py install dsh-plugin --allow-root ./inbox
```

它会：
1. 把技能装到 `$DSH_HOME/skills/zhiyu-rag`（DSH 官方用户技能目录）
2. 把本 bundle 复制到 `~/.dsh/profiles/desktop/plugins/zhiyu-rag-dsh`，并写入 `zhiyu-config.json`（指向你的检出目录）
3. 更新 `~/.dsh/profiles/desktop/package.json` 的 `dependencies` 与 `dsh.profile.bundles`
4. 在 `~/.dsh/profiles/desktop/cordis.patch.yml` 追加 `# >>> zhiyu-rag-dsh >>>` 标记块（幂等，不覆盖你的其他配置）

重启 DSH 后生效。可通过环境变量 `DSH_PROFILE` 指定 web 等其他 profile。

## 卸载

删除 `cordis.patch.yml` 中两个 `# >>> zhiyu-rag-dsh >>>` / `# <<< zhiyu-rag-dsh <<<` 标记之间的内容，并从 `package.json` 移除 `zhiyu-rag-dsh` 依赖与 bundle 项，再删除 `$DSH_HOME/skills/zhiyu-rag` 与 profile 下的插件目录。知屿知识库与本机服务不受影响。

## 文件

| 文件 | 作用 |
| --- | --- |
| `package.json` | 包名、版本、图标 `icon.png`、`dsh.bundle.patch` |
| `cordis.patch.yml` | 挂载 node 侧 bundle |
| `lib/index.js` | 注入 `mcpManager` 并注册 stdio 服务器 |
| `icon.png` | 256×256 插件图标 |
| `locale/zh.json`, `en.json` | 中英文展示信息 |
| `skills/zhiyu-rag/SKILL.md` | 检索与出处标注指引 |
