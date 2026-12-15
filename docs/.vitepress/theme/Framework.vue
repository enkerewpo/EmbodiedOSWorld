<script setup>
import { useData } from 'vitepress'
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

const zh = useData().lang.value.startsWith('zh')
const t = (en, cn) => zh ? cn : en
const systems = [
  { kind: t('Coding agents', '编程智能体'), does: t('Write and run whatever code the job needs', '按任务需要编写并运行代码'),
    names: [['Claude Code', claude], ['Codex', codex], ['OpenCode', opencode], ['Gemini CLI', gemini],
      ['Cursor', cursor], ['Copilot', copilot], ['Qwen Code', qwen], ['Cline', cline]],
    more: t('And any other agent that can run a command', '以及其他可执行命令的智能体') },
  { kind: t('Agentic operating systems', '智能体操作系统'), does: t('Plan the task and manage the robot', '规划任务并管理机器人'),
    names: [['Robonix', robonix], ['PhyAgentOS', phyagentos], ['OM1', om1], ['InsightOS', insightos]],
    more: t('Also meant for ROSClaw, ABot-Claw, AEROS and the system you are building', '同样适用于 ROSClaw、ABot-Claw、AEROS 以及开发中的系统') }
]
const ways = [
  [t('Programs', '程序'), t('Python, or any language the agent likes', 'Python 或其他编程语言')],
  [t('MCP tools', 'MCP 工具'), t('Look, measure, move, read messages', '观察、测量、移动、读取消息')],
  ['Shell', t('The same tools as commands', '以命令形式提供相同的工具')],
  ['gRPC', t('One interface file, every language', '一个接口文件，支持多种语言')],
  ['ROS 2', t('Topics and actions, as on a real robot', '与真实机器人相同的话题和动作')]
]
const world = [
  [t('Robot', '机器人'), t('Cameras, joints, arm, gripper and wheels, with the limits of the real machine', '相机、关节、机械臂、夹爪和底盘，限制参数与真机一致')],
  [t('World', '世界'), t('Streets, buildings and rooms in MuJoCo physics, at 1 ms steps. Doors open, elevators run and water pours', '街道、楼宇和房间，采用 MuJoCo 物理仿真，步长 1 ms，支持开门、乘电梯和倒水')],
  [t('Surprises', '突发事件'), t('New orders, canceled orders, a dark camera and late wheels, each at a set time', '新增指令、取消指令、相机黑屏和底盘延迟，均在设定时刻发生')],
  [t('Checks', '检查'), t('Goals and rules tested at every step against what really happened', '每一步依据仿真真实状态检查目标和规则')]
]
const results = [
  [t('Verdict', '判定结果'), t('Pass or fail, and the first broken rule', '通过或失败，以及首条被违反的规则')],
  [t('Video', '视频'), t('The whole run from the room camera', '旁观相机录制的完整过程')],
  [t('Recording', '记录'), t('Replay it, or turn it into training data', '可用于回放或转换为训练数据')]
]
</script>

<template>
  <figure class="framework" aria-label="Coding agents and agentic operating systems all connect through programs, MCP tools, a shell, gRPC or ROS 2. EmbodiedOSWorld runs the robot, the room, the surprises and the checks, and returns a verdict, a video and a recording.">
    <div class="systems">
      <div v-for="s in systems" :key="s.kind" class="card">
        <strong>{{ s.kind }}</strong>
        <small>{{ s.does }}</small>
        <ul><li v-for="[name, logo] in s.names" :key="name"><i aria-hidden="true" v-html="logo"></i>{{ name }}</li></ul>
        <small class="more">{{ s.more }}</small>
      </div>
    </div>
    <div class="join"><span>{{ t('Any system can use any of these, or mix them', '各类系统可选用任意方式，也可组合使用') }}</span></div>
    <dl class="links">
      <div v-for="[part, text] in ways" :key="part"><dt>{{ part }}</dt><dd>{{ text }}</dd></div>
    </dl>
    <div class="join"><span>{{ t('Camera images, joint readings and orders come out. Commands go in.', '输出相机图像、关节读数和指令，接收控制命令') }}</span></div>
    <div class="world">
      <img :src="room" alt="TIAGo at the kitchen island" width="800" height="450" loading="lazy">
      <div>
        <strong>EmbodiedOSWorld</strong>
        <dl><div v-for="[part, text] in world" :key="part"><dt>{{ part }}</dt><dd>{{ text }}</dd></div></dl>
      </div>
    </div>
    <div class="join down"><span>{{ t('When the run ends, you get', '测试结束后输出') }}</span></div>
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
.links { display: grid; grid-template-columns: repeat(5, 1fr); border: 1.5px solid var(--vp-c-brand-1); border-radius: .6rem; }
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
  .links > div:last-child { grid-column: 1 / -1; }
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
