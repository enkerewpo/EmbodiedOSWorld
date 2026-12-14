from embodiedosworld.blocks import Block


class SlidingDoor(Block):
    """Glass door that a hand pulls aside. Passage 0.95 m wide."""
    size = (2.1, .20, 2.3)

    def build(self, a):
        for x in (-1.03, .0, 1.03):
            a.box("iron", (x, .04 if x else .05, 1.12), (.05, .08, 2.24))
        a.box("iron", (0, 0, 2.27), (2.1, .16, .07))
        a.box("pane", (.515, .05, 1.12), (.98, .012, 2.22))
        door = a.part("door", (-.515, -.04, 0), axis=(1, 0, 0), limit=.95, slide=True)
        for x in (-.99, -.03):
            door.box("iron", (x, -.04, 1.12), (.05, .035, 2.18))
        for z in (.05, 2.19):
            door.box("iron", (-.51, -.04, z), (.96, .035, .07))
        door.box("pane", (-.51, -.04, 1.12), (.92, .012, 2.10))
        door.handle(-.90, -.057, 1.05, .42, vertical=True, finish="nickel", depth=.06)
