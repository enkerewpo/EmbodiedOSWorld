from math import degrees

from mujoco import mjtEq, mjtGeom

from embodiedosworld.blocks import Block
from embodiedosworld.blocks._detail import trim

# Collision bit of the bolt and its strike, as the other parts of a block pass through each other. Liquids use bit 2.
BOLT = 4


class HingedDoor(Block):
    """Door that a hand opens by its lever handle. It swings toward -y and stays where it is left."""
    width = 1.18   # clear opening
    height = 2.17
    handle = .95   # height of the lever. The ADA standards allow 0.86 to 1.22 m.
    frame = True   # False when the wall already has one

    @property
    def size(self):
        return self.width+.12, .20, self.height+.06

    def build(self, a):
        half, tall = self.width/2, self.height
        if self.frame:
            for side in (-1, 1):
                a.box("oak", (side*(half+.03), 0, tall/2), (.06, .16, tall))
            a.box("oak", (0, 0, tall+.03), (self.width+.12, .16, .06))

        # Hinged on the left, with a gap of 4 mm all around.
        leaf = a.part("door", (-half+.004, -.02, 0), axis=(0, 0, -1), limit=1.75)
        leaf.body.joints[0].frictionloss = 1
        leaf.box("oak", (0, 0, tall/2+.002), (self.width-.008, .04, tall-.012))
        for y in (-.0215, .0215):
            trim(leaf, "steel", (0, y, .16), (self.width-.1, .003, .25))
        for z in (.25, tall/2, tall-.25):
            leaf.rod("steel", (-half+.004, -.026, z-.05), (-half+.004, -.026, z+.05), .008)

        x, z = half-.07, self.handle
        lever = leaf.part("lever", (x, 0, z), axis=(0, -1, 0), limit=.75)
        for side in (-1, 1):
            trim(leaf, "nickel", (x, side*.022, z-.03), (.044, .004, .19))
            lever.rod("nickel", (x, 0, z), (x, side*.075, z), .010)
            lever.rod("nickel", (x, side*.075, z), (x-.125, side*.075, z), .010)
            lever.rod("nickel", (x-.125, side*.075, z), (x-.125, side*.045, z), .010)
        for geom in lever.body.geoms:
            geom.solref = [.004, 1]  # A hand must not sink into the metal.
        # Near its end the lever takes 12 N to hold down. The ADA standards allow up to 22 N.
        spring = lever.body.joints[0]
        spring.stiffness[0], spring.damping[0] = 1.2, .03
        spring.springref = degrees(-.4) if a.spec.compiler.degree else -.4

        # The lever draws the bolt out of the strike in the frame.
        bolt = leaf.part("bolt", (half-.012, 0, z-.06), axis=(-1, 0, 0), limit=.016, slide=True)
        bolt.solid("steel", mjtGeom.mjGEOM_BOX, [.018, .007, .012], contype=BOLT, conaffinity=0,
                   solref=[.004, 1])
        # A contact or a coupling with very light parts would be soft.
        slide = bolt.body.joints[0]
        slide.armature, slide.frictionloss, spring.armature = .5, 0, .01
        pull = a.spec.add_equality(type=mjtEq.mjEQ_JOINT, name1=bolt.body.name, name2=lever.body.name)
        pull.data[:5] = 0, .016/.6, 0, 0, 0
        pull.solref, pull.solimp[:2] = [.005, 1], [.99, .999]
        a.solid("steel", mjtGeom.mjGEOM_BOX, [.006, .008, .05], pos=[half+.004, -.018, z-.06],
                contype=0, conaffinity=1 | BOLT)
