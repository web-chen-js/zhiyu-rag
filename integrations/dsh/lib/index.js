import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

export const name = 'zhiyu-rag'
export const inject = ['mcpManager']

export function apply(ctx) {
  const root = dirname(dirname(fileURLToPath(import.meta.url)))
  const config = JSON.parse(readFileSync(join(root, 'zhiyu-config.json'), 'utf8'))
  ctx.mcpManager.register('zhiyu-rag', {
    transport: 'stdio',
    command: config.python,
    args: config.args,
    ...(config.cwd ? { cwd: config.cwd } : {}),
    ...(config.env ? { env: config.env } : {}),
    enabled: true,
  })
}
