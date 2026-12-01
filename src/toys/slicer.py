"""Bambu Studio command-line adapter. Judges a run by result.json; console output is empty on Windows."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from .models import Assembly, CheckResult

STUDIO = Path(os.environ.get("BAMBU_STUDIO", r"C:\Program Files\Bambu Studio\bambu-studio.exe"))
MACHINE = "Bambu Lab P1S 0.4 nozzle"
PROCESS = "0.20mm Standard @BBL X1C"                 # Bambu ships the P1S 0.2 mm process under this name
FILAMENT = "Bambu PETG HF @BBL P1S 0.4 nozzle"       # tougher than PLA and less prone to sharp breaks
STRENGTH = {"wall_loops": "4", "sparse_infill_density": "25%", "top_shell_layers": "6", "bottom_shell_layers": "5"}


def available() -> bool:
    return STUDIO.exists()


def _flat(kind: str, name: str) -> dict:
    """Resolve 'inherits'/'include' chains: the CLI refuses the shipped profile fragments."""
    base = STUDIO.parent / "resources" / "profiles" / "BBL" / kind
    d = json.loads((base / f"{name}.json").read_text(encoding="utf8"))
    out = _flat(kind, d["inherits"]) if d.get("inherits") else {}
    for inc in d.get("include", []):
        f = base / f"{inc}.json"
        if f.exists():
            out.update(json.loads(f.read_text(encoding="utf8")))
    out.update(d)
    return out


def profiles(work: Path, colour: str, supports: bool) -> dict[str, Path]:
    work.mkdir(parents=True, exist_ok=True)
    files = {}
    for kind, name in (("machine", MACHINE), ("process", PROCESS), ("filament", FILAMENT)):
        d = _flat(kind, name)
        d.pop("inherits", None)
        d.pop("include", None)
        d["from"] = "system"
        if kind == "process":
            d.update(STRENGTH, enable_support="1" if supports else "0", support_type="tree(auto)")
        if kind == "filament":
            d["filament_colour"] = [colour.upper()]
        files[kind] = work / f"{kind}_{colour.strip('#')}_{int(supports)}.json"
        files[kind].write_text(json.dumps(d, indent=1), encoding="utf8")
    return files


def slice_stls(stls: list[Path], out3mf: Path, work: Path, colour: str, supports: bool, timeout: int = 600) -> dict:
    prof = profiles(work, colour, supports)
    res_file = work / "result.json"
    res_file.unlink(missing_ok=True)
    out3mf.unlink(missing_ok=True)
    cmd = [str(STUDIO), "--load-settings", f"{prof['machine']};{prof['process']}", "--load-filaments",
           str(prof["filament"]), "--curr-bed-type", "Textured PEI Plate", "--arrange", "1", "--slice", "0", "--outputdir", str(work), "--export-3mf",
           out3mf.name, *map(str, stls)]
    try:
        # --export-3mf is resolved against the working directory / outputdir
        subprocess.run(cmd, cwd=work, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "slicer timed out"}
    if not res_file.exists():
        return {"ok": False, "error": "slicer crashed (no result.json)"}
    r = json.loads(res_file.read_text(encoding="utf8"))
    made = work / out3mf.name
    if made.exists() and made != out3mf:
        made.replace(out3mf)
    plates = r.get("sliced_plates", [])
    objects = [o["name"] for p in plates for o in p.get("objects", [])]
    grams = sum(f.get("total_used_g", 0) for p in plates for f in p.get("filaments", []))
    secs = sum(p.get("total_predication", p.get("main_predication", 0)) for p in plates)
    missing = [s.name for s in stls if not any(s.stem in o for o in objects)]
    ok = r.get("return_code") == 0 and not missing and out3mf.exists()
    err = "" if ok else (r.get("error_string", "") + (f"; not sliced: {missing}" if missing else ""))
    return {"ok": ok, "error": err, "grams": grams, "hours": secs / 3600, "plates": len(plates), "objects": objects}


def check(a: Assembly, stl_dir: Path, out: Path) -> tuple[list[CheckResult], dict]:
    """One project file per colour (plus supports), so every colour can also be printed without the AMS."""
    groups: dict[tuple[str, bool], list[str]] = {}
    for p in a.parts:
        groups.setdefault((p.colour, p.supports_ok), []).append(p.id)
    results, stats = [], {}
    out.mkdir(parents=True, exist_ok=True)
    for i, ((colour, sup), ids) in enumerate(groups.items()):
        dest = out / f"plate_{i + 1}_{colour.strip('#')}.gcode.3mf"
        r = slice_stls([stl_dir / f"{x}.stl" for x in ids], dest, out / "work", colour, sup)
        stats[dest.name] = {**r, "parts": ids, "colour": colour, "supports": sup}
        results.append(CheckResult(
            check="PR8", subject=", ".join(ids), status="pass" if r["ok"] else "fail", level="S",
            explanation=(f"slices for the P1S in PETG: {r['grams']:.0f} g, {r['hours']:.1f} h, {r['plates']} plate(s)"
                         if r["ok"] else f"slicing failed: {r['error']}")))
    return results, stats
