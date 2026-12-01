"""Design studio: an agent asks, shows pictures and videos of real CAD, and reacts to answers and commands.

One session = one folder in conversations/, holding events.jsonl (see record.py) and media/. The page is served on
127.0.0.1 only. The agent is either
  - whoever drives the session from outside (a Claude Code conversation, a person): backend "none"
  - Claude, run per turn through the local `claude` command and its existing login: backend "claude"
The agent gets studio tools only: no shell, no file access, and it cannot change checks or limits.
"""
from __future__ import annotations

import glob
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import record
from .pipeline import safe_slug

PAGE = Path(__file__).parent / "studio_page"
TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".mp4": "video/mp4", ".pdf": "application/pdf"}

GUIDE = """You are a toy designer who helps a parent find the toy they will love, then proves it can be made.
How to work, each turn:
1. Read the user's new answers, comments and commands. A command outranks your plan. Call note_preference for every
   preference you learn: source "stated" if the user said it, "inferred" if you concluded it.
2. Make something to look at. preview() builds real CAD and shows pictures and, if asked, a video of it running.
   Show 2 to 4 options that differ in ONE respect, and say what differs.
3. Ask with ask(): at most 3 short questions per turn, only about things that change the design. Give a recommendation and
   a reason. Attach the media of each option. Never ask what the user already told you (see preferences()).
4. Stop after asking. The answers arrive in your next turn.
When the user is happy, run check() and report honestly: what is proven, computed, only estimated, and not checked.
Never say a toy is safe. Ask the child's age early; under 3 years no part may fit the small-parts cylinder.
Design original toys; do not recreate an existing commercial game or character. The final text of your turn is shown to the
user as a chat message: keep it to a few sentences."""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class Session:
    """Append-only event log. Safe for several processes: every event is one short append, and readers reread the file."""

    def __init__(self, name: str, home: Path | None = None):
        self.id = safe_slug(name)
        self.dir = (home or record.HOME) / self.id
        self.media = self.dir / "media"
        self.media.mkdir(parents=True, exist_ok=True)
        self.log = self.dir / "events.jsonl"
        self.lock = threading.Lock()

    def events(self) -> list[dict]:
        if not self.log.exists():
            return []
        out = []
        for line in self.log.read_text(encoding="utf8").splitlines():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass                                # another process is writing this line right now
        return out

    def add(self, who: str, kind: str, **data) -> dict:
        e = {"t": now(), "who": who, "kind": kind, **data}
        with self.lock, open(self.log, "a", encoding="utf8") as f:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
        return e

    def put(self, path: Path, name: str | None = None) -> str:
        """Copy a picture or video into the session and return the name the page uses."""
        path = Path(path)
        if path.suffix.lower() not in TYPES:
            raise ValueError(f"cannot show {path.suffix} files")
        stem = safe_slug(name or path.stem)
        dest, k = self.media / f"{stem}{path.suffix.lower()}", 2
        while dest.exists():                        # never overwrite: earlier events refer to the old picture
            dest, k = self.media / f"{stem}-{k}{path.suffix.lower()}", k + 1
        shutil.copyfile(path, dest)
        return dest.name

    # what the agent can do
    def say(self, text: str) -> dict:
        return self.add("agent", "message", text=text)

    def show(self, files: list[str], caption: str = "") -> dict:
        self._exists(files)
        return self.add("agent", "show", files=files, caption=caption)

    def ask(self, question: str, options: list[dict], recommended: str | None = None, why: str = "", multi: bool = False) -> dict:
        labels = [o["label"] for o in options]
        if len(set(labels)) != len(labels):
            raise ValueError("two options have the same label")
        if recommended is not None and recommended not in labels:
            raise ValueError("the recommendation is not one of the options")
        self._exists([o["media"] for o in options if o.get("media")])
        return self.add("agent", "ask", id=secrets.token_hex(4), question=question, options=options, recommended=recommended, why=why, multi=multi)

    def note(self, text: str, source: str, strength: str) -> dict:
        if source not in ("stated", "inferred") or strength not in ("must", "strong", "weak"):
            raise ValueError("source is stated or inferred; strength is must, strong or weak")
        return self.add("agent", "preference", text=text, source=source, strength=strength)

    def _exists(self, files):
        for f in files:
            if not (self.media / f).is_file() or (self.media / f).resolve().parent != self.media.resolve():
                raise ValueError(f"no such picture in this session: {f}")

    # what the user can do
    def answer(self, qid: str, choice: list[str], comment: str = "") -> dict:
        q = next((e for e in self.events() if e["kind"] == "ask" and e["id"] == qid), None)
        if q is None:
            raise ValueError("no such question")
        labels = [o["label"] for o in q["options"]]
        if any(c not in labels for c in choice) or (len(choice) > 1 and not q["multi"]) or not (choice or comment):
            raise ValueError("not a possible answer")
        return self.add("user", "answer", id=qid, question=q["question"], choice=", ".join(choice), comment=comment,
                        free_text=not choice, recommended=q.get("recommended") in choice and q.get("recommended") is not None,
                        seconds=record.seconds(q["t"], now()))

    def finish_files(self) -> None:
        ev = self.events()
        (self.dir / "conversation.md").write_text(record.markdown(ev, self.id), encoding="utf8")
        (self.dir / "summary.json").write_text(json.dumps(record.summary(ev), indent=1, ensure_ascii=False), encoding="utf8")


