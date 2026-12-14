from embodiedosworld.blocks import Block

MODEL = "drawer_cabinet.gltf"                    # its textures are listed beside it in block.json
DRAWERS = {1: 1.028, 2: .853, 3: .678, 4: .503}  # height of the middle of each drawer
SHELVES = {"counter": 1.131, "shelf": 1.451, "top": 1.755}


class DrawerCabinet(Block):
    """A model by somebody else whose drawers a robot can pull open."""
    size = (1.15, .55, 1.89)

    def build(self, a):
        # What you see: the object "drawer_cabinet" of the model, which is everything except the drawers.
        a.scan(self.files, MODEL, only="drawer_cabinet")
        # What is solid: posts, shelves, sides and back, as plain boxes.
        for x in (-.553, .553):
            for y in (-.22, .23):
                a.collide((x, y, .94), (.03, .03, 1.88))
            a.collide((x*.96, 0, .77), (.02, .46, .72))
        for z in (.418, *SHELVES.values()):
            a.collide((0, 0, z-.009), (1.08, .46, .018))
        a.collide((0, .24, .77), (1.08, .012, .72))

        self.drawers = {}
        for n, z in DRAWERS.items():
            # What moves: a part that slides to the front. Whatever goes onto `drawer` moves with it.
            drawer, self.drawers[n] = a.joint(f"drawer_{n}", (0, 0, z), axis=(0, -1, 0), limit=.32, slide=True)
            drawer.scan(self.files, MODEL, only=f"drawer_cabinet_drawer_0{n}")
            drawer.collide((0, -.225, z), (1.03, .03, .148))
            drawer.collide((0, -.02, z-.065), (1., .40, .012))
            # The model has no handles, and a gripper needs one.
            drawer.handle(0, -.24, z, length=.2, finish="steel")

    def places(self):
        return {name: (0, 0, z, 1., .42) for name, z in SHELVES.items()}

    def step(self):
        for n, joint in self.drawers.items():
            self.state[f"drawer_{n}"] = "open" if joint.position > .25 else "closed"
