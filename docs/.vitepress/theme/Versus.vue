<script setup>
import { useData } from 'vitepress'

const zh = useData().lang.value.startsWith('zh')
const t = (en, cn) => zh ? cn : en
const { world } = defineProps({ world: Boolean })
const projects = world
  ? ['EmbodiedOSWorld', 'SpatialWorld', 'EmbodiedWorld\u200bBench', 'MANSION', 'SimWorld Studio', 'Virtual Community', 'RoboARCade']
  : ['EmbodiedOSWorld', 'BEHAVIOR-1K', 'RoboCasa', 'LIBERO-Pro2.0', 'ManiSkill3', 'Isaac Lab-Arena', 'MuJoCo Playground']
const rows = world ? [
  [t('Streets and the rooms behind them in one world', '街道和楼里的房间在同一个世界'), 'yyy--y-'],
  [t('The robot operates the elevator and rides it upstairs', '机器人自己按电梯上楼'), 'y--p---'],
  [t('The robot handles things on the way', '途中动手操作物体'), 'yy-p-yy'],
  [t('An agent builds whole places from a sentence', '智能体听一句话搭出整个场景'), 'y--yy--'],
  [t('Agents drive the robot', '智能体控制机器人'), 'y-yy-yy'],
  [t('Orders and devices change midway', '中途换指令、设备出故障'), 'y-p----'],
  [t('People walk around', '有人走动'), '--y--y-']
] : [
  [t('Orders change midway, and the score follows', '中途换指令，评分跟着变'), 'y--p--p'],
  [t('Cameras go dark and commands arrive late, on a schedule', '相机按时黑屏，命令按时延迟'), 'y-py--p'],
  [t('The world keeps moving while the model thinks', '模型思考时世界不停'), 'yp-----'],
  [t('A broken rule counts, even if it is put right later', '违反规则就算数，事后补救也不行'), 'y-p-pp-'],
  [t('Coding agents drive the robot', '编程智能体控制机器人'), 'y-----y'],
  [t('Coding agents build new scenes and tasks', '编程智能体搭建新场景和新任务'), 'y----y-'],
  [t('Physics, camera pictures and scoring without a GPU', '物理、相机图像和评分都不需要 GPU'), 'yxyxpxp']
]
const shapes = { y: 'M4 10.5 8.3 15 16 5.5', p: 'M10 3a7 7 0 1 0 0 14a7 7 0 1 0 0-14v14', x: 'M5 5l10 10M15 5 5 15', '-': 'M6 10h8' }
const words = zh ? { y: '有', p: '部分', x: '没有', '-': '未找到' } : { y: 'Yes', p: 'Partly', x: 'No', '-': 'Not found' }
</script>

<template>
  <table class="versus" :aria-label="world ? t('EmbodiedOSWorld beside six newer projects', 'EmbodiedOSWorld 与另外六个较新的项目') : t('EmbodiedOSWorld beside six other simulators', 'EmbodiedOSWorld 与另外六个仿真器')">
    <thead><tr><td></td><th v-for="p in projects" :key="p" scope="col"><span>{{ p }}</span></th></tr></thead>
    <tbody>
      <tr v-for="[name, marks] in rows" :key="name">
        <th scope="row">{{ name }}<em v-if="marks.lastIndexOf('y') === 0">{{ t('Only here', '只有这里有') }}</em></th>
        <td v-for="(m, i) in marks" :key="i">
          <svg viewBox="0 0 20 20" :class="m" aria-hidden="true"><path :d="shapes[m]" /></svg>
          <span :class="{ words: 'px'.includes(m), hidden: 'y-'.includes(m) }">{{ words[m] }}</span>
        </td>
      </tr>
    </tbody>
  </table>
  <p class="legend">
    <span v-for="m in 'ypx-'" :key="m"><svg viewBox="0 0 20 20" :class="m" aria-hidden="true"><path :d="shapes[m]" /></svg>{{ words[m] }}</span>
  </p>
</template>

<style scoped>
.vp-doc .versus { display: table; width: 100%; margin: 1.5rem 0 1rem; border-collapse: collapse; table-layout: fixed; font-size: 1rem; line-height: 1.35; overflow: visible; }
.vp-doc .versus tr { border: 0; background: none; }
.vp-doc .versus tbody tr { border-top: 1px solid var(--vp-c-divider); }
.vp-doc .versus :is(th, td) { min-width: 0; padding: .8rem .3rem; border: 0; text-align: center; vertical-align: middle; background: none; }
.vp-doc .versus thead th { font-size: .92rem; font-weight: 600; vertical-align: bottom; color: var(--vp-c-text-2); }
.vp-doc .versus :is(thead td, tbody th) { width: 28%; padding-left: 0; padding-right: .9rem; text-align: left; font-size: 1rem; font-weight: 550; color: var(--vp-c-text-1); }
.vp-doc .versus thead th:nth-child(2) { width: 15%; border-radius: .5rem .5rem 0 0; color: var(--vp-c-brand-1); }
.vp-doc .versus :is(th, td):nth-child(2) { background: var(--vp-c-brand-soft); }
th em { display: inline-block; margin-left: .5rem; padding: .05rem .5rem; border-radius: 1rem; background: var(--vp-c-brand-soft); color: var(--vp-c-brand-1); font-size: .85rem; font-style: normal; font-weight: 600; white-space: nowrap; }
svg { display: inline-block; width: 1.35rem; height: 1.35rem; fill: none; stroke: var(--vp-c-text-2); stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; vertical-align: middle; }
svg.y { stroke: var(--vp-c-brand-1); stroke-width: 2.8; }
td svg:is(.p, .x) { display: none; }
.words { color: var(--vp-c-text-2); }
.hidden { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
.legend { display: none; }
/* The table stays a table. Only the project names turn upright. */
@media (max-width: 74rem) {
  .vp-doc .versus thead th { padding: .7rem 0; }
  .versus thead span { display: inline-block; writing-mode: vertical-rl; transform: rotate(180deg); white-space: nowrap; }
  .vp-doc .versus thead th:nth-child(2) { width: auto; }
}
@media (max-width: 48rem) {
  .vp-doc .versus :is(thead td, tbody th) { width: 38%; padding-right: .5rem; }
  .vp-doc .versus :is(tbody td, thead th) { padding-left: 0; padding-right: 0; }
  td svg:is(.p, .x) { display: inline-block; }
  .words { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
  .vp-doc .legend { display: flex; flex-wrap: wrap; gap: .4rem 1.1rem; margin: 0 0 1rem; font-size: .95rem; color: var(--vp-c-text-2); }
  .legend span { display: inline-flex; align-items: center; gap: .35rem; }
}
</style>
