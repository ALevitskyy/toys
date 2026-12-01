"""Local web page: pick a toy, tweak it, preview, download. Listens on 127.0.0.1 only."""
from __future__ import annotations

import html
import json
import secrets
import threading
import traceback
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import OUT, pipeline
from .names import DEFAULT_NAME
from .templates import TEMPLATES

TOKEN = secrets.token_urlsafe(24)          # blocks other web pages from submitting jobs
LOCK = threading.Lock()                    # one build at a time
JOBS: dict[str, dict] = {}
TYPES = {".png": "image/png", ".mp4": "video/mp4", ".pdf": "application/pdf", ".3mf": "model/3mf", ".stl": "model/stl",
         ".md": "text/plain; charset=utf-8", ".json": "application/json", ".blend": "application/octet-stream"}
CSS = """:root{--bg:#f7f4ee;--ink:#2b2a27;--card:#fff;--line:#ddd5c6;--accent:#2f6f6a;--bad:#a63d2f;--warn:#8a6414}
@media(prefers-color-scheme:dark){:root{--bg:#1d1f21;--ink:#ece7dc;--card:#282b2e;--line:#42464a;--accent:#7cc4bd;--bad:#f0907f;--warn:#e0b65c}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif}
main{max-width:980px;margin:0 auto;padding:24px 16px}a{color:var(--accent)}h1{margin:.2em 0}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px}
label{display:block;margin:12px 0}label small{display:block;opacity:.75}
input{font:inherit;padding:7px 10px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--ink);width:100%;max-width:320px}
button{font:inherit;padding:9px 20px;border:0;border-radius:8px;background:var(--accent);color:var(--bg);cursor:pointer}
img,video{max-width:100%;border-radius:8px}.fail,.unknown{color:var(--bad)}.warn{color:var(--warn)}
table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:5px 8px;border-bottom:1px solid var(--line);vertical-align:top}
.scroll{overflow-x:auto}"""
E = html.escape


def page(title: str, body: str, refresh: bool = False) -> bytes:
    r = '<meta http-equiv="refresh" content="2">' if refresh else ""
    return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">{r}'
            f"<title>{E(title)}</title><style>{CSS}</style><main><p><a href='/'>All toys</a></p><h1>{E(title)}</h1>{body}</main></html>"
            ).encode()


def home() -> bytes:
    cards = "".join(f"<a class=card href='/t/{t.id}'><b>{E(t.title)}</b><br>from {t.min_age_months} months</a>"
                    for t in TEMPLATES.values())
    made = "".join(f"<li><a href='/toy/{urllib.parse.quote(d.name)}'>{E(d.name)}</a></li>"
                   for d in sorted(OUT.iterdir()) if (d / "report.json").exists()) if OUT.exists() else ""
    return page("Toys", f"<div class=grid>{cards}</div><h2>Already made</h2><ul>{made or '<li>nothing yet</li>'}</ul>")


def form(t, values: dict, error: str = "") -> bytes:
    rows = []
    for k, f in t.Params.model_fields.items():
        v = values.get(k, f.default)
        lim = {n: getattr(m, n) for m in f.metadata for n in ("ge", "le", "max_length") if getattr(m, n, None) is not None}
        if isinstance(v, tuple):
            v = json.dumps(list(v))
        num = isinstance(f.default, (int, float))
        colour = isinstance(f.default, str) and f.default.startswith("#")
        kind = "color" if colour else "number" if num else "text"
        attrs = "".join([f" min={lim['ge']}" if "ge" in lim else "", f" max={lim['le']}" if "le" in lim else "",
                         f" maxlength={lim['max_length']}" if "max_length" in lim else "",
                         " step=any" if isinstance(f.default, float) else ""])
        hint = (f.description or "") + (f" ({lim['ge']} to {lim['le']})" if "ge" in lim and "le" in lim else "")
        rows.append(f"<label>{E(k.replace('_', ' '))}<small>{E(hint)}</small>"
                    f"<input name='{k}' type={kind} value='{E(str(v), quote=True)}'{attrs}></label>")
    err = f"<p class=fail>{E(error)}</p>" if error else ""
    return page(t.title, f"{err}<form method=post class=card><input type=hidden name=token value='{TOKEN}'>{''.join(rows)}"
                "<button>Build and verify</button></form>")


def toy(slug: str) -> bytes:
    d = OUT / slug
    job = JOBS.get(slug)
    if job and job["state"] == "running":
        return page(slug, f"<p>Working: {E(job['step'])}…</p>", refresh=True)
    if job and job["state"] == "error":
        return page(slug, f"<p class=fail>{E(job['step'])}</p>")
    r = json.loads((d / "report.json").read_text(encoding="utf8"))
    base = f"/file/{urllib.parse.quote(slug)}"
    media = ""
    if (d / "assembly.mp4").exists():
        media += f"<video controls src='{base}/assembly.mp4'></video>"
    elif (d / "finished.png").exists():
        media += f"<img src='{base}/finished.png' alt='the finished toy'>"
    names = ("instructions.pdf", "toy.3mf", "toy.blend", "report.md")
    links = [f"<li><a href='{base}/{n}'>{n}</a></li>" for n in names if (d / n).exists()]
    for sub in ("print", "stl"):
        links += [f"<li><a href='{base}/{sub}/{urllib.parse.quote(p.name)}'>{E(p.name)}</a></li>"
                  for p in sorted((d / sub).glob("*.*mf" if sub == "print" else "*.stl"))]
    rank = {"fail": 0, "unknown": 1, "warn": 2, "pass": 3}
    rows = "".join(f"<tr class={x['status']}><td>{x['status']}<td>{x['level']}<td>{E(x['check'])}<td>{E(x['subject'])}<td>{E(x['explanation'])}"
                   for x in sorted(r["results"], key=lambda x: (rank[x["status"]], "PCSHT".index(x["level"]))))
    tests = "".join(f"<li><label><input type=checkbox style='width:auto'> {E(t)}</label></li>" for t in r["physical_tests"])
    notes = "".join(f"<li>{E(t)}</li>" for t in r["not_checked"])
    head = ("All automatic checks passed. Now do the physical tests below." if r["verdict"] == "pass"
            else "<b class=fail>Checks failed. Do not print this for a child.</b>")
    return page(slug, f"<p>{head}</p>{media}<h2>Files</h2><ul>{''.join(links)}</ul><h2>Physical tests before use</h2><ul>{tests}</ul>"
                f"<h2>Not checked</h2><ul>{notes}</ul><h2>Checks</h2><p>P proven, C computed, S simulated, H heuristic.</p>"
                f"<div class=scroll><table><tr><th>Status<th>Level<th>Check<th>Part<th>Result</tr>{rows}</table></div>")


