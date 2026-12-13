<script setup>

const projects = ['EmbodiedOSWorld', 'BEHAVIOR-1K', 'RoboCasa', 'LIBERO-Pro2.0', 'ManiSkill3', 'Isaac Lab-Arena', 'MuJoCo Playground']
const rows = [
  ['Orders change midway, and the score follows', 'y--p--p'],
  ['Cameras go dark and commands arrive late, on a schedule', 'y-py--p'],
  ['The world keeps moving while the model thinks', 'yp-----'],
  ['A broken rule counts, even if it is put right later', 'y-p-pp-'],
  ['Coding agents drive the robot', 'y-----y'],
  ['Coding agents build new scenes and tasks', 'y----y-'],
  ['Physics, camera pictures and scoring without a GPU', 'yxyxpxp']
]
const words = { y: 'Yes', p: 'Partly', x: 'No', '-': 'Not found' }
</script>

<template>
  <div class="versus" role="table" aria-label="EmbodiedOSWorld beside six other simulators">
    <div role="row" class="head"><span role="columnheader"></span><span v-for="p in projects" :key="p" role="columnheader">{{ p }}</span></div>
    <div v-for="[name, marks] in rows" :key="name" role="row">
      <span role="rowheader">{{ name }}</span>
      <span v-for="(m, i) in marks" :key="i" role="cell" :class="['m' + (m === '-' ? 'n' : m)]" :data-project="projects[i]">
        <svg v-if="m === 'y'" viewBox="0 0 20 20" aria-hidden="true"><path d="M4 10.5 8.3 15 16 5.5" /></svg>
        <em :class="{ hidden: m === 'y' || m === '-' }">{{ words[m] }}</em>
        <template v-if="m === '-'"><i aria-hidden="true">–</i></template>
      </span>
    </div>
  </div>
</template>

<style scoped>
.versus { margin: 1.5rem 0 1rem; font-size: 1rem; line-height: 1.35; }
.versus > div { display: grid; grid-template-columns: minmax(0, 2.2fr) minmax(0, 1.4fr) repeat(6, minmax(0, 1fr)); }
.versus > div + div { border-top: 1px solid var(--vp-c-divider); }
.versus span { display: flex; align-items: center; justify-content: center; padding: .8rem .35rem; text-align: center; }
.versus span:first-child { justify-content: start; padding-left: 0; padding-right: 1rem; text-align: left; font-weight: 550; }
.head span { align-items: end; font-size: .92rem; font-weight: 600; color: var(--vp-c-text-2); }
.versus span:nth-child(2) { background: var(--vp-c-brand-soft); }
.head span:nth-child(2) { border-radius: .5rem .5rem 0 0; color: var(--vp-c-brand-1); }
.versus > div:last-child span:nth-child(2) { border-radius: 0 0 .5rem .5rem; }
svg { width: 1.35rem; height: 1.35rem; fill: none; stroke: var(--vp-c-brand-1); stroke-width: 2.6; stroke-linecap: round; stroke-linejoin: round; }
em, i { font-style: normal; color: var(--vp-c-text-2); }
.hidden { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
/* On a narrow screen each row becomes a question with the projects that answer it. */
@media (max-width: 70rem) {
  .versus .head { display: none; }
  .versus > div { display: flex; flex-wrap: wrap; gap: .45rem; padding: 1rem 0; }
  .versus span, .versus span:nth-child(2) { padding: .25rem .7rem; gap: .4rem; border-radius: 2rem; background: var(--vp-c-bg-soft); font-size: .92rem; }
  .versus span:first-child { flex: 0 0 100%; padding: 0; background: none; font-size: 1.02rem; }
  .versus span[data-project]::before { content: attr(data-project); }
  .versus span:nth-child(2) { background: var(--vp-c-brand-soft); color: var(--vp-c-brand-1); font-weight: 600; }
  .versus .mn { display: none; }
  svg { width: 1.05rem; height: 1.05rem; }
}
</style>
