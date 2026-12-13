<script setup>
import room from '../../media/gallery/tiago-800.webp'
import claude from '../../media/logos/claude.svg?raw'
import codex from '../../media/logos/codex.svg?raw'
import opencode from '../../media/logos/opencode.svg?raw'
import robonix from '../../media/logos/robonix.svg?raw'

const systems = [
  { names: [['Claude Code', claude], ['Codex', codex], ['OpenCode', opencode]],
    does: 'Coding agents', via: 'Robot tools', how: 'MCP or a shell' },
  { names: [['Robonix', robonix]],
    does: 'Agentic operating system', via: 'Python', how: 'its model writes the calls' },
  { names: [['Your own system', '']],
    does: 'Any language', via: 'gRPC', how: 'one stream' }
]
const world = [
  ['Robot', 'Cameras, joints, arm, gripper and wheels, with the limits of the real machine'],
  ['Room', 'MuJoCo physics in 1 ms steps. Doors open, objects fall and water pours'],
  ['Surprises', 'New orders, cancelled orders, a dark camera and late wheels, each at a set time'],
  ['Checks', 'Goals and rules tested at every step against what really happened']
]
const results = [
  ['Verdict', 'Pass or fail, and the first broken rule'],
  ['Video', 'The whole run from the room camera'],
  ['Recording', 'Replay it, or turn it into training data']
]
</script>

<template>
  <figure class="framework" aria-label="Coding agents, Robonix and your own system connect to EmbodiedOSWorld, which runs the robot, the room, the surprises and the checks, and returns a verdict, a video and a recording.">
    <div class="systems">
      <div v-for="s in systems" :key="s.via" class="row">
        <div class="system">
          <div class="names">
            <span v-for="[name, logo] in s.names" :key="name"><i v-if="logo" aria-hidden="true" v-html="logo"></i><b>{{ name }}</b></span>
          </div>
          <small>{{ s.does }}</small>
        </div>
        <div class="link"><b>{{ s.via }}</b><span class="line" aria-hidden="true"></span><small>{{ s.how }}</small></div>
      </div>
    </div>
    <div class="world">
      <img :src="room" alt="TIAGo at the kitchen island" width="800" height="450" loading="lazy">
      <strong>EmbodiedOSWorld</strong>
      <dl><div v-for="[part, text] in world" :key="part"><dt>{{ part }}</dt><dd>{{ text }}</dd></div></dl>
    </div>
    <dl class="results">
      <div v-for="[part, text] in results" :key="part"><dt>{{ part }}</dt><dd>{{ text }}</dd></div>
    </dl>
  </figure>
</template>

<style scoped>
.framework { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr); font-size: 1rem; line-height: 1.4; }
small { font-size: .9rem; line-height: 1.35; color: var(--vp-c-text-2); }
.systems { display: grid; grid-template-rows: repeat(3, 1fr); gap: 1rem; }
.row { display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr); align-items: center; }
.system {
  height: 100%; display: flex; flex-direction: column; justify-content: center; gap: .35rem;
  padding: .9rem 1.1rem; border: 1px solid var(--vp-c-divider); border-radius: .6rem; background: var(--vp-c-bg);
}
.names { display: grid; gap: .5rem; }
.names span { display: flex; align-items: center; gap: .65rem; font-size: 1.08rem; }
.names b { font-weight: 650; }
.names i { display: grid; width: 1.9rem; height: 1.6rem; place-items: center; color: var(--vp-c-brand-1); }
.names i :deep(svg) { display: block; max-width: 100%; height: 1.5rem; }
.link { display: grid; gap: .3rem; padding: 0 .7rem; text-align: center; }
.link b { font-weight: 650; }
/* A line with a head at each end: both sides talk. */
.line { position: relative; height: 2px; margin: 0 .45rem; background: var(--vp-c-brand-1); }
.line::before, .line::after {
  content: ''; position: absolute; top: 50%; border: .38rem solid transparent; transform: translateY(-50%);
}
.line::before { right: calc(100% - .1rem); border-right-color: var(--vp-c-brand-1); }
.line::after { left: calc(100% - .1rem); border-left-color: var(--vp-c-brand-1); }
.world { padding: 1.3rem 1.5rem; border: 1.5px solid var(--vp-c-brand-1); border-radius: .6rem; background: var(--vp-c-brand-soft); }
.vp-doc .world img { width: 100%; height: 9.5rem; margin: 0 0 1rem; object-fit: cover; border-radius: .4rem; }
.world strong { font-size: 1.25rem; font-weight: 650; }
dl, dt, dd { margin: 0; }
.world dl { display: grid; gap: .85rem; margin-top: .9rem; }
dt { font-weight: 650; color: var(--vp-c-brand-1); }
dd { color: var(--vp-c-text-1); }
.results {
  position: relative; grid-column: 1 / -1; display: grid; grid-template-columns: repeat(3, 1fr);
  margin-top: 2.2rem; border: 1px solid var(--vp-c-divider); border-radius: .6rem;
}
.results > div { padding: .9rem 1.2rem; }
.results > div + div { border-left: 1px solid var(--vp-c-divider); }
.results::before {
  content: ''; position: absolute; right: 21%; bottom: calc(100% + .55rem); width: 2px; height: 1.65rem; background: var(--vp-c-brand-1);
}
.results::after {
  content: ''; position: absolute; right: calc(21% + 1px); bottom: 100%; border: .38rem solid transparent; border-bottom: 0;
  border-top: .6rem solid var(--vp-c-brand-1); transform: translateX(50%);
}
@media (max-width: 60rem) {
  .framework { grid-template-columns: 1fr; gap: 1.2rem; }
  .results { margin-top: 1rem; }
}
@media (max-width: 38.75rem) {
  .systems { grid-template-rows: none; }
  .row { grid-template-columns: 1fr; }
  .link { grid-template-columns: auto 1fr; align-items: baseline; gap: .1rem .6rem; padding: .5rem 1.1rem 0; text-align: left; }
  .line { display: none; }
  .results { grid-template-columns: 1fr; }
  .results > div + div { border-left: 0; border-top: 1px solid var(--vp-c-divider); }
}
</style>
