import { readFileSync } from 'node:fs'
import { relative } from 'node:path'

// What the scoreboard shows of each file in results/. The commands and the transcript stay on GitHub.
const root = new URL('../../../', import.meta.url).pathname
export default {
  watch: ['../../../results/**/*.json'],
  load: files => files.map(file => {
    const { said, calls, ...result } = JSON.parse(readFileSync(file, 'utf8'))
    return { ...result, calls: calls?.length ?? null, file: relative(root, file) }
  })
}
