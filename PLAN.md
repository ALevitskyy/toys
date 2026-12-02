# Toy generator: project plan

Status: 2026-12-01. Section 0 says what is built; the rest is the plan it follows.

## 0. Status

Decided: Bambu P1S with AMS (256 mm bed), youngest child 6 months, family use only, US rules, Latin and Cyrillic names.

| Milestone | State | Notes |
|---|---|---|
| M0 Skeleton | Done | |
| M1 First toy | Software done | **Nothing has been printed.** Clearances are defaults until you print `toys calibrate` |
| M2 LLM loop | Done, not measured | MCP server, sandbox. The 40-prompt evaluation in `eval/` has not been run |
| M3 Assembly | Mostly | AS1-AS5 done. AS6, AS7 and snap joints not built |
| M4 Video | Done | "Someone else builds it from the video" needs a person |
| M5 Blender | Done | Panel scripts were exercised headless through the same commands; the panel itself needs a human look |
| M6 Lean | Choking, plan and motion proved | T3 comes with T4 (surfaces). T5 and solids-from-surfaces are not formalised |
| M7 Free-form | Works on two designs | `designs/`: take-apart car and egg-and-cup |
| M8 UI | Done | `toys web`, local only |

Tested: 253 automated tests pass. In a sabotage audit (`scripts/mutation_audit.py`) each of 38 deliberate breakages of the checks is
caught. A first run missed four, including one in the line that computes the verdict; tests were added and those now fail as they should.

Templates built: interlocking discs, ring stacker, object permanence box, shape sorter, name puzzle.

### Added on 2026-12-01 and 02

| Piece | State | Notes |
|---|---|---|
| Gear name wall | Software done, nothing printed | 62 parts, ten themes, all pass every check. Mechanism checks ME1-ME8; Lean specs for balance under any infill, gear ratio, letter order, scenes, floor clearance at any angle, spools and filament budget |
| Filament economy | Done | Shell-model estimate (tested against the slicer), "would a cavity save anything", multi-colour slicing with purge, spool budget per colour |
| Critic loop | Done | `toy-critic` agent, rubric and growing lessons in `critic/`; six iterations saved in `gallery/` (git-ignored); `/critique`, `/gallery` |
| Design studio | Built, not tried with a live model | `toys studio`: page plus an agent run through the local `claude` command; tested with a stand-in command |
| Conversation records | Done | Stop hook writes `conversations/` (git-ignored); `toys record` |

