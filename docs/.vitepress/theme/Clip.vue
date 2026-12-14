<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { preview } from './preview'

const props = defineProps({
  name: { type: String, required: true },
  label: { type: String, required: true },
  width: { type: Number, default: 960 },
  height: { type: Number, default: 540 }
})
const files = import.meta.glob('../../media/clips/*.{mp4,webp}', { eager: true, query: '?url', import: 'default' })
const file = ext => {
  const url = files[`../../media/clips/${props.name}.${ext}`]
  if (!url) throw new Error('Missing clip ' + props.name + '.' + ext)
  return url
}
const video = ref()
const still = ref(false)
const shown = ref(false)
let sight
// No film is downloaded before the clip is on screen, and nothing moves for people who asked for that.
onMounted(() => {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches || navigator.connection?.saveData) {
    still.value = true
    return
  }
  sight = new IntersectionObserver(([entry]) => {
    if (entry.isIntersecting) video.value.play().catch(() => {})
    else video.value.pause()
  }, { threshold: .25 })
  sight.observe(video.value)
})
onBeforeUnmount(() => sight?.disconnect())
</script>

<template>
  <!-- A video is a black box until its first frame, so it stays invisible over the still picture until it moves. -->
  <div class="clip">
    <img :src="file('webp')" :style="preview('clips/' + name)" alt="" decoding="async" :width="width" :height="height">
    <video ref="video" :class="{ shown: shown || still }" :src="file('mp4')" :poster="still ? file('webp') : null" :controls="still" :aria-label="label"
           muted loop playsinline preload="none" @timeupdate="shown = true"></video>
  </div>
</template>

<style scoped>
.clip { position: relative; }
img { display: block; width: 100%; height: auto; margin: 0; }
.clip video { position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; background: none; opacity: 0; transition: opacity .25s; }
.clip video.shown { opacity: 1; }
</style>
