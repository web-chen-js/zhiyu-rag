// 使用项目隔离的 Python，避免 pnpm 在 Windows 下误读斜杠路径。
import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
const python = process.platform === 'win32' ? '.venv\\Scripts\\python.exe' : '.venv/bin/python'
const test = process.argv.includes('--test')
if (!existsSync(python) || (!test && !existsSync('dist/index.html'))) {
  console.error('请按 README.md 安装依赖并执行 pnpm build。')
  process.exit(1)
}
const child = spawn(python, test ? ['-m','pytest','-q'] :
  ['-m','uvicorn','api.main:app','--host','127.0.0.1','--port','8766'],{stdio:'inherit'})
child.once('error',err=>{console.error(err);process.exitCode=1})
child.once('exit',code=>{process.exitCode=code??1})