Picked on 2026-12-02: round 6 Bauhaus and Ladybirds (the critic's top two). Looks frozen; the robustness rounds changed
only the mechanics:

| Piece | State | Notes |
|---|---|---|
| Slip clutch | Software done | Middle wheel = ring with V-notches + two-arm printed spring + flanged pinion; everything after it sized for its highest slip torque |
| Crank | Software done | Printed lying (layers along axle and arm); keyed gear with a round hub in a round bushing; arm under 5 mm in front of the caps |
| Retention | Software done | Caps lock (hook behind a lip; a latch released with a toothpick through a hole in the cap); snap pins; middle foot pinned from the back; beam pins removable from the back to change the name |
| Stability | Software done | End feet 250 mm plus snap-locked skis reaching 24 cm forward; Lean proves 10 N forward / 7 N back or sideways at the top edge does not tip it |
| Turn checker | Done | `chkTurn` in the Lean motion checker: cap seating turns proved collision-free |
| Robustness bounds | Done | `robust.py`, `profiles/materials.toml`: ASTM 3-8 loads, clutch window, fits under 0.075 mm print error, retention in six directions; Lean `AtMost`/`AtLeast`/`KeepsGap`/`AllHeld`/`PlanBuilds`/`PrintedOnly` |
| Engineering inspection | Done twice | Inspector agent on renders and cut-away sections (`toys.sections`); second pass: "sign off with fixes" |

Open, for a print: the clutch window is narrow and rests on an estimated running torque (measure it on the first print);
a pull at the top above about 12 N forward (8 N back) still tips it; open gear meshes are pinch points (the clutch limits
the force); SF4 still reports square edges on the frame and feet. Nothing printed yet.
Not built from the roadmap: knobbed cylinders, gear board, map puzzle.
Checks not built: SF7 (cup seal), SF9 (strength), AS6, AS7, PR9; ASTM F963 clauses listed in every report.

### What a 6-month-old changes

- The discs and the stacker are the only templates offered from 6 months; the others state a later age.
- Babies mouth everything. Printed layers trap saliva and bacteria, and makers of filament advise against printed
  [teethers and toys for prolonged mouthing](https://wiki.polymaker.com/polymaker-products/more-about-our-products/safety-in-3d-printing/child-and-toy-safety).
  Treat these as supervised toys, wash them, and retire them early. PETG is sliced by default because PLA is brittle.
- The harshest federal abuse test applies (10 drops from 1.37 m); every report lists it.
- No rattle: 16 CFR 1510 has its own fixture, whose dimensions are only in a drawing we could not read.

## 1. Goal and verdict

Turn a description, or a template plus a few parameters such as a child's name, into a set of
3D-printable parts that has been checked for printability, assemblability and toy-safety geometry,
together with an assembly video. The model can be opened and edited in Blender and handed back to the LLM.

**It is doable.** How confident we can be varies by piece:

| Piece | Verdict | Why |
|---|---|---|
| Template + parameters → CAD | Solid | Ran in the spike |
| Choking-hazard geometry check | Solid | Ran in the spike, and can be made a machine-checked proof |
| Assemblability check, rigid parts | Solid | Ran in the spike |
| Printability | Solid | Geometry rules plus a real slicer run. A test print still has the last word |
| Multi-colour, multi-part output | Solid, fiddly | Works, but the Bambu CLI crashes on some inputs |
| Assembly video | Solid | Headless Blender rendered one in the spike |
| Blender edits back to the LLM | Good, with one limit | Sculpted mesh edits cannot become clean CAD automatically (section 8) |
| Free-form description → new toy | Medium | LLMs do write CAD code, but need check-and-repair loops and human review |
| Lean proofs | Medium | Realistic for a narrow set of geometric claims (section 7) |
| Snap-fit flex and breakage strength | Weak | Needs calibrated rules and physical tests; we will not claim proof |

**First-phase scope:** every part is 3D printed. No screws, magnets, electronics, string, glue or fabric.

## 2. What the spike established

Run on this machine (Windows 11, RTX 3090, Python 3.12, build123d 0.13 / OpenCascade 8, Blender 5.1,
Bambu Studio 2.9). Test toy: a board with pockets for the letters M-I-L-A, each letter a separate part and colour.

| Question | Result |
|---|---|
| Does the CAD stack install and run on Windows? | Yes. Letters and pocketed board generate in about 1 s; meshes are watertight |
| Choking check | At 40 mm tall, **I and L are flagged and M and A pass**. At 60 mm all four pass. Under 0.1 s per part |
| Is that check trustworthy? | 150 random boxes and cylinders: 86 certified, 0 contradicted by brute-force sampling; 53 flagged and 11 undecided (treated as hazard) |
| Assemblability | Each letter lifts out vertically and is blocked sideways. Clearance measured at 0.25 mm, as designed |
| Negative control | A T-shaped peg sealed in a T-shaped cavity: no exit in any of 26 directions |
| Blender round trip | Part IDs survive save and reload. Stretching the board by 10 mm was recovered as exactly +27,400 mm³ |
| Video | 45-frame H.264 clip; whole Blender run about 6 s. The fixed camera cropped a part, so auto-framing is needed |
| Slicing | Headless Bambu slicing works in one and two colours. Our 3MF loads and slices in one colour |
| Bed-size control | The 274 mm board is rejected on an A1 (256 mm bed) |

Lessons that shaped the design:

1. **The thinnest letter sets the minimum size.** "Is it big enough?" depends on the name typed. Templates must
   be checked per instance, never approved once.
2. **Names outgrow the bed.** Four 60 mm letters already do. Boards need to split into interlocking segments.
3. **My first choking check was wrong.** Its error bound was slightly too small. No test result changed
   when it was fixed, so testing would not have caught it. This is the best argument for using Lean here.
4. **The Bambu CLI is fragile.** Two multi-colour invocations crashed and one rejected our hand-written assembly list.
   Distinct filament profiles plus explicit `--load-filament-ids` worked. The cause of the crashes was not isolated.
   Profiles must be flattened first. Judge runs by `result.json`, because console output is empty.

Not tested: Lean, snap fits, colour-aware slicing of one combined 3MF, and any physical print.

## 3. Principles

1. **Check the exact mesh that gets printed.** Parts may come from a template, LLM code or Blender;
   all end as triangle meshes, so one set of checks covers everything.
2. **The LLM proposes, deterministic code decides.** The LLM cannot edit thresholds, safety profiles or checks.
3. **Every claim states its strength.** See the levels below; the report never blurs them.
4. **Unknown means fail** for safety checks.
5. **Parameters first.** Template + parameters is the default; free-form code is used when no template fits.

| Level | Meaning | Example |
|---|---|---|
| **P** Proven | A certificate was accepted by a Lean-verified checker, for the exact mesh | Part cannot fit in the small-parts cylinder |
| **C** Computed | Deterministic algorithm with known error bounds | Minimum clearance 0.25 mm |
| **S** Simulated | Depends on a model or slicer | Slices without errors, no supports needed |
| **H** Heuristic | Rule of thumb, or LLM visual judgement | "Looks like a giraffe" |
| **T** Tested | A person printed it and ran the physical procedure | Survived the drop test |

## 4. Architecture

```
 description / template / photo / Blender edit
                    |
             LLM (via MCP tools) <-----------------------------+
                    |                                          |
        ToySpec (what is wanted)                               |
                    |                                          |
     template params  or  build123d code (sandboxed)           |
                    |                                          | structured
        Assembly (parts, poses, joints, colours, steps)        | failures
                    |                                          | + renders
   +----------------+-----------------+                        |
   |                |                 |                        |
 print checks   safety checks   assembly checks --> Report ----+
   |                |                 |                |
 slicer         certificates     step sequence      (all pass)
                    |                 |                |
              Lean checker      Blender video     3MF per plate, STEP, .blend, PDF
```

### Stack

| Concern | Choice | Reason |
|---|---|---|
| Language | Python 3.12, `uv` | Best supported by the CAD libraries here |
| CAD | build123d (OpenCascade underneath) | Readable for LLMs; drop to OpenCascade only when needed |
| Mesh operations | manifold3d, trimesh | Robust booleans and minimum-gap queries |
| Data models | Pydantic v2 → JSON Schema | One definition for files, tools and LLM structured output |
| LLM access | Local **MCP server**, driven by Claude Code | Usable from VS Code at once; no API app to build first |
| Standalone app (later) | Anthropic SDK, `claude-opus-5-5`, same tools | Only when there is a UI for non-developers |
| Blender | 5.1 headless for rendering, plus an add-on | Pin one version; scripts differ across versions |
| Slicer | Bambu Studio CLI behind an adapter | Already installed; allows PrusaSlicer or OrcaSlicer as backup |
| 3MF | lib3mf | Standard, carries colours |
| Proof | Lean 4 via elan | Only for the certificate checker |
| Video | Blender + ffmpeg | Installed |
| Tests | pytest, hypothesis | Property tests suit geometry well |
| Fonts | Andika or Noto Sans (open licence) | Legible for early readers, Latin and Cyrillic. The spike used Arial, which we should not ship |

Existing work to evaluate before writing our own:
[build123d-mcp](https://pypi.org/project/build123d-mcp/) (Apache-2.0; CAD session, rendering, measurement) and
[Assemble Them All](https://github.com/yunshengtian/assemble-them-all) (MIT; physics-based assembly planning;
its dataset has separate terms).

### Repository layout

```
src/toys/
  models/      ToySpec, Assembly, Report, Certificate, EditDiff
  templates/   one package per toy
  joints/      vetted joint library: peg, dovetail, snap, axle, pocket
  cad/         sandboxed execution, tessellation, STEP/3MF/STL export
  checks/      print/  safety/  assembly/  pedagogy/
  profiles/    printers, filaments, safety (YAML, read-only to the LLM)
  slicers/     bambu.py, prusa.py
  blender/     bridge, video renderer, add-on
  llm/         MCP server, prompts, repair loop
  cli.py
lean/          certificate checker and proofs
ideas/         source catalogue (metadata and notes only)
tests/         including deliberately bad toys
out/           generated, git-ignored
```

## 5. Interfaces

These are the contracts. Freeze them in M0, so later pieces can be built independently.

```python
class ToySpec:                      # intent; written by the user or LLM
    template: str | None            # None = free-form
    params: dict                    # validated against the template's schema
    description: str
    age_months: tuple[int, int]     # e.g. (18, 36); selects safety rules
    safety_profile: str             # "us-u3", "eu-u3", "household-u3"
    printer: str; filaments: list[str]
    requirements: list[Requirement] # e.g. "only piece i fits hole i"

class Template(Protocol):
    id: str
    Params: type[BaseModel]         # ranges, units and help text drive UI and LLM
    def build(self, p: Params, ctx: BuildContext) -> Assembly: ...
    def requirements(self, p: Params) -> list[Requirement]: ...

class Part:
    id: str; mesh: MeshRef          # content hash of the exact printed mesh
    source: "brep" | "mesh"; step: Path | None
    colour: str; print_orientation: Rotation; quantity: int

class Joint:
    a: str; b: str
    kind: "loose" | "press" | "snap" | "axle" | "slide" | "print_in_place"
    insertion_axis: Vec3; clearance_mm: float
    permanence: "child_removable" | "adult_removable" | "permanent"

class Step:
    part_ids: list[str]             # one part or a subassembly
    onto: list[str]
    path: list[Pose]                # piecewise-linear insertion path
    hint: str                       # caption for the video

class Assembly:
    parts: list[Part]; poses: dict[str, Pose]; joints: list[Joint]; steps: list[Step]

class CheckResult:
    check: str; subject: list[str]
    status: "pass" | "fail" | "unknown"
    level: "P" | "C" | "S" | "H" | "T"
    measured: float | None; limit: float | None
    location: Vec3 | None           # so the LLM and Blender can point at it
    explanation: str; suggestion: str | None
    certificate: CertificateRef | None

class Report:
    assembly_hash: str; profile_hash: str   # a report is void if either changes
    results: list[CheckResult]; verdict: str
```

**MCP tools:** `list_templates`, `describe_template`, `build_from_template`, `build_from_code`, `run_checks`,
`render`, `measure`, `section_view`, `plan_assembly`, `import_blender_edit`, `render_video`, `slice`, `export_bundle`.

**CLI:**

```
toys new name-puzzle --set name=MILA --age 18-36 --printer a1
toys check out/mila            toys blender out/mila
toys import out/mila           toys video out/mila
toys export out/mila
```

**Sandbox:** free-form code is LLM output and is treated as untrusted. It runs in a separate process with a timeout,
a memory cap, no network and an allow-list of imports. An import allow-list alone is not a security boundary in
Python, so process isolation (WSL, already installed, or a container) carries the weight.

## 6. Specifications and checks

A specification is a list of checks with limits, stored in a versioned profile.

### 6.1 Printability

| Id | Check | Level |
|---|---|---|
| PR1 | Watertight, consistently oriented, no self-intersections, one solid per part | C → P |
| PR2 | Fits the bed in its print orientation | C |
| PR3 | Minimum wall and feature thickness (default 1.2 mm structural) | C |
| PR4 | Overhang and bridge limits; no supports inside closed or moving areas | C |
| PR5 | Bed contact area and tipping stability | C |
| PR6 | Clearance per joint kind within the calibrated range | C |
| PR7 | Minimum readable text stroke and emboss depth | C |
| PR8 | Slices without errors; time, grams, supports, filament changes | S |
| PR9 | Layer orientation is not the weak direction under the expected load | H |

Clearances come from a **calibration print** (M1), not from defaults. They differ by printer and filament.

### 6.2 Safety

| Id | Check | Basis | Level |
|---|---|---|---|
| SF1 | No loose or child-removable part fits the small-parts cylinder | 31.7 mm diameter, 25.4–57.1 mm slanted depth | **P** |
| SF2 | No ball passes a 44.4 mm hole | 16 CFR 1500.18(a)(17) | **P** |
| SF3 | Every reachable *partial* assembly also passes SF1 and SF2 | Our rule | P / C |
| SF4 | Edge and corner radii | Our rule, default 1 mm | C |
| SF5 | No sharp points or thin protruding pins | Our rule | C |
| SF6 | Holes and gaps avoid finger-trap sizes | Limits to be taken from the standards | C |
| SF7 | No enclosed cup shape that could seal over a mouth | Limits to be taken from the standards | C |
| SF8 | No magnets, batteries, cords or loose metal | By scope | C |
| SF9 | Permanent joints survive the abuse loads | Table below | H, then T |

How SF1 works: a part fits a convex container if and only if its convex hull does. We relax the slanted
cylinder to a full 31.75 × 57.15 mm cylinder (anything that cannot fit the larger shape cannot fit the smaller) and
search all axis directions, recording for each region why the part cannot fit. That record is the certificate.
A configurable margin allows for print error.

Physical abuse targets for SF9, read from [16 CFR 1500.51](https://www.law.cornell.edu/cfr/text/16/1500.51)
and [1500.52](https://www.law.cornell.edu/cfr/text/16/1500.52):

| | Up to 18 months | 18–36 months |
|---|---|---|
| Drop | 10 × from 1.37 m | 4 × from 0.92 m |
| Torque | 2 in·lbf (0.23 N·m) | 3 in·lbf (0.34 N·m) |
| Tension | 10 lbf (44.5 N) | 15 lbf (66.7 N) |
| Compression | 20 lbf (89 N) | 25 lbf (111 N) |

**What "no choking hazard" can mean.** The software can prove that an *intact* part is too large. It cannot prove that a
printed part will not snap along a layer line and produce a small piece. SF1 therefore always ships
with a printable physical-test checklist covering SF9, and no toy is labelled safe on geometry alone. The federal small-parts rule
covers toys for [under 3 years](https://www.law.cornell.edu/cfr/text/16/1501.2); we apply it to every toy by default.

This is design assistance, not certification. **Selling or distributing** toys brings legal testing and labelling duties (US CPSIA; EU toy
rules, where [Regulation 2025/2509](https://www.cps.bureauveritas.com/newsroom/eu-toy-safety-regulation-20252509-published)
applies fully from 1 August 2030). EN 71-1 and ASTM F963 are paid documents; an `eu-u3` profile needs the actual text before it can claim anything.

### 6.3 Assemblability

Yes, this can be a checkable specification. An assembly with steps 1…n is **assemblable** when:

| Id | Condition | Level |
|---|---|---|
| AS1 | **Disjoint:** in the final pose no two parts overlap; gaps match each joint's range | C → P |
| AS2 | **Complete:** every part appears in exactly one step and the order has no cycles | P (simple replay) |
| AS3 | **Reachable:** along each step's path, the moving part never hits what is already placed | C → P |
| AS4 | **Stable:** after each step, placed parts stay put under gravity or are held by a joint | S |
| AS5 | **Retained:** parts meant to stay cannot leave, except along a joint's declared release path | C |
| AS6 | **Doable:** at most two hands, graspable part, insertion force within reach | H |
| AS7 | **Unambiguous:** a part cannot be inserted wrongly, or a wrong insertion is harmless | C |
| AS8 | **Functional:** declared motion works over its whole range (wheel turns, gear meshes) | C |

Method: take the toy apart and reverse the result. Moving a part by less than its current minimum gap cannot cause a
collision, so stepping by the gap gives a continuous check with no tunnelling between frames.

Limits, stated in the report rather than hidden:

- **A found path is evidence; not finding one is not disproof.** The result is `unknown`, which blocks release.
  Rotating and multi-segment paths are added in M3.
- **Snap fits look impossible to a rigid checker.** Only vetted joints may flex. Each is modelled in its flexed shape
  with a strain limit and backed by a printed test coupon.
- **Press fits overlap on purpose.** They are declared in the joint and checked against a range instead of zero overlap.

### 6.4 Montessori checks

These reuse the same geometry engine and are what would set this project apart.

| Id | Check | Level |
|---|---|---|
| MO1 | **Control of error:** piece *i* enters hole *j* if and only if *i = j*, so the child can see the mistake | C; "fits" uses AS3, "does not fit" needs an SF1-style bound |
| MO2 | **Isolation of quality:** a series varies in exactly one dimension | C |
| MO3 | **Graded steps:** differences are even, and at least a chosen minimum | C |
| MO4 | **Graspable:** knob size suits the age band | C |
| MO5 | Simple, realistic, uncluttered look | H |

## 7. Verification: Lean, a model checker, or a solver?

Use each where it fits. The pattern throughout is **untrusted search, trusted check**: ordinary Python looks for a
certificate, and a small verified program decides whether to believe it. A bug in the search can only reject a good toy.

| Question | Right tool | Why |
|---|---|---|
| Can this part fit the choking cylinder, in any position? | **Lean** certificate | Infinitely many positions, so testing cannot settle it |
| Does anything collide along the assembly path? | **Lean** certificate | Continuous motion; same reason |
| Is the assembly order complete? Every partial assembly safe? | Lean, small enough to enumerate | A model checker (TLA+, NuSMV) would also do, but adds a tool for a problem with few states |
| Wrong piece, wrong hole | Branch and bound with a proven bound | Level C today; same certificate idea would reach P |
| Printable? | Layer-by-layer induction | Each layer rests on the one below. It *is* a transition system, checked directly at level C |
| Interacting mechanisms (latches, locks, sequential puzzles) | **Model checker** | Discrete states and unlocking orders; worth adding when such toys exist |
| Parameter feasibility ("is any size legal?") | **SMT solver** | Good at finding a value or a counterexample |
| Strength, adhesion, hygiene | None of these | Physics and chemistry: test it |

**Measured comparison** on the real choking problem (exact arithmetic, Z3 against the certificate search):

| Part | Z3 | Certificate search |
|---|---|---|
| Letters with straight edges | usually under 1 s; one took 17 s | under 0.1 s |
| O and S (curved) | no answer after 50 s | 0.03 s |
| Can a separate program check the answer? | Not in the form we used it | Yes, by the Lean kernel |

Can safety standards be encoded? The geometric ones, yes: the small-parts cylinder is encoded exactly, slant included
(`lean/ToyCert.lean`, a six-line definition a person can compare with the regulation). Performance tests such as drop,
torque and tension cannot be, short of a validated physical model.

What is proved (no `sorry`; axioms only `propext`, `Classical.choice`, `Quot.sound`):

| Theorem | File | Says | Trusts |
|---|---|---|---|
| `check_sound` | ToyCert.lean | Certificate accepted ⇒ no rotation, reflection or translation puts the part in the cylinder | Lean kernel |
| `chk_sound` | Motion.lean | Certificate accepted ⇒ during the whole straight motion no point of one surface touches the other | Kernel for the theorem, compiler for running it |
| `plan_complete` | per toy | Every part is placed exactly once | Lean kernel |

Parts are certified 3% smaller than drawn, so an undersized print is still covered. Each connected body is certified
separately: the letter Ї has two loose dots that a whole-part check would have waved through.

Not proved: that surfaces which never touch imply solids that never overlap (standard topology, not formalised); that the
mesh Lean saw is the one printed (the file is hashed, the printer is not); anything about material.

## 8. Blender round trip

`toys blender` opens a `.blend` with one object per part, carrying part ID, parameters and mesh hash. The add-on adds a panel
with parameter sliders, *Rebuild*, *Run checks* (failures highlighted in place) and *Send to LLM*.

| What you change | How it returns | Lossless? |
|---|---|---|
| A slider in the panel | Parameter change, rebuilt from CAD | Yes |
| Move or rotate a part | Pose update | Yes |
| Colour or name | Metadata update | Yes |
| Vertices, sculpting, modifiers | Added and removed volumes, location, before/after renders | See below |

For mesh edits there are two outcomes, and you pick:

1. **Re-express:** the LLM changes parameters or code to reproduce your edit. Accepted only if the rebuilt part matches your mesh within tolerance, so it cannot quietly drop part of your change.
2. **Freeze:** your mesh becomes the part. All checks still apply, but that part is no longer parametric.

Edits are rejected with a reason if the mesh is not watertight, or if units or scale were changed by accident.

## 9. LLM workflow

1. **Interpret** request and any photo into a `ToySpec`; ask only if age or size is missing.
2. **Choose a lane:** template parameters, adapt a template, or free-form build123d code restricted to the joint library.
3. **Build → check → repair**, at most 6 rounds. Feedback is the structured `CheckResult` plus renders and section views.
4. **Visual review** against the request (level H).
5. **Stop honestly:** if checks still fail, return the best attempt with the failures listed. Never loosen a limit.

Evaluation set: 40 prompts (templates, tweaks, free-form, and 10 that *should* be refused or fail, such as "a 2 cm ball for a one-year-old").
Track first-pass rate, rounds to pass, wrong approvals (target: zero), cost and time. Published work supports the loop, for example
[CADSmith](https://arxiv.org/abs/2603.26512) and [CADTestBench](https://arxiv.org/abs/2605.07807), both without our toy-specific checks.

## 10. Ideas and sources

`ideas.py` searches Wikimedia Commons (pictures, scanned books) and GitHub (open-source parametric models) through their
public APIs, and records the licence of each entry. It downloads a file only on request and only under a licence that
allows reuse. Third-party code is a reference and is never run.

Best find: the **public-domain 1910s Montessori apparatus catalogue and manual**, which describe the original materials.

MakerWorld's [terms](https://makerworld.com/en/user-agreement) appear to prohibit robots and page-scraping, and it, Thingiverse's
developer pages and Printables' terms all refused automated reading, so none is visited. If you find a model there, send the
picture, or download the file yourself under its licence. Thingiverse has an API, but it needs a token you would create.

Avoid brand names, characters and distinctive commercial shapes; the mechanisms themselves are generic.

### Template roadmap

| # | Template | Personalised by | Exercises |
|---|---|---|---|
| 1 | Name puzzle tray | Name, font, colours | Text, pockets, choking check, board splitting |
| 2 | Graded ring stacker | Sizes, count, colours, name on base | Series, press fit, permanent post |
| 3 | Knobbed cylinders | Count, grading | Control of error (MO1–MO3) |
| 4 | Shape sorter box | Shapes, name | MO1, snap-on lid, retention |
| 5 | Ball drop box (balls above 44.4 mm) | Size, track | SF2, function |
| 6 | Gear board | Layout, tooth count | Axles, motion (AS8) |
| 7 | Pull-apart vehicle | Body, name | Full multi-part assembly, axles, wheels |
| 8 | Map or animal puzzle | Outline image | Free-form outlines, thin-feature checks |

## 11. Milestones

Effort is a rough guess in focused days with LLM help. Each milestone ends with something usable.

| M | Deliverable | Done when | Days |
|---|---|---|---|
| **M0** Skeleton | Repo, data models, CLI stub, CI, spike rewritten as tests | Models frozen; good and bad fixture toys in the test suite | 2–3 |
| **M1** First toy | Name puzzle, PR and SF1–SF2 checks, 3MF export, slicer adapter, calibration print | **You hold a printed puzzle with a real name**, and clearances are measured from it | 5–7 |
| **M2** LLM loop | MCP server, sandbox, templates 2–3, MO checks, evaluation set v1 | From Claude Code, a sentence gives a checked toy; zero wrong approvals | 5–8 |
| **M3** Assembly | Assembly model, joint library, AS1–AS8, sequence planner, templates 4 and 7 | 10 valid toys pass and 10 broken ones are all caught | 8–12 |
| **M4** Video | Step video with captions, auto-framing, exploded view, PDF instructions | Someone else builds a toy from the video alone | 4–6 |
| **M5** Blender | Add-on, edit import, re-express and freeze | All four edit kinds round-trip; bad edits rejected | 6–8 |
| **M6** Lean | T1, T2, T5, then T3/T4; certificate format | Reports show P-level SF1; corrupted certificates are rejected | 8–15 |
| **M7** Free-form | Description or photo to new toy, templates 5, 6 and 8 | At least 60% of free-form prompts pass within 6 rounds | 8–12 |
| **M8** UI | Local web app: pick, tweak, preview, download | A non-developer makes a toy | 6–10 |

M4, M5 and M6 are independent of one another once M3 is done (T1 and T5 need only M1). The first milestone worth showing anyone is M1; the first that matches your vision is M4.

## 12. Risks

| Risk | Response |
|---|---|
| A safety check has a bug | Adversarial fixtures, brute-force cross-checks, then Lean; unknown counts as fail |
| People over-trust "verified" | Levels in every report; physical checklist always attached |
| Printed clearances differ from CAD | Calibration print per printer and filament |
| Breakage along layer lines | Orientation rule, thick walls, physical tests; no proof claimed |
| Bambu CLI crashes | Adapter, retry, one plate per colour as fallback, second slicer |
| LLM games the checks (deletes the feature that fails) | Template requirements and visual review run beside the checks |
| OpenCascade boolean failures on odd text | Mesh validity gate, fallback fonts, property tests over many names |
| Lean takes too long | Off the critical path; level C is fully usable |
| Blender changes its API | Pin 5.1; keep the bridge thin |

## 13. Stretch goals

1. **Threads, screws, inserts:** printed threads first, then metal hardware as "bought parts".
2. **Non-printed parts:** wooden dowels, string, felt, magnets. Each reopens safety: cord length, magnet strength, small-part release.
3. **Electronics:** LEDs, sound, sealed battery boxes with screw-closed lids.
4. **Structural simulation** (FEM with layer anisotropy) to raise SF9 from H to S.
5. **Print in place** and flexible TPU parts.
6. **Photo of the finished print** compared with the model.
7. **Direct send to printer** with explicit confirmation each time.
8. **Curriculum mode:** propose the next toy by age and skill.
9. **Sharing or selling:** accounts, licence tracking and formal compliance testing.

## 14. What only you can do next

1. Print `toys calibrate`, find your snug and loose clearances, and pass them as parameters.
2. Print the interlocking discs first: two parts, about 1.3 hours in total, and the right age.
3. Run the physical tests in the report before the child gets anything.
4. Compare `SmallPartsCylinder` in `lean/ToyCert.lean` with Figure 1 of 16 CFR 1501.4. The proof is only as good as that definition.
