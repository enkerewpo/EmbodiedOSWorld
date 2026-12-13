from embodiedosworld.blocks import Block


class Phone(Block):
    size = (.12, .12, .23)
    rings_at = None  # seconds after the start, or None for never

    def build(self, a):
        a.box("iron", (0, 0, .006), (.11, .11, .012))
        a.box("steel", (0, .022, .045), (.06, .012, .08))
        a.box("iron", (0, 0, .122), (.078, .010, .200))
        a.box("lens", (0, -.0054, .142), (.072, .001, .148), contype=0, conaffinity=0)
        # Every screen is a thin sheet that comes forward when it is shown.
        self.screens = {}
        for name in ("home", "ringing", "in_call"):
            sheet, self.screens[name] = a.switch(name, (0, 0, .142), (0, -.003, 0))
            sheet.box("lens", (0, -.0025, .142), (.07, .0006, .146), contype=0, conaffinity=0, mass=1e-4)
            sheet.picture(self.files[name+".jpg"], (0, -.0042, .142), .071, .146, glow=True)
        self.bars = [a.light(f"bar_{i}", (-.024+.012*i, -.0062, .207), (.008, .004)) for i in range(5)]
        self.call = a.button("call", (-.018, -.005, .046), radius=.011, color="green")
        self.hang_up = a.button("hang_up", (.018, -.005, .046), radius=.011, color="red")
        side = a.turned((.039, 0, 0), 90)
        self.power = side.button("power", (0, -.002, .190), radius=.005)
        self.louder = side.button("volume_up", (0, -.002, .165), radius=.005)
        self.quieter = side.button("volume_down", (0, -.002, .148), radius=.005)
        self.state = dict(screen="off", volume=3)

    def step(self):
        screen, volume = self.state["screen"], self.state["volume"]
        if self.rings_at is not None and self.time >= self.rings_at:
            self.rings_at, screen = None, "ringing"
        if self.power.pressed:
            screen = "home" if screen == "off" else "off"
        if self.call.pressed and screen != "off":
            screen = "in_call"
        if self.hang_up.pressed and screen in ("ringing", "in_call"):
            screen = "home"
        volume = min(5, max(0, volume+self.louder.pressed-self.quieter.pressed))
        for name, switch in self.screens.items():
            switch.on = name == screen
        for i, bar in enumerate(self.bars):
            bar.on = screen != "off" and i < volume
        self.state = dict(screen=screen, volume=volume)
