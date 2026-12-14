<script setup>
import { useData } from 'vitepress'
import Clip from './Clip.vue'

const zh = useData().lang.value.startsWith('zh')
const devices = (zh ? [
  ['phone', '手机', '接听', '来电界面切换为通话状态'],
  ['washing_machine', '洗衣机', '启动', '滚筒转动，屏幕开始倒计时，舱门锁定'],
  ['vending_machine', '自动售货机', '2', '2 号饮料落入取货口'],
  ['parcel_locker', '快递柜', '7', '7 号柜门开启，屏幕显示 07'],
  ['coffee_machine', '咖啡机', '制作', '指示灯变为黄色，咖啡注入杯中'],
  ['traffic_light', '红绿灯', '请求通行', '机动车信号灯变红，行人信号灯变绿']
] : [
  ['phone', 'Phone', 'Answer', 'The call screen changes and the call begins'],
  ['washing_machine', 'Washing machine', 'Start', 'The drum turns, the time counts down and the door locks'],
  ['vending_machine', 'Vending machine', '2', 'A can of drink 2 falls into the tray'],
  ['parcel_locker', 'Parcel locker', '7', 'Door 7 springs open and the screen shows 07'],
  ['coffee_machine', 'Coffee machine', 'Brew', 'The lamp turns amber and coffee runs into the mug'],
  ['traffic_light', 'Traffic light', 'Request', 'Cars get red, and people get green']
]).map(([id, name, key, effect]) => ({ id, name, key, effect }))
const press = zh ? '按下' : 'Press'
</script>

<template>
  <div class="functions">
    <figure v-for="d in devices" :key="d.id">
      <Clip :name="d.id" :label="`${d.name}: ${d.effect}`" :width="720" :height="480" />
      <figcaption><strong>{{ d.name }}</strong><span class="press">{{ press }} <kbd>{{ d.key }}</kbd></span><p>{{ d.effect }}</p></figcaption>
    </figure>
  </div>
</template>

<style scoped>
.functions { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 19rem), 1fr)); gap: 1.4rem; margin: 1.5rem 0; }
.functions figure { margin: 0; overflow: hidden; border: 1px solid var(--vp-c-divider); border-radius: .8rem; }
figcaption { display: grid; grid-template-columns: 1fr auto; align-items: center; gap: .2rem 1rem; padding: .9rem 1.1rem 1rem; }
strong { font-size: 1.12rem; font-weight: 650; }
.press { color: var(--vp-c-text-2); font-size: .95rem; }
kbd { display: inline-block; margin-left: .25rem; padding: .05rem .6rem; border: 1px solid var(--vp-c-brand-1); border-radius: 999px; font: inherit; font-weight: 600; color: var(--vp-c-brand-1); }
.functions p { grid-column: 1 / -1; margin: 0; line-height: 1.45; color: var(--vp-c-text-2); }
/* Some of these clips are 16:9 and some are 3:2. */
.functions :deep(:is(img, video)) { aspect-ratio: 3 / 2; object-fit: cover; }
</style>
