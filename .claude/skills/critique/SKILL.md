---
name: critique
description: Run the quality-control loop on a toy design - save a version, let the toy-critic agent rate it, improve, repeat until improvements are marginal. Use when the user asks to critique, rate, review, polish or improve a design, or says /critique.
---

# Critic loop

1. **Save a version**: `uv run toys gallery add <project> <design> --template T --set k=v ... --label "..."`. It renders the standard
   pictures (start, middle, name, caterpillar, close-ups, back, a video), runs the checks and writes the dossier.
2. **Critic**: launch the `toy-critic` agent (if that type is not loaded, a general-purpose agent told to follow
   `.claude/agents/toy-critic.md` exactly) with only the dossier path. A fresh agent every time, and never tell it what you
   changed or hope for. For close calls use two critics and average.
3. Save its JSON: `uv run toys gallery critique <version> <file.json>`.
4. **Improve**: fix blockers and majors first, then the highest gain per effort. A check that fails outranks any opinion.
   Disagree with the critic when it contradicts the user, and say so.
5. **Learn**: add its `new_lessons` to `critic/lessons.md` if they are general, not already there, and you agree. Remove lessons
   that proved wrong. If a machine check or the user finds something the critic missed, add that as a lesson too.
6. Repeat with the next iteration number until the best design has no blocker or major issue and `remaining_gain` is below about
   0.5, or two rounds in a row gained less than 0.2. Commit after every iteration.
