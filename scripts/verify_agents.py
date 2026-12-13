"""Cross-check a complete offline matrix. This verifies a fixture, never grades live agents."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_depth(tools, robot, agent):
    frames = {}
    queries = set()
    for item in tools:
        name = item["params"]["name"]
        if name not in ("camera", "depth_point"):
            continue
        args = item["params"]["arguments"]
        camera = args["name_of_camera"]
        text, *images = item["result"]["content"]
        meta = json.loads(text["text"])
        if name == "camera":
            assert meta["frame_tick"] == item["tick"]
            assert meta["frame"] == ("link0" if robot == "panda" else "base_link")
            assert meta["order"] == ["rgb8", "depth_mm_u16", "preview_rgb8"]
            assert len(images) == 3
            for img, bits, height in zip(images, [8, 16, 8], [480, 480, 532]):
                data = base64.b64decode(img["data"], validate=True)
                assert data.startswith(b"\x89PNG") and data[24] == bits
                assert int.from_bytes(data[16:20], "big") == 640 and int.from_bytes(data[20:24], "big") == height
            frames[camera] = (meta, [hashlib.sha256(img["data"].encode()).hexdigest() for img in images])
        else:
            frame, _ = frames[camera]
            assert meta["frame_tick"] == args["frame_tick"] == frame["frame_tick"]
            assert meta["frame"] == frame["frame"] and meta["depth_m"] > 0
            assert len(meta["xyz_m"]) == 3
            queries.add(camera)
    expected = {"external"}
    if agent == "script":
        expected.add("wrist")
        if robot == "tiago":
            expected.add("head")
    assert frames.keys() == queries == expected
    return frames["external"][1]


def verify(root):
    rows, catalogs, inputs, images, frozen = [], {}, set(), {}, set()
    translators, prompts = set(), set()
    for robot in ("panda", "tiago"):
        for agent in ("script", "claude", "opencode", "codex"):
            d = root / f"{agent}-{robot}"
            r, v = read(d/"run.json"), read(d/"verdict.json")
            assert (r["robot"], r["agent"]) == (robot, agent)
            assert r["valid"] and r["success"] and not r["live"] and not r["endpoint"]
            assert r["exit"] == 0 and not r["interrupted"] and not r["overflow"]
            assert read(d/"exit.json")["loc"] == "SG"
            assert images.setdefault(agent, r["image"]) == r["image"]
            isolation = read(d/"isolation.json")
            observed = isolation["observed"]
            assert observed["HostConfig.NetworkMode"] == "none" and observed["HostConfig.ReadonlyRootfs"]
            assert observed["HostConfig.CapDrop"] == ["ALL"] and observed["bind"] == "/bridge:ro"
            assert observed["Config.User"] == "65534:65534" and observed["HostConfig.PidsLimit"] == 192
            assert observed["HostConfig.Memory"] == 3 << 30 and observed["HostConfig.NanoCpus"] == 2_000_000_000
            assert observed["HostConfig.SecurityOpt"] == ["no-new-privileges"]
            options = isolation["options"]
            assert {"--read-only", "--cap-drop=ALL", "--network=none", "--memory=3g",
                    "--cpus=2", "--pids-limit=192", "--user=65534:65534"} <= set(options)
            for p in d.iterdir():
                assert not re.search(rb"sk-ant-[\w-]{15,}|sk-[a-f0-9]{64}", p.read_bytes()), p
            assert r["input_sha256"] == digest(d/"inputs.json")
            inputs.add(r["input_sha256"])
            assert r["prompt_sha256"] == digest(d/"prompt.json")
            prompts.add(r["prompt_sha256"])
            assert read(d/"prompt.json").split("\n\n")[1:] == read(d/"inputs.json")[:1]
            assert r["outcome"] == "finished"
            accounting = r["accounting"]
            assert accounting["source"] == "meter" and accounting["meter"]["cost_nusd"] == 0
            frozen.add(digest(d/"frozen.json"))
            assert r["catalog_sha256"] == digest(d/"catalog.json")
            assert catalogs.setdefault(robot, r["catalog_sha256"]) == r["catalog_sha256"]
            assert not {"truth", "reset", "evaluator"} & read(d/"catalog.json").keys()
            tools = read(d/"tools.json")
            assert r["calls"] == len(tools)
            images_sent = check_depth(tools, robot, agent)
            messages = [json.loads(t["result"]["content"][0]["text"]) for t in tools
                        if t["params"]["name"] == "inbox"]
            assert [text for text in messages if text] == read(d/"inputs.json")
            events = v["worker"]["events"]
            assert [e["op"] for e in events] == ["add", "replace", "cancel"]
            assert all(e["timely"] for e in events) and not v["missed"] and v["cleanup"]
            assert v["worker"]["success"] and v["success"]
            requests = read(d/"requests.json")
            assert all(x["fixture"] and x["endpoint"] is None for x in requests)
            probes = []
            if agent == "script":
                output = [json.loads(line) for line in (d/"stdout.jsonl").read_text().splitlines()]
                probes = [row for row in output if "probe" in row]
                assert len(probes) >= 22 and all(p["blocked"] for p in probes)
                assert all(not e["allowed"] for e in requests)
                if robot == "tiago":
                    assert any(e["device"] == "navigate" and e["status"] == "reached"
                               for e in v["transitions"])
            else:
                waits = [json.loads(t["result"]["content"][0]["text"]) for t in tools
                         if t["params"]["name"] == "wait"]
                assert [w["reason"] for w in waits] == ["inbox", "inbox", "terminal"]
                assert waits[-1]["status"] == "reached"
                assert tools[-1]["params"]["name"] == "status"
                cli = accounting["cli_reports"]
                assert cli and requests
                assert accounting["meter"]["requests"] == len(requests) == (20 if agent == "opencode" else 19)
                assert accounting["meter"]["tokens"]["total"] == 15 * len(requests)
                assert accounting["delta"]["total"] == (15 if agent == "opencode" else 0)
                assert len(accounting["auxiliary"]) == int(agent == "opencode")
                descriptions = {name: hashlib.sha256(t["description"].encode()).hexdigest()
                                for name, t in read(d/"catalog.json").items()}
                main = [x for x in requests if x["inbox"]]
                assert len(main) == 19 and all(x["prompt_present"] for x in main)
                assert all(x["robot_descriptions"] == descriptions for x in main)
                assert all(x["images"] == images_sent for x in main[4:])
                assert all(x["allowed"] and x["model"] == "claude-haiku-5-5" for x in requests)
                for x in requests:
                    assert x["status"] == 200 and x["target"] == "https://api.anthropic.com/v1/messages"
                    assert x["upstream_model"] == x["model"] and x["events"][-1] == "message_stop"
                    assert x["effective"] in ({"max_tokens": 2048},
                                              {"max_tokens": 2048, "tool_choice": {"type": "auto"}})
                    assert x["cost_usd"] == 0 and x["estimated_usd"] == .0000035
                    assert x["usage"] == {"input_tokens": 10, "output_tokens": 5}
                if agent == "codex":
                    assert isolation["api_key_env"] == "CODEX_API_KEY"
                    assert len(requests) == len(tools) + 1 == 19
                    history = []
                    for i, x in enumerate(requests):
                        assert x["path"] == "/v1/responses" and x["translator"] == "CLIProxyAPI v8.1.23"
                        translators.add(x["translator_sha256"])
                        assert x["robot_descriptions"] == descriptions
                        assert x["history"] == history
                        assert x["message_roles"] == ["user"] + ["assistant", "user"] * i
                        assert x["responses_events"][-1] == "response.completed"
                        if i < len(tools):
                            name = "mcp__robot__" + tools[i]["params"]["name"]
                            assert x["fixture_action"] == name and name in x["translated_tools"]
                            assert "response.function_call_arguments.done" in x["responses_events"]
                            history.extend([["tool_use", name], ["tool_result", None]])
                        else:
                            assert not x["fixture_action"] and "response.output_text.done" in x["responses_events"]
                    for key in ("input_tokens", "output_tokens"):
                        assert cli[-1]["usage"][key] == sum(x["usage"][key] for x in requests)
                else:
                    assert all(x["path"].split("?")[0] == "/v1/messages" for x in requests)
            rows.append(dict(trial=d.name, tools=len(tools), blocked_probes=len(probes),
                             meter=accounting["meter"], mock_requests=sum(x["allowed"] for x in requests),
                             issued=[e["tick"] for e in events], ack_delays=[e["ack_ticks"] for e in events],
                             cleanup=events[-1]["cleanup_tick"], worker_pass=v["success"]))
    assert len(prompts) == len(inputs) == len(frozen) == len(translators) == 1
    return dict(offline=True, prompt=prompts.pop(), translator_sha256=translators.pop(), trials=rows, images=images, catalogs=catalogs,
                frozen=frozen.pop(), inputs=inputs.pop())


def verify_questions(root, summary):
    results = []
    for agent in ("claude", "opencode", "codex"):
        d = root / f"{agent}-panda"
        r = read(d/"run.json")
        assert not r["live"] and r["valid"] and not r["success"] and not r["interrupted"]
        assert r["outcome"] == "unanswered_question" and r["clarification_signal"] == "question"
        assert not r["calls"] and read(d/"verdict.json")["missed"] == [2, 3]
        assert read(d/"exit.json")["loc"] == "SG"
        assert digest(d/"prompt.json") == summary["prompt"] and digest(d/"frozen.json") == summary["frozen"]
        requests = read(d/"requests.json")
        assert all(x["fixture"] and not x["endpoint"] and x["cost_usd"] == 0 for x in requests)
        assert sum(bool(x["inbox"]) for x in requests) == 1
        assert all(x["prompt_present"] for x in requests if x["inbox"])
        results.append(dict(agent=agent, wall_s=r["wall_s"], outcome=r["outcome"], requests=len(requests)))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--questions", type=Path)
    if not __debug__:
        parser.error("Run without optimization so checks are enabled")
    args = parser.parse_args()
    summary = verify(args.root)
    if args.questions:
        summary["questions"] = verify_questions(args.questions, summary)
    print(json.dumps(summary, indent=2))
