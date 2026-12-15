<script setup>
import { computed, ref } from 'vue'
import { useData, withBase } from 'vitepress'
import { data } from './results.data.mjs'
import { logo } from './logos.js'

const zh = useData().lang.value.startsWith('zh')
const t = (en, cn) => zh ? cn : en
const repo = 'https://github.com/enkerewpo/EmbodiedOSWorld/blob/main/'
const submit = withBase((zh ? '/zh' : '') + '/scoreboard.html#submit')
const tasks = {
  tidy: t('Tidy blocks', '收纳积木'), stack: t('Stack blocks', '堆叠积木'), drawer: t('Open a drawer', '打开抽屉'),
  conveyor: t('Stop a conveyor', '停止传送带'), reading_room: t('Lobby to reading room', '大厅到阅览室'),
  cafe: t('Street to café', '街道到咖啡厅'), hall: t('Into an office', '进入办公楼'),
  parcel: t('Open a locker box', '打开快递柜格口'), elevator: t('Elevator to floor 3', '乘电梯到三楼')
}
const versions = [t('As planned', '按计划'), t('Plans change', '中途变更'), t('A device fails', '设备故障')]
// Each kind of system has a board of its own.
const kinds = { agent: t('Agents', '智能体'), vla: 'VLA', vln: 'VLN', vlm: 'VLM', os: t('Robot OS', '机器人操作系统') }
const track = ref('agent')
const systemNames = { claude: 'Claude Code', opencode: 'OpenCode', codex: 'Codex' }
// claude-haiku-5-5 reads Claude Haiku 5.5
const label = model => !model ? '' : model.startsWith('claude-')
  ? model.replace(/-(\d+)-(\d+)$/, ' $1.$2').split(/[- ]/).map(w => w[0].toUpperCase() + w.slice(1)).join(' ') : model
const version = r => r.episode.endsWith('.change') ? 1 : r.episode.endsWith('.fault') ? 2 : 0
const won = list => list.filter(r => r.score.success).length
const mean = list => list.length ? list.reduce((a, b) => a + b) / list.length : null
// The Wilson score interval, which also holds for few trials.
const interval = (k, n, z = 1.96) => {
  const p = k / n, mid = p + z * z / (2 * n), half = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
  return [mid - half, mid + half].map(v => 100 * v / (1 + z * z / n))
}
const cell = (s, name, side) => s.sides[side].filter(r => r.episode.split('.')[0] === name)
const named = system => systemNames[system] ?? system
const systems = Object.values(Object.groupBy(data, r => `${r.system} ${r.model}`)).map(all => ({
  // The system is what is tested. Its model is one of its settings.
  name: named(all[0].system), model: label(all[0].model),
  kind: all[0].kind, logo: logo(all[0].model || all[0].system),
  range: interval(won(all), all.length), sides: [0, 1, 2].map(side => all.filter(r => version(r) === side)),
  usd: mean(all.map(r => r.cost_usd).filter(v => v != null)), date: all.map(r => r.date).sort().at(-1)
})).map(s => {
  // Every task and version counts the same, and only a system that tried all of them has a rate.
  const cells = Object.keys(tasks).flatMap(name => [0, 1, 2].map(side => cell(s, name, side)))
  return { ...s, rate: cells.every(c => c.length) ? 100 * mean(cells.map(c => won(c) / c.length)) : null }
}).sort((a, b) => (b.rate ?? -1) - (a.rate ?? -1))
const shown = computed(() => systems.filter(s => s.kind === track.value))
const rank = s => s.rate == null ? '–' : 1 + shown.value.filter(o => o.rate > s.rate).length
const about = r => `${r.score.success ? t('Done', '完成') : t('Failed', '失败')}, ${t('layout', '布局')} ${r.layout}, ` +
  `${(r.end_tick / 1000).toFixed(0)} s` + (r.calls == null ? '' : `, ${r.calls} ${t('commands', '条命令')}`) + `, @${r.by}`
</script>

