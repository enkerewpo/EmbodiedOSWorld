"""Generate SDK signatures and prose without importing the simulator."""
import ast
from pathlib import Path

docs = Path(__file__).resolve().parents[1]
package = docs.parent / "src" / "embodiedosworld"
lines = [
    "---\noutline: [2, 3]\neditLink: false\n---",
    "# Python API",
    "`Robot` is what an agent's program uses, in [your own simulation or in a trial](agents.md#write-a-program). "
    "`Simulation` gives you the whole world behind it, for tests, training and scripted demonstrations. "
    "Both need the [installation](setup.md#more-examples). A system in another language uses the "
    "[gRPC interface](interface.md). [The code and its interfaces](code.md) compares them.",
    """```python
from embodiedosworld import Robot, Simulation

with Robot("panda") as robot:
    picture = robot.camera.capture()

with Simulation("panda") as sim:
    sim.step(100)
    picture = sim.camera.capture()
```""",
]


def signature(node):
    args = node.args
    if args.args and args.args[0].arg in ("self", "cls"):
        args.args.pop(0)
    return f"({ast.unparse(args)})"


def describe(node):
    if text := ast.get_docstring(node):
        lines.append(text)


for module in ("robot", "interfaces", "simulation", "camera", "predicates"):
    path = package / f"{module}.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    lines.append(f"## embodiedosworld.{module}")
    describe(tree)
    for obj in tree.body:
        if not isinstance(obj, (ast.ClassDef, ast.FunctionDef)) or obj.name.startswith("_"):
            continue
        methods = [m for m in obj.body if isinstance(m, ast.FunctionDef)]
        init = next((m for m in methods if m.name == "__init__"), None)
        call = init if isinstance(obj, ast.ClassDef) else obj
        lines.append(f"### {obj.name}")
        lines.append(f"`{obj.name}{signature(call) if call else ''}`")
        describe(obj)
        for method in methods:
            if method.name.startswith("_"):
                continue
            prop = any(isinstance(d, ast.Name) and d.id == "property" for d in method.decorator_list)
            suffix = "" if prop else signature(method)
            lines.append(f"**`{obj.name}.{method.name}{suffix}`**")
            describe(method)
    lines.append(f"[View {path.name}](../src/embodiedosworld/{path.name})")

lines.append("[Edit this page on GitHub](https://github.com/enkerewpo/EmbodiedOSWorld/edit/main/docs/.vitepress/api.py)")
(docs / "api.md").write_text("\n\n".join(lines) + "\n", encoding="utf-8")

# The docstrings stay English. Only the introduction changes.
lines[2] = ("智能体的程序用 `Robot`，在[自己的仿真里或正式测试中](agents.md#write-a-program)都一样。"
            "`Simulation` 提供背后的整个世界，用于测试、训练和脚本演示。两者都要先[安装](setup.md#more-examples)。"
            "其他语言的系统请用 [gRPC 接口](interface.md)。几种接口的区别见[代码和接口](code.md)。下面的说明直接取自源代码，所以是英文。")
(docs / "zh" / "api.md").write_text("\n\n".join(lines).replace("](../src/", "](../../src/") + "\n", encoding="utf-8")
