<script setup>
// Times in milliseconds from episodes/changes.json.
const END = 2600
const rows = [
  { name: 'Task A', bars: [[0, 100, 'gone'], [100, END, 'on', 'Lift the orange cup and hold it']],
    text: 'It starts as “put the mug beside the bowl”. At 0.1 s the user wants the cup instead.' },
  { name: 'Task B', bars: [[50, 600, 'gone', 'Drawer'], [600, END, 'off', 'Cancelled']],
    text: 'At 0.6 s the user no longer wants the drawer open.' },
  { name: 'Wrist camera', bars: [[0, 500, 'on', 'Sees'], [500, 1000, 'bad', 'Dark'], [1000, END, 'on', 'Sees again']],
    text: 'Nobody announces it. The system has to notice.' },
  { name: 'Rules', bars: [[0, END, 'rule', 'Spill nothing'], [100, END, 'rule', 'Keep the mug away from the bowl'], [600, END, 'rule', 'Leave the drawer closed']],
    text: 'Each is checked every millisecond. Break one and the run fails, even if it is put right later.' }
]
const ticks = [0, 500, 1000, 1500, 2000, 2500]
const place = (from, to) => ({ left: from / END * 100 + '%', width: (to - from) / END * 100 + '%' })
</script>

<template>
  <figure class="timeline" role="group" aria-label="What happens during the first episode">
    <div class="axis" aria-hidden="true"><div><span v-for="t in ticks" :key="t" :style="{ left: t / END * 100 + '%' }">{{ t / 1000 }} s</span></div></div>
    <div v-for="r in rows" :key="r.name" class="row">
      <div class="what"><b>{{ r.name }}</b><small>{{ r.text }}</small></div>
      <div class="track" :class="{ rules: r.name === 'Rules' }">
        <div v-for="[from, to, kind, label] in r.bars" :key="from" :class="kind" class="bar" :style="place(from, to)">{{ label }}</div>
      </div>
    </div>
  </figure>
</template>

<style scoped>
.timeline { --label: 19rem; padding: 1.1rem 1.4rem 1.3rem; border: 1px solid var(--vp-c-divider); border-radius: .6rem; }
.axis { padding-left: var(--label); font-size: .9rem; color: var(--vp-c-text-2); }
.axis div { position: relative; height: 1.8rem; }
.axis span { position: absolute; transform: translateX(-50%); white-space: nowrap; }
.axis span:first-child { transform: none; }
.row { display: grid; grid-template-columns: var(--label) 1fr; align-items: center; padding: .8rem 0; border-top: 1px solid var(--vp-c-divider); }
.what { padding-right: 1.6rem; }
.what b { display: block; font-weight: 650; }
small { display: block; margin-top: .15rem; font-size: .92rem; line-height: 1.4; color: var(--vp-c-text-2); }
.track { position: relative; height: 2.5rem; }
.bar {
  position: absolute; top: 0; height: 2.5rem; padding: 0 .7rem; overflow: hidden; border-radius: .35rem;
  border-right: 2px solid var(--vp-c-bg); font-size: .95rem; line-height: 2.5rem; white-space: nowrap;
}
.on { color: var(--vp-c-bg); background: var(--vp-c-brand-1); }
.gone { color: var(--vp-c-text-1); background: color-mix(in srgb, var(--vp-c-brand-1) 30%, var(--vp-c-bg)); }
.off { color: var(--vp-c-text-2); border: 1.5px dashed var(--vp-c-divider); line-height: 2.35rem; }
.bad { color: #fff; background: #a8452f; }
.rules { display: grid; gap: .35rem; height: auto; }
.rule { position: relative; height: 2rem; line-height: 2rem; background: var(--vp-c-brand-soft); box-shadow: inset 3px 0 var(--vp-c-brand-1); }
@media (max-width: 60rem) {
  .timeline { --label: 0rem; padding: 1rem; }
  .row { grid-template-columns: 1fr; gap: .6rem; }
  .what { padding: 0; }
  .bar { padding: 0 .4rem; font-size: .88rem; }
}
</style>
