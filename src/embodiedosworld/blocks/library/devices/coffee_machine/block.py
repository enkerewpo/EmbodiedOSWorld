from embodiedosworld.blocks import Block


class CoffeeMachine(Block):
    """Press the button and coffee runs into the cup below, which then holds it. Stands on a countertop."""
    size = (.28, .40, .39)
    seconds = 8.

    def places(self):
        return {"tray": (0, -.10, .041, .12, .10)}

    def build(self, a):
        black = a.finish("machine_black", (.018, .018, .020), .36)
        coffee = a.finish("coffee", (.115, .046, .016), .12)

        def slab(finish, x, y, z, round):
            """A block with rounded upright edges, as ranges."""
            (x0, x1), (y0, y1), (z0, z1) = x, y, z
            middle = [(x0+x1)/2, (y0+y1)/2, (z0+z1)/2]
            a.box(finish, middle, (x1-x0, y1-y0-2*round, z1-z0))
            a.box(finish, middle, (x1-x0-2*round, y1-y0, z1-z0))
            for cx in (x0+round, x1-round):
                for cy in (y0+round, y1-round):
                    a.disc(finish, cx, cy, z0, z1-z0, round)

        slab(black, (-.13, .13), (-.20, .19), (0, .030), .028)
        slab("steel", (-.112, .112), (-.188, -.018), (.030, .034), .016)
        for i in range(13):  # the grille over the drip tray
            a.box("iron", (-.096+.016*i, -.103, .0375), (.005, .150, .007))
        slab(black, (-.13, .13), (-.005, .19), (.030, .365), .028)
        a.box("steel", (0, -.0065, .135), (.200, .003, .195))
        slab(black, (-.13, .13), (-.165, .19), (.245, .365), .028)
        a.box("smoke", (0, -.1655, .305), (.196, .003, .094))
        slab("steel", (-.112, .112), (-.145, .172), (.365, .371), .018)
        slab("smoke", (-.085, .085), (.020, .160), (.371, .388), .020)
        # Two nozzles in one head, close above a cup.
        slab("steel", (-.034, .034), (-.130, -.070), (.158, .245), .012)
        for x in (-.011, .011):
            a.disc("iron", x, -.10, .146, .012, .0055)
        self.brew = a.button("brew", (.062, -.167, .305), radius=.016, color="white")
        self.lamps = {name: a.light(name+"_light", (x, -.1675, .305), (.026, .008), color)
                      for name, x, color in (("ready", -.072, "green"), ("busy", -.034, "amber"))}
        # The streams wait inside the head until they are needed.
        stream, self.stream = a.switch("stream", (0, -.10, .245), (0, 0, -.10))
        for x in (-.011, .011):
            stream.solid(coffee, 5, [.0021, .0495, 0], pos=[x, 0, -.0497], contype=0, conaffinity=0, mass=1e-4)
        self.drink = a.drink("coffee", (0, -.10, .20), coffee, self.seconds-2)
        self.until, self.cups = 0., 0
        self.state = dict(coffee="ready", cups=0)

    def step(self):
        busy = self.time < self.until
        if self.brew.pressed and not busy:
            self.until, busy = self.time+self.seconds, True
            self.cups += 1
        self.stream.on = self.drink.pouring = busy and self.until-self.time < self.seconds-2
        self.lamps["busy"].on, self.lamps["ready"].on = busy, not busy
        self.state = dict(coffee="brewing" if busy else "ready", cups=self.cups)
