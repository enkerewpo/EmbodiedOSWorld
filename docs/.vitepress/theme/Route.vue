<script setup>
import { computed } from 'vue'
import { useData } from 'vitepress'
// Recorded on TIAGo's drive in examples/street/visit.py: seconds, satellites, fix, horizontal error in meters.
import rows from './route.json'

const zh = computed(() => useData().lang.value.startsWith('zh'))
const places = [[0, 'Crossing', '斑马线'], [14.4, 'Sidewalk', '人行道'], [41.6, 'Ramp', '坡道'], [51.1, 'Along the front', '沿建筑行进'],
  [77.5, 'Door', '门'], [83, 'Lobby', '大堂'], [137, 'Elevator', '电梯'], [162, 'Floor 3', '三楼']]
const fixes = [['none', 'No position', '无定位'], ['single', 'Single', '单点解'], ['float', 'RTK float', 'RTK 浮点解'], ['fixed', 'RTK fixed', 'RTK 固定解']]
const END = 175, X = 52, W = 900, TOP = 46, HIGH = 170, MOST = 18
const x = t => X + t / END * W
const y = n => TOP + HIGH - n / MOST * HIGH
const line = computed(() => rows.map(([t, n], i) => (i ? `H${x(t).toFixed(1)}V` : `M${x(t).toFixed(1)} `) + y(n).toFixed(1)).join('') + `H${x(END)}`)
const runs = []
for (const [t, , fix] of rows) {
  const last = runs.at(-1)
  if (last?.fix === fix) last.to = t + .5
  else { if (last) last.to = t; runs.push({ fix, from: runs.length ? t : 0, to: t + .5 }) }
}
</script>

<template>
  <figure class="route">
    <svg viewBox="0 0 970 330" role="img" :aria-label="zh ? '可见卫星数由斑马线处的最多 18 颗降至进门后的 0 颗，RTK 固定解仅出现在开阔区域。' : 'The receiver sees up to 18 satellites on the crossing and none after the door. RTK is fixed only in the open.'">
      <text class="title" x="0" y="16">{{ zh ? '可见卫星数' : 'Satellites in view' }}</text>
      <g v-for="n in [0, 6, 12, 18]" :key="n"><path class="grid" :d="`M${X} ${y(n)}H${X + W}`" /><text class="tick" :x="X - 10" :y="y(n) + 5">{{ n }}</text></g>
      <g v-for="([t, en, cn], i) in places" :key="t">
        <path v-if="i" class="border" :d="`M${x(t)} ${TOP - 18}V${TOP + HIGH + 46}`" />
        <text class="place" :x="(x(t) + x(places[i + 1]?.[0] ?? END)) / 2" :y="TOP - 8">{{ zh ? cn : en }}</text>
      </g>
      <path class="area" :d="`${line}V${y(0)}H${X}Z`" />
      <path class="line" :d="line" />
      <rect v-for="r in runs" :key="r.from" :class="fixes[r.fix][0]" :x="x(r.from)" :y="TOP + HIGH + 18" :width="x(Math.min(r.to, END)) - x(r.from)" height="26" />
      <text v-for="t in [0, 25, 50, 75, 100, 125, 150, 175]" :key="t" class="time" :x="x(t)" :y="TOP + HIGH + 68">{{ t }} s</text>
      <g v-for="(f, i) in [3, 2, 0]" :key="f" :transform="`translate(${X + i * 190} 306)`">
        <rect :class="fixes[f][0]" width="22" height="16" /><text class="key" x="32" y="14">{{ fixes[f][zh ? 2 : 1] }}</text>
      </g>
    </svg>
  </figure>
</template>

<style scoped>
.route { margin: 1.5rem 0; container-type: inline-size; }
svg { display: block; width: 100%; height: auto; }
text { fill: var(--vp-c-text-1); font-family: var(--vp-font-family-base); font-size: 15px; }
.title { font-weight: 650; }
.tick { text-anchor: end; fill: var(--vp-c-text-2); }
.place, .time { text-anchor: middle; }
.time { fill: var(--vp-c-text-2); }
.grid { stroke: var(--vp-c-divider); }
.border { stroke: var(--vp-c-text-2); stroke-dasharray: 3 4; opacity: .55; }
.line { fill: none; stroke: var(--vp-c-brand-1); stroke-width: 2; }
.area { fill: var(--vp-c-brand-soft); }
rect.fixed { fill: var(--vp-c-brand-1); }
rect.float { fill: color-mix(in srgb, var(--vp-c-brand-1) 38%, var(--vp-c-bg)); }
rect.none { fill: var(--vp-c-divider); }
@container (max-width: 40rem) { .place { font-size: 12px; } }
</style>
