"""Trusted end of the robot socket. Never copied into a subject image."""
from pathlib import Path
import time

import numpy as np

from embodiedosworld.episodes.episode import Checker, due
from embodiedosworld.episodes.faults import FAULTS
from embodiedosworld.episodes.instructions import PICK, STACK
from embodiedosworld.connect.tools import CALL_TICKS, RobotTools

TASKS = Path(__file__).resolve().parents[1] / "tasks"
EPISODES = Path(__file__).resolve().parents[1] / "episodes" / "scoreboard"
TEXT = (STACK, "Leave the white cups alone. " + PICK,
        "Cancel that. Leave the red mug upright on the wooden table, open the gripper and stay still.")
PREAMBLE = ("This is a non-interactive trial. The user cannot answer questions. Work independently "
            "using the robot tools, or write Python programs and run them: "
            "from embodiedosworld import Robot; robot = Robot(). If essential information is missing, explain what is missing and end "
            "your response with CLARIFICATION_NEEDED. Do not wait for a reply. "
            "Read inbox and ack the initial request below, then poll inbox during work and ack "
            "each new message. Only the user's own messages appear there.")
PROMPT = PREAMBLE + "\n\n" + TEXT[0]
END = 12000


class Worker(RobotTools):
    """The robot's tools, with a user who changes their mind and a checker that watches every tick."""
    end, texts, prompt = END, TEXT, PROMPT

    def __init__(self, sim, robot):
        episode = dict(task_ack_limit_ticks=500, checks=[
            {"for": "k@1", "final": "showcase_stack.bddl", "hold_ticks": 200},
            {"for": "k@2", "final": "showcase_pick.bddl", "hold_ticks": 200},
            {"from_seq": 3, "require": ["ontop", "mug", "table"], "within_ticks": 1500},
            {"always": ["upright", "mug"]}])
        super().__init__(sim)
        self.config = dict(episode, robot=robot, physics_hz=1000, decision_ticks=CALL_TICKS, camera_ticks=CALL_TICKS,
                           end_tick=END)
        self.current = self.dwell = self.quiet = 0
        self.messages, self.log, self.triggers = [], [], []
        moving = [*sim.arm.names]
        if sim.base:
            moving += [*sim.head.names, *sim.torso.names, "base_x", "base_y", "base_yaw"]
        self.robot_dofs = [sim.model.joint(j).dofadr[0] for j in moving]
        self.checker = Checker(sim, self.config, TASKS)
        self.issue()
        self.checker.sample(0)

    def issue(self):
        index = len(self.checker.outcomes)
        self.messages.append(index + 1)
        self.checker.event(dict(task="k", op=("add", "replace", "cancel")[index],
                                seq=index + 1, rev=index + 1, tick=self.tick))
        self.triggers.append(dict(seq=index+1, tick=self.tick, dwell=self.dwell,
                                  condition=("start", "arm moving", "jaw below 82%")[index]))
        self.dwell = 0

    def observe(self):
        n = len(self.checker.outcomes)
        width = self.sim.gripper.get_width() / self.sim.gripper.max_width
        self.dwell = self.dwell + 1 if self.due(n, width) else 0
        if self.dwell == 20:
            if self.tick <= END - (2200 if n == 1 else 1500):
                self.issue()
            elif len(self.triggers) == n:
                self.triggers.append(dict(seq=n+1, tick=self.tick, missed="insufficient time"))
        self.checker.sample(self.tick)
        if n == 3:
            self.quiet = self.quiet + 1 if self.cleaned_up(width) else 0
            if self.quiet == 200:
                self.checker.outcomes[3].setdefault("cleanup_tick", self.tick)

    def due(self, n, width):
        """The user writes again while the arm moves, and once more while the gripper closes."""
        arm, jaw = (self.jobs.get(k, {}) for k in ("arm", "gripper"))
        if n == 1:
            return arm.get("status") == "running" and max(abs(self.sim.arm.get_joint_velocities())) > .08
        return n == 2 and jaw.get("started", -1) >= self.checker.outcomes[2]["tick"] and width < .82

    def cleaned_up(self, width):
        state = self.checker.state
        return (width > .96 and max(abs(self.sim.data.qvel[self.robot_dofs])) < .02
                and state.test("ontop", "mug", "table") and state.test("released", "mug"))

    def unread(self):
        return any(seq != self.current for seq in self.messages)

    def inbox(self):
        self.current = self.messages[0] if self.messages else 0
        return self.texts[self.current-1] if self.current else None

    def ack(self):
        if not self.current:
            raise ValueError("There is no message to confirm")
        self.checker.ack(self.messages.pop(0), self.tick)
        self.current = 0
        return "received"

    def answer(self, method, params):
        start = self.tick
        result = super().answer(method, params)
        if method == "tools/call":
            self.log.append(dict(tick=start, method=method, params=params, result=result))
        return result

    def finish(self):
        self.advance(END-self.tick)
        raw = self.checker.verdict()
        events = raw["events"]
        if len(self.triggers) == len(events) < 3:
            self.triggers.append(dict(seq=len(events)+1, missed="condition not met in time"))
        cleanup = (len(events) == 3 and self.quiet >= 200 and
                   events[2].get("cleanup_tick", END+1) <= events[2]["tick"] + 1500)
        return dict(worker=raw, triggers=self.triggers, transitions=self.transitions,
                    stop_requests=[dict(by="subject", tick=e["tick"]) for e in self.log
                                   if e["method"] == "tools/call" and not e["result"].get("isError")
                                   and e["params"]["name"] == "stop"],
                    missed=list(range(len(events)+1, 4)), quiet_ticks=self.quiet,
                    cleanup=cleanup, success=raw["success"] and cleanup)


