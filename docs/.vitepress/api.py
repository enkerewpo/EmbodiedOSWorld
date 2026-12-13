"""Generate SDK signatures and prose without importing the simulator."""
import ast
from pathlib import Path

docs = Path(__file__).resolve().parents[1]
package = docs.parent / "src" / "embodiedosworld"
lines = [
    "---\noutline: [2, 3]\neditLink: false\n---",
    "# Python API",
    "Use `Simulation` for in-process control after [installation](setup.md#more-examples). "
    "For an external system, use the [gRPC interface](interface.md).",
    """```python
from embodiedosworld.sdk import Simulation

with Simulation("panda") as sim:
    sim.step()
    rgb = sim.camera.render()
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


for module in ("sdk", "camera", "predicates"):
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
lines[2] = ("[安装](setup.md#more-examples)之后，在自己的 Python 程序里用 `Simulation` 控制仿真。"
            "外部系统请用 [gRPC 接口](interface.md)。下面的说明直接取自源代码，所以是英文。")
(docs / "zh" / "api.md").write_text("\n\n".join(lines).replace("](../src/", "](../../src/") + "\n", encoding="utf-8")
