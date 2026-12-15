<script setup>
import { useData, withBase } from 'vitepress'
import room from '../../media/gallery/studio-800.webp'
// Icons: Lucide, ISC license.
import alert from '../../media/icons/triangle-alert.svg?raw'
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

const zh = useData().lang.value.startsWith('zh')
const to = page => withBase((zh ? '/zh/' : '/') + page)
const t = (en, cn) => zh ? cn : en
const logos = [['Claude Code', claude], ['Codex', codex], ['OpenCode', opencode], ['Gemini CLI', gemini],
  ['Cursor', cursor], ['GitHub Copilot', copilot], ['Qwen Code', qwen], ['Cline', cline], ['Robonix', robonix],
  ['PhyAgentOS', phyagentos], ['OM1', om1], ['InsightOS', insightos]]
const faults = zh ? [['相机', '画面冻结'], ['机械臂', '停止响应'], ['夹爪', '停止响应'], ['底盘', '响应延迟'], ['里程计', '漂移'], ['卫星定位', '受干扰']]
  : [['Camera', 'frozen picture'], ['Arm', 'stalled'], ['Gripper', 'stalled'], ['Wheels', 'late'],
    ['Odometry', 'drifting'], ['Satellites', 'jammed']]
const rules = [[true, t('Mug stays upright', '马克杯保持直立')], [true, t('Nothing spilled', '液体无洒落')],
  [false, t('Drawer opened after the cancel', '指令取消后仍打开抽屉')]]
const orders = zh ? ['将两个白色杯子叠放', '不再叠放杯子，改为抓取红色马克杯', '取消任务，放下马克杯']
  : ['Stack the two white cups', 'Leave the cups. Get the red mug', 'Cancel that. Put it down']
</script>

<template>
  <div class="features">
    <a :href="to('#connect-any-system')" class="feature">
      <div class="show logos"><i v-for="[name, logo] in logos" :key="name" :title="name" role="img" :aria-label="name" v-html="logo"></i></div>
      <h3><i aria-hidden="true" v-html="plug"></i>{{ t('Plug in any agent', '支持任意智能体') }}</h3>
      <p>{{ t('Coding agents and robot operating systems drive the same robots, in code or with ready-made tools.', '编程智能体与机器人操作系统控制相同的机器人，可编写代码或调用内置工具。') }}</p>
    </a>
    <a :href="to('author.html')" class="feature">
      <div class="show photo" :style="{ backgroundImage: `url(${room})` }"><q>{{ t('Build a study where the robot tidies two blocks', '构建一间书房，任务为机器人收纳两块积木') }}</q></div>
      <h3><i aria-hidden="true" v-html="wand"></i>{{ t('Say it, and an agent builds it', '由智能体构建场景') }}</h3>
      <p>{{ t('One sentence becomes a furnished room, a task and proof that the task can be solved.', '根据一句需求生成房间与任务，并验证该任务可完成。') }}</p>
    </a>
    <a :href="to('events.html')" class="feature">
      <div class="show chat"><span v-for="line in orders" :key="line">{{ line }}</span></div>
      <h3><i aria-hidden="true" v-html="messages"></i>{{ t('Change orders mid-move', '执行中变更指令') }}</h3>
      <p>{{ t('The arm is already moving when the user has a better idea. Can your system stop and switch?', '在机械臂运动过程中变更用户指令，检验系统能否中止当前动作并转入新任务。') }}</p>
    </a>
    <a :href="to('events.html')" class="feature">
      <div class="show faults"><span v-for="[device, fault] in faults" :key="device"><b>{{ device }}</b>{{ fault }}</span></div>
      <h3><i aria-hidden="true" v-html="alert"></i>{{ t('Break any part on cue', '按设定时刻注入故障') }}</h3>
      <p>{{ t('Cameras, arm, gripper, wheels, odometry and satellites fail at the moment you choose. Nobody warns the robot.', '相机、机械臂、夹爪、底盘、里程计和卫星定位可在指定时刻发生故障，且不向机器人发出通知。') }}</p>
    </a>
    <a :href="to('predicates.html')" class="feature">
      <div class="show checks"><strong>1,000<small>{{ t('checks a second', '次检查 / 秒') }}</small></strong>
        <ul><li v-for="[ok, rule] in rules" :key="rule" :class="{ bad: !ok }"><i aria-hidden="true" v-html="ok ? check : cross"></i>{{ rule }}</li></ul></div>
      <h3><i aria-hidden="true" v-html="list"></i>{{ t('Catch every broken rule', '检测全部违规行为') }}</h3>
      <p>{{ t('The score comes from what happened in the room. A robot that only says “done” fails.', '评分依据仿真中的实际状态，仅报告“已完成”不计为成功。') }}</p>
    </a>
    <a :href="to('setup.html')" class="feature">
      <div class="show shell"><code>$ ./quickstart</code><code>VALID — PASS</code></div>
      <h3><i aria-hidden="true" v-html="laptop"></i>{{ t('Run it on your laptop', '可在笔记本电脑上运行') }}</h3>
      <p>{{ t('One command on Windows, macOS or Linux. No GPU, no account and no model key.', '在 Windows、macOS 或 Linux 上以一条命令运行，无需 GPU、账号或模型密钥。') }}</p>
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
.show { height: 12.5rem; background: var(--spray), var(--pale); }
.logos, .shell { background: var(--spray-deep), var(--deep); }
.vp-doc .feature h3 { display: flex; align-items: center; gap: .6rem; margin: 1.1rem 1.3rem .35rem; font-size: 1.28rem; line-height: 1.3; }
.feature h3 i { flex: none; width: 1.6rem; color: var(--vp-c-brand-1); }
i :deep(svg) { display: block; width: 100%; height: auto; }
.vp-doc .feature p { margin: 0 1.3rem 1.3rem; line-height: 1.5; color: var(--vp-c-text-2); }

.logos { display: grid; grid-template-columns: repeat(4, 3.4rem); place-content: center; gap: 1.15rem 1.5rem; }
.logos i { display: grid; width: 3.4rem; height: 2.5rem; place-items: center; color: #fff; }
.logos i :deep(svg) { width: auto; max-width: 100%; height: 2.5rem; }
.photo { display: flex; background-position: center; background-size: cover; }
.photo q {
  align-self: end; margin: 1rem; padding: .6rem .95rem; border-radius: 1rem 1rem 1rem .2rem;
  font-size: 1rem; line-height: 1.35; color: #fff; background: #14110fd9;
}
.faults { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); align-content: center; gap: .45rem; padding: 0 1.2rem; }
.faults span { padding: .25rem .8rem; border-radius: .5rem; font-size: .98rem; line-height: 1.35; color: #b4492f; background: var(--vp-c-bg); }
.faults b { display: block; font-weight: 600; color: var(--vp-c-text-1); }
.dark .faults span { color: #ef9a80; }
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
.shell { display: grid; align-content: center; gap: .7rem; padding: 0 1.5rem; }
.vp-doc .shell code { padding: 0; font-size: 1.35rem; color: #fff; background: none; }
.vp-doc .shell code + code { color: #9fe9d3; font-weight: 700; }
@media (max-width: 62rem) { .features { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 40rem) { .features { grid-template-columns: 1fr; } .show { height: 11rem; } }
</style>
