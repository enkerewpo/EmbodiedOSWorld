<script setup>
import { withBase } from 'vitepress'
import room from '../../media/gallery/studio-800.webp'
import kitchen from '../../media/gallery/kitchen-filament-800.webp'
// Icons: Lucide, ISC licence.
import cameraOff from '../../media/icons/camera-off.svg?raw'
import check from '../../media/icons/check.svg?raw'
import cross from '../../media/icons/x.svg?raw'
import laptop from '../../media/icons/laptop.svg?raw'
import list from '../../media/icons/list-checks.svg?raw'
import messages from '../../media/icons/messages-square.svg?raw'
import plug from '../../media/icons/plug.svg?raw'
import wand from '../../media/icons/wand-sparkles.svg?raw'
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

const logos = [['Claude Code', claude], ['Codex', codex], ['OpenCode', opencode], ['Gemini CLI', gemini],
  ['Cursor', cursor], ['GitHub Copilot', copilot], ['Qwen Code', qwen], ['Cline', cline], ['Robonix', robonix],
  ['PhyAgentOS', phyagentos], ['OM1', om1], ['InsightOS', insightos]]
const rules = [[true, 'Mug stays upright'], [true, 'Nothing spilled'], [false, 'Drawer opened after the cancel']]
</script>

<template>
  <div class="features">
    <a :href="withBase('/#connect-any-system')" class="feature">
      <div class="show logos"><i v-for="[name, logo] in logos" :key="name" :title="name" role="img" :aria-label="name" v-html="logo"></i></div>
      <h3><i aria-hidden="true" v-html="plug"></i>Plug in any agent</h3>
      <p>Coding agents and robot operating systems drive the same robots, in code or with ready-made tools.</p>
    </a>
    <a :href="withBase('/author.html')" class="feature">
      <div class="show photo" :style="{ backgroundImage: `url(${room})` }"><q>Build a study where the robot tidies two blocks</q></div>
      <h3><i aria-hidden="true" v-html="wand"></i>Say it, and an agent builds it</h3>
      <p>One sentence becomes a furnished room, a task and proof that the task can be solved.</p>
    </a>
    <a :href="withBase('/events.html')" class="feature">
      <div class="show chat"><span>Stack the two white cups</span><span>Leave the cups. Get the red mug</span><span>Cancel that. Put it down</span></div>
      <h3><i aria-hidden="true" v-html="messages"></i>Change orders mid-move</h3>
      <p>The arm is already moving when the user has a better idea. Can your system stop and switch?</p>
    </a>
    <a :href="withBase('/events.html')" class="feature">
      <div class="show photo lost" :style="{ backgroundImage: `url(${kitchen})` }"><b>Camera lost</b></div>
      <h3><i aria-hidden="true" v-html="cameraOff"></i>Break a camera on cue</h3>
      <p>Cameras go dark and wheels answer late, at the exact moment you choose. Nobody warns the robot.</p>
    </a>
    <a :href="withBase('/predicates.html')" class="feature">
      <div class="show checks"><strong>1,000<small>checks a second</small></strong>
        <ul><li v-for="[ok, rule] in rules" :key="rule" :class="{ bad: !ok }"><i aria-hidden="true" v-html="ok ? check : cross"></i>{{ rule }}</li></ul></div>
      <h3><i aria-hidden="true" v-html="list"></i>Catch every broken rule</h3>
      <p>The score comes from what happened in the room. A robot that only says “done” fails.</p>
    </a>
    <a :href="withBase('/setup.html')" class="feature">
      <div class="show shell"><code>$ ./quickstart</code><code>VALID — PASS</code></div>
      <h3><i aria-hidden="true" v-html="laptop"></i>Run it on your laptop</h3>
      <p>One command on macOS or Linux. No GPU, no account and no model key.</p>
    </a>
  </div>
</template>

<style scoped>
.features { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 1.4rem; margin: 1.5rem 0 1rem; }
.vp-doc .feature {
  display: flex; flex-direction: column; overflow: hidden; border: 1px solid var(--vp-c-divider); border-radius: .8rem;
  color: var(--vp-c-text-1); font-weight: 400; text-decoration: none; background: var(--vp-c-bg); transition: border-color .2s;
}
.vp-doc .feature:is(:hover, :focus-visible) { border-color: var(--vp-c-brand-1); }
.show { height: 12.5rem; background: var(--vp-c-brand-soft); }
.vp-doc .feature h3 { display: flex; align-items: center; gap: .6rem; margin: 1.1rem 1.3rem .35rem; font-size: 1.28rem; line-height: 1.3; }
.feature h3 i { flex: none; width: 1.6rem; color: var(--vp-c-brand-1); }
i :deep(svg) { display: block; width: 100%; height: auto; }
.vp-doc .feature p { margin: 0 1.3rem 1.3rem; line-height: 1.5; color: var(--vp-c-text-2); }

.logos { display: grid; grid-template-columns: repeat(4, 3.4rem); place-content: center; gap: 1.15rem 1.5rem; }
.logos i { display: grid; width: 3.4rem; height: 2.5rem; place-items: center; color: var(--vp-c-brand-1); }
.logos i :deep(svg) { width: auto; max-width: 100%; height: 2.5rem; }
.photo { display: flex; background-position: center; background-size: cover; }
.photo q {
  align-self: end; margin: 1rem; padding: .6rem .95rem; border-radius: 1rem 1rem 1rem .2rem;
  font-size: 1rem; line-height: 1.35; color: #fff; background: #14110fd9;
}
.lost { position: relative; }
.lost::before { content: ''; position: absolute; inset: 0 0 0 46%; background: #0b0908; }
.lost b { position: absolute; top: 50%; left: 73%; transform: translate(-50%, -50%); white-space: nowrap; font-size: 1.1rem; color: #fff; }
.chat { display: flex; flex-direction: column; align-items: end; justify-content: center; gap: .55rem; padding: 0 1.2rem; }
.chat span { padding: .5rem .95rem; border-radius: 1rem 1rem .2rem 1rem; line-height: 1.35; color: var(--vp-c-bg); background: var(--vp-c-brand-1); }
.chat span:not(:last-child) { color: var(--vp-c-text-2); background: var(--vp-c-bg); text-decoration: line-through; }
.checks { display: grid; align-content: center; gap: .8rem; padding: 0 1.4rem; }
.checks strong { display: flex; align-items: baseline; gap: .6rem; font-size: 3rem; line-height: 1; font-weight: 700; letter-spacing: -.02em; color: var(--vp-c-brand-1); }
.checks small { font-size: 1.05rem; font-weight: 600; letter-spacing: 0; }
.vp-doc .checks ul { display: grid; gap: .3rem; margin: 0; padding: 0; list-style: none; }
.checks li { display: flex; align-items: center; gap: .5rem; margin: 0; }
.checks li i { width: 1.2rem; color: var(--vp-c-brand-1); }
.checks .bad, .checks .bad i { font-weight: 600; color: #b4492f; }
.dark .checks .bad, .dark .checks .bad i { color: #ef9a80; }
.shell { display: grid; align-content: center; gap: .7rem; padding: 0 1.5rem; background: #14110f; }
.vp-doc .shell code { padding: 0; font-size: 1.35rem; color: #fff; background: none; }
.vp-doc .shell code + code { color: #6fd6b6; font-weight: 700; }
@media (max-width: 62rem) { .features { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 40rem) { .features { grid-template-columns: 1fr; } .show { height: 11rem; } }
</style>
