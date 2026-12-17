<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useData, withBase } from 'vitepress'
import poster from '../../media/film.webp'
import { preview } from './preview'

const props = defineProps({ shots: { type: Array, required: true } })
const zh = useData().lang.value.startsWith('zh')
const film = ref()
const video = ref()
const still = ref()
const beside = ref()
const source = ref()
const shown = ref(false)
const playing = ref(false)
const time = ref(0)
const shot = computed(() => props.shots.findLast(([start]) => time.value >= start)?.[1])

// White text stays readable without dimming every picture: measure what is behind each
// group of words and darken only where the contrast would fall below WCAG AA.
const WORDS = {
  '--title': ['.film h1', 3],
  '--lead': ['.film h1 + p', 4.5],
  '--bar': ['.VPNavBar.top :is(.title, .VPNavBarMenuLink, .DocSearch-Button, .VPNavBarHamburger)', 4.5],
  '--note': ['.film .shot span', 4.5]
}
let picture, sight
// Mirrored, the film goes on from its left edge without a seam.
function extend(frame) {
  const pen = beside.value?.getContext('2d')
  if (!pen) return
  pen.setTransform(-1, 0, 0, 1, 64, 0)
  pen.drawImage(frame, 0, 0, 64, 36)
}
function follow() {
  if (!video.value) return
  extend(video.value)
  video.value.requestVideoFrameCallback?.(follow)
}
function shade() {
  const v = video.value, box = v?.getBoundingClientRect()
  if (!box || box.bottom < 0) return
  const frame = shown.value ? v : still.value
  const wide = frame.videoWidth ?? frame.naturalWidth, high = frame.videoHeight ?? frame.naturalHeight
  if (!wide) return
  picture ??= document.createElement('canvas').getContext('2d', { willReadFrequently: true })
  const size = box.width / 240, w = 240, h = Math.round(box.height / size)
  if (picture.canvas.height !== h || picture.canvas.width !== w) Object.assign(picture.canvas, { width: w, height: h })
  // Crop the frame the way object-fit: cover does.
  const fit = Math.max(w / wide, h / high)
  const [x, y] = getComputedStyle(v).objectPosition.split(' ').map(p => parseFloat(p) / 100)
  picture.drawImage(frame, (w - wide * fit) * x, (h - high * fit) * y, wide * fit, high * fit)
  const { data } = picture.getImageData(0, 0, w, h)
  const linear = c => (c / 255) ** 2.2
  for (const [name, [words, contrast]] of Object.entries(WORDS)) {
    // One bright patch can hide a single letter, so judge each square of text on its own.
    let brightest = 0
    for (const element of document.querySelectorAll(words)) {
      const text = document.createRange()
      text.selectNodeContents(element)
      for (const r of text.getClientRects())
        for (let left = r.left; left < r.right; left += r.height) {
          const light = []
          for (let j = Math.max(0, Math.floor((r.top - box.top) / size)); j < Math.min(h, (r.bottom - box.top) / size); j++)
            for (let i = Math.max(0, Math.floor((left - box.left) / size)); i < Math.min(w, (Math.min(left + r.height, r.right) - box.left) / size); i++) {
              const k = (j * w + i) * 4
              light.push(.2126 * linear(data[k]) + .7152 * linear(data[k + 1]) + .0722 * linear(data[k + 2]))
            }
          if (light.length) brightest = Math.max(brightest, light.sort((a, b) => a - b)[Math.floor(light.length * .85)])
        }
    }
    if (!brightest) continue
    const allowed = 1.05 / contrast - .05
    const black = brightest > allowed ? 1 - (allowed / brightest) ** (1 / 2.2) : 0
    film.value.parentElement.closest('.Layout').style.setProperty(name, Math.ceil(black * 20) / 20)
  }
}
function tick() {
  time.value = video.value.currentTime
  shown.value = true
  shade()
}
// The page shows the still picture first and fetches the film once everything else is in.
function load() {
  const v = video.value
  if (!v || source.value) return
  const phone = matchMedia('(max-width: 51rem)').matches
  const av1 = v.canPlayType('video/mp4; codecs="av01.0.08M.08"')
  source.value = withBase('/media/film' + (phone ? '-720' : av1 ? '.av1' : '') + '.mp4')
}
async function play() {
  load()
  await nextTick()
  video.value?.play().catch(() => {})
}
function start() {
  const { saveData, effectiveType = '' } = navigator.connection ?? {}
  // With little bandwidth or a wish for less motion, the still picture stays until someone presses play.
  if (saveData || effectiveType.includes('2g') || matchMedia('(prefers-reduced-motion: reduce)').matches) return
  let wanted = true
  sight = new IntersectionObserver(([entry]) => {
    if (entry.isIntersecting && wanted) play()
    else if (!entry.isIntersecting) { wanted = playing.value; video.value.pause() }
  })
  sight.observe(film.value)
}
onMounted(() => {
  if (still.value.complete) extend(still.value)
  shade()
  addEventListener('resize', shade)
  document.readyState === 'complete' ? start() : addEventListener('load', start, { once: true })
})
onBeforeUnmount(() => {
  sight?.disconnect()
  removeEventListener('resize', shade)
  removeEventListener('load', start)
})
function toggle() {
  playing.value ? video.value.pause() : play()
}
</script>

<template>
  <section ref="film" class="film">
    <!-- A video is a black box until its first frame, so it stays invisible over the still picture until it moves. -->
    <canvas ref="beside" width="64" height="36" aria-hidden="true"></canvas>
    <div class="view" :style="preview('film')">
      <img ref="still" :src="poster" alt="" fetchpriority="high" @load="extend(still), shade()">
      <video ref="video" :class="{ shown }" :src="source" muted loop playsinline preload="auto" tabindex="-1" aria-hidden="true"
             @loadeddata.once="follow" @play="playing = true" @pause="playing = false" @timeupdate="tick"></video>
    </div>
    <div class="over"><div class="words"><slot /></div></div>
    <p class="shot">
      <span>{{ shot }}</span>
      <button type="button" :aria-label="playing ? (zh ? '暂停背景视频' : 'Pause the background video') : zh ? '播放背景视频' : 'Play the background video'" @click="toggle">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="playing ? 'M7 5h3.5v14H7zM13.5 5H17v14h-3.5z' : 'M8 5v14l11-7z'" /></svg>
      </button>
    </p>
  </section>
</template>
