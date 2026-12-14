from embodiedosworld.blocks import Block


class Counter(Block):
    """Kitchen countertop on fixed cabinets."""
    size = (1.64, .64, .90)
    clearance = True

    def places(self):
        return {"top": (0, 0, .901, 1.56, .56)}

    def build(self, a):
        a.box("iron", (0, .02, .05), (1.56, .52, .10))
        a.box("oak", (0, .01, .484), (1.60, .56, .768))
        for x in (-.60, -.20, .20, .60):
            a.box("paint", (x, -.28, .484), (.392, .02, .75))
            a.handle(x, -.29, .78, .168)
        a.box("stone", (0, 0, .884), (1.64, .64, .032))
