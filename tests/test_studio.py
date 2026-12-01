"""Design studio and conversation recorder."""
import http.client
import json
import re
import sys
import threading
import time
from pathlib import Path

import pytest
from PIL import Image

from toys import record, studio
from toys.studio import Runner, Session


@pytest.fixture
def s(tmp_path):
    return Session("test", tmp_path)


def picture(tmp_path, name="a.png"):
    p = tmp_path / name
    Image.new("RGB", (4, 4)).save(p)
    return p


OPTS = [{"label": "red", "description": ""}, {"label": "blue"}]


def test_ask_and_answer(s):
    q = s.ask("Which?", OPTS, "red")
    a = s.answer(q["id"], ["red"], "nice")
    assert a["recommended"] and not a["free_text"] and a["seconds"] >= 0
    assert s.answer(q["id"], [], "neither")["free_text"]
    for choice, comment in ((["green"], ""), (["red", "blue"], ""), ([], "")):
        with pytest.raises(ValueError):
            s.answer(q["id"], choice, comment)
    with pytest.raises(ValueError):
        s.answer("nope", ["red"])
    with pytest.raises(ValueError):
        s.ask("Which?", OPTS, "green")
    with pytest.raises(ValueError):
        s.ask("Which?", [{"label": "x"}, {"label": "x"}])
    assert record.summary(s.events())["recommendation_taken"] == "1 of 2"


def test_media(s, tmp_path):
    a = s.put(picture(tmp_path), "pic")
    assert s.put(picture(tmp_path), "pic") != a, "an old picture must never be replaced"
    with pytest.raises(ValueError):
        s.show(["missing.png"])
    with pytest.raises(ValueError):
        s.show(["../events.jsonl"])
    evil = tmp_path / "x.html"
    evil.write_text("<script>")
    with pytest.raises(ValueError):
        s.put(evil)


def test_names_cannot_escape(tmp_path):
    assert Session("../../x", tmp_path).dir.parent == tmp_path


def test_half_written_line_is_ignored(s):
    s.say("one")
    with open(s.log, "a", encoding="utf8") as f:
        f.write('{"t": "2026')
    assert [e["text"] for e in s.events()] == ["one"]


class Fake:
    def __init__(self, s):
        self.s, self.seen = s, []

    def run(self, text):
        self.seen.append(text)
        if "crash" in text:
            raise RuntimeError("boom")
        self.s.say("ok")


def wait(cond, t=8):
    end = time.time() + t
    while time.time() < end and not cond():
        time.sleep(0.05)
    assert cond()


def test_runner_sends_each_event_once_and_survives_errors(s):
    s.add("user", "message", text="old")                   # before the runner started: already handled
    f = Fake(s)
    r = Runner(s, f, settle=0.2)
    q = s.ask("Which?", OPTS)
    s.answer(q["id"], ["blue"], "please")
    s.add("user", "message", text="make it smaller")
    r.poke()
    wait(lambda: len(f.seen) == 1)
    assert 'Answer to "Which?": blue. Comment: please' in f.seen[0] and "make it smaller" in f.seen[0] and "old" not in f.seen[0]
    s.add("user", "message", text="crash")
    r.poke()
    wait(lambda: any(e.get("error") for e in s.events()))
    s.add("user", "message", text="again")
    r.poke()
    wait(lambda: len(f.seen) == 3)
    assert f.seen[2] == "Message: again"