def user_turn(events: list[dict]) -> str:
    """New user events as text for the agent. User text is quoted as data the agent should act on."""
    s = []
    for e in events:
        if e["kind"] == "answer":
            s.append(f"Answer to \"{e['question']}\": {e['choice'] or '(none of these)'}" + (f". Comment: {e['comment']}" if e.get("comment") else ""))
        elif e["kind"] == "message":
            s.append(f"Message: {e['text']}")
    return "\n".join(s)


def find_claude() -> str | None:
    if os.environ.get("TOYS_CLAUDE"):
        return os.environ["TOYS_CLAUDE"]
    if shutil.which("claude"):
        return shutil.which("claude")
    hits = glob.glob(str(Path.home() / ".vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude*"))
    return max(hits, key=lambda p: [int(x) for x in "".join(c if c.isdigit() else " " for c in p.split("claude-code-")[1]).split()[:3]]) if hits else None


class ClaudeAgent:
    """One `claude -p` run per user turn; the conversation continues through --resume."""

    def __init__(self, s: Session, command: str | None = None):
        self.s, self.command = s, command or find_claude()
        if not self.command:
            raise RuntimeError("the claude command was not found; set TOYS_CLAUDE")
        self.state = s.dir / "agent.json"
        cfg = {"mcpServers": {"studio": {"command": sys.executable, "args": ["-m", "toys.studio_mcp", s.id, str(s.dir.parent)]}}}
        self.mcp = s.dir / "mcp.json"
        self.mcp.write_text(json.dumps(cfg), encoding="utf8")

    def run(self, text: str) -> None:
        st = json.loads(self.state.read_text(encoding="utf8")) if self.state.exists() else {}
        cmd = [self.command, "-p", "--output-format", "json", "--tools", "", "--strict-mcp-config", "--mcp-config", str(self.mcp),
               "--allowedTools", "mcp__studio", "--system-prompt", GUIDE]
        if st.get("session"):
            cmd += ["--resume", st["session"]]
        r = subprocess.run(cmd, input=text, capture_output=True, text=True, encoding="utf8", errors="replace", timeout=3600, cwd=self.s.dir)
        try:
            d = json.loads(r.stdout)
        except json.JSONDecodeError:
            self.s.add("agent", "message", text=f"The agent could not run: {(r.stderr or r.stdout)[-300:]}", error=True)
            return
        if d.get("session_id"):
            self.state.write_text(json.dumps({"session": d["session_id"]}), encoding="utf8")
        if d.get("result"):
            self.s.add("agent", "message", text=d["result"], error=bool(d.get("is_error")), cost_usd=d.get("total_cost_usd"))


class Runner:
    """Hands user turns to the agent, one at a time. Waits a moment so that several answers travel together."""

    def __init__(self, s: Session, agent, settle: float = 4.0):
        self.s, self.agent, self.settle = s, agent, settle
        self.busy, self.wake, self.sent = False, threading.Event(), sum(e["who"] == "user" for e in s.events())
        threading.Thread(target=self.loop, daemon=True).start()

    def poke(self):
        self.wake.set()

    def loop(self):
        while True:
            self.wake.wait()
            self.wake.clear()
            while self.wake.wait(self.settle):
                self.wake.clear()
            ev = [e for e in self.s.events() if e["who"] == "user"]
            text, self.sent = user_turn(ev[self.sent:]), len(ev)
            if not text:
                continue
            self.busy = True
            try:
                self.agent.run(text)
            except Exception as e:                  # noqa: BLE001  (report it in the chat; keep the page alive)
                self.s.add("agent", "message", text=f"The agent stopped with an error: {e}", error=True)
            self.busy = False
            self.s.finish_files()


