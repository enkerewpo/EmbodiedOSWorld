<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'

const props = defineProps({ name: { type: String, required: true }, label: { type: String, required: true } })
const files = import.meta.glob('../../media/clips/*.{mp4,webp}', { eager: true, query: '?url', import: 'default' })
const file = ext => {
  const url = files[`../../media/clips/${props.name}.${ext}`]
  if (!url) throw new Error('Missing clip ' + props.name + '.' + ext)
  return url
}
const video = ref()
let sight
// Nothing is downloaded before the clip is on screen, and nothing moves for people who asked for that.
onMounted(() => {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches || navigator.connection?.saveData) {
    video.value.controls = true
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
  <video ref="video" :src="file('mp4')" :poster="file('webp')" :aria-label="label" muted loop playsinline preload="none" width="960" height="540"></video>
</template>

<style scoped>
video { display: block; width: 100%; height: auto; margin: 0; background: var(--vp-c-bg-soft); }
</style>
