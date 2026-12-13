import base64
import io
import json
from types import SimpleNamespace

import numpy as np
from PIL import Image
import pytest

from embodiedosworld.policy_tools import vision
from embodiedosworld.policy_tools.geometry import backproject, propose_grasps


def test_vision_model_directory(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("EOW_VISION_MODEL_DIR", raising=False)
    assert vision._root() == tmp_path / ".cache/embodiedosworld/vision"
    monkeypatch.setenv("EOW_VISION_MODEL_DIR", "~/models")
    assert vision._root() == tmp_path / "models"


@pytest.fixture
def image():
    stream = io.BytesIO()
    Image.new("RGB", (16, 12)).save(stream, "PNG")
    return base64.b64encode(stream.getvalue()).decode()


def test_backproject_rectified_metric_depth():
    depth = np.array([[0, 1, np.nan], [np.inf, -1, 2]])
    intrinsics = [[10, 0, 1], [0, 20, 0], [0, 0, 1]]
    expected = np.array([[0, 0, 1], [0.2, 0.1, 2]])
    np.testing.assert_allclose(backproject(depth, intrinsics), expected)
    transform = [[0, -1, 0, 3], [1, 0, 0, 4], [0, 0, 1, 5], [0, 0, 0, 1]]
    points = backproject(depth, intrinsics, depth > 1, transform)
    np.testing.assert_allclose(points, [[2.9, 4.2, 7]])
    assert backproject(depth, intrinsics, np.zeros_like(depth)).shape == (0, 3)
    with pytest.raises(ValueError):
        backproject(depth, intrinsics, np.ones((3, 2)))


def test_top_down_grasps_and_width_rejection():
    x, y = np.meshgrid(np.linspace(-0.02, 0.02, 30), np.linspace(-0.08, 0.08, 50))
    cloud = np.column_stack((x.ravel(), y.ravel(), np.zeros(x.size)))
    normal = np.array([0.6, 0.8, 0])
    cloud = cloud @ [[*normal], [-0.8, 0.6, 0], [0, 0, 1]] + [1, 2, 3]
    candidates = propose_grasps(cloud, max_width=0.09, count=2)
    assert len(candidates) == 2
    assert candidates[0]["score"] >= candidates[1]["score"]
    best = candidates[0]
    assert best["width"] == pytest.approx(0.04)
    rot = np.array(best["rotation"])
    np.testing.assert_allclose(best["position"], [1, 2, 3])
    assert abs(rot[:, 0] @ normal) == pytest.approx(1)
    np.testing.assert_allclose(rot[:, 2], [0, 0, -1])
    np.testing.assert_allclose(rot.T @ rot, np.eye(3), atol=1e-10)
    assert np.linalg.det(rot) == pytest.approx(1)
    json.dumps(candidates, allow_nan=False)
    assert not propose_grasps(cloud, max_width=0.03)
    assert not propose_grasps(cloud[:4])


def test_argument_checks_precede_worker(image, monkeypatch):
    monkeypatch.setattr(vision.subprocess, "run", lambda *a, **kw: pytest.fail("started worker"))
    assert vision.call("segment", dict(image=image, boxes=[])) == {"masks": [], "scores": []}
    for params in [dict(query=""), dict(query="cup", count=True), dict(query="cup", path="model"),
                   dict(query="cup", threshold=float("nan"))]:
        with pytest.raises(ValueError):
            vision.call("detect", dict(image=image, **params))
    for box in [[5, 6, 4, 7], [0, 0, 16, 13], [1, 1, 1, 2], [0, 0, "3", 4]]:
        with pytest.raises(ValueError):
            vision.call("segment", dict(image=image, boxes=[box]))
    with pytest.raises(ValueError):
        vision.call("detect", dict(image="file:///image.png", query="cup"))
    with pytest.raises(ValueError):
        vision.call("download", {})


def test_isolated_worker_contract(image, monkeypatch):
    calls = []

    def run(cmd, **kwargs):
        assert cmd[0:2] == ["/vision/python", "-I"]
        assert cmd[-1] == "worker"
        assert kwargs["env"]["HF_HUB_OFFLINE"] == "1"
        assert kwargs["timeout"] > 0
        calls.append(json.loads(kwargs["input"]))
        return SimpleNamespace(returncode=0, stdout='{"boxes": [], "labels": [], "scores": []}')

    monkeypatch.setenv("EOW_VISION_PYTHON", "/vision/python")
    monkeypatch.setattr(vision.subprocess, "run", run)
    params = dict(image=image, query="cup")
    for _ in range(2):
        assert vision.call("detect", params)["boxes"] == []
    assert calls == [["detect", params], ["detect", params]]
