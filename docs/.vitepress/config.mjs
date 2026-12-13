import { copyFileSync, mkdirSync, readdirSync, readFileSync, statSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { defineConfig } from 'vitepress'

const repo = 'https://github.com/enkerewpo/EmbodiedOSWorld'
const site = 'https://embodiedos.world'
const base = process.env.SITE_BASE ?? '/'
const downloads = new Set()

// Every page exists in English and in Chinese: [file, English title, Chinese title].
const menu = [
  ['Get started', '开始', [
    ['use', 'How to use it', '怎么用'], ['setup', 'Installation', '安装'], ['first-episode', 'Your first episode', '第一次测试'],
    ['connect', 'Connect your system', '接入你的系统']]],
  ['Join in', '参与建设', [
    ['contribute', 'Contribute', '怎样贡献'], ['roadmap', 'Goal and roadmap', '目标和路线图'], ['block-spec', 'Block specification', '积木规范']]],
  ['What is in the box', '有什么', [
    ['blocks', 'Building blocks', '积木'], ['scenes', 'Scenes', '场景'], ['positioning', 'Outdoor positioning', '户外定位'],
    ['robots', 'Robots', '机器人'], ['tasks', 'Tasks and scoring', '任务和评分'], ['events', 'Instructions and faults', '指令和故障'],
    ['world', 'Simulated time', '仿真时间'], ['recording', 'Recordings', '记录']]],
  ['Guides', '指南', [
    ['author', 'Let a model build the test', '让模型搭建测试'], ['agents', 'Connect a coding agent', '接入编程智能体'],
    ['robonix', 'Robonix stows a bottle', 'Robonix 把瓶子放进冰箱'], ['motion', 'Script a robot', '用脚本控制机器人'],
    ['showcase', 'Scripted demonstrations', '脚本演示'], ['liquid', 'Pour liquid', '倒液体'], ['rendering', 'Rendering', '渲染'],
    ['replay', 'Replay a recording', '回放记录'], ['data', 'Collect data', '采集数据'], ['training', 'Train a policy', '训练策略']]],
  ['Kitchens', '厨房', [
    ['modeled-kitchen', 'Modeled kitchen', '建模厨房'], ['kitchen-assets', 'Textured kitchen', '贴图厨房'],
    ['kitchen', 'Compact kitchen', '精简厨房']]],
  ['Reference', '参考', [
    ['interface', 'gRPC protocol', 'gRPC 协议'], ['api', 'Python API', 'Python API'], ['names', 'Command line', '命令行'],
    ['predicates', 'Task predicates', '任务谓词'], ['data-format', 'Data format', '数据格式']]],
  ['Measurements', '测量结果', [
    ['comparison', 'Compared with other simulators', '与其他仿真器比较'], ['known-answers', 'Is the scoring right?', '评分准不准'],
    ['agent-trials', 'Run agent trials', '运行智能体测试'], ['agent-measurements', 'Agent results', '智能体测试结果'],
    ['scene-measurements', 'Rendering speed', '渲染速度'], ['data-measurements', 'Data and training speed', '数据和训练速度'],
    ['early-measurements', 'Physics speed', '物理速度']]]
]
const top = [['use', 'Get started', '开始'], ['blocks', 'Blocks', '积木'], ['scenes', 'Scenes', '场景'], ['robots', 'Robots', '机器人'],
  ['tasks', 'Tasks', '任务'], ['contribute', 'Contribute', '参与贡献'], ['roadmap', 'Roadmap', '路线图']]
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
  description: 'Build streets and buildings from working blocks, let any agent drive a robot from the pavement into the lift, and change its orders and break its sensors on the way. A test environment for agentic operating systems for embodied AI.',
  base,
  ignoreDeadLinks: false,
  sitemap: { hostname: site },
  head: [
    ['link', { rel: 'icon', href: base + 'mark.svg' }],
    ['meta', { property: 'og:site_name', content: 'EmbodiedOSWorld' }],
    ['meta', { property: 'og:image', content: site + '/card.jpg' }]
  ],
  // The preview of a link on GitHub, in forums and in chats.
  transformHead: ({ title, description }) => [
    ['meta', { property: 'og:title', content: title }],
    ['meta', { property: 'og:description', content: description }]
  ],
  locales: {
    root: { label: 'English', lang: 'en', themeConfig: navigation(0) },
    zh: {
      label: '简体中文', lang: 'zh-CN', link: '/zh/',
      description: '用能运转的积木搭出街道和楼房，让任何智能体控制机器人从马路走进电梯，途中改指令、让设备出故障。面向具身智能的智能体操作系统测试环境。',
      themeConfig: {
        ...navigation(1),
        editLink: { pattern: repo + '/edit/main/docs/:path', text: '在 GitHub 上编辑此页' },
        outline: { label: '本页目录' }, docFooter: { prev: '上一页', next: '下一页' },
        darkModeSwitchLabel: '外观', lightModeSwitchTitle: '切换到浅色', darkModeSwitchTitle: '切换到深色',
        sidebarMenuLabel: '目录', returnToTopLabel: '回到顶部', langMenuLabel: '切换语言', skipToContentLabel: '跳到正文',
        notFound: { title: '没有这个页面', quote: '链接可能已经改名。', linkText: '回到首页', linkLabel: '回到首页' }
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
            modal: { displayDetails: '显示详情', resetButtonTitle: '清空', backButtonTitle: '关闭', noResultsText: '没有找到',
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
          } else if (file.startsWith('media/')) {
            downloads.add(file)
            token.attrSet('href', base + file)
          }
        }
        return render(tokens, index, options, env, ...args)
      }
    }
  },
  buildEnd({ outDir }) {
    const indexes = readdirSync(join(outDir, 'assets/chunks')).filter(name => name.startsWith('@localSearchIndex'))
    for (const index of indexes) {
      if (readFileSync(join(outDir, 'assets/chunks', index), 'utf8').includes('"documentCount":0')) throw new Error('A search index is empty')
    }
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
