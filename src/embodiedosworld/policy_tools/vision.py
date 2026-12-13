"""Offline RGB perception. Each request owns a short-lived CUDA subprocess.

Provision with `python -m embodiedosworld.policy_tools.vision download` in the vision environment.
Set EOW_VISION_MODEL_DIR to the same local directory at provision and runtime.
EOW_VISION_PYTHON may point to a separate CUDA-enabled Python interpreter.
"""

import base64
import io
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from threading import Lock

_MODELS = {
    "detect": ("IDEA-Research/grounding-dino-tiny", "a2bb814dd30d776dcf7e30523b00659f4f141c71"),
    "segment": ("facebook/sam2.1-hiera-tiny", "de431c4043854a71d8101e17995dfe596bf101a5"),
}
_SERIAL = Lock()


def _root():
    return Path(os.environ.get("EOW_VISION_MODEL_DIR", "~/.cache/embodiedosworld/vision")).expanduser().resolve()


def _download():
    from huggingface_hub import snapshot_download

    for repo, revision in _MODELS.values():
        snapshot_download(
            repo_id=repo, revision=revision, token=False,
            allow_patterns=["*.json", "*.txt", "*.safetensors"],
            local_dir=_root() / repo.split("/")[-1],
        )


def _decode(image):
    from PIL import Image

    if not isinstance(image, str) or len(image) > 16_000_000:
        raise ValueError("image must be a base64 PNG")
    try:
        raw = base64.b64decode(image, validate=True)
        with Image.open(io.BytesIO(raw), formats=["PNG"]) as src:
            if max(src.size) > 4096 or src.width * src.height > 4_194_304:
                raise ValueError("image too large")
            return src.convert("RGB")
    except (ValueError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("invalid or oversized PNG") from exc


def _validate(method, params):
    if method not in _MODELS or not isinstance(params, dict):
        raise ValueError("expected detect or segment and an argument object")
    fields = {"query", "threshold", "count"} if method == "detect" else {"boxes"}
    if params.keys() - (fields | {"image"}):
        raise ValueError("unexpected argument")
    image = _decode(params.get("image"))
    if method == "detect":
        text = params.get("query")
        if not isinstance(text, str) or len(text) > 256 or not text.replace(".", "").strip():
            raise ValueError("provide a short object description")
        threshold, count = params.get("threshold", 0.25), params.get("count", 5)
        if type(threshold) not in (float, int) or not 0 <= threshold <= 1:
            raise ValueError("threshold must be between 0 and 1")
        if type(count) is not int or not 1 <= count <= 16:
            raise ValueError("count must be an integer from 1 to 16")
    else:
        boxes = params.get("boxes")
        if not isinstance(boxes, list) or len(boxes) > 16:
            raise ValueError("provide up to 16 XYXY boxes")
        for box in boxes:
            if (not isinstance(box, list) or len(box) != 4
                    or not all(type(x) in (int, float) for x in box)
                    or not 0 <= box[0] < box[2] <= image.width
                    or not 0 <= box[1] < box[3] <= image.height):
                raise ValueError("invalid pixel box [left, top, right, bottom]")
    return image


def call(method, params):
    """Detect from a text query or segment pixel XYXY boxes in a base64 PNG."""
    _validate(method, params)
    if method == "segment" and not params["boxes"]:
        return {"masks": [], "scores": []}
    request = json.dumps([method, params], allow_nan=False)
    env = dict(os.environ, HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
               HF_HUB_DISABLE_IMPLICIT_TOKEN="1", HF_HUB_DISABLE_PROGRESS_BARS="1")
    python = os.environ.get("EOW_VISION_PYTHON", sys.executable)
    with _SERIAL:
        proc = subprocess.run(
            [python, "-I", str(Path(__file__).resolve()), "worker"],
            input=request, text=True, stdout=subprocess.PIPE, env=env, timeout=120,
        )
    if proc.returncode:
        raise RuntimeError("vision worker failed; check CUDA and local checkpoints")
    return json.loads(proc.stdout)


def _encode_mask(mask):
    from PIL import Image

    out = io.BytesIO()
    Image.fromarray(mask.cpu().numpy().astype("uint8") * 255).save(out, "PNG")
    return base64.b64encode(out.getvalue()).decode("ascii")


def _infer(method, params):
    import torch
    from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor, Sam2Model

    image = _validate(method, params)
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA required for vision inference")
    path = _root() / _MODELS[method][0].split("/")[-1]
    processor = AutoProcessor.from_pretrained(path, local_files_only=True)
    model_class = AutoModelForZeroShotObjectDetection if method == "detect" else Sam2Model
    model = model_class.from_pretrained(path, local_files_only=True, use_safetensors=True).eval().cuda()
    size = [(image.height, image.width)]
    with torch.inference_mode():
        if method == "segment":
            batch = processor(images=image, input_boxes=[params["boxes"]], return_tensors="pt")
            pred = model(**batch.to("cuda"), multimask_output=False)
            masks = processor.post_process_masks(pred.pred_masks, size)[0]
            return {"masks": [_encode_mask(m[0]) for m in masks],
                    "scores": pred.iou_scores.flatten().tolist()}

        prompt = params["query"].strip().lower().rstrip(".") + "."
        batch = processor(images=image, text=prompt, return_tensors="pt").to("cuda")
        threshold = params.get("threshold", 0.25)
        pred = processor.post_process_grounded_object_detection(
            model(**batch), input_ids=batch.input_ids, target_sizes=size,
            threshold=threshold, text_threshold=min(0.25, threshold),
        )[0]
        boxes, scores, labels = [], [], []
        for i in pred["scores"].argsort(descending=True).tolist():
            box = pred["boxes"][i].tolist()
            if not all(map(math.isfinite, box)):
                continue
            x, y, u, v = [max(0, min(p, n)) for p, n in zip(box, image.size * 2)]
            if x < u and y < v:
                boxes.append([x, y, u, v])
                scores.append(float(pred["scores"][i]))
                labels.append(pred["text_labels"][i])
                if len(boxes) == params.get("count", 5):
                    break
        return {"boxes": boxes, "scores": scores, "labels": labels}


if __name__ == "__main__":
    if sys.argv[1:] == ["download"]:
        _download()
    elif sys.argv[1:] == ["worker"]:
        json.dump(_infer(*json.load(sys.stdin)), sys.stdout, allow_nan=False)
    else:
        raise SystemExit("usage: python -m embodiedosworld.policy_tools.vision download")
