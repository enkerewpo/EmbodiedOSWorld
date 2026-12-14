from math import cos, pi, sin

import mujoco as mj

from embodiedosworld.blocks import Block
from embodiedosworld.blocks.shapes import pipe, trim


class WashingMachine(Block):
    """Choose a program, press start and the drum turns until the time is up. A hand opens the door, which stays locked meanwhile."""
    size = (.60, .68, .86)
    programs = {"quick": 15, "cotton": 40, "wool": 30}  # seconds in this model

    def build(self, a):
        a.box("chalk", (0, 0, .44), (.60, .58, .80))
        trim(a, "iron", (0, .01, .02), (.56, .52, .04))
        trim(a, "marking", (0, -.001, .85), (.61, .60, .02))
        trim(a, "iron", (0, -.293, .765), (.58, .012, .12))
        pipe(a, "lens", (0, -.288, .39), (0, -.293, .39), .178)
        drum, self.drum = a.motor("drum", (0, -.30, .39), (0, -1, 0), (0, 4000), speed=4.5, force=20,
                                  acceleration=6, turns=True, stiffness=40)
        for i in range(3):
            t = 2*pi*i/3
            trim(drum, "steel", (.135*cos(t), -.30, .39+.135*sin(t)), (.07, .012, .022),
                 quat=(cos(t/2), 0, -sin(t/2), 0))
        a.finish("denim", (.045, .075, .13), .85)
        for finish, x, z, r, tilt in (("linen", -.07, -.085, .10, .5), ("denim", .06, -.095, .10, -.4), ("clay", .0, -.055, .085, .15),
                                      ("linen", .095, -.03, .06, -1.1), ("denim", -.105, -.02, .055, 1.2), ("sage", .03, -.005, .06, -.3)):
            drum.solid(finish, mj.mjtGeom.mjGEOM_ELLIPSOID, [r, .012+.02*r, .42*r], pos=(x, .002*r, z),
                       quat=[cos(tilt/2), 0, sin(tilt/2), 0], contype=0, conaffinity=0)
        door, self.door = a.joint("door", (-.21, -.315, .39), (0, 0, -1), limit=1.7)
        for i in range(24):
            t = pi*i/12
            trim(door, "nickel", (.19*cos(t), -.323, .39+.19*sin(t)), (.028, .032, .052), quat=(cos(t/2), 0, -sin(t/2), 0))
        door.solid("pane", mj.mjtGeom.mjGEOM_CYLINDER, [.178, .004, 0], pos=(.21, -.015, 0), quat=[.7071068, .7071068, 0, 0])
        door.handle(.19, -.339, .39, .13, vertical=True, finish="iron")
        self.start = a.button("start", (.23, -.30, .765), radius=.016, color="green")
        self.choose = a.button("program", (-.02, -.30, .765), radius=.013)
        self.lamps = {name: a.light(f"{name}_light", (-.25+.07*i, -.30, .765), .006, "green", round=True)
                      for i, name in enumerate(self.programs)}
        self.shown = a.display("display", (.07, -.30, .765), ["--", *range(max(self.programs.values())+1)], .028, "white")
        self.program, self.until = "quick", None
        self.state = dict(washer="idle", program="quick", door="closed")

    def step(self):
        names = list(self.programs)
        if self.until is None and self.choose.pressed:
            self.program = names[(names.index(self.program)+1) % len(names)]
        closed = self.door.position < .05
        if self.until is None and self.start.pressed and closed:
            self.until = self.time+self.programs[self.program]
            self.drum.target = self.drum.position+4000
        if self.until is not None and self.time >= self.until:
            self.until = None
            self.drum.stop()
        self.door.locked = self.until is not None
        self.start.light.on = self.until is not None
        for name, lamp in self.lamps.items():
            lamp.on = name == self.program
        self.shown.show("--" if self.until is None else int(self.until-self.time)+1)
        self.state = dict(washer="idle" if self.until is None else "washing", program=self.program,
                          door="closed" if closed else "open")