<template>
  <div class="board">
    <div class="tracks" role="tablist" :aria-label="t('Tracks', '赛道')">
      <button v-for="(title, kind) in kinds" :key="kind" role="tab" :aria-selected="track === kind"
              :class="{ on: track === kind }" @click="track = kind">
        {{ title }}<small>{{ systems.filter(s => s.kind === kind).length }}</small>
      </button>
    </div>
    <table>
      <thead><tr>
        <th scope="col">#</th>
        <th scope="col">{{ t('System', '系统') }}</th>
        <th scope="col">{{ t('Success rate', '成功率') }}</th>
        <th v-for="v in versions" :key="v" scope="col" class="n">{{ v }}</th>
        <th scope="col" class="n more">{{ t('Cost per trial', '单次费用') }}</th>
        <th scope="col" class="n more">{{ t('Date', '日期') }}</th>
      </tr></thead>
      <tbody>
        <tr v-for="s in shown" :key="s.name + s.model">
          <td>{{ rank(s) }}</td>
          <th scope="row">
            {{ s.name }}
            <small v-if="s.model" class="model">
              <svg v-if="s.logo" class="logo" viewBox="0 0 24 24" aria-hidden="true"><path :fill="s.logo[0]" :d="s.logo[1]" /></svg>
              {{ s.model }}
            </small>
          </th>
          <td class="rate">
            <div>
              <b>{{ s.rate == null ? '–' : `${s.rate.toFixed(0)}%` }}</b>
              <span v-if="s.rate == null" class="bar" />
              <span v-else class="bar" :title="t('95% interval', '95% 置信区间') + ` ${s.range.map(v => v.toFixed(0)).join('–')}%`">
                <i :style="{ width: s.rate + '%' }" /><u :style="{ left: s.range[0] + '%', right: 100 - s.range[1] + '%' }" />
              </span>
            </div>
          </td>
          <td v-for="side in [0, 1, 2]" :key="side" class="n">{{ won(s.sides[side]) }} / {{ s.sides[side].length }}</td>
          <td class="n more">{{ s.usd == null ? '–' : `$${s.usd.toFixed(3)}` }}</td>
          <td class="n more">{{ s.date }}</td>
        </tr>
        <tr class="open">
          <td />
          <th scope="row">
            {{ t('Your system', '待提交') }}<small><a :href="submit">{{ t('Add a result', '提交成绩') }}</a></small>
          </th>
          <td class="rate"><div><b>–</b><span class="bar" /></div></td>
          <td class="n">–</td><td class="n">–</td><td class="n">–</td><td class="n more">–</td><td class="n more">–</td>
        </tr>
      </tbody>
    </table>

    <details v-for="s in shown" :key="'trials ' + s.name + s.model" class="trials">
      <summary>{{ t('Every trial of', '全部试验：') }} {{ [s.name, s.model].filter(Boolean).join(' · ') }}</summary>
      <table>
        <thead><tr><td /><th v-for="v in versions" :key="v" scope="col">{{ v }}</th></tr></thead>
        <tbody>
          <tr v-for="(title, name) in tasks" :key="name">
            <th scope="row">{{ title }}</th>
            <td v-for="side in [0, 1, 2]" :key="side">
              <a v-for="r in cell(s, name, side)" :key="r.file" :href="repo + r.file" :class="{ won: r.score.success }"
                 :title="about(r)" :aria-label="about(r)">
                <svg viewBox="0 0 16 16" aria-hidden="true"><path :d="r.score.success ? 'M3.5 8.5l3 3 6-7' : 'M4.5 4.5l7 7m0-7l-7 7'" /></svg>
              </a>
            </td>
          </tr>
        </tbody>
      </table>
    </details>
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
.board .model { display: flex; align-items: center; gap: .3rem; white-space: nowrap; }
.board .logo { flex: none; width: .85rem; height: .85rem; fill: currentColor; stroke: none; }
.board .trials { margin-top: 1.2rem; }
.board .tracks { display: flex; flex-wrap: wrap; gap: .4rem; margin-bottom: .6rem; }
.board .tracks button { padding: .35rem .8rem; border: 1px solid var(--vp-c-divider); border-radius: 1rem; font-size: .9rem; color: var(--vp-c-text-2); }
.board .tracks button.on { border-color: var(--vp-c-brand-1); color: var(--vp-c-brand-1); font-weight: 600; }
.board .tracks small { display: inline; margin-left: .35rem; font-size: .8rem; }
.board .trials summary { cursor: pointer; font-weight: 600; }
.vp-doc .board .trials :is(thead th, td) { padding-inline: .3rem; text-align: center; }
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
  .vp-doc .board .trials thead th { font-size: .8rem; line-height: 1.25; }
  .vp-doc .board .trials :is(th, td) { padding-inline: .1rem; }
  .vp-doc .board .trials td a { width: 1.4rem; height: 1.4rem; margin: 0; }
}
</style>
