import { copyFileSync, mkdirSync, statSync } from 'node:fs'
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
  description: 'Test how robots respond to changing instructions in MuJoCo.',
  base,
  head: [['link', { rel: 'icon', href: base + 'mark.svg' }]],
  themeConfig: {
    logo: '/mark.svg',
    nav: [
      { text: 'Guide', link: '/setup' },
      { text: 'Tasks', link: '/tasks' },
      { text: 'API', link: '/api' }
    ],
    socialLinks: [{ icon: 'github', link: repo }],
    search: { provider: 'local' },
    sidebar: [
      group('Get started', { setup: 'Installation', connect: 'Connect your OS', showcase: 'Demonstrations' }),
      group('Tasks and agents', { tasks: 'Kitchen tasks', 'known-answers': 'Known answers', agents: 'Coding agents', robonix: 'Robonix' }),
      group('Simulation', { robots: 'Robots', kitchen: 'Kitchen scene', 'modeled-kitchen': 'Modeled kitchen', 'kitchen-assets': 'Kitchen assets', scenes: 'Apartment, patio and connected scenes', liquid: 'Liquid', rendering: 'Rendering', replay: 'Offline replay' }),
      group('Data and evaluation', { data: 'Collect data', training: 'Train a policy', comparison: 'Simulator comparison', 'early-measurements': 'Early measurements' }),
      group('Reference', { api: 'Python API', interface: 'Device and task protocol', names: 'Name inventory' })
    ]
  },
  markdown: {
    footnote: true,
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
    // Vite bundles inline images, but plain download links need their original paths.
    mkdirSync(join(outDir, 'media'), { recursive: true })
    for (const file of downloads) copyFileSync(file, join(outDir, file))
    for (const font of ['dm-sans', 'jetbrains-mono']) {
      copyFileSync(resolve('node_modules/@fontsource-variable', font, 'LICENSE'),
        join(outDir, font + '-LICENSE.txt'))
    }
  }
})
