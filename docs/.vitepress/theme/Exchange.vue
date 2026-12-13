<template>
  <figure class="exchange">
    <svg viewBox="0 0 860 500" role="img"
         aria-label="The worker sends hello and your system answers ready. They then repeat one output and one input until the worker sends finished.">
      <defs>
        <marker id="tip" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" orient="auto-start-reverse">
          <path d="M0 0 10 5 0 10z" fill="currentColor" />
        </marker>
      </defs>
      <g class="party">
        <rect x="40" y="10" width="200" height="50" rx="8" /><text x="140" y="42">Worker</text>
        <rect x="620" y="10" width="200" height="50" rx="8" /><text x="720" y="42">Your system</text>
      </g>
      <path class="life" d="M140 60V490M720 60V490" />
      <rect class="loop" x="60" y="212" width="740" height="168" rx="8" />
      <text class="note" x="78" y="240">Repeats until the episode ends</text>
      <g v-for="m in messages" :key="m.y">
        <text class="name" x="430" :y="m.y - 12">{{ m.name }}</text>
        <path class="send" :d="m.back ? `M714 ${m.y}H148` : `M146 ${m.y}H712`" marker-end="url(#tip)" />
        <text class="detail" x="430" :y="m.y + 24">{{ m.detail }}</text>
      </g>
    </svg>
  </figure>
</template>

<script setup>
const messages = [
  { y: 100, name: 'Output.hello', detail: 'robot profile, clock and last tick' },
  { y: 168, name: 'Input.ready', detail: 'protocol name and profile hash', back: true },
  { y: 276, name: 'Output', detail: 'sensor data, task events, command receipts' },
  { y: 344, name: 'Input', detail: 'acknowledgments, commands, task status', back: true },
  { y: 430, name: 'Output.finished', detail: 'last receipts. Do not reply.' }
]
</script>

<style scoped>
.exchange { margin: 1.5rem 0; }
svg { display: block; width: 100%; max-width: 860px; margin: auto; color: var(--vp-c-text-1); }
text { fill: currentColor; text-anchor: middle; font-family: var(--vp-font-family-base); font-size: 18px; }
.party rect { fill: var(--vp-c-brand-soft); stroke: var(--vp-c-brand-1); stroke-width: 1.5; }
.party text { font-size: 20px; font-weight: 650; }
.life { stroke: var(--vp-c-text-2); stroke-dasharray: 5 6; fill: none; }
.loop { fill: var(--vp-c-bg-soft); stroke: var(--vp-c-divider); fill-opacity: .55; }
.note { text-anchor: start; fill: var(--vp-c-text-2); font-size: 17px; }
.send { stroke: currentColor; stroke-width: 1.8; fill: none; }
.name { font-family: var(--vp-font-family-mono); font-weight: 600; font-size: 17px; }
.detail { fill: var(--vp-c-text-2); font-size: 17px; }
</style>
