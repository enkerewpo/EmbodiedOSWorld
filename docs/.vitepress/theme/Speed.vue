<script setup>
import { useData } from 'vitepress'

const zh = useData().lang.value.startsWith('zh')
// Median time for one colour and depth picture, from docs/scene-measurements.md.
const times = [['EmbodiedOSWorld', 73.9], ['robosuite', 128.2], ['MuJoCo Playground', 393.9]]
</script>

<template>
  <figure class="speed">
    <figcaption>{{ zh ? '不用 GPU，一个 CPU 核画一张 1280 × 720 的彩色图和深度图所需的时间，越短越好。' : 'One 1280 × 720 colour and depth picture on one CPU core, no GPU. Shorter is better.' }}</figcaption>
    <div v-for="([name, ms], i) in times" :key="name" :class="{ ours: i === 0 }"><span>{{ name }}</span><i :style="{ width: ms / 393.9 * 100 + '%' }"></i><b>{{ Math.round(ms) }} ms</b></div>
  </figure>
</template>

<style scoped>
.speed { font-size: 1rem; }
.vp-doc .speed figcaption { margin: 0 0 .8rem; }
.speed div { display: grid; grid-template-columns: 11rem 1fr 4.5rem; align-items: center; gap: .9rem; padding: .3rem 0; }
i { display: block; height: 1.5rem; border-radius: .25rem; background: color-mix(in srgb, var(--vp-c-text-2) 45%, var(--vp-c-bg)); }
.ours i { background: var(--vp-c-brand-1); }
.ours span, b { font-weight: 650; }
@media (max-width: 38.75rem) { .speed div { grid-template-columns: 1fr 4.2rem; gap: .1rem .8rem; } .speed span { grid-column: 1 / -1; } }
</style>
