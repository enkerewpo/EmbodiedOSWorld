import { copyFileSync, mkdirSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { defineConfig } from 'vitepress'

const repo = 'https://github.com/enkerewpo/EmbodiedOSWorld'
const site = 'https://embodiedos.world'
const base = process.env.SITE_BASE ?? '/'

// Every page exists in English and in Chinese: [file, English title, Chinese title].
const menu = [
  ['Get started', '入门', [
    ['about', 'What is it?', '项目简介'], ['use', 'How to use it', '使用方法'], ['setup', 'Installation', '安装'], ['first-episode', 'Your first episode', '首次测试'],
    ['connect', 'Connect your system', '系统接入'], ['ros2', 'ROS 2', 'ROS 2'], ['comparison', 'Other simulators', '与其他仿真器比较'], ['scoreboard', 'Scoreboard', '成绩榜']]],
  ['Join in', '参与共建', [
    ['contribute', 'Contribute', '贡献指南'], ['roadmap', 'Goal and roadmap', '目标与路线图'], ['block-spec', 'Block specification', '积木规范']]],
  ['What is in the box', '功能组成', [
    ['blocks', 'Building blocks', '积木'], ['inside-a-block', 'How a block works', '积木的工作原理'], ['models', 'Your own model and textures', '自定义模型与贴图'], ['scenes', 'Scenes', '场景'], ['positioning', 'Outdoor positioning', '户外定位'],
    ['robots', 'Robots', '机器人'], ['hardware', 'One interface for every robot', '统一的机器人接口'], ['tasks', 'Tasks and scoring', '任务与评分'], ['events', 'Instructions and faults', '指令与故障'],
    ['world', 'Simulated time', '仿真时间'], ['recording', 'Recordings', '记录']]],
  ['Guides', '指南', [
    ['author', 'Let a model build the test', '由模型构建测试'], ['agents', 'Connect a coding agent', '接入编程智能体'], ['agent-trials', 'Run agent trials', '运行智能体测试'],
    ['robonix-services', 'Robonix services', 'Robonix 服务'], ['robonix-robots', 'Robonix robot setup', 'Robonix 本体配置'], ['robonix', 'Robonix stows a bottle', 'Robonix 将瓶子放入冰箱'], ['motion', 'Script a robot', '用脚本控制机器人'],
    ['showcase', 'Scripted demonstrations', '脚本演示'], ['liquid', 'Pour liquid', '倒液体'], ['rendering', 'Rendering', '渲染'], ['render-profiles', 'Rendering profiles and hardware ray tracing', '渲染档位与硬件光追'], ['rgbd-validation', 'Compare RGB-D across computers', '跨机器 RGB-D 一致性检查'], ['rt-validation', 'Qualify ray-traced RGB-D', '光线追踪 RGB-D 验收'],
    ['replay', 'Replay a recording', '回放记录'], ['data', 'Collect data', '采集数据'], ['training', 'Train a policy', '训练策略']]],
  ['Reference', '参考', [
    ['code', 'The code and its interfaces', '代码与接口'], ['coordinates', 'Coordinates and units', '坐标系与单位'],
    ['interface', 'gRPC protocol', 'gRPC 协议'], ['api', 'Python API', 'Python API'], ['names', 'Command line', '命令行'],
    ['predicates', 'Task predicates', '任务谓词'], ['data-format', 'Data format', '数据格式'],
    ['modeled-kitchen', 'Modeled kitchen', '建模厨房'], ['kitchen-assets', 'Textured kitchen', '贴图厨房'],
    ['kitchen', 'Compact kitchen', '精简厨房']]]
]
const top = [['use', 'Get started', '入门'], ['blocks', 'Blocks', '积木'], ['scenes', 'Scenes', '场景'], ['robots', 'Robots', '机器人'],
  ['tasks', 'Tasks', '任务'], ['contribute', 'Contribute', '参与贡献']]
const summary = 'An open-source simulator and benchmark environment for embodied AI. It tests LLM agents, coding agents, agentic operating systems, VLA and VLN policies that control robots, in streets, buildings and homes built from working blocks. Instructions change and sensors fail during a run, and BDDL goals are checked at every simulated millisecond. Built on MuJoCo, no GPU needed.'

// The first paragraph of a page says what it is about. Agents and search engines see it before the page.
const opening = source => {
  const text = source.replace(/^---[\s\S]*?---/, '').replace(/<script[\s\S]*?<\/script>/g, '')
  const first = text.split(/\n\s*\n/).map(part => part.trim()).find(part => /^[\p{L}*`\[]/u.test(part) && !part.startsWith('[!'))
  return (first ?? '').replace(/\[([^\]]*)\]\([^)]*\)/g, '$1').replace(/[*`]/g, '').replace(/\s+/g, ' ')
}
// The same page as plain Markdown, with links that also work outside the site.
const plain = (source, zh) => source.replace(/<script[\s\S]*?<\/script>\n*/g, '').replace(/^---[\s\S]*?---\n+/, '')
  .replace(zh ? /\]\(\.\.\/\.\.\/([^)]+)\)/g : /\]\(\.\.\/([^)]+)\)/g, `](${repo}/blob/main/$1)`)

