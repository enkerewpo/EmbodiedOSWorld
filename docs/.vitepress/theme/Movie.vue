<script setup>
import { withBase } from 'vitepress'
import { preview } from './preview'

const props = defineProps({
  name: { type: String, required: true }, // media/<name>.mp4
  picture: { type: String, required: true }, // media/<picture>.jpg, shown before the film plays
  label: { type: String, required: true }
})
const pictures = import.meta.glob('../../media/*.jpg', { eager: true, query: '?url', import: 'default' })
const poster = pictures[`../../media/${props.picture}.jpg`]
if (!poster) throw new Error('Missing picture ' + props.picture + '.jpg')
</script>

<template>
  <!-- Safari drops the poster when play is pressed, before it has a frame, so the same picture also lies behind the film. -->
  <video controls playsinline preload="none" width="1280" height="720" :poster="poster" :src="withBase(`/media/${name}.mp4`)" :aria-label="label"
         :style="preview(picture, poster)"></video>
</template>
