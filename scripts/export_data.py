"""Convert recording.v1 directories to LeRobot v3, robomimic or RLDS.

Install only the chosen format's dependencies (see docs/data.md). Training
features are independent of simulator internals. The public numeric originals
live under originals/ because policy tensors typically use float32.
"""
import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import shutil
import tempfile

import numpy as np


REPO_ID = "local/embodiedosworld"
RGB_SETTINGS = dict(vcodec="h264", pix_fmt="yuv420p", crf=18, g=12)


@dataclass
class Episode:
    path: Path
    meta: dict

    def samples(self):
        with np.load(self.path / "samples.npz", allow_pickle=False) as data:
            return dict(data)

    def camera(self, index):
        with np.load(self.path / "frames" / f"{index:06d}.npz", allow_pickle=False) as data:
            return {f"{cam}_{key}": data[f"{cam}_{key}"] for cam in self.meta["cameras"]
                    for key in ("rgb", "depth", "valid", "K", "T_world_camera")}

    def shapes(self):
        if not self.meta["cameras"]:
            return {}
        frame = self.camera(0)
        return {cam: frame[f"{cam}_rgb"].shape for cam in self.meta["cameras"]}

    @property
    def size(self):
        return self.meta["frames"]


def recordings(source, success_only=False, failure_only=False):
    if success_only and failure_only:
        raise ValueError("Select either successful or failed recordings")
    episodes = []
    shapes = None
    for file in sorted(Path(source).rglob("episode.json")):
        if "privileged" in file.parts:
            continue
        meta = json.loads(file.read_text(encoding="utf-8"))
        if (meta.get("schema") != "recording.v1" or (success_only and not meta["success"])
                or (failure_only and meta["success"])):
            continue
        ep = Episode(file.parent, meta)
        if ep.size <= 0 or meta["fps"] <= 0:
            raise ValueError(f"Empty recording or invalid frame rate in {file}")
        if episodes:
            first = episodes[0]
            for field in ("robot", "joints", "fps", "cameras"):
                if first.meta[field] != meta[field]:
                    raise ValueError(f"Incompatible {field} in {file}. Export homogeneous batches.")
            if shapes != ep.shapes():
                raise ValueError(f"Incompatible image shapes in {file}")
        else:
            shapes = ep.shapes()
        episodes.append(ep)
    if not episodes:
        raise ValueError(f"No matching recording.v1 episodes under {source}")
    return episodes


def policy(ep):
    samples = ep.samples()
    state = np.concatenate((samples["q"], samples["gripper"]), axis=1)
    action = samples["action"]
    size = len(ep.meta["joints"])
    if state.shape != (ep.size, size + 1) or action.shape != (ep.size, size + 3):
        raise ValueError(f"Unexpected state or action shape in {ep.path}")
    if not np.isfinite(state).all() or not np.isfinite(action).all():
        raise ValueError(f"Non-finite policy data in {ep.path}")
    return state, action, samples["instruction"]


def originals(episodes, output):
    """Copy only public data. Avoid traversing optional privileged/ streams."""
    for i, ep in enumerate(episodes):
        folder = output / "originals" / f"{i:06d}"
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ep.path / "episode.json", folder / "metadata.json")
        shutil.copyfile(ep.path / "samples.npz", folder / "samples.npz")


def rgb_shapes(ep, width):
    shapes = ep.shapes()
    if width is not None:
        if width < 2 or width % 2:
            raise ValueError("--width must be a positive even integer")
        for cam, (h, w, channels) in shapes.items():
            height = max(2, 2 * round(h * width / (2 * w)))
            shapes[cam] = (height, width, channels)
    return shapes


