"""Idea catalogue: pictures, descriptions and models from sources that offer an API, with their licences.

Nothing is bulk-scraped. Sites whose terms or servers refuse automated access are not visited. Files are
downloaded only on request, only under a licence that allows reuse, and are data: they are never executed.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import ROOT

CATALOGUE = ROOT / "ideas" / "catalogue.json"
AGENT = "toy-ideas/0.1"                      # deliberately generic: no personal or project details are sent
FREE = re.compile(r"^(public domain|cc0|cc[ -]by([ -]sa)?([ -]\d\.\d.*)?|pdm.*|mit|bsd.*|apache.*|unlicense|0bsd)$", re.I)
TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "application/pdf": ".pdf"}


def _get(url: str, limit: int = 40_000_000) -> tuple[bytes, str]:
    if urllib.parse.urlsplit(url).scheme != "https":
        raise ValueError("only https is allowed")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=30) as r:
        data = r.read(limit + 1)
        if len(data) > limit:
            raise ValueError("file too large")
        return data, r.headers.get_content_type()


def commons(query: str, n: int = 8) -> list[dict]:
    """Wikimedia Commons files with licence and author."""
    q = urllib.parse.urlencode(dict(action="query", format="json", generator="search", gsrsearch=query, gsrnamespace=6,
                                    gsrlimit=n, prop="imageinfo", iiprop="extmetadata|url|mime", iiurlwidth=1000))
    pages = json.loads(_get("https://commons.wikimedia.org/w/api.php?" + q)[0]).get("query", {}).get("pages", {}).values()
    out = []
    for p in pages:
        i = p["imageinfo"][0]
        m = i["extmetadata"]
        lic = m.get("LicenseShortName", {}).get("value", "")
        strip = lambda s: re.sub(r"<[^>]+>", "", s)[:300].strip()  # noqa: E731
        out.append({"source": "commons", "title": p["title"][5:], "url": i["descriptionurl"], "licence": lic,
                    "reusable": bool(FREE.match(lic)), "author": strip(m.get("Artist", {}).get("value", "")),
                    "description": strip(m.get("ImageDescription", {}).get("value", "")),
                    "file": i.get("thumburl") if i["mime"].startswith("image/") else i["url"], "kind": "image" if
                    i["mime"].startswith("image/") else "document"})
    return out


def github(query: str, n: int = 8) -> list[dict]:
    """Open-source parametric models. Read the licence; the code is a reference and is never run."""
    q = urllib.parse.urlencode(dict(q=query, sort="stars", per_page=n))
    out = []
    for r in json.loads(_get("https://api.github.com/search/repositories?" + q)[0]).get("items", []):
        lic = (r["license"] or {}).get("spdx_id") or "none stated"
        out.append({"source": "github", "title": r["full_name"], "url": r["html_url"], "licence": lic,
                    "reusable": bool(FREE.match(lic)), "author": r["owner"]["login"],
                    "description": (r["description"] or "")[:300], "kind": "model"})
    return out


def search(query: str, n: int = 8) -> list[dict]:
    res = commons(query, n)
    time.sleep(1)
    return res + github(query + " openscad", n)


def load() -> list[dict]:
    return json.loads(CATALOGUE.read_text(encoding="utf8")) if CATALOGUE.exists() else []


def add(entry: dict) -> None:
    items = [e for e in load() if e["url"] != entry["url"]] + [entry]
    CATALOGUE.parent.mkdir(exist_ok=True)
    CATALOGUE.write_text(json.dumps(items, indent=1, ensure_ascii=False) + "\n", encoding="utf8")


def fetch(entry: dict, folder: Path | None = None) -> Path:
    """Download one picture or document, if its licence allows reuse. The licence is stored beside it."""
    if not entry.get("reusable") or not entry.get("file"):
        raise ValueError(f"{entry['title']}: licence '{entry['licence']}' does not allow reuse, or there is no file")
    data, kind = _get(entry["file"])
    if kind not in TYPES:
        raise ValueError(f"unexpected file type {kind}")
    folder = folder or ROOT / "ideas" / "files"
    folder.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^A-Za-z0-9]+", "-", entry["title"])[:60].strip("-").lower() or "item"
    f = folder / (stem + TYPES[kind])
    f.write_bytes(data)
    f.with_suffix(".licence.txt").write_text(
        f"{entry['title']}\n{entry['url']}\n{entry['author']}\n{entry['licence']}\n", encoding="utf8")
    return f