def handler(s: Session, runner: Runner | None, token: str):
    class H(BaseHTTPRequestHandler):
        server_version = "toys-studio"

        def log_message(self, *a):
            pass

        def local(self) -> bool:
            ok = self.headers.get("Host", "") in {f"{h}:{self.server.server_port}" for h in ("127.0.0.1", "localhost")}
            if not ok:
                self.send_error(HTTPStatus.FORBIDDEN)
            return ok

        def reply(self, body: bytes, kind: str, code=200, extra=()):
            self.send_response(code)
            for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))), ("X-Content-Type-Options", "nosniff"), ("Cache-Control", "no-store"),
                         ("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'"), ("Referrer-Policy", "no-referrer"), *extra):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if not self.local():
                return
            path = urllib.parse.unquote(self.path.split("?")[0])
            if path == "/":
                html = (PAGE / "index.html").read_text(encoding="utf8").replace("{{TOKEN}}", token)
                return self.reply(html.encode(), "text/html; charset=utf-8")
            if path in ("/app.js", "/app.css"):
                return self.reply((PAGE / path[1:]).read_bytes(), "text/javascript" if path.endswith("js") else "text/css")
            if path == "/events":
                return self.reply(json.dumps({"session": s.id, "busy": bool(runner and runner.busy), "agent": runner is not None,
                                              "events": s.events()}).encode(), "application/json")
            if path.startswith("/media/"):
                f = (s.media / path[7:]).resolve()
                if f.parent == s.media.resolve() and f.suffix in TYPES and f.is_file():
                    data, rng = f.read_bytes(), self.headers.get("Range", "")
                    a, _, z = rng[6:].partition("-")
                    if rng.startswith("bytes=") and a.isdigit() and int(a) < len(data) and (z == "" or z.isdigit()):
                        hi = min(int(z) if z else len(data) - 1, len(data) - 1)
                        return self.reply(data[int(a):hi + 1], TYPES[f.suffix], 206, [("Content-Range", f"bytes {a}-{hi}/{len(data)}")])
                    return self.reply(data, TYPES[f.suffix], extra=[("Accept-Ranges", "bytes")])
            self.send_error(HTTPStatus.NOT_FOUND)

        def do_POST(self):
            if not self.local():
                return
            n = int(self.headers.get("Content-Length") or 0)
            if not secrets.compare_digest(self.headers.get("X-Token", "").encode(), token.encode()) or n > 20_000:
                return self.send_error(HTTPStatus.FORBIDDEN)
            try:
                d = json.loads(self.rfile.read(n))
                if self.path == "/answer":
                    s.answer(str(d["id"]), [str(x) for x in d.get("choice", [])], str(d.get("comment", ""))[:4000].strip())
                elif self.path == "/message" and str(d["text"]).strip():
                    s.add("user", "message", text=str(d["text"])[:4000].strip())
                elif self.path == "/viewed":
                    s._exists([str(d["file"])])
                    s.add("user", "viewed", file=str(d["file"]))
                    return self.reply(b"{}", "application/json")
                else:
                    return self.send_error(HTTPStatus.NOT_FOUND)
            except (ValueError, KeyError, TypeError, AttributeError) as e:
                return self.reply(json.dumps({"error": str(e)}).encode(), "application/json", 400)
            s.finish_files()
            if runner:
                runner.poke()
            self.reply(b"{}", "application/json")
    return H


def make_server(s: Session, port: int, runner: Runner | None = None) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", port), handler(s, runner, secrets.token_urlsafe(24)))


def serve(name: str, port: int = 8766, agent: str = "none") -> None:
    s = Session(name)
    runner = Runner(s, ClaudeAgent(s)) if agent == "claude" else None
    if runner and not s.events():
        s.say("What would you like to make, and who is it for? Describe it in your own words, or say \"surprise me\".")
    srv = make_server(s, port, runner)
    print(f"http://127.0.0.1:{srv.server_port}/   session {s.id}, agent: {agent}   (Ctrl+C to stop)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        s.finish_files()


def wait_for_user(s: Session, after: int, timeout: float) -> list[dict]:
    """For an agent that drives the session from outside."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        new = [e for e in s.events() if e["who"] == "user" and e["kind"] != "viewed"][after:]
        if new:
            return new
        time.sleep(1)
    return []