def write_lerobot(episodes, output, width):
    from PIL import Image
    from lerobot.configs.video import RGBEncoderConfig
    from lerobot.datasets.lerobot_dataset import LeRobotDataset

    meta = episodes[0].meta
    joints = meta["joints"]
    features = {
        "observation.state": dict(dtype="float32", shape=(len(joints)+1,), names=joints+["gripper"]),
        "action": dict(dtype="float32", shape=(len(joints)+3,),
                       names=joints+["gripper", "linear", "angular"]),
    }
    shapes = rgb_shapes(episodes[0], width)
    for cam, shape in shapes.items():
        if shape[0] % 2 or shape[1] % 2:
            raise ValueError("H.264 yuv420p needs even image width and height")
        features[f"observation.images.{cam}"] = dict(
            dtype="video", shape=shape, names=["height", "width", "channels"])
    dataset = LeRobotDataset.create(REPO_ID, root=output, robot_type=meta["robot"],
                                    fps=meta["fps"], features=features,
                                    rgb_encoder=RGBEncoderConfig(**RGB_SETTINGS),
                                    video_backend="pyav", encoder_threads=2)
    try:
        for i, ep in enumerate(episodes):
            state, action, instruction = policy(ep)
            depth = output / "originals" / f"{i:06d}" / "depth"
            if meta["cameras"]:
                depth.mkdir(parents=True)
            for j in range(ep.size):
                frame = {"observation.state": state[j].astype(np.float32),
                         "action": action[j].astype(np.float32), "task": str(instruction[j])}
                if meta["cameras"]:
                    images = ep.camera(j)
                    for cam in meta["cameras"]:
                        rgb = images.pop(f"{cam}_rgb")
                        if rgb.shape != shapes[cam]:
                            h, w, _ = shapes[cam]
                            rgb = np.asarray(Image.fromarray(rgb).resize((w, h), Image.Resampling.BILINEAR))
                        frame[f"observation.images.{cam}"] = rgb
                    np.savez_compressed(depth / f"{j:06d}.npz", **images)
                dataset.add_frame(frame)
            dataset.save_episode(parallel_encoding=False)
    finally:
        dataset.finalize()


def identical(actual, expected, label):
    a, b = np.asarray(actual), np.asarray(expected)
    if a.shape != b.shape or a.dtype != b.dtype or a.tobytes() != b.tobytes():
        raise ValueError(f"Round trip failed for {label}")


def verify_originals(episodes, output):
    for i, ep in enumerate(episodes):
        folder = output / "originals" / f"{i:06d}"
        if json.loads((folder / "metadata.json").read_text(encoding="utf-8")) != ep.meta:
            raise ValueError(f"Metadata mismatch for episode {i}")
        with np.load(folder / "samples.npz", allow_pickle=False) as data:
            for name, values in ep.samples().items():
                identical(data[name], values, f"{i}/{name}")


def check_lerobot(episodes, output, preview, width):
    from lerobot.datasets.lerobot_dataset import LeRobotDataset

    data = LeRobotDataset(REPO_ID, root=output, video_backend="pyav")
    if len(data) != sum(ep.size for ep in episodes) or data.num_episodes != len(episodes):
        raise ValueError("LeRobot dataset size mismatch")
    columns = data.select_columns(["observation.state", "action"]).with_format("numpy")
    offset = 0
    shapes = rgb_shapes(episodes[0], width)
    strip = []
    picks = set(np.linspace(0, episodes[0].size-1, 6, dtype=int))
    for i, ep in enumerate(episodes):
        state, action, instruction = policy(ep)
        rows = columns[offset:offset+ep.size]
        identical(rows["observation.state"], state.astype(np.float32), "state")
        identical(rows["action"], action.astype(np.float32), "action")
        # Seek across each episode to verify video decoding and boundary offsets.
        for j in (sorted(picks) if i == 0 else sorted({0, ep.size-1})):
            row = data[offset+j]
            if int(row["episode_index"]) != i or row["task"] != instruction[j]:
                raise ValueError("LeRobot episode or task mismatch")
            identical(row["observation.state"], state[j].astype(np.float32), "state")
            identical(row["action"], action[j].astype(np.float32), "action")
            images = []
            for cam, (h, w, _) in shapes.items():
                rgb = row[f"observation.images.{cam}"]
                if tuple(rgb.shape) != (3, h, w):
                    raise ValueError(f"Unexpected decoded shape for {cam}")
                images.append((rgb.permute(1, 2, 0).numpy()*255).round().astype(np.uint8))
            if i == 0 and preview and images:
                max_width = max(image.shape[1] for image in images)
                strip.append(np.vstack([np.pad(image, ((0, 0), (0, max_width-image.shape[1]), (0, 0)))
                                        for image in images]))
        if ep.meta["cameras"]:
            for j in range(ep.size):
                with np.load(output / "originals" / f"{i:06d}/depth/{j:06d}.npz") as stored:
                    for key, value in ep.camera(j).items():
                        if not key.endswith("_rgb"):
                            identical(stored[key], value, key)
        offset += ep.size
    if preview:
        from PIL import Image
        if not strip:
            raise ValueError("Preview requires a camera")
        preview.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(np.hstack(strip)).save(preview)
    return {"loader": "LeRobotDataset", "video": RGB_SETTINGS, "decoded_backend": "pyav", "rgb_shapes": shapes}


