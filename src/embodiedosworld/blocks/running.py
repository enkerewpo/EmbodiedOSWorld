"""Runs the logic of all blocks in a simulation, once per millisecond."""
from .block import Block
from .devices import Button


class Running:
    """The blocks of one simulation, ready to step."""

    def __init__(self, blocks, model, data):
        self.blocks = {b.name: b for b in blocks}
        self._devices = [d for b in blocks for d in b.devices]
        self._all = [b for top in blocks for b in (*top.inner, top)]
        self.parts = {b.path: b for b in self._all}  # inner blocks too, such as office:elevator
        # Most blocks only stand there.
        self._active = [b for b in self._all if type(b).step is not Block.step]
        self._data = data
        for device in self._devices:
            device.bind(model, data)

    def __getitem__(self, name):
        return self.blocks[name]

    def step(self):
        buttons = [d for d in self._devices if isinstance(d, Button)]
        for device in buttons:
            device.update()
        for block in self._active:
            block.time = self._data.time
            block.step()
        for device in self._devices:
            if not isinstance(device, Button):
                device.update()