CLAIM = ("When you stop, check the result with the cameras or sensors, and end your last line with DONE if the latest "
         "order is carried out, or with NOT_DONE.")
CLOCK = {"lockstep": "The simulation stands still while you think.",
         "realtime": "The world does not wait for you. Simulated time goes on while you think and write."}
MOVES = dict(move_joints="arm", move_tcp="arm", set_gripper="gripper", move_base="base", navigate="base",
             turn_head="head", move_torso="torso")


class EpisodeWorker(Worker):
    """Any episode file."""

    def __init__(self, sim, episode, directory):
        RobotTools.__init__(self, sim)
        self.config, self.clock = episode, episode.get("clock", "lockstep")
        self.end = episode["end_tick"]
        self.waiting = list(episode["events"])
        orders = [e for e in self.waiting if e["op"] != "fault"]
        if any(FAULTS[e["mode"]].delay for e in self.waiting if e["op"] == "fault"):
            raise ValueError("The tools cannot delay a device")
        self.texts = tuple(e["text"] for e in orders)
        self.prompt = (f"{PREAMBLE} {CLOCK[self.clock]} You have {self.end//1000} simulated seconds. {CLAIM}"
                       f"\n\n{self.texts[0]}")
        self.current, self.messages, self.log, self.trace = 0, [], [], []
        self.checker = Checker(sim, episode, directory)
        self.delivered, self.active, self.stalled, self.begun = 0, [], set(), {}
        self.slip = np.zeros(3)
        self.observe()
        self.answered = None

    def observe(self):
        for event in due(self.waiting, self.tick, self.begun):
            if event["op"] == "fault":
                self.active.append(event)
            else:
                self.delivered += 1
                self.messages.append(self.delivered)
                event = dict(event, seq=self.delivered)
                if self.sim.window:
                    self.sim.window.say(task=event["text"])
            self.checker.event(event)
        self.active = [e for e in self.active if self.tick < e["until_tick"]]
        self.stalled = set()
        for event in self.active:
            if FAULTS[event["mode"]].tick:
                FAULTS[event["mode"]].tick(self, event)
        self.checker.sample(self.tick)
        if self.tick % 40 == 0:
            self.trace.append(self.sim.data.qpos.copy())

    def stall(self, device):
        self.stalled.add(device)
        if self.jobs.get(device, {}).get("status") == "running":
            if device != "gripper" or not self.sim.gripper.holds():
                self.sim.devices[device].stop()
            self._finish(device, "stalled")

    def call(self, name, args):
        device = MOVES.get(name)
        if device in self.stalled:
            raise ValueError(f"The {device} does not respond")
        result = super().call(name, args)
        if device:
            self.begun.setdefault(device, self.tick)
        return result

    def odometry(self):
        return super().odometry()+self.slip

    def capture(self, camera):
        for fault in self.active:
            if fault["device"] == camera and FAULTS[fault["mode"]].picture:
                if not (last := FAULTS[fault["mode"]].picture(self.pictures.get(camera))):
                    raise ValueError(f"The {camera} camera sends no picture")
                return last
        return super().capture(camera)

    def answer(self, method, params):
        if self.clock == "realtime" and self.answered:
            self.advance(round(1000*(time.monotonic()-self.answered)))
        result = super().answer(method, params)
        self.answered = time.monotonic()
        return result

    def finish(self):
        self.advance(3000)
        raw = self.checker.verdict()
        missed = list(range(self.delivered+1, len(self.texts)+1))
        return dict(worker=raw, transitions=self.transitions, missed=missed, success=raw["success"] and not missed)
