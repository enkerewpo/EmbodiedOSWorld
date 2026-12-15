from hashlib import sha256

from embodiedosworld.episodes.record import _input_hashes


def test_manifest_distinguishes_files_with_the_same_basename(tmp_path):
    package = tmp_path/"src"/"embodiedosworld"
    roots = {
        "code/__init__.py": (package/"__init__.py", b"top"),
        "code/robots/__init__.py": (package/"robots"/"__init__.py", b"robots"),
        "code/connect/world.proto": (package/"connect"/"world.proto", b"proto"),
        "inputs/episode.json": (tmp_path/"episode.json", b"episode"),
        "inputs/goals/0/task.bddl": (tmp_path/"a"/"task.bddl", b"goal A"),
        "inputs/goals/1/task.bddl": (tmp_path/"b"/"task.bddl", b"goal B"),
        "start.npy": (tmp_path/"trial"/"start.npy", b"state"),
        "uv.lock": (tmp_path/"uv.lock", b"lock"),
    }
    for path, content in roots.values():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    episode = roots["inputs/episode.json"][0]
    start = roots["start.npy"][0]
    cfg = {"checks": [{"final": "a/task.bddl"}, {"final": "b/task.bddl"}]}
    expected = {key: sha256(content).hexdigest() for key, (_, content) in roots.items()}
    assert _input_hashes(package, episode, cfg, start) == expected

    roots["code/__init__.py"][0].write_bytes(b"changed")
    current = _input_hashes(package, episode, cfg, start)
    assert {key for key in current if current[key] != expected[key]} == {"code/__init__.py"}
