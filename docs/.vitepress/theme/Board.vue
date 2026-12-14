<script setup>
import { useData, withBase } from 'vitepress'
import { data } from './results.data.mjs'

defineProps({ trials: Boolean }) // also show a mark for every trial
const zh = useData().lang.value.startsWith('zh')
const t = (en, cn) => zh ? cn : en
const repo = 'https://github.com/enkerewpo/EmbodiedOSWorld/blob/main/'
const submit = withBase((zh ? '/zh' : '') + '/scoreboard.html#submit')
const tasks = {
  tidy: t('Tidy blocks', '收纳积木'), drawer: t('Open a drawer', '打开抽屉'),
  conveyor: t('Stop a conveyor', '停止传送带'), visit: t('Street to café', '街道到咖啡厅')
}
const agents = { claude: 'Claude Code', opencode: 'OpenCode', codex: 'Codex' }
// claude-haiku-5-5 reads Claude Haiku 5.5
const label = model => model.startsWith('claude-')
  ? model.replace(/-(\d+)-(\d+)$/, ' $1.$2').split(/[- ]/).map(w => w[0].toUpperCase() + w.slice(1)).join(' ') : model
const changed = r => r.clock === 'runs' || r.episode.endsWith('.changes')
const won = list => list.filter(r => r.score.success).length
const mean = list => list.length ? list.reduce((a, b) => a + b) / list.length : null
// The Wilson score interval, which also holds for few trials.
const interval = (k, n, z = 1.96) => {
  const p = k / n, mid = p + z * z / (2 * n), half = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
  return [mid - half, mid + half].map(v => 100 * v / (1 + z * z / n))
}
const cell = (s, name, side) => s.sides[side].filter(r => r.episode.split('.')[0] === name)
const systems = Object.values(Object.groupBy(data, r => `${r.agent} ${r.model}`)).map(all => ({
  agent: agents[all[0].agent] ?? all[0].agent, model: label(all[0].model),
  range: interval(won(all), all.length),
  sides: [all.filter(r => !changed(r)), all.filter(changed)],
  usd: mean(all.map(r => r.cost_usd).filter(v => v != null)), date: all.map(r => r.date).sort().at(-1)
})).map(s => {
  // Every task counts the same, and only a system that tried all of them has a rate.
  const cells = Object.keys(tasks).flatMap(name => [0, 1].map(side => cell(s, name, side)))
  return { ...s, rate: cells.every(c => c.length) ? 100 * mean(cells.map(c => won(c) / c.length)) : null }
}).sort((a, b) => (b.rate ?? -1) - (a.rate ?? -1))
const rank = s => s.rate == null ? '–' : 1 + systems.filter(o => o.rate > s.rate).length
const about = r => `${r.score.success ? t('Done', '完成') : t('Failed', '失败')}, ${(r.end_tick / 1000).toFixed(0)} s, ` +
  `${r.calls} ${t('commands', '条命令')}, @${r.by}`
</script>

<template>
  <div class="board">
    <table>
      <thead><tr>
        <th scope="col">#</th>
        <th scope="col">{{ t('Model and agent', '模型与智能体') }}</th>
        <th scope="col">{{ t('Success rate', '成功率') }}</th>
        <th scope="col" class="n">{{ t('As planned', '按计划执行') }}</th>
        <th scope="col" class="n">{{ t('Plans change', '执行中变更') }}</th>
        <th scope="col" class="n more">{{ t('Cost per trial', '单次费用') }}</th>
        <th scope="col" class="n more">{{ t('Date', '日期') }}</th>
      </tr></thead>
      <tbody>
        <tr v-for="s in systems" :key="s.agent + s.model">
          <td>{{ rank(s) }}</td>
          <th scope="row">{{ s.model }}<small>{{ s.agent }}</small></th>
          <td class="rate">
            <div>
              <b>{{ s.rate == null ? '–' : `${s.rate.toFixed(0)}%` }}</b>
              <span v-if="s.rate == null" class="bar" />
              <span v-else class="bar" :title="t('95% interval', '95% 置信区间') + ` ${s.range.map(v => v.toFixed(0)).join('–')}%`">
                <i :style="{ width: s.rate + '%' }" /><u :style="{ left: s.range[0] + '%', right: 100 - s.range[1] + '%' }" />
              </span>
            </div>
          </td>
          <td v-for="side in [0, 1]" :key="side" class="n">{{ won(s.sides[side]) }} / {{ s.sides[side].length }}</td>
          <td class="n more">{{ s.usd == null ? '–' : `$${s.usd.toFixed(3)}` }}</td>
          <td class="n more">{{ s.date }}</td>
        </tr>
        <tr class="open">
          <td />
          <th scope="row">{{ t('Your agent', '待提交') }}<small><a :href="submit">{{ t('Add a result', '提交成绩') }}</a></small></th>
          <td class="rate"><div><b>–</b><span class="bar" /></div></td>
          <td class="n">–</td><td class="n">–</td><td class="n more">–</td><td class="n more">–</td>
        </tr>
      </tbody>
    </table>

    <table v-if="trials" class="trials">
      <caption>{{ t('Every trial', '全部试验') }}</caption>
      <thead>
        <tr><td /><th v-for="name in tasks" :key="name" scope="colgroup" colspan="2">{{ name }}</th></tr>
        <tr><td /><template v-for="(_, name) in tasks" :key="name">
          <th scope="col">{{ t('planned', '计划') }}</th><th scope="col">{{ t('changed', '变更') }}</th>
        </template></tr>
      </thead>
      <tbody>
        <tr v-for="s in systems" :key="s.agent + s.model">
          <th scope="row">{{ s.model }}<small>{{ s.agent }}</small></th>
          <template v-for="(_, name) in tasks" :key="name">
            <td v-for="side in [0, 1]" :key="side">
              <a v-for="r in cell(s, name, side)" :key="r.file" :href="repo + r.file" :class="{ won: r.score.success }"
                 :title="about(r)" :aria-label="about(r)">
                <svg viewBox="0 0 16 16" aria-hidden="true"><path :d="r.score.success ? 'M3.5 8.5l3 3 6-7' : 'M4.5 4.5l7 7m0-7l-7 7'" /></svg>
              </a>
            </td>
          </template>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.board { container-type: inline-size; margin: 1.25rem 0; }
