"""Exercise the viewer's loopback protocol and stored-pose sampling."""
import base64
from contextlib import closing
import json
from pathlib import Path
import runpy
import struct
from threading import Thread
from urllib.error import HTTPError
from urllib.request import urlopen

import mujoco as mj
import numpy as np
import pytest

from embodiedosworld.rendering.export import Exporter


viewer = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts" / "view_data.py"))


def test_viewer_http(tmp_path):
    folder = tmp_path / "runs" / "example"
    (folder / "frames").mkdir(parents=True)
    meta = dict(schema="recording.v1", task="lift_cup", robot="panda", seed=17, frames=1,
                source="os", success=False, cameras=["wrist", "external"])
    (folder / "episode.json").write_text(json.dumps(meta), encoding="utf-8")
    (tmp_path / "episode.json").write_text('{"schema":"episode.v1"}', encoding="utf-8")
    rgb = np.arange(18, dtype=np.uint8).reshape(2, 3, 3)
    depth = np.arange(6, dtype=np.float32).reshape(2, 3) / 3
    np.savez(folder / "frames" / "000000.npz", wrist_valid=False, external_valid=True,
             external_rgb=rgb, external_depth=depth)
    np.savez(folder / "samples.npz", tick=[0], q=[[1]], dq=[[0]], tcp=[[0]*7], base=[[0]*7],
             gripper=[[.07]], action=[[1, .07, 0, 0]], odometry=[[0]*3], progress=[np.nan],
             joint_target=[[1]], gripper_valid=[True], tcp_valid=[False], tcp_target=[[0]*7], instruction=["Lift"])
    episodes = viewer["discover"](tmp_path)
    assert episodes == viewer["discover"](folder)
    assert len(episodes) == 1
    server = viewer["ThreadingHTTPServer"](("127.0.0.1", 0), viewer["handler"](episodes))

    def read(path):
        with urlopen(f"http://127.0.0.1:{server.server_port}/{path}", timeout=4) as response:
            return response.read()

    with server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            assert b"EmbodiedOSWorld" in read("")
            assert json.loads(read("index"))[0]["source"] == "os"
            assert json.loads(read("0/samples"))["tracks"]["progress"] == [None]
            packet = read("0/frame/0")
            end = 4 + struct.unpack_from("<I", packet)[0]
            assert json.loads(packet[4:end]) == [None, [2, 3]]
            assert packet[end:] == rgb.tobytes() + depth.astype("<f4").tobytes()
            for path in ("../episode.json", "0/episode.json", "0/frame/-1", "2/samples"):
                with pytest.raises(HTTPError, match="404"):
                    read(path)
        finally:
            server.shutdown()
            thread.join()


def test_replay_exact_samples(tmp_path):
    model = mj.MjModel.from_xml_string("""
      <mujoco><worldbody><body name="box"><freejoint/>
        <geom type="box" size=".1 .2 .3" pos=".1 .2 .3"/>
      </body></worldbody></mujoco>
    """)
    data = mj.MjData(model)
    with closing(Exporter(model, tmp_path / "privileged")) as exporter:
        exporter.record(data, 0)
        data.qpos[:3] = [1, 2, 3]
        exporter.record(data, 10)
    np.savez(tmp_path / "samples.npz", tick=[0, 10])
    (tmp_path / "episode.json").write_text('{"privileged": false}', encoding="utf-8")
    with pytest.raises(ValueError, match="disabled"):
        viewer["replay"](tmp_path)
    (tmp_path / "episode.json").write_text('{"privileged": true}', encoding="utf-8")
    replay = viewer["replay"](tmp_path)
    key, = replay["clouds"]
    points = np.frombuffer(base64.b64decode(replay["clouds"][key]), "<f4").reshape(-1, 6)
    np.testing.assert_allclose(points[:, :3].max(axis=0), [.2, .4, .6], atol=1e-5)
    assert replay["poses"][0][key][:3] == [0, 0, 0]
    assert replay["poses"][1][key][:3] == [1, 2, 3]
    np.savez(tmp_path / "samples.npz", tick=[0, 5])
    with pytest.raises(ValueError, match="tick 5"):
        viewer["replay"](tmp_path)
