# toys

Generate customizable 3D-printable toys, verify them, and print them.

- Five templates that take a name in Latin or Cyrillic: interlocking discs (6 months and up), ring stacker (6), object
  permanence box (8), shape sorter (12), name puzzle (18).
- Every toy is checked for printability, choking hazard and assemblability. Choking and assembly claims are
  **proved in Lean**; everything else states how strongly it is known.
- Output: STL, STEP (CAD parts, without lettering), coloured 3MF, sliced files for a Bambu P1S, a Blender file, an
  assembly video and PDF instructions.
- Free-form designs written by an LLM run in an isolated sandbox and face the same checks.

**A proof here is about the intact geometry. Nothing in this project shows that a print will not break, or that a filament
is fit for a baby's mouth.** Every report ends with physical tests to do before a child gets the toy.

## Use

```
uv sync
uv run toys list                                  # templates and parameters
uv run toys new name-puzzle --name Isabel         # build, prove, slice, render -> out/name-puzzle-isabel/
uv run toys new ring-stacker --name Ізабель --set rings=5 --set step=10
uv run toys all --name Isabel                     # all five
uv run toys calibrate                             # print this first, to measure your printer's clearances
uv run toys web                                   # local page at http://127.0.0.1:8765
uv run toys design designs/take_apart_car.py      # free-form design, in the sandbox
```

`--quick` skips Lean, slicing and rendering. Results are in `out/<toy>/`: start with `report.md`.

**Names.** Letters the bundled font can draw, Latin or Cyrillic, accents included. Engraved names (stacker, box, sorter)
may also contain spaces, hyphens and apostrophes, and shrink to fit; if they would become illegible (capitals under
7 mm) you get an error saying how many letters fit. The puzzle takes up to 12 letters and splits into several boards.

**Blender.** `uv run toys blender <toy>` opens Blender 5.1 with a *Toys* tab in the side panel (press N): sliders,
*Run checks*, *Prepare for the LLM*, *Keep my mesh*. Nothing is installed into Blender.

**LLM.** `.mcp.json` registers the MCP server, so Claude Code opened in this folder can use it: ask for a toy in plain words.

## Gear name wall

`gear-name-wall` is a 49 cm machine: one crank turn per letter, three scenes on turning prisms (patterns, the name, a
caterpillar), ten visual themes (`--set theme=night`). Beyond the usual checks it gets:

| Check | What | Level |
|---|---|---|
| ME1 | drive and lock, gear teeth: never touching over a whole turn, with steps small enough that nothing in between can touch | C |
| ME2 | all parts at 144 positions of the machine | S |
| ME3 | every letter is either driven or blocked at every gear angle | S |
| ME5, SP1 | stands on a 15 degree slope whatever the infill of each part | C, P |
| ME8, SP5 | nothing that turns comes nearer the floor than 5 mm (knob 22 mm, for knuckles), at any angle | C, P |
| SP2-SP4 | gear ratio, letters strictly in order, every round ends with one whole scene | P |
| SP6-SP7 | at most 4 colours per print, all owned; filament per colour within the spools in `profiles/workshop.toml` | P |
| EC1-EC5 | grams, whether a cavity would save anything, purge waste, spools, print time (multi-colour slicing) | S |

## Designing with critique

- `toys gallery list | best | show | compare | pick | build | page` browses saved versions in `gallery/` (git-ignored).
  In Claude Code: `/gallery`. Picks are logged in `critic/calibration.jsonl` to calibrate the critic against your taste.
- `/critique` runs the loop: save a version with pictures, a video and full checks; the `toy-critic` agent
  (`.claude/agents/toy-critic.md`, rubric and lessons in `critic/`) rates it; improve; repeat. The critic's lessons grow
  with every design, and lessons that a machine can check become checks.
- `toys studio <name>` opens a local design page where an agent (the `claude` command, using your plan) asks questions,
  shows rendered options and reacts to answers. `--agent none` lets a Claude Code session drive it instead.
- Conversations are recorded for later study of how preferences are elicited: `conversations/` (git-ignored), written by a
  Stop hook in `.claude/settings.local.json`; `toys record` lists them.

## Reading a report

| Level | Meaning |
|---|---|
| P | Proven: accepted by Lean for the exact mesh that is printed |
| C | Computed by a deterministic algorithm |
| S | Simulated (slicer, gravity model) |
| H | Heuristic |
| T | Tested physically, by you |

## One-time setup

| Needed for | What |
|---|---|
| Everything | [uv](https://docs.astral.sh/uv/) |
| Video, round trip | Blender 5.1 and ffmpeg (`TOYS_BLENDER` overrides the path) |
| Slicing | Bambu Studio (`BAMBU_STUDIO` overrides the path) |
| Proofs | Lean via elan, in `.tools/elan` or on PATH; then `lake exe cache get && lake build && lake build motioncheck` in `lean/` |
| Free-form designs | WSL with bubblewrap; run `scripts/setup_sandbox.sh` inside WSL (`TOYS_WSL_DISTRO` names the distro) |

Missing tools are skipped: without Lean, results stay at level C. Without the sandbox, free-form code is refused, never run unprotected.

## Tests

```
uv run pytest -n 8                                # about 5 minutes with Blender, Lean and the sandbox
uv run python scripts/mutation_audit.py           # sabotages each check in turn; every sabotage must be caught
```

## Licences

Lettering uses [Andika](assets/fonts/OFL.txt) (SIL Open Font License). `ideas/catalogue.json` lists reference material with
its licence; no third-party model or picture is part of this repository.
