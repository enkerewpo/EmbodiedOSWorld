from embodiedosworld.blocks import Block


class OpenShelf(Block):
    """Open shelf with three boards."""
    size = (.93, .32, 1.40)
    clearance = True

    def places(self):
        return {"shelf_low": (0, -.01, .301, .80, .22), "shelf_middle": (0, -.01, .741, .80, .22),
                "shelf_high": (0, -.01, 1.181, .80, .22)}

    def build(self, a):
        for x in (-.45, .45):
            a.box("oak", (x, 0, .70), (.03, .32, 1.40))
        a.box("board", (0, .15, .70), (.87, .02, 1.40))
        for name, (_, _, z, _, _) in self.places().items():
            a.part(name, (0, 0, z)).box("oak", (0, -.01, z-.016), (.87, .30, .03))