def write_robomimic(episodes, output):
    import h5py

    output.mkdir()
    with h5py.File(output / "demo.hdf5", "w") as f:
        data = f.create_group("data")
        data.attrs["total"] = sum(ep.size for ep in episodes)
        data.attrs["env_args"] = json.dumps(dict(
            env_name="EmbodiedOSWorld", type=None, env_kwargs={"robot": episodes[0].meta["robot"]}))
        for i, ep in enumerate(episodes):
            demo = data.create_group(f"demo_{i}")
            demo.attrs["num_samples"] = ep.size
            demo.attrs["success"] = ep.meta["success"]
            demo.attrs["seed"] = ep.meta["seed"]
            state, action, instruction = policy(ep)
            demo["actions"] = action
            demo.create_dataset("language_instruction", data=instruction.astype(object),
                                dtype=h5py.string_dtype())
            demo["dones"] = np.arange(ep.size) == ep.size-1
            obs = demo.create_group("obs")
            obs["state"] = state
            if ep.meta["cameras"]:
                for j in range(ep.size):
                    for key, value in ep.camera(j).items():
                        if j == 0:
                            obs.create_dataset(key, shape=(ep.size, *value.shape), dtype=value.dtype,
                                               chunks=(1, *value.shape), compression="lzf")
                        obs[key][j] = value


def check_robomimic(episodes, output):
    from robomimic.utils.dataset import SequenceDataset

    keys = list(episodes[0].camera(0)) if episodes[0].meta["cameras"] else []
    # A synchronous recorder has no additional post-terminal observation.
    data = SequenceDataset(str(output / "demo.hdf5"), obs_keys=["state", *keys],
                           dataset_keys=["actions", "dones"], load_next_obs=False)
    try:
        index = 0
        for ep in episodes:
            state, action, _ = policy(ep)
            for j in range(ep.size):
                row = data[index]
                identical(row["obs"]["state"][0], state[j], "state")
                identical(row["actions"][0], action[j], "action")
                identical(row["dones"][0], j == ep.size-1, "dones")
                if keys:
                    for key, value in ep.camera(j).items():
                        identical(row["obs"][key][0], value, key)
                index += 1
        if index != len(data):
            raise ValueError("Unexpected sequence count")
    finally:
        data.close_and_delete_hdf5_handle()
    return {"loader": "robomimic.SequenceDataset"}


def write_rlds(episodes, output):
    import tensorflow_datasets as tfds

    # TF Example's float_list is float32. Use byte encoding for float64 tensors.
    def tensor(value):
        if value.ndim == 0:
            return value.dtype.type
        if value.ndim == 3 and value.dtype == np.uint8:
            return tfds.features.Image(shape=value.shape, encoding_format="png")
        return tfds.features.Tensor(shape=value.shape, dtype=value.dtype, encoding="zlib")

    class EmbodiedOsWorld(tfds.core.GeneratorBasedBuilder, skip_registration=True):
        VERSION = tfds.core.Version("1.0.0")

        def _info(self):
            first = episodes[0]
            state, action, _ = policy(first)
            cameras = first.camera(0) if first.meta["cameras"] else {}
            observation = {"state": tensor(state[0]), **{k: tensor(v) for k, v in cameras.items()}}
            steps = dict(observation=observation, action=tensor(action[0]),
                         language_instruction=tfds.features.Text(), is_first=np.bool_,
                         is_last=np.bool_, is_terminal=np.bool_)
            return tfds.core.DatasetInfo(builder=self, disable_shuffling=True, features=tfds.features.FeaturesDict({
                "steps": tfds.features.Dataset(steps),
                "episode_metadata": {"index": np.int64, "success": np.bool_, "seed": np.int64},
            }))

        def _split_generators(self, dl_manager):
            return {"train": self._generate_examples()}

        def _generate_examples(self):
            for i, ep in enumerate(episodes):
                state, action, instruction = policy(ep)
                steps = []
                for j in range(ep.size):
                    obs = ep.camera(j) if ep.meta["cameras"] else {}
                    # Recording ends at a time limit, not an observed terminal MDP state.
                    steps.append(dict(observation={"state": state[j], **obs}, action=action[j],
                                      language_instruction=str(instruction[j]), is_first=j == 0,
                                      is_last=j == ep.size-1, is_terminal=False))
                yield i, {"steps": steps, "episode_metadata": dict(
                    index=i, success=ep.meta["success"], seed=ep.meta["seed"])}

    builder = EmbodiedOsWorld(data_dir=str(output))
    builder.download_and_prepare(download_config=tfds.download.DownloadConfig(try_download_gcs=False))


