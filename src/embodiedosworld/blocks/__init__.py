"""Everything in a scene is a block: a folder with the shape, the moving parts and the logic of one thing.

`store` finds a block, `builder` turns it into shapes and parts of a MuJoCo model, and `running` runs its logic. The
blocks themselves are in `library`. docs/blocks.md shows how to write one.
"""
from .block import COLORS, Block
from .builder import place
from .devices import Belt, Button
from .running import Running
from .store import LIMIT, add, catalog, kinds, load, manifest

__all__ = ["COLORS", "LIMIT", "Belt", "Block", "Button", "Running", "add", "catalog", "kinds", "load", "manifest", "place"]
