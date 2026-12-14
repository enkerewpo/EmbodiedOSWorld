<script setup>
import { useData } from 'vitepress'
import { data } from './results.data.mjs'

const zh = useData().lang.value.startsWith('zh')
const t = (en, cn) => zh ? cn : en
const repo = 'https://github.com/enkerewpo/EmbodiedOSWorld/blob/main/'
const tasks = {
  tidy: t('Two blocks into the basket', '将两块积木放入篮子'), drawer: t('Open the top drawer', '打开顶层抽屉'),
  conveyor: t('Stop the conveyor in time', '及时停止传送带'), visit: t('From the street to the library café', '从街道到图书馆咖啡厅')
}
const agents = { claude: 'Claude Code', opencode: 'OpenCode', codex: 'Codex' }
const task = r => r.episode.split('.')[0]
const changed = r => r.clock === 'runs' || r.episode.endsWith('.changes')
const won = list => list.filter(r => r.score.success).length
const mean = (list, field) => {
  const known = list.map(r => r[field]).filter(v => v != null)
  return known.length ? known.reduce((a, b) => a + b) / known.length : null
}
const systems = Object.values(Object.groupBy(data, r => `${r.agent} ${r.model}`)).map(all => ({
  agent: agents[all[0].agent] ?? all[0].agent, model: all[0].model, all,
  people: new Set(all.map(r => r.by)).size,
  sides: [all.filter(r => !changed(r)), all.filter(changed)], usd: mean(all, 'cost_usd')
})).sort((a, b) => won(b.all) / b.all.length - won(a.all) / a.all.length)
const cell = (system, name, side) => system.sides[side].filter(r => task(r) === name)
</script>

<template>
  <div v-for="s in systems" :key="s.agent + s.model" class="board">
    <h3>{{ s.agent }} <span>{{ s.model }}</span></h3>
    <table>
      <thead><tr>
        <td></td><th scope="col">{{ t('As planned', '按计划执行') }}</th><th scope="col">{{ t('When plans change', '执行中变更') }}</th>
      </tr></thead>
      <tbody>
        <tr v-for="(title, name) in tasks" :key="name">
          <th scope="row">{{ title }}</th>
          <td v-for="side in [0, 1]" :key="side">
            <a v-for="r in cell(s, name, side)" :key="r.file" :href="repo + r.file" :class="{ won: r.score.success }"
               :title="`${(r.end_tick / 1000).toFixed(0)} s, ${r.calls} ${t('commands', '条命令')}, @${r.by}`">
              {{ r.score.success ? t('done', '完成') : t('failed', '失败') }}</a>
            <span v-if="!cell(s, name, side).length">–</span>
          </td>
        </tr>
      </tbody>
      <tfoot><tr>
        <th scope="row">{{ t('Done', '完成') }}</th>
        <td v-for="side in [0, 1]" :key="side"><b>{{ won(s.sides[side]) }}</b> / {{ s.sides[side].length }}</td>
      </tr></tfoot>
    </table>
    <p>
      <template v-if="s.usd != null">{{ t(`USD ${s.usd.toFixed(3)} per trial`, `每次 ${s.usd.toFixed(3)} 美元`) }} · </template>
      {{ t(`run by ${s.people} ${s.people > 1 ? 'people' : 'person'}`, `由 ${s.people} 人运行`) }}
    </p>
  </div>
</template>

<style scoped>
.vp-doc .board h3 { margin: 2rem 0 .6rem; }
.board h3 span { font-weight: 400; color: var(--vp-c-text-2); }
.vp-doc .board table { display: table; width: 100%; margin: 0; border-collapse: collapse; table-layout: fixed; }
.vp-doc .board tr { border: 0; background: none; }
.vp-doc .board :is(tbody, tfoot) tr { border-top: 1px solid var(--vp-c-divider); }
.vp-doc .board :is(th, td) { padding: .75rem .4rem; border: 0; background: none; font-size: 1rem; color: var(--vp-c-text-1); }
.vp-doc .board :is(tbody th, tfoot th, thead td) { width: 46%; padding-left: 0; text-align: left; font-weight: 500; }
.vp-doc .board thead th { text-align: left; font-weight: 600; color: var(--vp-c-text-2); }
.vp-doc .board td a { display: inline-block; margin: 0 .35rem .2rem 0; padding: .1rem .6rem; border: 1px solid var(--vp-c-divider); border-radius: 1rem; font-weight: 500; text-decoration: none; color: var(--vp-c-text-2); }
.vp-doc .board td a.won { border-color: transparent; background: var(--vp-c-brand-soft); color: var(--vp-c-brand-1); }
.vp-doc .board p { margin: .6rem 0 0; color: var(--vp-c-text-2); }
</style>
