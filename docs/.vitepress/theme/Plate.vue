<script setup>
import { computed, ref } from 'vue'
import { withBase } from 'vitepress'

const props = defineProps({
  photo: { type: String, required: true },
  alt: { type: String, required: true },
  caption: { type: String, required: true },
  title: String,
  link: String,
  hero: Boolean
})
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
const sizes = computed(() => props.hero ? '(max-width: 816px) 94vw, 720px' :
  props.title ? '(max-width: 620px) 92vw, (max-width: 960px) 46vw, 400px' :
  '(max-width: 960px) 92vw, 970px')
const dialog = ref()
const expanded = ref(false)
function zoom(event) {
  if (props.link || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
  event.preventDefault()
  expanded.value = true
  dialog.value.showModal()
}
</script>

<template>
  <figure class="plate" :class="{ tile: title }">
    <a :href="link ? withBase(link) : file('.jpg')" :class="{ zoomable: !link }" @click="zoom">
      <picture>
        <source type="image/webp" :srcset="sources('webp')" :sizes="sizes">
        <img :src="file('.jpg')" :srcset="sources('jpg')" :sizes="sizes" :alt="alt"
             width="1600" height="900" loading="lazy" decoding="async"
             :fetchpriority="hero ? 'high' : 'auto'">
      </picture>
      <strong v-if="title">{{ title }}</strong>
    </a>
    <figcaption>{{ caption }}</figcaption>
    <dialog v-if="!link" ref="dialog" :aria-label="alt" @click="dialog.close()" @close="expanded = false">
      <button type="button" aria-label="Close image" autofocus>×</button>
      <picture v-if="expanded">
        <source type="image/webp" :srcset="file('.webp')">
        <img :src="file('.jpg')" :alt="alt" loading="lazy">
      </picture>
      <div>{{ caption }}</div>
    </dialog>
  </figure>
</template>

<style scoped>
.plate { position: relative; margin: 1rem 0; min-width: 0; }
.plate a, picture, img { display: block; width: 100%; }
.plate a { text-decoration: none; color: inherit; }
.zoomable { cursor: zoom-in; }
.plate img { margin: 0; height: auto; background: var(--vp-c-bg-soft); }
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
