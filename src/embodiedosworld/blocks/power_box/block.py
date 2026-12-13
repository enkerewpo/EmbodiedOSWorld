from embodiedosworld.blocks import Block
from embodiedosworld.blocks._detail import pipe, trim


class PowerBox(Block):
    """Electrical cabinet on the sidewalk with a hinged door and a main switch inside."""
    size = (.90, .45, 1.25)

    def build(self, a):
        a.box("concrete", (0, 0, .05), (.94, .48, .10))
        a.box("enamel", (0, .20, .66), (.88, .02, 1.12))
        for x in (-.43, .43):
            a.box("enamel", (x, 0, .66), (.02, .40, 1.12))
        a.box("enamel", (0, 0, 1.23), (.94, .48, .03))
        a.box("enamel", (0, 0, .11), (.86, .40, .02))
        a.box("steel", (0, .17, .68), (.70, .02, .80))
        for i in range(6):
            a.box("iron", (-.25+.1*i, .145, .78), (.07, .05, .12))
            a.box("chalk", (-.25+.1*i, .115, .79), (.02, .02, .05))
        self.switch = a.button("main_switch", (0, .155, .52), radius=.03, color="green", finish="rust")
        door = a.part("door", (-.42, -.205, 0), axis=(0, 0, -1), limit=1.9)
        door.box("enamel", (0, -.205, .66), (.84, .02, 1.08))
        door.box("safety", (.18, -.217, .86), (.16, .004, .14))
        door.handle(.34, -.215, .62, .14, vertical=True, finish="iron")
        for i in range(5):
            door.box("iron", (-.16, -.217, .30+.03*i), (.34, .004, .012))
        trim(a, "iron", (0, 0, .106), (.91, .43, .038))
        trim(a, "iron", (0, 0, 1.204), (.91, .44, .023))
        for z in (.248, 1.072):
            pipe(door, "steel", (-.423, -.217, z-.059), (-.423, -.217, z+.059), .016)
        for i in range(5):
            trim(door, "enamel", (-.16, -.225, .308+.03*i), (.34, .018, .01))
        trim(door, "chalk", (-.245, -.218, 1.05), (.18, .004, .072))
        door.text("42", (-.245, -.221, 1.05), .044, "iron")
        for x, z, u, v in ((.193, .912, .159, .86), (.159, .86, .197, .86), (.197, .86, .17, .809)):
            pipe(door, "iron", (x, -.222, z), (u, -.222, v), .007)
        self.live = True
        self.state = dict(power="on")

    def step(self):
        self.live ^= self.switch.pressed
        self.switch.light.on = self.live
        self.state = dict(power="on" if self.live else "off")
