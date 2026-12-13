<script setup>
import room from '../../media/gallery/tiago-800.webp'
import claude from '../../media/logos/claude.svg?raw'
import cline from '../../media/logos/cline.svg?raw'
import codex from '../../media/logos/codex.svg?raw'
import copilot from '../../media/logos/copilot.svg?raw'
import cursor from '../../media/logos/cursor.svg?raw'
import gemini from '../../media/logos/gemini.svg?raw'
import insightos from '../../media/logos/insightos.svg?raw'
import om1 from '../../media/logos/om1.svg?raw'
import opencode from '../../media/logos/opencode.svg?raw'
import phyagentos from '../../media/logos/phyagentos.svg?raw'
import qwen from '../../media/logos/qwen.svg?raw'
import robonix from '../../media/logos/robonix.svg?raw'

const systems = [
  { kind: 'Coding agents', does: 'Write and run whatever code the job needs',
    names: [['Claude Code', claude], ['Codex', codex], ['OpenCode', opencode], ['Gemini CLI', gemini],
      ['Cursor', cursor], ['Copilot', copilot], ['Qwen Code', qwen], ['Cline', cline]],
    more: 'And any other agent that can run a command' },
  { kind: 'Agentic operating systems', does: 'Plan the task and manage the robot',
    names: [['Robonix', robonix], ['PhyAgentOS', phyagentos], ['OM1', om1], ['InsightOS', insightos]],
    more: 'Also meant for ROSClaw, ABot-Claw, AEROS and the system you are building' }
]
const ways = [
  ['Programs', 'Python, or any language the agent likes'],
  ['MCP tools', 'Look, measure, move, read messages'],
  ['Shell', 'The same tools as commands'],
  ['gRPC', 'One interface file, every language']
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
  <figure class="framework" aria-label="Coding agents and agentic operating systems all connect through programs, MCP tools, a shell or gRPC. EmbodiedOSWorld runs the robot, the room, the surprises and the checks, and returns a verdict, a video and a recording.">
    <div class="systems">
      <div v-for="s in systems" :key="s.kind" class="card">
        <strong>{{ s.kind }}</strong>
        <small>{{ s.does }}</small>
        <ul><li v-for="[name, logo] in s.names" :key="name"><i aria-hidden="true" v-html="logo"></i>{{ name }}</li></ul>
        <small class="more">{{ s.more }}</small>
      </div>
    </div>
    <div class="join"><span>Any system can use any of these, or mix them</span></div>
    <dl class="links">
      <div v-for="[part, text] in ways" :key="part"><dt>{{ part }}</dt><dd>{{ text }}</dd></div>
    </dl>
    <div class="join"><span>Camera images, joint readings and orders come out. Commands go in.</span></div>
    <div class="world">
      <img :src="room" alt="TIAGo at the kitchen island" width="800" height="450" loading="lazy">
      <div>
        <strong>EmbodiedOSWorld</strong>
        <dl><div v-for="[part, text] in world" :key="part"><dt>{{ part }}</dt><dd>{{ text }}</dd></div></dl>
      </div>
    </div>
    <div class="join down"><span>When the run ends, you get</span></div>
    <dl class="results">
      <div v-for="[part, text] in results" :key="part"><dt>{{ part }}</dt><dd>{{ text }}</dd></div>
    </dl>
  </figure>
</template>

<style scoped>
.framework { container-type: inline-size; font-size: 1rem; line-height: 1.4; }
strong { font-size: 1.15rem; font-weight: 650; }
small { display: block; font-size: .95rem; line-height: 1.4; color: var(--vp-c-text-2); }
dl, dt, dd { margin: 0; }
dt { font-weight: 650; color: var(--vp-c-brand-1); }
dd { color: var(--vp-c-text-1); }
.systems { display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; }
.card { display: flex; flex-direction: column; padding: 1.1rem 1.3rem 1.2rem; border: 1px solid var(--vp-c-divider); border-radius: .6rem; background: var(--vp-c-bg); }
.vp-doc .card ul { display: grid; grid-template-columns: repeat(4, 1fr); flex: 1; align-content: center; gap: 1.2rem .4rem; margin: 1.2rem 0; padding: 0; list-style: none; }
.card li { display: grid; justify-items: center; gap: .55rem; margin: 0; font-weight: 600; text-align: center; white-space: nowrap; }
.card i { display: grid; height: 2.4rem; place-items: center; color: var(--vp-c-brand-1); }
.card i :deep(svg) { display: block; width: auto; max-width: 3.4rem; height: 2.4rem; }
/* A vertical line with a head at each end: both sides talk. */
.join { position: relative; display: grid; min-height: 3.4rem; place-items: center start; padding-left: calc(50% + 1.1rem); color: var(--vp-c-text-2); font-size: .95rem; }
.join::before {
  content: ''; position: absolute; top: .4rem; bottom: .4rem; left: calc(50% - .4rem); width: .8rem; background: var(--vp-c-brand-1);
  clip-path: polygon(50% 0, 100% .6rem, calc(50% + 1px) .6rem, calc(50% + 1px) calc(100% - .6rem), 100% calc(100% - .6rem), 50% 100%, 0 calc(100% - .6rem), calc(50% - 1px) calc(100% - .6rem), calc(50% - 1px) .6rem, 0 .6rem);
}
.down::before {
  clip-path: polygon(calc(50% - 1px) 0, calc(50% + 1px) 0, calc(50% + 1px) calc(100% - .6rem), 100% calc(100% - .6rem), 50% 100%, 0 calc(100% - .6rem), calc(50% - 1px) calc(100% - .6rem));
}
.links { display: grid; grid-template-columns: repeat(4, 1fr); border: 1.5px solid var(--vp-c-brand-1); border-radius: .6rem; }
.links > div, .results > div { padding: .9rem 1.2rem; }
.links > div + div, .results > div + div { border-left: 1px solid var(--vp-c-divider); }
.world {
  display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.35fr); gap: 1.5rem; align-items: center;
  padding: 1.3rem; border: 1.5px solid var(--vp-c-brand-1); border-radius: .6rem; background: var(--vp-c-brand-soft);
}
.vp-doc .world img { width: 100%; height: 100%; min-height: 12rem; margin: 0; object-fit: cover; border-radius: .4rem; }
.world dl { display: grid; grid-template-columns: 1fr 1fr; gap: .9rem 1.4rem; margin-top: .9rem; }
.results { display: grid; grid-template-columns: repeat(3, 1fr); border: 1px solid var(--vp-c-divider); border-radius: .6rem; }
@container (max-width: 52rem) {
  .systems { grid-template-columns: 1fr; }
  .links { grid-template-columns: 1fr 1fr; }
  .links > div:nth-child(odd) { border-left: 0; }
  .links > div:nth-child(n + 3) { border-top: 1px solid var(--vp-c-divider); }
  .world { grid-template-columns: 1fr; }
  .vp-doc .world img { height: 13rem; }
}
@container (max-width: 34rem) {
  .vp-doc .card ul { grid-template-columns: 1fr 1fr; }
  .join { padding-left: calc(50% - 5.5rem); }
  .join::before { left: calc(50% - 7rem); }
  .links, .world dl, .results { grid-template-columns: 1fr; }
  .links > div + div, .results > div + div { border-left: 0; border-top: 1px solid var(--vp-c-divider); }
}
</style>
