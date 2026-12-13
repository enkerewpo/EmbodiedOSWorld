import { copyFileSync, mkdirSync, readdirSync, readFileSync, statSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { defineConfig } from 'vitepress'

const repo = 'https://github.com/enkerewpo/EmbodiedOSWorld'
const base = '/EmbodiedOSWorld/'
const downloads = new Set()
const group = (text, pages) => ({
  text,
  items: Object.entries(pages).map(([slug, text]) => ({ text, link: '/' + slug }))
})

export default defineConfig({
  title: 'EmbodiedOSWorld',
  description: 'A test environment for agentic operating systems for embodied AI.',
  base,
  ignoreDeadLinks: false,
  head: [['link', { rel: 'icon', href: base + 'mark.svg' }]],
  themeConfig: {
    logo: '/mark.svg',
    nav: [
      { text: 'Get started', link: '/setup' },
      { text: 'Robots', link: '/robots' },
      { text: 'Scenes', link: '/scenes' },
      { text: 'Tasks', link: '/tasks' },
      { text: 'Reference', link: '/api' }
    ],
    socialLinks: [{ icon: 'github', link: repo, ariaLabel: 'GitHub repository' }],
    editLink: { pattern: repo + '/edit/main/docs/:path', text: 'Edit this page on GitHub' },
    footer: {
      copyright: '© 2026 <a href="https://www.oscommunity.cn/">Yulong Han</a> · ' +
        `<a href="${repo}/blob/main/LICENSE">Apache-2.0</a> · <a href="${repo}">GitHub</a>`
    },
    search: {
      provider: 'local',
      options: {
        // The index splits pages at the links in headings, which the pages themselves do not show.
        _render: async (source, env, md) => (await md.renderAsync(source, env))
          .replace(/<h(\d)([^>]* id="([^"]+)"[^>]*)>(.*?)<\/h\1>/gs, '<h$1$2>$4 <a href="#$3"></a></h$1>')
      }
    },
    sidebar: [
      group('Get started', {
        setup: 'Installation', 'first-episode': 'Your first episode', connect: 'Connect your system'
      }),
      group('What is in the box', {
        robots: 'Robots', scenes: 'Scenes', tasks: 'Tasks and scoring',
        events: 'Instructions and faults', world: 'Simulated time', recording: 'Recordings'
      }),
      group('Guides', {
        author: 'Let a model build the test',
        robonix: 'Robonix stows a bottle', agents: 'Connect a coding agent', motion: 'Script a robot',
        showcase: 'Scripted demonstrations', liquid: 'Pour liquid', rendering: 'Rendering',
        replay: 'Replay a recording', data: 'Collect data', training: 'Train a policy'
      }),
      group('Kitchens', {
        'modeled-kitchen': 'Modeled kitchen', 'kitchen-assets': 'Textured kitchen', kitchen: 'Compact kitchen'
      }),
      group('Reference', {
        interface: 'gRPC protocol', api: 'Python API', names: 'Command line', predicates: 'Task predicates',
        'data-format': 'Data format'
      }),
      group('Measurements', {
        comparison: 'Compared with other simulators', 'known-answers': 'Is the scoring right?',
        'agent-trials': 'Run agent trials', 'agent-measurements': 'Agent results',
        'scene-measurements': 'Rendering speed', 'data-measurements': 'Data and training speed',
        'early-measurements': 'Physics speed'
      })
    ]
  },
  markdown: {
    footnote: true,
    anchor: { permalink: false },
    config(md) {
      const render = md.renderer.rules.link_open
      md.renderer.rules.link_open = (tokens, index, ...args) => {
        const token = tokens[index]
        const href = token.attrGet('href')
        if (href?.startsWith('../')) {
          // Source links leave docs/. Keep line fragments and fail on missing files.
          const path = href.split('#')[0]
          const kind = statSync(path).isDirectory() ? 'tree' : 'blob'
          token.attrSet('href', `${repo}/${kind}/main/${href.slice(3)}`)
        } else if (href?.startsWith('media/')) {
          downloads.add(href)
        }
        return render(tokens, index, ...args)
      }
    }
  },
  buildEnd({ outDir }) {
    const index = readdirSync(join(outDir, 'assets/chunks')).find(name => name.startsWith('@localSearchIndex'))
    if (readFileSync(join(outDir, 'assets/chunks', index), 'utf8').includes('"documentCount":0')) throw new Error('The search index is empty')
    // Vite bundles inline images, but videos and plain download links need their original paths.
    mkdirSync(join(outDir, 'media'), { recursive: true })
    for (const file of readdirSync('media')) if (file.endsWith('.mp4')) downloads.add('media/' + file)
    for (const file of downloads) copyFileSync(file, join(outDir, file))
    for (const font of ['dm-sans', 'jetbrains-mono']) {
      copyFileSync(resolve('node_modules/@fontsource-variable', font, 'LICENSE'),
        join(outDir, font + '-LICENSE.txt'))
    }
  }
})
