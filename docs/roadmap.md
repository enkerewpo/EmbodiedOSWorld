# Goal and roadmap

**The goal is one open world in which any robot system can be tested as a whole, indoors and outdoors, before it meets people.** Anyone can build a piece of it from small parts, with an agent's help, on an ordinary computer.

We lay the foundation and show one working example of each idea. The rest grows with the people who use it.

## Where we are

| Idea | Works today | Next |
| --- | --- | --- |
| **[Blocks](blocks.md)**: form, motion and logic in two small files | 64 blocks, from a cup to a whole building. A check presses their buttons | Hundreds, from many people |
| **One world, indoors and outdoors** | [Street, ramp, automatic door, elevator, third floor](scenes.md#street-and-office) in one run | A district with shops, a station and a hospital |
| **[Outdoor positioning](positioning.md)** | GPS, Galileo and BeiDou with RTK, blocked by buildings | Reflections and interference by direction |
| **Things go wrong** | [Changing orders, and faults](events.md) of cameras, arm, gripper, wheels, odometry and satellites | Faults of doors, elevators and networks |
| **[Scoring](tasks.md)** | Goals in BDDL and rules, checked every millisecond | Tasks that last an hour and cross several buildings |
| **[Any system can connect](connect.md)** | Programs, MCP, shell, gRPC, [ROS 2](ros2.md). Claude Code, Codex, OpenCode and Robonix have driven robots | Full trials of more systems, VLN and VLA models |
| **Agents build the tests** | [Rooms and tasks](author.md) from one sentence, blocks from a description | Whole districts from a map or a photograph |

## Help wanted {#help-wanted}

Nothing in this table is supported yet. Take one, open an issue so that nobody does it twice, and [start](contribute.md).

| Area | What is missing | A good first step | Size |
| --- | --- | --- | :---: |
| Devices | Revolving door, reception kiosk, till, printer, charging dock, light switch, thermostat | Copy the [wall lamp](../examples/blocks/wall_lamp) and change it | S |
| Places | Shop, station, clinic, warehouse, parking lot, school | Arrange existing blocks in one scene | S |
| Better looks | Most devices have simple shapes | Rework one and keep its buttons and state | S |
| Weather and light | Rain, fog, night, the sun at a given hour | Night on the street | M |
| Industry | Forklift, machine tool, robot cell, loading dock | A machine with a door, a cycle and an alarm | M |
| People | Pedestrians, colleagues and customers who walk, wait and talk | One person who crosses when the light is green | L |
| Traffic | Cars and bicycles that obey the signals | One car that stops at red | M |
| Wild ground | Hills, golf courses, gravel, grass and mud | A block that makes a height field | M |
| Robots that climb | [Go2](robots.md#unitree-go2) climbs stairs. Add robots with wheels on their legs | One [driver](hardware.md#add-a-robot) behind the existing interface | L |
| Satellite signals | Reflections from façades | Extend [`gnss.py`](../src/embodiedosworld/gnss.py) | M |
| VLN and VLA models | An adapter for each common model and data set | Follow a route through the office from one sentence | M |
| More systems | Full trials of those that have only been connected so far | Run [one trial](agent-trials.md) and share the recording | S |

S is an evening, M a weekend or two, L a project.

## How it grows

1. **Now: the foundation.** The block and scene formats, the checks, the street and the first devices. These stay small and stable.
2. **Then: the library.** Blocks and places from the community, each with an owner, pictures and a check that runs on every change.
3. **Then: the test.** A public set of long tasks across streets and buildings, with the same surprises for everyone, and results that anybody can replay.

There are no dates, because the second step depends on how many people join. [Contribute](contribute.md) tells you how.

## Where different systems plug in

| You want to test | It gets | It answers with |
| --- | --- | --- |
| A coding agent | A task in words, a shell, the camera and robot tools | Programs and commands |
| An agentic operating system | Orders that change, sensor streams, faults | Commands over gRPC or MCP |
| A language or vision model | Pictures and a list of tools | Tool calls |
| A navigation model (VLN) | Camera pictures, odometry, satellite position | Base speed or a goal pose |
| A manipulation model (VLA) | Camera pictures and joint angles | Joint or gripper targets |

The first three have been run. For the last two the interface exists, but no public model has been tried through it yet.
