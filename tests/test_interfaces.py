"""MCP server over the real protocol, and the web page including hostile requests."""
import asyncio
import http.client
import re
import sys
import threading
import urllib.parse

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from toys import OUT, cli, sandbox, web


def session(*calls):
    async def go():
        params = StdioServerParameters(command=sys.executable, args=["-m", "toys.mcp_server"])
        async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
            await s.initialize()
            tools = {t.name for t in (await s.list_tools()).tools}
            return tools, [await s.call_tool(n, a) for n, a in calls]
    return asyncio.run(go())


def test_mcp_offers_design_tools_and_no_way_to_change_limits():
    tools, (good, bad) = session(
        ("build_from_template", {"template": "interlocking-discs", "params": {"initial": "I"}, "toy": "test-mcp"}),
        ("build_from_template", {"template": "name-puzzle", "params": {"name": "R2D2"}, "toy": "test-mcp"}))
    assert {"build_from_template", "build_from_code", "run_checks", "render", "match_edit", "finish"} <= tools
    assert not any(w in t for t in tools for w in ("profile", "limit", "override", "approve"))
    assert '"verdict": "pass"' in good.content[0].text and "not_checked" in good.content[0].text
    assert "refused" in bad.content[0].text


@pytest.mark.skipif(not sandbox.available(), reason="sandbox not set up")
def test_mcp_free_form_hazard_is_reported():
    code = ("from build123d import Box, Align\ndef build():\n"
            "    b = Box(20, 20, 20, align=(Align.CENTER, Align.CENTER, Align.MIN))\n"
            "    return Toy('tiny', [Part('cube', b)], [Step('cube')], 12)\n")
    _, (r,) = session(("build_from_code", {"code": code, "toy": "test-mcp-code"}))
    text = r.content[0].text
    assert '"verdict": "fail"' in text and "SF1" in text and "choking hazard" in text


def test_mcp_toy_name_cannot_escape_the_output_folder():
    session(("build_from_template", {"template": "interlocking-discs", "params": {}, "toy": "../../test-escape"}))
    assert not (OUT.parent.parent / "test-escape").exists() and not (OUT.parent / "test-escape").exists()


@pytest.fixture(scope="module")
def port():
    s = web.make_server(0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s.server_port
    s.shutdown()


def req(port, method, path, body=None, host=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    c.putrequest(method, path, skip_host=True)
    c.putheader("Host", host or f"127.0.0.1:{port}")
    data = body.encode() if body else b""
    c.putheader("Content-Length", str(len(data)))
    c.putheader("Content-Type", "application/x-www-form-urlencoded")
    c.endheaders(data)
    r = c.getresponse()
    return r.status, r.read().decode("utf8", "replace")


def test_web_home_and_forms(port):
    assert "Object permanence box" in req(port, "GET", "/")[1]
    code, text = req(port, "GET", "/t/name-puzzle")
    assert code == 200 and "Isabel" in text and "name='letter_height'" in text


@pytest.mark.parametrize("path", ["/file/../PLAN.md", "/file/..%2f..%2fPLAN.md", "/file/%2e%2e/%2e%2e/PLAN.md", "/file/x/..%5c..%5cPLAN.md",
                                  "/file/C:%5cWindows%5cwin.ini", "/toy/..", "/toy/..%2f..", "/t/../", "/file/a/b.py"])
def test_web_path_traversal(port, path):
    assert req(port, "GET", path)[0] == 404


def test_web_refuses_other_hosts_and_missing_token(port):
    assert req(port, "GET", "/", host="evil.example")[0] == 403
    assert req(port, "POST", "/t/name-puzzle", "name=Isabel")[0] == 403
    assert req(port, "POST", "/t/name-puzzle", "name=Isabel&token=wrong")[0] == 403


def test_web_escapes_input_and_explains_errors(port):
    q = urllib.parse.urlencode({"token": web.TOKEN, "name": "<script>alert(1)</script>"})
    code, text = req(port, "POST", "/t/name-puzzle", q)
    assert code == 400 and "<script>alert" not in text and "class=fail" in text
    q = urllib.parse.urlencode({"token": web.TOKEN, "letter_height": "20"})
    code, text = req(port, "POST", "/t/name-puzzle", q)
    assert code == 400 and re.search("greater than or equal to 60", text)


def test_cli_exit_codes(capsys):
    assert cli.main(["new", "interlocking-discs", "--quick", "--slug", "test-cli"]) == 0
    assert "PASS" in capsys.readouterr().out
    assert cli.main(["new", "nonsense", "--quick"]) == 2
    assert cli.main(["new", "name-puzzle", "--name", "R2D2", "--quick"]) == 2
