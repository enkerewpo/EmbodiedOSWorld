<script setup>
import { useData } from 'vitepress'

const zh = useData().lang.value.startsWith('zh')
const files = import.meta.glob('../../media/functions/*.webp', { eager: true, query: '?url', import: 'default' })
const devices = (zh ? [
  ['phone', '手机', '接听', '来电界面变成通话中'],
  ['washing_machine', '洗衣机', '启动', '滚筒转起来，屏幕开始倒计时，门锁住'],
  ['vending_machine', '售货机', '2', '2 号饮料落进取货口'],
  ['parcel_locker', '快递柜', '7', '7 号柜门弹开，屏幕显示 07'],
  ['coffee_machine', '咖啡机', '制作', '指示灯变黄，咖啡流进杯子'],
  ['traffic_light', '红绿灯', '请求通行', '车灯变红，行人灯变绿']
] : [
  ['phone', 'Phone', 'Answer', 'The call screen changes and the call begins'],
  ['washing_machine', 'Washing machine', 'Start', 'The drum turns, the time counts down and the door locks'],
  ['vending_machine', 'Vending machine', '2', 'A can of drink 2 falls into the tray'],
  ['parcel_locker', 'Parcel locker', '7', 'Door 7 springs open and the screen shows 07'],
  ['coffee_machine', 'Coffee machine', 'Brew', 'The lamp turns amber and coffee runs into the mug'],
  ['traffic_light', 'Traffic light', 'Request', 'Cars get red, and people get green']
]).map(([id, name, key, effect]) => ({ id, name, key, effect, pictures: [0, 1].map(i => files[`../../media/functions/${id}-${i}.webp`]) }))
const words = zh ? ['按下', '之前', '之后'] : ['Press', 'Before', 'After']
</script>

<template>
  <div class="functions">
    <figure v-for="d in devices" :key="d.id">
      <div class="pair"><img v-for="(p, i) in d.pictures" :key="i" :src="p" :alt="`${d.name}: ${words[i + 1]}`" width="480" height="480" loading="lazy" decoding="async"></div>
      <figcaption><strong>{{ d.name }}</strong><span class="press">{{ words[0] }} <kbd>{{ d.key }}</kbd></span><p>{{ d.effect }}</p></figcaption>
    </figure>
  </div>
</template>

<style scoped>
.functions { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 19rem), 1fr)); gap: 1.4rem; margin: 1.5rem 0; }
.functions figure { margin: 0; overflow: hidden; border: 1px solid var(--vp-c-divider); border-radius: .8rem; }
.pair { display: grid; grid-template-columns: 1fr 1fr; gap: 2px; background: var(--vp-c-bg); }
.pair img { display: block; width: 100%; height: auto; margin: 0; }
figcaption { display: grid; grid-template-columns: 1fr auto; align-items: center; gap: .2rem 1rem; padding: .9rem 1.1rem 1rem; }
strong { font-size: 1.12rem; font-weight: 650; }
.press { color: var(--vp-c-text-2); font-size: .95rem; }
kbd { display: inline-block; margin-left: .25rem; padding: .05rem .6rem; border: 1px solid var(--vp-c-brand-1); border-radius: 999px; font: inherit; font-weight: 600; color: var(--vp-c-brand-1); }
.functions p { grid-column: 1 / -1; margin: 0; line-height: 1.45; color: var(--vp-c-text-2); }
</style>
