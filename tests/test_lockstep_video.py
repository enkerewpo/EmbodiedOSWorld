"""Classic lockstep observer recording keeps one frame in flight, in order."""
from concurrent.futures import Future
from io import BytesIO
from types import SimpleNamespace

import pytest

from embodiedosworld.episodes.record import Recorder


def recorder(monkeypatch):
    frames = []
    stream = BytesIO()

    def submit(data):
        assert data is sim.data
        assert len(stream.getvalue()) == len(frames)
        frames.append(Future())
        return frames[-1]

    sim = SimpleNamespace(data=object(), liquid=None)
    rec = Recorder.__new__(Recorder)
    rec.sim = sim
    rec.cfg = dict(end_tick=6, trace_ticks=20, video_ticks=2)
    rec.export = SimpleNamespace(record=lambda *args, **kwargs: None)
    rec.video = SimpleNamespace(stdin=stream)
    rec.trace, rec.ticks = [], []
    rec.video_ticks = 2
    rec.snapshots = rec.pending_frame = None
    rec.video_plane = SimpleNamespace(submit=submit)
    monkeypatch.setattr("embodiedosworld.episodes.record.integration", lambda sim: None)
    return rec, frames, stream


def test_lockstep_video_drains_in_order_before_verdict(monkeypatch):
    rec, frames, stream = recorder(monkeypatch)
    for tick in (2, 4):
        rec.sample(tick)
        frames[-1].set_result(bytes([tick]))
        rec.sample(tick + 1)
    assert stream.getvalue() == b"\x02"
    rec.sample(6)
    assert stream.getvalue() == b"\x02\x04"
    assert rec.pending_frame is None
    rec.drain_video()
    assert stream.getvalue() == b"\x02\x04"


def test_lockstep_video_reports_render_failure(monkeypatch):
    rec, frames, stream = recorder(monkeypatch)
    rec.sample(2)
    frames[0].set_exception(RuntimeError("draw failed"))
    with pytest.raises(RuntimeError, match="draw failed"):
        rec.sample(4)
    assert stream.getvalue() == b""
    assert rec.pending_frame is None
