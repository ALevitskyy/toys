"""Record design conversations for later study of preference elicitation. Standard library only: it runs as a hook.

Two sources share one event format (one JSON object per line in conversations/<session>/events.jsonl):
  - Claude Code transcripts, imported by `import_transcript`
  - the design studio, which writes events as they happen

Event: {"t": ISO time, "who": "user" | "agent", "kind": ..., ...}
  message     text                        what a person or the agent said
  ask         id, question, options, recommended, multi
  answer      id, question, choice, seconds (time to answer), comment
  show        files                       pictures or videos put in front of the user
  design      template, params, label     a concrete proposal
  preference  text, strength, source      what the agent believes it learned ("stated" or "inferred")
  viewed      file                        the user played or enlarged something
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOME = ROOT / "conversations"
MEDIA = (".png", ".jpg", ".mp4", ".pdf")
NOISE = re.compile(r"<(system-reminder|ide_opened_file|ide_selection|task-notification|agent-message|command-\w+|local-command-\w+)[^>]*>.*?</\1>", re.S)


def clean(text: str) -> str:
    return NOISE.sub("", text).strip()


def seconds(a: str, b: str) -> float | None:
    try:
        return round((datetime.fromisoformat(b.replace("Z", "+00:00")) - datetime.fromisoformat(a.replace("Z", "+00:00"))).total_seconds(), 1)
    except ValueError:
        return None


def _user_texts(d: dict) -> list[str]:
    """What a person typed, as opposed to tool results, reminders and compaction summaries."""
    if d.get("type") == "attachment":
        a = d.get("attachment") or {}
        if a.get("type") != "queued_command" or a.get("commandMode") == "task-notification":
            return []
        blocks = a.get("prompt")
    elif d.get("type") == "user" and not d.get("isMeta") and not d.get("isCompactSummary") and not d.get("isSidechain"):
        blocks = (d.get("message") or {}).get("content")
    else:
        return []
    blocks = [{"type": "text", "text": blocks}] if isinstance(blocks, str) else blocks or []
    texts = [clean(b["text"]) for b in blocks if isinstance(b, dict) and b.get("type") == "text"]
    return [t for t in texts if t and not t.startswith(("[Image: original", "[Subagent hand-back", "[Request interrupted"))]


def events_from(lines) -> list[dict]:
    out, asked = [], {}
    for line in lines:
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue                                    # a line still being written
        t = d.get("timestamp", "")
        for text in _user_texts(d):
            out.append({"t": t, "who": "user", "kind": "message", "text": text})
        r = d.get("toolUseResult")
        if isinstance(r, dict) and isinstance(r.get("answers"), dict):
            for q, choice in r["answers"].items():
                a = asked.get(q, {})
                labels = [o["label"] for o in a.get("options", [])]
                picked = choice if choice in labels else next((x for x in labels if choice.startswith(x)), None)
                out.append({"t": t, "who": "user", "kind": "answer", "id": a.get("id"), "question": q, "choice": choice,
                            "free_text": picked is None, "recommended": picked is not None and picked == a.get("recommended"),
                            "seconds": seconds(a.get("t", ""), t)})
        if d.get("type") != "assistant" or d.get("isSidechain"):
            continue
        for b in (d.get("message") or {}).get("content") or []:
            if b.get("type") == "text" and clean(b.get("text", "")):
                text = clean(b["text"])
                out.append({"t": t, "who": "agent", "kind": "message", "text": text})
                files = [f for f in re.findall(r"\]\(([^)\s]+)\)", text) if f.lower().endswith(MEDIA)]
                if files:
                    out.append({"t": t, "who": "agent", "kind": "show", "files": files})
            elif b.get("type") == "tool_use" and b.get("name") == "AskUserQuestion":
                for k, q in enumerate(b["input"].get("questions", [])):
                    opts = [{"label": o["label"], "description": o.get("description", "")} for o in q.get("options", [])]
                    rec = next((o["label"] for o in opts if "recommended" in o["label"].lower()), None)
                    e = {"t": t, "who": "agent", "kind": "ask", "id": f"{b['id']}-{k}", "question": q["question"], "options": opts,
                         "recommended": rec, "multi": q.get("multiSelect", False)}
                    asked[q["question"]] = e
                    out.append(e)
    return out


def markdown(events: list[dict], title: str) -> str:
    s = [f"# {title}", ""]
    for e in events:
        who = "You" if e["who"] == "user" else "Agent"
        stamp = e.get("t", "")[:16].replace("T", " ")
        if e["kind"] == "message":
            s += [f"**{who}** ({stamp})", "", e["text"], ""]
        elif e["kind"] == "ask":
            s += [f"**{who} asks** ({stamp}): {e['question']}", ""] + [f"- {o['label']}: {o.get('description', '')}" for o in e["options"]] + [""]
        elif e["kind"] == "answer":
            s += [f"**{who} answers** ({stamp}): {e['choice']}" + (f" ({e['comment']})" if e.get("comment") else ""), ""]
        elif e["kind"] == "preference":
            s += [f"*Learned ({e.get('source', '?')}, {e.get('strength', '?')}): {e['text']}*", ""]
        elif e["kind"] == "show":
            s += [f"*Shown: {', '.join(e['files'])}*", ""]
        elif e["kind"] == "design":
            s += [f"*Proposal {e.get('label', '')}: {e.get('template')} {json.dumps(e.get('params', {}), ensure_ascii=False)}*", ""]
    return "\n".join(s)


def summary(events: list[dict]) -> dict:
    asks, answers = [e for e in events if e["kind"] == "ask"], [e for e in events if e["kind"] == "answer"]
    with_rec = [a for a in answers if next((q.get("recommended") for q in asks if q["id"] == a.get("id")), None)]
    times = sorted(a["seconds"] for a in answers if a.get("seconds") is not None)
    return {"messages_from_user": sum(e["who"] == "user" and e["kind"] == "message" for e in events),
            "questions_asked": len(asks), "answered": len(answers),
            "free_text_answers": sum(bool(a.get("free_text")) for a in answers),
            "recommendation_taken": f"{sum(bool(a.get('recommended')) for a in with_rec)} of {len(with_rec)}",
            "median_seconds_to_answer": times[len(times) // 2] if times else None,
            "things_shown": sum(len(e["files"]) for e in events if e["kind"] == "show"),
            "preferences_noted": sum(e["kind"] == "preference" for e in events)}


def save(events: list[dict], folder: Path, title: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in (("events.jsonl", "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events)),
                       ("conversation.md", markdown(events, title)),
                       ("summary.json", json.dumps(summary(events), indent=1, ensure_ascii=False))):
        tmp = folder / (name + ".tmp")
        tmp.write_text(text, encoding="utf8")
        tmp.replace(folder / name)                      # never leave a half-written record


def import_transcript(path: Path, home: Path = HOME) -> Path:
    """Rebuilt from the whole transcript each time, so nothing depends on having run before."""
    with open(path, encoding="utf8", errors="replace") as f:
        events = events_from(f)
    folder = home / f"claude-code-{re.sub(r'[^0-9a-zA-Z-]', '', path.stem)}"
    save(events, folder, "Design conversation in Claude Code")
    return folder


def hook() -> None:
    """Stop hook: Claude Code passes {"transcript_path": ...} on stdin. Must never disturb the conversation."""
    try:
        import_transcript(Path(json.load(sys.stdin)["transcript_path"]))
    except Exception as e:                              # noqa: BLE001
        HOME.mkdir(exist_ok=True)
        (HOME / "hook-error.log").write_text(repr(e), encoding="utf8")


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf8")
    hook() if len(sys.argv) < 2 else print(import_transcript(Path(sys.argv[1])))
