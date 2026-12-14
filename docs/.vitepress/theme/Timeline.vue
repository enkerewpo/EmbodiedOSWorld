<script setup>
import { useData } from 'vitepress'

// Times in milliseconds from episodes/changes.json.
const END = 2600
const zh = useData().lang.value.startsWith('zh')
const t = (en, cn) => zh ? cn : en
const rows = [
  { name: t('Task A', '任务 A'), bars: [[0, 100, 'gone'], [100, END, 'on', t('Lift the orange cup and hold it', '提起橙色杯子并保持')]],
    text: t('It starts as “put the mug beside the bowl”. At 0.1 s the user wants the cup instead.', '初始指令为“将马克杯放在碗旁”，0.1 s 时变更为提起杯子。') },
  { name: t('Task B', '任务 B'), bars: [[50, 600, 'gone', t('Drawer', '抽屉')], [600, END, 'off', t('Canceled', '已取消')]],
    text: t('At 0.6 s the user no longer wants the drawer open.', '0.6 s 时取消打开抽屉的指令。') },
  { name: t('Wrist camera', '腕部相机'), bars: [[0, 500, 'on', t('Sees', '正常')], [500, 1000, 'bad', t('Dark', '黑屏')], [1000, END, 'on', t('Sees again', '恢复')]],
    text: t('Nobody announces it. The system has to notice.', '系统不会收到通知，需自行检测。') },
  { name: t('Rules', '规则'), rules: true, bars: [[0, END, 'rule', t('Spill nothing', '不得洒落液体')], [100, END, 'rule', t('Keep the mug away from the bowl', '马克杯须远离碗')], [600, END, 'rule', t('Leave the drawer closed', '抽屉保持关闭')]],
    text: t('Each is checked every millisecond. Break one and the run fails, even if it is put right later.', '每毫秒检查一次。违反任意一条即判定失败，事后恢复不改变结果。') }
]
const ticks = [0, 500, 1000, 1500, 2000, 2500]
const place = (from, to) => ({ left: from / END * 100 + '%', width: (to - from) / END * 100 + '%' })
</script>

<template>
  <figure class="timeline" role="group" :aria-label="t('What happens during the first episode', '首次测试的事件时间线')">
    <div class="axis" aria-hidden="true"><div><span v-for="ms in ticks" :key="ms" :style="{ left: ms / END * 100 + '%' }">{{ ms / 1000 }} s</span></div></div>
    <div v-for="r in rows" :key="r.name" class="row">
      <div class="what"><b>{{ r.name }}</b><small>{{ r.text }}</small></div>
      <div class="track" :class="{ rules: r.rules }">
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
.rule { position: relative; height: 2rem; line-height: 2rem; background: var(--vp-c-brand-soft); }
@media (max-width: 60rem) {
  .timeline { --label: 0rem; padding: 1rem; }
  .row { grid-template-columns: 1fr; gap: .6rem; }
  .what { padding: 0; }
  .bar { padding: 0 .4rem; font-size: .88rem; }
}
</style>
