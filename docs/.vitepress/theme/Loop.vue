<script setup>
import { useData } from 'vitepress'

const zh = useData().lang.value.startsWith('zh')
const steps = zh ? [
  ['读按钮', '手指把按钮压下 3 mm，它就算“按下了”，只算一次。', 'key.pressed'],
  ['你的 step 做决定', '看按钮、传感器和时间，给电机、灯和屏幕定目标。', 'fall.target = .25'],
  ['电机和灯跟上', '电机朝目标走，速度和力都有上限。灯和屏幕直接切换。', '≤ 2.6 m/s, ≤ 30 N'],
  ['物理推进 1 毫秒', '该掉的掉，该撞的撞。门被挡住就停在那里。', 'mj_step']
] : [
  ['Read the buttons', 'A finger has pushed one in by 3 mm, so it counts as pressed, once.', 'key.pressed'],
  ['Your step decides', 'It looks at buttons, sensors and the time, and sets goals for motors, lamps and screens.', 'fall.target = .25'],
  ['Motors and lamps follow', 'A motor heads for its target with a top speed and a top force. Lamps and screens switch.', '≤ 2.6 m/s, ≤ 30 N'],
  ['Physics moves on by 1 ms', 'Things fall, push and collide. A door that meets an obstacle stays there.', 'mj_step']
]
</script>

<template>
  <figure class="loop">
    <ol><li v-for="([name, text, code], i) in steps" :key="name"><b>{{ i + 1 }}</b><strong>{{ name }}</strong><p>{{ text }}</p><code>{{ code }}</code></li></ol>
    <figcaption>{{ zh ? '然后回到第 1 步。每仿真一秒走 1000 遍。' : 'Then back to 1. This happens a thousand times per simulated second.' }}</figcaption>
  </figure>
</template>

<style scoped>
.loop { container-type: inline-size; margin: 1.5rem 0; }
.loop ol { display: grid; grid-template-columns: repeat(2, 1fr); gap: 1rem; margin: 0; padding: 0; list-style: none; }
.loop li { display: grid; grid-template-rows: auto auto 1fr auto; justify-items: start; margin: 0; padding: 1.1rem 1.1rem 1.2rem; border: 1px solid var(--vp-c-divider); border-radius: .8rem; }
b { width: 1.9rem; border-radius: 50%; font-size: 1rem; line-height: 1.9rem; text-align: center; color: var(--vp-c-bg); background: var(--vp-c-brand-1); }
strong { margin-top: .7rem; font-size: 1.08rem; font-weight: 650; line-height: 1.35; }
.loop p { margin: .3rem 0 .8rem; font-size: 1rem; line-height: 1.45; color: var(--vp-c-text-2); }
code { font-size: .88rem; }
figcaption { margin-top: .9rem; text-align: center; color: var(--vp-c-text-2); }
@container (min-width: 56rem) { .loop ol { grid-template-columns: repeat(4, 1fr); } }
@container (max-width: 30rem) { .loop ol { grid-template-columns: 1fr; } }
</style>