.vp-doc .board table { display: table; width: 100%; margin: 0; border-collapse: collapse; font-variant-numeric: tabular-nums; }
.vp-doc .board tr { border: 0; background: none; }
.vp-doc .board tbody tr { border-top: 1px solid var(--vp-c-divider); }
.vp-doc .board :is(th, td) { min-width: 0; padding: .8rem .7rem; border: 0; background: none; font-size: 1rem; text-align: left; color: var(--vp-c-text-1); }
.vp-doc .board :is(th, td):first-child { padding-left: 0; }
.vp-doc .board :is(th, td):last-child { padding-right: 0; }
.vp-doc .board thead th { padding-block: .5rem; font-size: .9rem; font-weight: 500; color: var(--vp-c-text-2); }
.vp-doc .board tbody th { font-weight: 600; }
.vp-doc .board tbody td:first-child { width: 2rem; color: var(--vp-c-text-2); }
.vp-doc .board .n { text-align: right; white-space: nowrap; }
.board small { display: block; font-size: .9rem; font-weight: 400; color: var(--vp-c-text-2); }
.vp-doc .board .open :is(th, td) { color: var(--vp-c-text-2); }
.vp-doc .board .rate { width: 34%; }
.board .rate div { display: flex; align-items: center; gap: .8rem; }
.board .rate b { flex: 0 0 2.8rem; font-size: 1.15rem; }
.board .bar { position: relative; flex: 1; height: .7rem; border-radius: .2rem; background: var(--vp-c-default-soft); }
.board .bar i { position: absolute; inset: 0 auto 0 0; border-radius: inherit; background: var(--vp-c-brand-3); }
.board .bar u { position: absolute; top: calc(50% - 1px); height: 2px; background: var(--vp-c-text-1); opacity: .7; }
.board caption { margin: 2.2rem 0 .4rem; font-size: 1.15rem; font-weight: 600; text-align: left; }
.vp-doc .board .trials :is(thead th, td) { padding-inline: .3rem; text-align: center; }
.vp-doc .board .trials thead tr + tr th { padding-top: 0; font-size: .85rem; }
.vp-doc .board .trials td a { display: inline-grid; place-items: center; width: 1.75rem; height: 1.75rem; margin: .1rem; border-radius: .35rem; background: var(--vp-c-default-soft); color: var(--vp-c-text-2); }
.vp-doc .board .trials td a.won { background: var(--vp-c-brand-3); color: #fff; }
.board svg { width: 1rem; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
@container (max-width: 44rem) {
  .vp-doc .board .more { display: none; }
  .vp-doc .board :is(th, td) { padding-inline: .4rem; }
}
@container (max-width: 30rem) {
  .vp-doc .board table:not(.trials) .n { display: none; }
  .vp-doc .board .rate { width: 48%; }
  .vp-doc .board .trials thead tr + tr { display: none; }
  .vp-doc .board .trials thead th { font-size: .8rem; line-height: 1.25; }
  .vp-doc .board .trials :is(th, td) { padding-inline: .1rem; }
  .vp-doc .board .trials td a { width: 1.4rem; height: 1.4rem; margin: 0; }
}
</style>
