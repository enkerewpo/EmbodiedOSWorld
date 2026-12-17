"""A window that shows a robot at work. It runs in a process of its own, so it stays alive while the robot waits."""
import os
import pickle
import subprocess
import sys
from threading import Thread
import time

from . import console

SIZE = 640, 480
WAITING = "Preparing the first picture"


class Screen:
    """Pictures side by side, two lines of text below them."""

    def __init__(self):
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        import pygame
        self.pg = pygame
        pygame.init()
        self.surface = pygame.display.set_mode((2*SIZE[0], SIZE[1]+70))
        pygame.display.set_caption("EmbodiedOSWorld")
        # The font of pygame has only Latin letters. An instruction can be in any language.
        self.font = pygame.font.SysFont("arialunicode,microsoftyahei,notosanscjksc,notosans,arial", 18)
        self.large = pygame.font.Font(None, 44)
        self.places = {}

    def closed(self):
        pg = self.pg
        return any(event.type == pg.QUIT or event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE
                   for event in pg.event.get())

    def picture(self, name, rgb):
        """A picture keeps its place. Without `rgb` the place turns black. There is room for two."""
        place = self.places.setdefault(name, len(self.places))
        rect = (SIZE[0]*place, 0, *SIZE)
        self.surface.fill("black", rect)
        if rgb:
            self.surface.blit(self.pg.image.frombytes(rgb, SIZE, "RGB"), rect)

    def text(self, first, second):
        self.surface.fill("black", (0, SIZE[1], 2*SIZE[0], 70))
        for line, color, y in ((first, "white", 8), (second, "gray", 38)):
            self.surface.blit(self.font.render(" ".join(line.split()), True, color), (10, SIZE[1]+y))

    def waiting(self, text, below, part=None):
        """Says why there is no picture yet. `part` is how much of it is done."""
        self.surface.fill("black")
        if part is not None:
            self.surface.fill("gray25", (60, 160, 800, 12))
            self.surface.fill("white", (60, 160, 800*part, 12))
        self.surface.blit(self.large.render(text, True, "white"), (60, 200))
        self.surface.blit(self.font.render(below, True, "gray"), (60, 260))

    def show(self):
        self.pg.display.flip()


class Window:
    """The side of the simulation. Closing the window lets the robot go on without it."""

    def __init__(self, sim):
        from .episodes.driving import Chase
        self.sim, self.chase = sim, Chase(sim)
        inside = sim.cameras.get("wrist") or sim.cameras.get("head")
        self.cameras = [sim.camera, *([inside] if inside else [])]
        self.task, self.action, self.count, self.due = "", "", 0, 0.
        self.process = subprocess.Popen([sys.executable, "-m", "embodiedosworld.window"], stdin=subprocess.PIPE,
                                        stdout=subprocess.DEVNULL)
        console.built = lambda percent: self._send(percent, WAITING, "")

    def say(self, *, task=None, action=None):
        self.task = self.task if task is None else task
        self.action = self.action if action is None else action

    def _send(self, *message):
        if self.process is None:
            return
        try:
            pickle.dump(message, self.process.stdin)
            self.process.stdin.flush()
        except OSError:
            self.close()

    def update(self):
        """Draw if it is time. Drawing takes at most half of the time, and 30 pictures per second are enough."""
        start = time.monotonic()
        if start < self.due or self.process is None:
            return
        scene = self.chase.scene()
        # The outside picture moves most. The other one follows every third time.
        cameras = self.cameras if self.count % 3 == 0 else self.cameras[:1]
        self.count += 1
        renderer = self.sim.camera._renderer()
        pictures = {c.name: renderer.render(scene, c.name, False).tobytes() for c in cameras}
        self._send(pictures, f"{self.sim.data.time:.1f} s   {self.task}", self.action)
        end = time.monotonic()
        # The first picture takes long, because it prepares the scene.
        self.due = max(start+1/30, end+min(end-start, .2))

    def close(self):
        if self.process is None:
            return
        process, self.process, console.built = self.process, None, None
        try:
            process.stdin.close()
        except OSError:
            pass
        process.wait()


def main():
    screen, arrived = Screen(), []
    ended = False

    def read():
        nonlocal ended
        try:
            while True:
                arrived.append(pickle.load(sys.stdin.buffer))
        except (EOFError, pickle.UnpicklingError):
            ended = True

    Thread(target=read, daemon=True).start()
    keys = "Esc: close the window. The robot goes on without it."
    screen.waiting(WAITING, keys, 0.)
    screen.show()
    while not screen.closed() and not ended:
        while arrived:
            pictures, first, second = arrived.pop(0)
            if isinstance(pictures, int):
                screen.waiting(first, keys, pictures/100)
                screen.show()
                continue
            for name, rgb in pictures.items():
                screen.picture(name, rgb)
            screen.text(first, second)
            screen.show()
        time.sleep(.005)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    os._exit(0)  # the reader may still wait for the simulation
