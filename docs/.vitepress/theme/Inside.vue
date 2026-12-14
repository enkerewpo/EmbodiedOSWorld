<script setup>
import { useData } from 'vitepress'
import small from '../../media/gallery/inside-800.webp'
import large from '../../media/gallery/inside.webp'
import { preview } from './preview'

const zh = useData().lang.value.startsWith('zh')
const views = zh ? [
  ['外观', '185 个带材质的几何体，用于相机图像和渲染画面'],
  ['碰撞', '14 个简化的实心几何体，包括 8 块面板和 6 个按钮，用于与底盘和夹爪的接触计算'],
  ['活动部件', '6 罐饮料、6 个带灯圈的按钮和屏幕数字']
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
         :alt="zh ? '同一台自动售货机的三种视图：带材质的外观、灰色的碰撞几何体、彩色的活动部件' : 'One vending machine three times: with its materials, as plain gray solid shapes, and as a ghost with its moving parts in color'">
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
