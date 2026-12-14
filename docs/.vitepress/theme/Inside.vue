<script setup>
import { useData } from 'vitepress'
import small from '../../media/gallery/inside-800.webp'
import large from '../../media/gallery/inside.webp'
import { preview } from './preview'

const zh = useData().lang.value.startsWith('zh')
const views = zh ? [
  ['看到的', '185 个小形状，各有材质。相机和所有画面用的都是它们'],
  ['碰得到的', '14 个简单的实心形状：8 块面板和 6 个按钮。轮子和手指撞上的是它们'],
  ['会动的', '6 罐饮料，6 个按钮和它们的灯圈，还有屏幕上的数字']
] : [
  ['What you see', '185 small shapes with their materials. Every camera and every picture uses them'],
  ['What is solid', '14 plain solid shapes: 8 panels and 6 buttons. Wheels and fingers meet these'],
  ['What moves', 'Six cans, six buttons with their lit rings, and the digits on the screen']
]
</script>

<template>
  <figure class="inside">
    <img :src="large" :srcset="`${small} 800w, ${large} 1600w`" sizes="(max-width: 960px) 92vw, 970px" width="1600" height="800" loading="lazy" decoding="async"
         :style="preview('gallery/inside')"
         :alt="zh ? '同一台售货机的三个样子：带材质的外观、灰色的碰撞形状、会动的部件' : 'One vending machine three times: with its materials, as plain gray solid shapes, and as a ghost with its moving parts in color'">
    <figcaption><div v-for="[name, text] in views" :key="name"><strong>{{ name }}</strong><small>{{ text }}</small></div></figcaption>
  </figure>
</template>

<style scoped>
.inside { margin: 1.5rem 0; }
img { display: block; width: 100%; height: auto; border-radius: .8rem; }
figcaption { display: grid; grid-template-columns: repeat(3, 1fr); gap: 1.4rem; margin-top: .9rem; }
strong { font-size: 1.08rem; font-weight: 650; color: var(--vp-c-text-1); }
small { display: block; margin-top: .15rem; font-size: .95rem; line-height: 1.4; color: var(--vp-c-text-2); }
@media (max-width: 40rem) { figcaption { grid-template-columns: 1fr; gap: .8rem; } }
</style>