@pytest.fixture
def web(s):
    srv = studio.make_server(s, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def call(method, path, body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_port)
        c.request(method, path, json.dumps(body) if body is not None else None, headers)
        r = c.getresponse()
        return r.status, r.read(), r.headers
    yield call
    srv.shutdown()


def test_page_and_api(s, web, tmp_path):
    q = s.ask("Which?", OPTS)
    name = s.put(picture(tmp_path), "p")
    st, html, h = web("GET", "/")
    token = re.search(rb'name="token" content="([^"]+)"', html)[1].decode()
    assert st == 200 and "default-src 'self'" in h["Content-Security-Policy"]
    assert web("GET", f"/media/{name}")[0] == 200
    assert web("GET", f"/media/{name}", Range="bytes=0-3")[0] == 206
    for bad in ("/media/..%2fevents.jsonl", "/media/../events.jsonl", "/events.jsonl", "/../x"):
        assert web("GET", bad)[0] == 404, bad
    assert web("POST", "/answer", {"id": q["id"], "choice": ["red"]}) [0] == 403, "no token"
    assert web("GET", "/events", Host="evil.example")[0] == 403, "DNS rebinding"
    ok = {"X-Token": token}
    assert web("POST", "/answer", {"id": q["id"], "choice": ["red"]}, **ok)[0] == 200
    assert web("POST", "/answer", {"id": q["id"], "choice": ["nope"]}, **ok)[0] == 400
    assert web("POST", "/answer", ["not", "a", "dict"], **ok)[0] == 400
    assert web("POST", "/message", {"text": "hi <script>"}, **ok)[0] == 200
    assert web("POST", "/viewed", {"file": "../../x"}, **ok)[0] == 400
    ev = json.loads(web("GET", "/events")[1])["events"]
    assert [e["kind"] for e in ev] == ["ask", "answer", "message"]
    assert "hi <script>" in (s.dir / "conversation.md").read_text(encoding="utf8")


def test_page_never_uses_innerhtml():
    js = (studio.PAGE / "app.js").read_text(encoding="utf8")
    assert ".innerHTML" not in js and "insertAdjacentHTML" not in js


# a stand-in for the claude command: checks its arguments and talks to the studio's MCP tools' session directly
FAKE_CLAUDE = """
import json, sys
a = sys.argv
assert a[a.index("--tools") + 1] == "" and "--strict-mcp-config" in a
assert a[a.index("--allowedTools") + 1] == "mcp__studio"
text = sys.stdin.read()
print(json.dumps({"result": ("resumed " if "--resume" in a else "first ") + text, "session_id": "abc", "is_error": False}))
"""


def test_claude_backend_contract(s, tmp_path):
    f = tmp_path / "fake.py"
    f.write_text(FAKE_CLAUDE)
    runner = tmp_path / ("claude.cmd" if sys.platform == "win32" else "claude.sh")
    runner.write_text(f'@"{sys.executable}" "{f}" %*\n' if sys.platform == "win32" else f'#!/bin/sh\nexec "{sys.executable}" "{f}" "$@"\n')
    runner.chmod(0o755)
    real = studio.GUIDE
    studio.GUIDE = "guide"                                 # cmd.exe cannot pass newlines; the real claude is an .exe
    try:
        ag = studio.ClaudeAgent(s, str(runner))
        ag.run("hello")
        ag.run("more")
    finally:
        studio.GUIDE = real
    said = [e["text"] for e in s.events()]
    assert said == ["first hello", "resumed more"]


def test_agent_tools_over_mcp(tmp_path):
    """The real MCP server process, driven like Claude would drive it."""
    import asyncio

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def go():
        prm = StdioServerParameters(command=sys.executable, args=["-m", "toys.studio_mcp", "mcp", str(tmp_path)])
        async with stdio_client(prm) as (r, w), ClientSession(r, w) as c:
            await c.initialize()
            names = {t.name for t in (await c.list_tools()).tools}
            await c.call_tool("note_preference", {"text": "likes blue", "source": "stated", "strength": "strong"})
            await c.call_tool("ask", {"question": "Which?", "options": OPTS, "recommended": "red"})
            bad = await c.call_tool("ask", {"question": "Which?", "options": OPTS, "recommended": "green"})
            return names, bad.content[0].text
    names, bad = asyncio.run(go())
    assert {"preview", "preview_code", "ask", "show", "check", "note_preference", "templates", "compare"} <= names
    assert "refused" in bad
    assert [e["kind"] for e in Session("mcp", tmp_path).events()] == ["preference", "ask"]


# ---- transcripts ----------------------------------------------------------------------------------------
def transcript():
    ask = {"type": "tool_use", "id": "t1", "name": "AskUserQuestion", "input": {"questions": [
        {"question": "Which?", "options": [{"label": "A (Recommended)", "description": "x"}, {"label": "B", "description": "y"}]}]}}
    rows = [
        {"type": "user", "timestamp": "2026-01-01T10:00:00Z", "message": {"content": [{"type": "text", "text": "<ide_opened_file>x</ide_opened_file>Make a toy"}]}},
        {"type": "user", "isMeta": True, "message": {"content": [{"type": "text", "text": "skill text"}]}},
        {"type": "user", "isCompactSummary": True, "message": {"content": "summary"}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "content": "secret tool output"}]}},
        {"type": "assistant", "timestamp": "2026-01-01T10:00:05Z", "message": {"content": [
            {"type": "thinking", "thinking": "private"}, {"type": "text", "text": "See [pic](out/a.png)."}, ask]}},
        {"type": "user", "timestamp": "2026-01-01T10:00:35Z", "toolUseResult": {"answers": {"Which?": "A (Recommended)"}},
         "message": {"content": [{"type": "tool_result", "content": "answered"}]}},
        {"type": "attachment", "timestamp": "2026-01-01T10:01:00Z", "attachment": {"type": "queued_command", "prompt": [{"type": "text", "text": "and hurry"}]}},
        {"type": "attachment", "attachment": {"type": "queued_command", "prompt": "<task-notification>noise</task-notification>"}},
        {"type": "assistant", "isSidechain": True, "message": {"content": [{"type": "text", "text": "subagent"}]}},
    ]
    return [json.dumps(r) for r in rows] + ['{"half']


def test_transcript_import(tmp_path):
    f = tmp_path / "abc-1.jsonl"
    f.write_text("\n".join(transcript()), encoding="utf8")
    d = record.import_transcript(f, tmp_path / "home")
    ev = [json.loads(x) for x in (d / "events.jsonl").read_text(encoding="utf8").splitlines()]
    assert [(e["who"], e["kind"]) for e in ev] == [("user", "message"), ("agent", "message"), ("agent", "show"), ("agent", "ask"),
                                                   ("user", "answer"), ("user", "message")]
    assert ev[0]["text"] == "Make a toy" and ev[4]["seconds"] == 30.0 and ev[4]["recommended"] and ev[5]["text"] == "and hurry"
    text = (d / "conversation.md").read_text(encoding="utf8")
    assert "private" not in text and "secret tool output" not in text and "subagent" not in text


def test_hook_never_fails(tmp_path, monkeypatch, capsys):
    import io
    monkeypatch.setattr(record, "HOME", tmp_path)
    monkeypatch.setattr(sys, "stdin", io.StringIO("not json"))
    record.hook()
    assert (tmp_path / "hook-error.log").exists()
    assert capsys.readouterr().out == "", "output of a Stop hook could be taken as instructions"


def test_record_uses_only_the_standard_library():
    src = Path(record.__file__).read_text(encoding="utf8")
    mods = set(re.findall(r"^(?:from|import) (\w+)", src, re.M))
    assert mods <= {"__future__", "json", "re", "sys", "datetime", "pathlib"}
