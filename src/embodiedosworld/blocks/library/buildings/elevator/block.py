from embodiedosworld.blocks import Block


class Elevator(Block):
    """Elevator with call buttons on every floor, buttons in the car, sliding doors and a floor display."""
    floors = 3
    stories = []  # where it stops, such as [1, 3]. Empty means everywhere.
    story = 3.2
    start = 1
    hold = 8.  # seconds that the doors stay open
    low_panel = False  # a second row of buttons in the car, 1 m above the floor for people who sit

    @property
    def size(self):
        return 2.1, 2.1, self.floors*self.story

    @property
    def stops(self):
        return self.stories or list(range(1, self.floors+1))

    def places(self):
        return {f"landing_{n}": (0, -1.85, self._height(n), 1.6, 1.4) for n in self.stops}

    def _height(self, floor):
        return (floor-1)*self.story

    def _doors(self, a, name, y, z, finish="steel"):
        """Two leaves that meet in the middle."""
        pair = []
        for side, label in ((-1, "left"), (1, "right")):
            leaf, motor = a.motor(f"{name}_{label}", (side*.2425, y, z), (side, 0, 0), (0, .47),
                                  speed=.45, force=90, start=0.)
            leaf.box(finish, (side*.2425, y, z+1.04), (.483, .03, 2.06))
            pair.append(motor)
        return pair

    def build(self, a):
        self.landing, self.up, self.down, self.shown = {}, {}, {}, []
        self._shaft(a)
        self._panel(self._car(a))
        self.calls, self.direction, self.opened = set(), 0, None
        self.state = dict(floor=self.start, door="closed", moving=False)

    def _shaft(self, a):
        """The walls around the car and, on every floor, the doors, the call buttons and a display."""
        stops = self.stops
        low, top = self._height(stops[0]), stops[-1]*self.story
        for x in (-1.02, 1.02):
            a.box("concrete", (x, .05, (low+top)/2), (.06, 2., top-low))
        a.box("concrete", (0, 1.02, (low+top)/2), (1.98, .06, top-low))
        a.box("concrete", (0, .05, top-.03), (2.1, 2., .06))
        for n in range(stops[0], stops[-1]):
            if n not in stops:
                a.box("lime", (0, -1., self._height(n)+self.story/2), (2.1, .10, self.story))
        for n in stops:
            z = self._height(n)
            for side in (-1, 1):
                a.box("lime", (side*.7725, -1., z+self.story/2), (.555, .10, self.story))
                a.box("steel", (side*.51, -1.004, z+1.05), (.04, .112, 2.1))
            a.box("lime", (0, -1., z+(2.1+self.story)/2), (.99, .10, self.story-2.1))
            a.box("steel", (0, -1.004, z+2.12), (1.06, .112, .05))
            a.box("iron", (0, -.975, z-.02), (.98, .15, .046))
            self.landing[n] = self._doors(a, f"landing_{n}_door", -.925, z)
            both = .05 if stops[0] < n < stops[-1] else 0.
            a.box("iron", (.76, -1.056, z+1.12), (.11, .012, .18+2*both))
            if n < stops[-1]:
                self.up[n] = a.button(f"up_{n}", (.76, -1.062, z+1.12+both), "up", radius=.022)
            if n > stops[0]:
                self.down[n] = a.button(f"down_{n}", (.76, -1.062, z+1.12-both), "down", radius=.022)
            self.shown.append(a.display(f"display_{n}", (0, -1.06, z+2.32), stops, .11))

    def _car(self, a):
        car, self.motor = a.motor("car", (0, 0, 0), (0, 0, 1),
                                  (self._height(self.stops[0]), self._height(self.stops[-1])), speed=1.2,
                                  force=9000, acceleration=.7, start=self._height(self.start), stiffness=4e5)
        car.box("rubber", (0, -.025, -.022), (1.66, 1.72, .05))
        car.box("steel", (0, .85, 1.13), (1.72, .04, 2.26))
        for x in (-.85, .85):
            car.box("steel", (x, -.02, 1.13), (.04, 1.70, 2.26))
            car.box("steel", (x*.79, -.86, 1.13), (.38, .03, 2.26))
        car.box("steel", (0, -.86, 2.18), (.98, .03, .16))
        car.box("ceiling", (0, -.02, 2.25), (1.66, 1.70, .03))
        for x in (-.4, .4):
            car.box("lit_white", (x, 0, 2.23), (.34, .9, .012), contype=0, conaffinity=0)
        car.rod("nickel", (-.7, .74, .92), (.7, .74, .92), .018)
        self.doors = self._doors(car, "car_door", -.882, 0.)
        return car

    def _panel(self, car):
        """The buttons and the display in the car."""
        panel = car.turned((.83, .02, 0), -90)
        panel.box("iron", (0, -.006, 1.15), (.24, .012, .36+.1*self.floors))
        self.inside = [(n, panel.button(f"floor_{n}", (.03, -.012, .93+.1*n), n)) for n in self.stops]
        self.open = [panel.button("open", (-.03, -.012, .92), color="green")]
        self.close = [panel.button("close", (.06, -.012, .92), color="red")]
        if self.low_panel:
            wide = .09*(self.floors+2)
            row = car.turned((.83, .50, 1.), -90)
            row.box("iron", (0, -.006, 0), (wide+.04, .012, .11))
            x = [.06+.09*i-wide/2 for i in range(self.floors+2)]
            self.inside += [(n, row.button(f"low_floor_{n}", (x[n-1], -.012, 0), n)) for n in self.stops]
            self.open.append(row.button("low_open", (x[-2], -.012, 0), color="green"))
            self.close.append(row.button("low_close", (x[-1], -.012, 0), color="red"))
        self.shown.append(panel.display("car_display", (0, -.012, 1.10+.1*self.floors), self.stops, .07))

    def _next(self):
        """Keep going while anyone is waiting ahead, then turn round."""
        wanted = {n for n, _ in self.calls}
        for way in (self.direction or 1, -(self.direction or 1)):
            ahead = [n for n in wanted if (self._height(n)-self.motor.position)*way > self.motor.braking
                     or (self._height(n)-self.motor.target, way) == (0, self.direction)]
            if ahead:
                # Stop on the way only for people who travel the same way.
                stops = [n for n in ahead if {(n, way), (n, 0)} & self.calls]
                self.direction = way
                return self._height(min(stops or [max(ahead, key=lambda n: n*way)], key=lambda n: n*way))
        self.direction = 0
        return self.motor.target

    def step(self):
        self._collect_calls()
        height = self.motor.position
        floor = min(self.stops, key=lambda n: abs(self._height(n)-height))
        level = self.motor.arrived
        doors = [*self.doors, *self.landing[floor]]
        shut = all(d.position < .01 for d in doors)
        if level:
            self._answer(floor, doors)
        if self.opened is None and shut:
            self.motor.target = self._next()
        for n, pair in self.landing.items():
            for door in pair:
                door.target = .47 if level and n == floor and self.opened is not None else 0.
        for door in self.doors:
            door.target = .47 if level and self.opened is not None else 0.
        self._show(floor)
        self.state = dict(floor=floor, moving=not level, door="closed" if shut else
                          "open" if min(d.position for d in doors) > .45 else "moving")

    def _collect_calls(self):
        """A call is (floor, direction). Buttons in the car have direction 0."""
        for n, button in self.inside:
            if button.pressed:
                self.calls.add((n, 0))
        for way, buttons in ((1, self.up), (-1, self.down)):
            for n, button in buttons.items():
                if button.pressed:
                    self.calls.add((n, way))

    def _answer(self, floor, doors):
        """At a floor: open for a call, stay open while someone is in the way, close after a while."""
        here = {call for call in self.calls if call[0] == floor}
        if here or any(b.pressed for b in self.open):
            self.calls -= here
            self.opened = self.time
        if self.opened is not None:
            trapped = any(d.target == 0 and d.blocked for d in doors)
            if trapped or any(b.down for b in self.open):
                self.opened = self.time
            if self.time-self.opened > self.hold or any(b.pressed for b in self.close):
                self.opened = None

    def _show(self, floor):
        """Light the buttons of open calls and show the floor."""
        for n, button in self.inside:
            button.light.on = (n, 0) in self.calls
        for way, buttons in ((1, self.up), (-1, self.down)):
            for n, button in buttons.items():
                button.light.on = (n, way) in self.calls
        for display in self.shown:
            display.show(floor)