def work(slug: str, template: str, params: dict) -> None:
    job = JOBS[slug]
    try:
        with LOCK:
            job["step"] = "building and checking"
            b = pipeline.build(template, params, slug)
            if b.report.verdict == "pass":
                for step, fn in (("proving in Lean", pipeline.prove), ("slicing", pipeline.slice_), ("rendering the video", pipeline.render)):
                    job["step"] = step
                    fn(b)
        job["state"] = "done"
    except ValueError as e:
        job.update(state="error", step=str(e))
    except Exception:
        traceback.print_exc()
        job.update(state="error", step="internal error; see the terminal")


class Handler(BaseHTTPRequestHandler):
    server_version = "toys"

    def log_message(self, *a):
        pass

    def local(self) -> bool:
        """Refuse requests that reached us through another host name (DNS rebinding)."""
        ok = self.headers.get("Host", "") in {f"{h}:{self.server.server_port}" for h in ("127.0.0.1", "localhost")}
        if not ok:
            self.send_error(HTTPStatus.FORBIDDEN)
        return ok

    def send(self, body: bytes, kind="text/html; charset=utf-8", code=200, extra=()):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.local():
            return
        seg = [urllib.parse.unquote(s) for s in self.path.split("?")[0].split("/") if s]
        try:
            if not seg:
                return self.send(home())
            if seg[0] == "t" and len(seg) == 2 and seg[1] in TEMPLATES:
                t = TEMPLATES[seg[1]]
                return self.send(form(t, {"name": DEFAULT_NAME}))
            if seg[0] == "toy" and len(seg) == 2 and seg[1] == pipeline.safe_slug(seg[1]):
                return self.send(toy(seg[1]))
            if seg[0] == "file" and len(seg) >= 3:
                return self.file(seg[1:])
        except (FileNotFoundError, ValueError):
            pass
        self.send_error(HTTPStatus.NOT_FOUND)

    def file(self, seg: list[str]):
        p = OUT.joinpath(*seg).resolve()
        if OUT.resolve() not in p.parents or p.suffix not in TYPES or not p.is_file():
            return self.send_error(HTTPStatus.NOT_FOUND)
        data = p.read_bytes()
        rng = self.headers.get("Range", "")
        if rng.startswith("bytes=") and "," not in rng:           # browsers need ranges to seek in video
            a, _, z = rng[6:].partition("-")
            if a.isdigit() and (z == "" or z.isdigit()) and int(a) < len(data):
                lo, hi = int(a), min(int(z) if z else len(data) - 1, len(data) - 1)
                return self.send(data[lo:hi + 1], TYPES[p.suffix], 206, [("Content-Range", f"bytes {lo}-{hi}/{len(data)}")])
        self.send(data, TYPES[p.suffix], extra=[("Accept-Ranges", "bytes")])

    def do_POST(self):
        if not self.local():
            return
        seg = [urllib.parse.unquote(s) for s in self.path.split("/") if s]
        n = int(self.headers.get("Content-Length") or 0)
        if len(seg) != 2 or seg[0] != "t" or seg[1] not in TEMPLATES or n > 20_000:
            return self.send_error(HTTPStatus.NOT_FOUND)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(n).decode("utf8", "replace"), keep_blank_values=True).items()}
        if not secrets.compare_digest(q.pop("token", "").encode(), TOKEN.encode()):
            return self.send_error(HTTPStatus.FORBIDDEN)
        t, params = TEMPLATES[seg[1]], {}
        try:
            for k, v in q.items():
                f = t.Params.model_fields.get(k)
                params[k] = json.loads(v) if f and isinstance(f.default, (int, float, tuple)) else v
            p = t.Params(**params)
            slug = pipeline.safe_slug(f"{t.id}-{getattr(p, 'name', '') or getattr(p, 'initial', '')}")
        except ValueError as e:
            msg = "; ".join(f"{'.'.join(map(str, x['loc'])) or 'toy'}: {x['msg']}" for x in e.errors()) if hasattr(e, "errors") else str(e)
            return self.send(form(t, q, msg), code=400)
        if JOBS.get(slug, {}).get("state") != "running":
            JOBS[slug] = {"state": "running", "step": "waiting"}
            threading.Thread(target=work, args=(slug, t.id, p.model_dump()), daemon=True).start()
        self.send(b"", code=303, extra=[("Location", f"/toy/{urllib.parse.quote(slug)}")])


def make_server(port: int) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve(port: int) -> None:
    s = make_server(port)
    print(f"http://127.0.0.1:{s.server_port}/   (Ctrl+C to stop)")
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
