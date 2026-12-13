"""Exercise the cell protocol with trusted inputs and an in-memory parent."""

import io
import json
import sys

import numpy as np

from embodiedosworld.policy_tools import kernel


def test_persistent_cells_and_camera(monkeypatch):
    rgb = np.array([[[231, 12, 34]]], dtype=np.uint8)
    frame = dict(rgb_png=kernel.encode(rgb), depth_png=kernel.encode(np.array([[1346]], dtype=np.uint16)),
                 K=np.eye(3).tolist(), T_base_camera=np.eye(4).tolist())
    lines = [
        "rgb, depth, K, T = camera('wrist')", {"ok": frame},
        "raise ValueError('retry')",
        "show(rgb)\nprint(backproject(depth, K, T_world_camera=T)[0, 2])",
        "print(wait(7)['tick'])", {"ok": {}}, {"ok": {"tick": 7}},
    ]
    monkeypatch.setattr(sys, "stdin", io.StringIO("".join(json.dumps(line)+"\n" for line in lines)))
    output = io.StringIO()
    monkeypatch.setattr(sys, "__stdout__", output)
    kernel.serve()
    ready, camera, first, failed, recovered, wait, state, last = map(json.loads, output.getvalue().splitlines())
    assert ready == {"ready": True}
    assert camera == {"method": "camera", "params": {"name": "wrist"}}
    assert first == {"images": [], "text": ""}
    assert "ValueError: retry" in failed["text"]
    np.testing.assert_array_equal(kernel.decode(recovered["images"][0]), rgb)
    assert float(recovered["text"]) == 1.346
    assert wait == {"method": "wait", "params": {"ticks": 7}}
    assert state == {"method": "state", "params": {}}
    assert last["text"] == "7\n"