const links = (pages, zh) => pages.map(([file, ...names]) => ({ text: names[zh], link: (zh ? '/zh/' : '/') + file }))
const navigation = zh => ({
  nav: links(top, zh),
  sidebar: { [zh ? '/zh/' : '/']: menu.map(([en, cn, pages]) => ({ text: zh ? cn : en, items: links(pages, zh) })) },
  footer: {
    copyright: `© 2026 <a href="https://www.oscommunity.cn/">${zh ? '韩喻泷' : 'Yulong Han'}</a> · ` +
      `<a href="${repo}/blob/main/LICENSE">Apache-2.0</a> · <a href="${repo}">GitHub</a>`
  }
})

export default defineConfig({
  title: 'EmbodiedOSWorld',
  description: summary,
  base,
  ignoreDeadLinks: false,
  sitemap: { hostname: site },
  head: [
    ['link', { rel: 'icon', href: base + 'mark.svg' }],
    ['meta', { property: 'og:site_name', content: 'EmbodiedOSWorld' }],
    ['meta', { property: 'og:image', content: site + '/media/card.jpg' }]
  ],
  // The preview of a link on GitHub, in forums and in chats.
  transformHead: ({ title, description, page }) => {
    const path = page.replace(/(index)?\.md$/, name => name === '.md' ? '.html' : '')
    return [
      ['meta', { property: 'og:title', content: title }],
      ['meta', { property: 'og:description', content: description }],
      ['link', { rel: 'canonical', href: `${site}/${path}` }],
      ['link', { rel: 'alternate', type: 'text/markdown', href: `${site}/${page}` }],
      ...(page === 'index.md' ? [['script', { type: 'application/ld+json' }, JSON.stringify({
        '@context': 'https://schema.org', '@type': 'SoftwareSourceCode', name: 'EmbodiedOSWorld', description: summary,
        url: site + '/', codeRepository: repo, license: 'https://www.apache.org/licenses/LICENSE-2.0', programmingLanguage: 'Python',
        author: { '@type': 'Person', name: 'Yulong Han' }, datePublished: '2026-12-12', isAccessibleForFree: true,
        keywords: 'embodied AI benchmark, robot simulator, LLM agents, coding agents, agentic operating system, VLA, VLN, MuJoCo, BDDL, MCP, fault injection'
      })]] : [])
    ]
  },
  transformPageData(page, { siteConfig }) {
    if (/^(zh\/)?index\.md$/.test(page.relativePath) || page.description) return
    const text = opening(readFileSync(join(siteConfig.srcDir, page.relativePath), 'utf8'))
    if (text) return { description: text.length > 300 ? text.slice(0, 297) + '…' : text }
  },
  locales: {
    root: { label: 'English', lang: 'en', themeConfig: navigation(0) },
    zh: {
      label: '简体中文', lang: 'zh-CN', link: '/zh/',
      description: '开源的具身智能仿真器和评测环境（benchmark），用于测试控制机器人的大模型智能体、编程智能体、智能体操作系统、VLA 和 VLN 策略。以具备功能的积木构建街道、楼宇和住宅，支持在执行中变更指令和注入传感器故障，BDDL 目标每仿真毫秒检查一次。基于 MuJoCo，无需 GPU。',
      themeConfig: {
        ...navigation(1),
        editLink: { pattern: repo + '/edit/main/docs/:path', text: '在 GitHub 上编辑此页' },
        outline: { label: '本页目录' }, docFooter: { prev: '上一页', next: '下一页' },
        darkModeSwitchLabel: '外观', lightModeSwitchTitle: '切换到浅色', darkModeSwitchTitle: '切换到深色',
        sidebarMenuLabel: '目录', returnToTopLabel: '返回顶部', langMenuLabel: '切换语言', skipToContentLabel: '跳到正文',
        notFound: { title: '页面不存在', quote: '链接可能已变更。', linkText: '返回首页', linkLabel: '返回首页' }
      }
    }
  },
  themeConfig: {
    logo: '/mark.svg',
    socialLinks: [{ icon: 'github', link: repo, ariaLabel: 'GitHub repository' }],
    editLink: { pattern: repo + '/edit/main/docs/:path', text: 'Edit this page on GitHub' },
    search: {
      provider: 'local',
      options: {
        // Chinese has no spaces between words, so the index asks the platform where they are.
        miniSearch: {
          options: {
            tokenize: text => [...new Intl.Segmenter('zh', { granularity: 'word' }).segment(text)]
              .filter(part => part.isWordLike).map(part => part.segment)
          }
        },
        locales: {
          zh: { translations: {
            button: { buttonText: '搜索', buttonAriaLabel: '搜索' },
            modal: { displayDetails: '显示详情', resetButtonTitle: '清空', backButtonTitle: '关闭', noResultsText: '未找到结果',
              footer: { selectText: '打开', navigateText: '切换', closeText: '关闭' } }
          } }
        },
        // The index splits pages at the links in headings, which the pages themselves do not show.
        _render: async (source, env, md) => (await md.renderAsync(source, env))
          .replace(/<h(\d)([^>]* id="([^"]+)"[^>]*)>(.*?)<\/h\1>/gs, '<h$1$2>$4 <a href="#$3"></a></h$1>')
      }
    }
  },
  markdown: {
    footnote: true,
    anchor: { permalink: false },
    config(md) {
      const render = md.renderer.rules.link_open
      md.renderer.rules.link_open = (tokens, index, options, env, ...args) => {
        const token = tokens[index]
        const href = token.attrGet('href')
        if (href && !/^([a-z]+:|[/#])/.test(href)) {
          const [path, line] = href.split('#')
          const file = join(dirname(env.relativePath), path)
          if (file.startsWith('../')) {
            // Source links leave docs/. Keep line fragments and fail on missing files.
            const kind = statSync(file).isDirectory() ? 'tree' : 'blob'
            token.attrSet('href', `${repo}/${kind}/main/${file.slice(3)}${line ? '#' + line : ''}`)
          }
        }
        return render(tokens, index, options, env, ...args)
      }
      // A phone shows a wide table row by row, so every cell carries the name of its column.
      md.core.ruler.push('tables', ({ tokens, Token }) => {
        let table, names, column
        tokens.forEach((token, i) => {
          const cell = tokens[i + 1]
          if (token.type === 'table_open') [table, names] = [token, []]
          else if (token.type === 'tr_open') column = 0
          else if (token.type === 'th_open') {
            names.push(cell.children.map(t => t.content).join(''))
            if (names.length === 3) table.attrJoin('class', 'rows')
          } else if (token.type === 'td_open') {
            token.attrSet('data-column', names[column++])
            for (const t of cell.children) t.meta = { ...t.meta, cell: true }
            const html = content => Object.assign(new Token('html_inline', '', 0), { content })
            cell.children = [html('<span>'), ...cell.children, html('</span>')]
          }
        })
      })
      for (const kind of ['code_inline', 'text']) {
        const plain = md.renderer.rules[kind]
        md.renderer.rules[kind] = (tokens, index, ...args) => {
          const html = plain(tokens, index, ...args)
          // Long names in a cell may break after these characters, and nowhere else.
          return tokens[index].meta?.cell ? html.replace(/(?<=[\w;>])([-_./:=,])(?=[\w&{])(?![^<]*>)/g, '$1<wbr>') : html
        }
      }
    }
  },
  buildEnd({ outDir }) {
    const indexes = readdirSync(join(outDir, 'assets/chunks')).filter(name => name.startsWith('@localSearchIndex'))
    for (const index of indexes) {
      if (readFileSync(join(outDir, 'assets/chunks', index), 'utf8').includes('"documentCount":0')) throw new Error('A search index is empty')
    }
    // Agents read llms.txt first, and every page without its layout at the same address ending in .md.
    const pages = menu.flatMap(([, , list]) => list)
    for (const zh of [0, 1]) {
      for (const [file] of [['index'], ...pages]) {
        const name = (zh ? 'zh/' : '') + file + '.md'
        writeFileSync(join(outDir, name), plain(readFileSync(name, 'utf8'), zh))
      }
    }
    // The guide for coding agents, with links that work wherever an agent reads it.
    writeFileSync(join(outDir, 'AGENTS.md'), readFileSync('../AGENTS.md', 'utf8')
      .replace(/\]\(docs\/([\w-]+\.md)/g, `](${site}/$1`)
      .replace(/\]\(((?:examples|src)\/[^)]+)\)/g, `](${repo}/blob/main/$1)`)
      .replace(/`(examples\/[\w-]+)`/g, `[\`$1\`](${repo}/tree/main/$1)`))
    const read = file => readFileSync(join(outDir, file + '.md'), 'utf8')
    writeFileSync(join(outDir, 'llms.txt'), `# EmbodiedOSWorld\n\n> ${summary}\n\nSource: ${repo}\nChinese: ${site}/zh/\nEverything in one file: ${site}/llms-full.txt\nGuide for coding agents that build scenes, tasks and blocks: ${site}/AGENTS.md\n\n` +
      menu.map(([title, , list]) => `## ${title}\n\n` + list.map(([file, name]) => `- [${name}](${site}/${file}.md): ${opening(read(file))}`).join('\n')).join('\n\n') + '\n')
    writeFileSync(join(outDir, 'llms-full.txt'), pages.filter(([file]) => file !== 'api').map(([file]) => `<!-- ${site}/${file}.html -->\n\n${read(file)}`).join('\n\n'))
    // Vite bundles the pictures of components. Films, and pictures that GitHub shows too, keep their addresses.
    const texts = ['../README.md', '../README.zh-CN.md', ...pages.flatMap(([file]) => [file + '.md', 'zh/' + file + '.md'])]
    const pictures = texts.flatMap(file => [...readFileSync(file, 'utf8').matchAll(/embodiedos\.world\/media\/([\w./-]+)/g)].map(m => m[1]))
    for (const file of new Set([...pictures, ...readdirSync('media').filter(name => name.endsWith('.mp4')), 'card.jpg'])) {
      mkdirSync(dirname(join(outDir, 'media', file)), { recursive: true })
      copyFileSync(join('media', file), join(outDir, 'media', file))
    }
    for (const font of ['dm-sans', 'jetbrains-mono']) {
      copyFileSync(resolve('node_modules/@fontsource-variable', font, 'LICENSE'),
        join(outDir, font + '-LICENSE.txt'))
    }
  }
})
