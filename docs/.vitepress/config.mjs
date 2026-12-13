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
  description: 'A test environment for embodied AI operating systems.',
  base,
  ignoreDeadLinks: false,
  head: [['link', { rel: 'icon', href: base + 'mark.svg' }]],
  themeConfig: {
    logo: '/mark.svg',
    nav: [
      { text: 'Getting started', link: '/setup' },
      { text: 'Concepts', link: '/world' },
      { text: 'Guides', link: '/motion' },
      { text: 'Reference', link: '/api' },
      { text: 'Benchmarks', link: '/comparison' }
    ],
    socialLinks: [{ icon: 'github', link: repo, ariaLabel: 'GitHub repository' }],
    editLink: { pattern: repo + '/edit/main/docs/:path', text: 'Edit this page on GitHub' },
    footer: {
      copyright: '© 2026 <a href="https://www.oscommunity.cn/">Yulong Han</a> · ' +
        `<a href="${repo}/blob/main/LICENSE">Apache-2.0</a> · <a href="${repo}">GitHub</a>`
    },
    search: { provider: 'local' },
    sidebar: [
      group('Getting started', {
        setup: 'Installation', 'first-episode': 'First episode', connect: 'Connect a system'
      }),
      group('Concepts', {
        world: 'World and clock', robots: 'Robots and interfaces', tasks: 'Tasks and BDDL scoring',
        events: 'Events and faults', recording: 'Recording'
      }),
      group('Guides', {
        motion: 'Control a robot', kitchen: 'Kitchen', 'modeled-kitchen': 'Modeled kitchen',
        'kitchen-assets': 'Kitchen assets', scenes: 'Apartment, patio and delivery',
        liquid: 'Liquid', showcase: 'Demonstrations', agents: 'Agent integration',
        robonix: 'Robonix example', rendering: 'Rendering', replay: 'Offline replay',
        data: 'Collect data', training: 'Train a policy'
      }),
      group('Reference', {
        api: 'Python API', names: 'Command line', predicates: 'Task predicates', interface: 'gRPC protocol'
      }),
      group('Benchmarks and measurements', {
        comparison: 'Environment comparison', 'known-answers': 'Checker validation',
        'agent-measurements': 'Agent trials', 'scene-measurements': 'Scenes and rendering',
        'data-measurements': 'Data and training', 'early-measurements': 'Episode and physics timings'
      })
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
