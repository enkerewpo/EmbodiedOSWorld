# Contribute

EmbodiedOSWorld is a library that grows with everyone who uses it. We keep the foundation small: how a thing is described, how it is checked and how it is scored. Streets, shops, machines, robots and tests come from all of us.

You do not need to be a 3D artist or a simulation expert. A coding agent can write a block from your description, and a check tells you whether it works.

## What you can bring

| If you have | Bring | Where it goes |
| --- | --- | --- |
| Ten minutes | A report of what went wrong, or a free model or material that others could use | [An issue](https://github.com/enkerewpo/EmbodiedOSWorld/issues/new/choose) |
| An evening | A block: a device, a piece of furniture, a shop | A pull request, or your own repository |
| A weekend | A place with a task in it, or a better version of an existing block | A pull request |
| A system to test | A trial with its recording, or an adapter | A pull request |
| A robot | Its model and controller | Open an issue first, so that we can plan it together |

Not sure what to make? The [roadmap](roadmap.md#help-wanted) lists what is missing, with a first step for each.

## From an idea to the library

1. **Ask your agent or write it yourself.** In a coding agent: “Read AGENTS.md. Make a revolving door that stops when somebody touches it.” By hand: copy [`examples/blocks/wall_lamp`](../examples/blocks/wall_lamp).
2. **Check it.** The check presses the buttons and compares the result with the promise. It has to say `"ok": true`.

   ```sh
   uv run python -m embodiedosworld.author \
     block revolving_door --output out/revolving_door
   ```

3. **Look at it.** The check saves three pictures. If it looks wrong to you, it looks wrong to everybody.
4. **Put large files somewhere lasting** and list them. See below.
5. **Send a pull request** with the pictures. The template asks for the rest.

A maintainer reviews it by running the same check, looking at the pictures and reading the code. You stay its author, by name, in `block.json`.

## Two ways to share

| | Here, in the library | In your own repository |
| --- | --- | --- |
| Good for | What many people need: doors, elevators, desks | Collections, special machines, large models |
| Others use it by | Writing its name in a scene | `author add github.com/you/blocks/kiosk@v1.0` |
| You decide | Together with the reviewers | Everything, also the license |
| People find it | In the [block table](blocks.md#the-blocks-that-come-with-it) | In [Blocks from the community](blocks.md#community), after a one-line pull request |

Both follow the same [specification](block-spec.md), so a block can move from one to the other.

## Where large files go

**Text goes into git. Models, textures and sounds do not.** Otherwise every clone would weigh gigabytes.

| Rule | Details |
| --- | --- |
| Put them | In a release of your GitHub repository, on Hugging Face, or use what [Poly Haven](https://polyhaven.com) already has |
| List them | In `block.json`, with address, SHA-256 checksum, license and author |
| Never | Replace a file at an address that is in use. Upload a new one beside it |
| Licenses | `CC0-1.0`, `CC-BY-4.0`, `Apache-2.0`, `MIT` or `BSD-3-Clause` for blocks in this repository |

After the merge we keep a copy of each file under its checksum, so your block survives if your address does not. [The specification](block-spec.md#assets) has the details.

## Find your way around the code

| Folder | What is in it |
| --- | --- |
| [`src/embodiedosworld`](../src/embodiedosworld) | What you import: `robot.py`, `sdk.py`, `camera.py`, `predicates.py`, and the commands `server` and `cli` |
| [`blocks/library`](../src/embodiedosworld/blocks/library) | The blocks, one folder each, sorted into buildings, street, furniture, objects, devices and industry |
| [`blocks`](../src/embodiedosworld/blocks) | What blocks are made of and how they run. [How a block works](inside-a-block.md#where-this-is-in-the-code) goes through the files |
| [`author`](../src/embodiedosworld/author) | The commands that check a scene or a block, try a solution and write a test |
| [`scenes`](../src/embodiedosworld/scenes) | Scene files, rooms, materials and the model that MuJoCo runs |
| [`robots`](../src/embodiedosworld/robots) | Robot data, grippers and the walking robot dog |
| [`rendering`](../src/embodiedosworld/rendering) | Pictures, baked light and export |
| [`episodes`](../src/embodiedosworld/episodes) | A scored run: devices, orders, faults, recording and verdict |
| [`agents`](../agents) | Trials with coding agents in a container |
| [`scripts`](../scripts) | Downloads, measurements, recordings and solved tasks. The package never imports from here |
| [`tests`](../tests) | Run them with `uv run pytest` |

`uvx ruff check` must pass.

## What a reviewer looks for

- **It works.** The check passes, and every button does what the sheet says.
- **It behaves like the real thing.** Parts move with motors and forces and never jump.
- **It is safe to run.** No network, no files written, no programs started.
- **It is free to share.** The license allows it, and no brand or protected design is copied.
- **It is small.** Few triangles, small pictures, little code.

Looks can improve later. A plain block that works is welcome.

## How we build this together

- **Blocks have owners.** Whoever adds a block is asked first when somebody wants to change it.
- **The format changes in the open.** A change to `block.v1` or `scene.v1` starts as an issue with an example. Existing scenes keep working, or the version number goes up.
- **Good work leads to a say.** After a few accepted contributions, you can review and merge in your area.
- **Results need evidence.** A claim about a system or a speed comes with the recording or the command that shows it.
- **Agents may write, people answer for it.** Read what your agent wrote before you send it.

Questions are welcome in an [issue](https://github.com/enkerewpo/EmbodiedOSWorld/issues), in English or Chinese.

## Change the simulator itself

Write the least code that solves the problem. Run `uv run pytest` and say in the pull request what you ran. Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/), for example `feat: add a revolving door`.

Pull requests are checked automatically: blocks are built and their buttons pressed, and the first episode runs on Linux and macOS.
