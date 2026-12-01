"""Saved design versions, their critiques, and the user's pick.

gallery/<project>/<iteration>/<design>/
    version.json   template, parameters, commit, time, label
    *.png, running.mp4, sheet.png
    facts.json     measurements and check results
    brief.md       what the critic is told about the user's wishes
    critique*.json one per critic run
Nothing here is ever overwritten: a new idea is a new iteration.
"""
from __future__ import annotations

import json
import statistics
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from . import ROOT

HOME = ROOT / "gallery"
CALIBRATION = ROOT / "critic" / "calibration.jsonl"
WEIGHTS = {"look": 0.28, "coherence": 0.14, "child": 0.20, "practical": 0.18, "build": 0.12, "economy": 0.08}


def commit() -> str:
    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    dirty = subprocess.run(["git", "status", "--porcelain", "src"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return r.stdout.strip() + ("+changes" if dirty else "")


def folder(project: str, iteration: int, design: str) -> Path:
    from .pipeline import safe_slug
    return HOME / safe_slug(project) / f"i{iteration:02d}" / safe_slug(design)


def save(project: str, iteration: int, design: str, template: str, params: dict, label: str, facts: dict, brief: str) -> Path:
    d = folder(project, iteration, design)
    if (d / "version.json").exists():
        raise ValueError(f"{d} exists; versions are never overwritten, use the next iteration number")
    d.mkdir(parents=True, exist_ok=True)
    (d / "version.json").write_text(json.dumps({"project": project, "iteration": iteration, "design": design, "label": label,
                                                "template": template, "params": params, "commit": commit(),
                                                "time": datetime.now(timezone.utc).isoformat(timespec="seconds")}, indent=1, ensure_ascii=False), encoding="utf8")
    (d / "facts.json").write_text(json.dumps(facts, indent=1, ensure_ascii=False), encoding="utf8")
    (d / "brief.md").write_text(brief, encoding="utf8")
    return d


def overall(c: dict) -> float:
    s = sum(w * float(c["scores"][k]) for k, w in WEIGHTS.items())
    return round(min(s, 4.0) if any(i["severity"] == "blocker" for i in c["issues"]) else s, 2)


def validate(c: dict) -> list[str]:
    """Problems that make a critique unusable."""
    bad = [f"missing {k}" for k in ("first_impression", "scores", "issues", "best_next_step", "remaining_gain", "new_lessons") if k not in c]
    if bad:
        return bad
    bad += [f"score {k} missing or out of range" for k in WEIGHTS if not (isinstance(c["scores"].get(k), (int, float)) and 0 <= c["scores"][k] <= 10)]
    bad += [f"issue without {k}" for i in c["issues"] for k in ("severity", "what", "change") if not i.get(k)]
    bad += ["unknown severity" for i in c["issues"] if i.get("severity") not in ("blocker", "major", "minor", "polish")]
    return bad


def add_critique(d: Path, c: dict) -> Path:
    bad = validate(c)
    if bad:
        raise ValueError("; ".join(bad))
    n = len(list(d.glob("critique*.json"))) + 1
    f = d / f"critique{n}.json"
    f.write_text(json.dumps({**c, "overall": overall(c)}, indent=1, ensure_ascii=False), encoding="utf8")
    return f


def versions(project: str | None = None) -> list[dict]:
    out = []
    for f in sorted(HOME.glob("*/i*/*/version.json")):
        v = json.loads(f.read_text(encoding="utf8"))
        if project and v["project"] != project:
            continue
        cs = [json.loads(c.read_text(encoding="utf8")) for c in sorted(f.parent.glob("critique*.json"))]
        facts = json.loads((f.parent / "facts.json").read_text(encoding="utf8"))
        v |= {"dir": f.parent, "critiques": cs, "facts": facts, "verdict": facts.get("verdict", "not checked"),
              "score": round(statistics.mean(c["overall"] for c in cs), 2) if cs else None,
              "remaining_gain": round(statistics.mean(float(c["remaining_gain"]) for c in cs), 2) if cs else None}
        out.append(v)
    return out


def ref(v: dict) -> str:
    return f"{v['project']}/i{v['iteration']:02d}/{v['design']}"


def find(name: str) -> dict:
    """Full reference, or a design name (its best-rated version), or iteration/design."""
    vs = [v for v in versions() if ref(v) == name or v["design"] == name or f"i{v['iteration']:02d}/{v['design']}" == name]
    if not vs:
        raise ValueError(f"no version called {name!r}; see `toys gallery list`")
    return max(vs, key=lambda v: (v["iteration"], v["score"] or 0)) if len({v["design"] for v in vs}) == 1 else vs[0]


def best(project: str | None = None, per: str = "iteration") -> list[dict]:
    """Best-rated version of every iteration (or of every design)."""
    groups: dict = {}
    for v in versions(project):
        if v["score"] is not None:
            groups.setdefault((v["project"], v[per]), []).append(v)
    return [max(g, key=lambda v: v["score"]) for _, g in sorted(groups.items())]


def pick(name: str, comment: str = "") -> dict:
    """The user's choice. Also recorded next to the critic's ranking, so the critic can be calibrated against real taste."""
    v = find(name)
    peers = sorted((x for x in versions(v["project"]) if x["score"] is not None), key=lambda x: -x["score"])
    rank = next((i + 1 for i, x in enumerate(peers) if ref(x) == ref(v)), None)
    rec = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "picked": ref(v), "comment": comment, "critic_rank": rank, "of": len(peers),
           "critic_best": ref(peers[0]) if peers else None, "score": v["score"], "critic_best_score": peers[0]["score"] if peers else None}
    CALIBRATION.parent.mkdir(exist_ok=True)
    with open(CALIBRATION, "a", encoding="utf8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    (HOME / v["project"] / "picked.json").write_text(json.dumps({**rec, "params": v["params"], "template": v["template"]}, indent=1, ensure_ascii=False), encoding="utf8")
    return rec


def table(vs: list[dict]) -> str:
    rows = [f"{'version':44} {'score':>5} {'left':>5}  {'checks':11} {'g':>5} {'h':>4}  label"]
    for v in vs:
        f = v["facts"]
        rows.append(f"{ref(v):44} {v['score'] if v['score'] is not None else '-':>5} {v['remaining_gain'] if v['remaining_gain'] is not None else '-':>5}  "
                    f"{v['verdict']:11} {f.get('grams', '-'):>5} {f.get('hours', '-'):>4}  {v['label']}")
    return "\n".join(rows)