def check_rlds(episodes, output):
    import tensorflow_datasets as tfds

    directory = next(output.glob("*/*/dataset_info.json")).parent
    builder = tfds.builder_from_directory(str(directory))
    train = builder.as_dataset(split="train", shuffle_files=False)
    for i, (ep, item) in enumerate(zip(episodes, tfds.as_numpy(train), strict=True)):
        if item["episode_metadata"]["index"] != i:
            raise ValueError("Unexpected RLDS episode order")
        state, action, instruction = policy(ep)
        for j, step in zip(range(ep.size), item["steps"], strict=True):
            identical(step["observation"]["state"], state[j], "state")
            identical(step["action"], action[j], "action")
            identical(step["is_first"], j == 0, "is_first")
            identical(step["is_last"], j == ep.size-1, "is_last")
            if step["language_instruction"].decode() != instruction[j]:
                raise ValueError("RLDS instruction mismatch")
            if ep.meta["cameras"]:
                for key, value in ep.camera(j).items():
                    identical(step["observation"][key], value, key)
    return {"loader": "tfds.builder_from_directory", "data_dir": str(directory.relative_to(output))}


def convert(source, output, fmt, *, success_only=False, failure_only=False, verify=False,
            preview=None, width=None):
    if output.exists():
        raise FileExistsError(f"Choose a new output directory: {output}")
    if width is not None and fmt != "lerobot":
        raise ValueError("--width requires --format lerobot")
    if preview and preview.exists():
        raise FileExistsError(f"Choose a new preview path: {preview}")
    if preview and preview.suffix.lower() not in (".png", ".jpg", ".jpeg"):
        raise ValueError("--preview expects a PNG or JPEG path")
    if preview and fmt != "lerobot":
        raise ValueError("--preview requires --format lerobot")
    episodes = recordings(source, success_only, failure_only)
    report = dict(format=fmt, episodes=len(episodes), frames=sum(ep.size for ep in episodes),
                  fps=episodes[0].meta["fps"], cameras=episodes[0].meta["cameras"])
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        dest = Path(tmp) / "dataset"
        if preview and preview.is_relative_to(output):
            preview = dest / preview.relative_to(output)
        if fmt == "lerobot":
            write_lerobot(episodes, dest, width)
        elif fmt == "robomimic":
            write_robomimic(episodes, dest)
        elif fmt == "rlds":
            write_rlds(episodes, dest)
        else:
            raise ValueError(f"Unsupported format {fmt}")
        originals(episodes, dest)
        if verify or preview:
            verify_originals(episodes, dest)
            if fmt == "lerobot":
                report.update(check_lerobot(episodes, dest, preview, width))
            elif fmt == "robomimic":
                report.update(check_robomimic(episodes, dest))
            else:
                report.update(check_rlds(episodes, dest))
            report["lossless_originals"] = True
        dest.rename(output)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Episode directory or tree of recordings")
    parser.add_argument("--output", type=Path, required=True, help="New directory to create")
    parser.add_argument("--format", choices=["lerobot", "robomimic", "rlds"], default="lerobot")
    result = parser.add_mutually_exclusive_group()
    result.add_argument("--success-only", action="store_true")
    result.add_argument("--failure-only", action="store_true")
    parser.add_argument("--verify", action="store_true", help="Read back with the official loader")
    parser.add_argument("--width", type=int, help="Resize LeRobot RGB only, preserving aspect to the nearest even height")
    parser.add_argument("--preview", type=Path, help="Save a decoded LeRobot contact sheet (implies --verify)")
    args = parser.parse_args()
    report = convert(args.source, args.output, args.format, success_only=args.success_only,
                     failure_only=args.failure_only,
                     verify=args.verify, preview=args.preview, width=args.width)
    print(json.dumps(report))


if __name__ == "__main__":
    main()
