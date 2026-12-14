<script setup>
import { computed, ref } from 'vue'
import Clip from './Clip.vue'
import { useData, withBase } from 'vitepress'
import { preview } from './preview'

const props = defineProps({
  photo: String,
  tall: Number, // phones get <photo>-tall.webp, an upright version 1080 wide and this high
  clip: String, // a short silent loop from media/clips instead of a picture
  alt: { type: String, required: true },
  caption: { type: String, required: true },
  title: String,
  link: String
})
const zh = useData().lang.value.startsWith('zh')
const files = import.meta.glob('../../media/gallery/*.{jpg,webp}', {
  eager: true, query: '?url', import: 'default'
})
const file = (suffix) => {
  const name = props.photo + suffix
  const url = files['../../media/gallery/' + name]
  if (!url) throw new Error('Missing gallery image ' + name)
  return url
}
const sources = ext => file('-800.' + ext) + ' 800w, ' + file('.' + ext) + ' 1600w'
const sizes = computed(() => props.title ? '(max-width: 620px) 92vw, (max-width: 960px) 46vw, 400px' :
  '(max-width: 960px) 92vw, 970px')
const dialog = ref()
const expanded = ref(false)
function zoom(event) {
  if (props.link || props.clip || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
  event.preventDefault()
  expanded.value = true
  dialog.value.showModal()
}
</script>

<template>
  <figure class="plate" :class="{ tile: title }">
    <component :is="clip && !link ? 'div' : 'a'" :href="clip && !link ? null : link ? withBase(link) : file('.jpg')" :class="{ zoomable: !link && !clip }" @click="zoom">
      <Clip v-if="clip" :name="clip" :label="alt" />
      <picture v-else>
        <source v-if="tall" media="(max-width: 620px)" type="image/webp" :srcset="file('-tall.webp')" width="1080" :height="tall">
        <source type="image/webp" :srcset="sources('webp')" :sizes="sizes">
        <img :src="file('.jpg')" :srcset="sources('jpg')" :sizes="sizes" :alt="alt"
             :style="preview('gallery/' + photo)" width="1600" height="900" loading="lazy" decoding="async">
      </picture>
      <strong v-if="title">{{ title }}</strong>
    </component>
    <figcaption>{{ caption }}</figcaption>
    <dialog v-if="!link && !clip" ref="dialog" :aria-label="alt" @click="dialog.close()" @close="expanded = false">
      <button type="button" :aria-label="zh ? '关闭图片' : 'Close image'" autofocus>×</button>
      <picture v-if="expanded">
        <source v-if="tall" media="(max-width: 620px)" type="image/webp" :srcset="file('-tall.webp')">
        <source type="image/webp" :srcset="file('.webp')">
        <img :src="file('.jpg')" :alt="alt" loading="lazy">
      </picture>
      <div>{{ caption }}</div>
    </dialog>
  </figure>
</template>

<style scoped>
.plate { position: relative; min-width: 0; }
.plate a, picture, img { display: block; width: 100%; }
.plate a { text-decoration: none; color: inherit; }
.zoomable { cursor: zoom-in; }
.plate img { margin: 0; height: auto; }
figcaption { margin-top: .45rem; font-size: .95rem; line-height: 1.45; color: var(--vp-c-text-2); }
.tile strong { display: block; margin-top: .75rem; font-size: 1.22rem; font-weight: 650; }
.tile a::after { content: ''; position: absolute; inset: 0; }
.tile a:hover strong { color: var(--vp-c-brand-1); text-decoration: underline; }
.tile figcaption { margin-top: .18rem; }
dialog {
  margin: auto; max-width: 96vw; max-height: 96dvh; padding: 0; border: 0;
  border-radius: .55rem; color: var(--vp-c-text-1); background: var(--vp-c-bg);
  cursor: zoom-out;
}
dialog::backdrop { background: #070d0ed9; }
dialog img { max-height: 84dvh; object-fit: contain; }
dialog div { padding: .45rem 1rem; font-size: .9rem; text-align: center; }
dialog button {
  position: absolute; right: .65rem; top: .65rem; width: 2.5rem; height: 2.5rem;
  color: white; background: #121919d9; border-radius: 50%; font-size: 1.6rem;
}
</style>
