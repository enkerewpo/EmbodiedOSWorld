# Contributing

Blocks, materials, models, scenes, tasks, faults, robots, trials, fixes and better explanations are all welcome. [Contribute](docs/contribute.md) explains everything, in [Chinese](docs/zh/contribute.md) too. In short:

1. **Make it.** Copy [`examples/blocks/wall_lamp`](examples/blocks/wall_lamp), or ask a coding agent to read [AGENTS.md](AGENTS.md).
2. **Check it** with `uv run python -m embodiedosworld.author block <name> --output out/<name>`. It must print `"ok": true`.
3. **Look** at the three pictures that it saves.
4. **Keep large files out of git.** Put them in a release of your own repository, on Hugging Face or in a public library, and list them in `block.json` with checksum and license. [The specification](docs/block-spec.md#assets) has the rules.
5. **Send a pull request** with the pictures.

You can also keep a block in your own repository. Others install it with `author add github.com/<you>/<repository>/<block>@<tag>`.

Looking for something to do? See [Help wanted](docs/roadmap.md#help-wanted).
