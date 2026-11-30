#!/usr/bin/env python3
"""ghweek - what actually changed in a GitHub repo, in one readable Markdown page.

    ghweek sharkdp/fd
    ghweek torvalds/linux --since 30d --limit 10
    ghweek owner/repo --since 2026-11-01 --out weekly.md
    ghweek owner/repo --json > data.json

Single file, Python 3.8+, standard library only.
Set GITHUB_TOKEN to raise the rate limit from 60/h to 5000/h.
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

API = "https://api.github.com"
UA = "ghweek/1.0"


def fail(msg):
    print("ghweek: " + msg, file=sys.stderr)
    raise SystemExit(1)


def token():
    return os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""


def api(path, retries=4):
    t = token()
    last = None
    for attempt in range(1, retries + 1):
        req = urllib.request.Request(API + path, headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": UA,
            "X-GitHub-Api-Version": "2022-11-28",
        })
        if t:
            req.add_header("Authorization", "Bearer " + t)
        try:
            with urllib.request.urlopen(req, timeout=45) as r:
                return json.load(r), r.headers
        except urllib.error.HTTPError as e:
            if e.code == 404:
                fail("not found: " + path)
            if e.code in (403, 429):
                fail("rate limit hit, set GITHUB_TOKEN and retry")
            if e.code == 401:
                fail("bad credentials, check GITHUB_TOKEN")
            if e.code < 500:
                fail("HTTP %s on %s" % (e.code, path))
            last = e
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
            last = e
        if attempt < retries:
            print("  retry %d/%d after: %s" % (attempt, retries, last), file=sys.stderr)
            time.sleep(attempt)
    fail("network error after %d attempts: %s" % (retries, last))


def paged(path, stop=None, max_pages=10):
    """Collect pages of a list endpoint until exhausted, or stop(last_item) is True."""
    out = []
    for page in range(1, max_pages + 1):
        sep = "&" if "?" in path else "?"
        batch, _ = api("%s%spage=%d" % (path, sep, page))
        if not isinstance(batch, list):
            break
        out.extend(batch)
        if len(batch) < 100:
            break
        if stop and batch and stop(batch[-1]):
            break
    return out


def parse_since(s):
    m = re.fullmatch(r"(\d+)\s*([dwm])", s.strip().lower())
    if m:
        n, unit = int(m.group(1)), m.group(2)
        days = n * {"d": 1, "w": 7, "m": 30}[unit]
        return datetime.now(timezone.utc) - timedelta(days=days)
    try:
        d = datetime.fromisoformat(s.strip())
    except ValueError:
        fail("bad --since %r, use 7d / 2w / 3m / 2026-11-01" % s)
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d


def iso(d):
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def when(s):
    return s[:10] if s else ""


def collect(repo, since):
    data = {}
    info, _ = api("/repos/" + repo)
    data["repo"] = repo
    data["description"] = info.get("description") or ""
    data["stars"] = info.get("stargazers_count") or 0
    data["language"] = info.get("language") or ""
    data["archived"] = bool(info.get("archived"))

    commits = paged("/repos/%s/commits?since=%s" % (repo, iso(since)))
    data["commits"] = [{
        "sha": c["sha"][:7],
        "message": (c.get("commit", {}).get("message") or "").splitlines()[0],
        "author": (c.get("author") or {}).get("login")
                  or (c.get("commit", {}).get("author") or {}).get("name") or "?",
        "date": (c.get("commit", {}).get("author") or {}).get("date") or "",
    } for c in commits]

    def old_enough(pr):
        return (pr.get("updated_at") or "") < iso(since)

    pulls = paged("/repos/%s/pulls?state=closed&sort=updated&direction=desc" % repo,
                  stop=old_enough)
    merged = []
    for p in pulls:
        m = p.get("merged_at")
        if not m or m < iso(since):
            continue
        merged.append({
            "number": p["number"],
            "title": p["title"],
            "author": (p.get("user") or {}).get("login") or "?",
            "merged_at": m,
            "url": p["html_url"],
            "labels": [l["name"] for l in p.get("labels") or []],
        })
    data["merged"] = merged

    issues = paged("/repos/%s/issues?state=all&since=%s" % (repo, iso(since)))
    opened, closed = [], []
    for it in issues:
        if "pull_request" in it:
            continue
        row = {
            "number": it["number"],
            "title": it["title"],
            "author": (it.get("user") or {}).get("login") or "?",
            "url": it["html_url"],
            "labels": [l["name"] for l in it.get("labels") or []],
            "created_at": it["created_at"],
            "closed_at": it.get("closed_at"),
        }
        if it["created_at"] >= iso(since):
            opened.append(row)
        if it.get("closed_at") and it["closed_at"] >= iso(since):
            closed.append(row)
    data["issues_opened"] = opened
    data["issues_closed"] = closed

    releases = []
    try:
        releases, _ = api("/repos/%s/releases?per_page=5" % repo, retries=6)
    except SystemExit:
        print("  warning: could not fetch releases, skipping that section", file=sys.stderr)
    data["releases"] = [{
        "tag": r.get("tag_name"),
        "name": r.get("name") or r.get("tag_name"),
        "published_at": r.get("published_at") or r.get("created_at") or "",
        "url": r.get("html_url"),
        "prerelease": bool(r.get("prerelease")),
        "body": (r.get("body") or "").strip(),
    } for r in releases if (r.get("published_at") or "") >= iso(since)]
    return data


def bar(n, width=24):
    return "#" * min(width, n)


def render_md(d, since, until, limit):
    L = []
    a = L.append
    a("# %s: %s to %s" % (d["repo"], when(iso(since)), when(iso(until))))
    if d["description"]:
        a("")
        a("> " + d["description"])
    a("")
    a("**%d commits** by %d contributors | **%d merged PRs** | **%d new issues** "
      "(%d closed) | **%d releases**"
      % (len(d["commits"]), len({c["author"] for c in d["commits"]}),
         len(d["merged"]), len(d["issues_opened"]), len(d["issues_closed"]),
         len(d["releases"])))

    if d["releases"]:
        a("")
        a("## Releases")
        for r in d["releases"]:
            flag = " (pre-release)" if r["prerelease"] else ""
            a("")
            a("### %s (%s)%s" % (r["name"], when(r["published_at"]), flag))
            body = r["body"]
            if body:
                a("")
                for ln in [x for x in body.splitlines() if x.strip()][:12]:
                    a(ln if ln.lstrip().startswith(("#", "-", "*", ">", "|")) else "  " + ln)

    if d["merged"]:
        a("")
        a("## Merged")
        for p in d["merged"][:limit]:
            lab = (" [\x60" + "\x60 \x60".join(p["labels"]) + "\x60]") if p["labels"] else ""
            a("- #%d %s (@%s)%s" % (p["number"], p["title"], p["author"], lab))
        if len(d["merged"]) > limit:
            a("- ... and %d more" % (len(d["merged"]) - limit))

    if d["issues_opened"]:
        a("")
        a("## New issues")
        for i in d["issues_opened"][:limit]:
            a("- #%d %s (@%s)" % (i["number"], i["title"], i["author"]))
        if len(d["issues_opened"]) > limit:
            a("- ... and %d more" % (len(d["issues_opened"]) - limit))

    if d["issues_closed"]:
        a("")
        a("## Closed issues")
        for i in d["issues_closed"][:limit]:
            a("- #%d %s" % (i["number"], i["title"]))
        if len(d["issues_closed"]) > limit:
            a("- ... and %d more" % (len(d["issues_closed"]) - limit))

    if d["commits"]:
        by = {}
        for c in d["commits"]:
            by[c["author"]] = by.get(c["author"], 0) + 1
        a("")
        a("## Contributors")
        a("")
        a("| who | commits |")
        a("| --- | --- |")
        for who, n in sorted(by.items(), key=lambda kv: -kv[1])[:8]:
            a("| @%s | %d %s |" % (who, n, bar(n)))

        a("")
        a("## Recent commits")
        for c in d["commits"][:limit]:
            a("- \x60%s\x60 %s (@%s)" % (c["sha"], c["message"][:100], c["author"]))
        if len(d["commits"]) > limit:
            a("- ... and %d more" % (len(d["commits"]) - limit))

    if not any([d["commits"], d["merged"], d["issues_opened"],
                d["issues_closed"], d["releases"]]):
        a("")
        a("_Nothing happened in this window. Try a longer --since._")

    return "\n".join(L).rstrip() + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="ghweek",
        description="Summarize what changed in a GitHub repo over a time window.")
    p.add_argument("repo", help="owner/repo")
    p.add_argument("--since", default="7d", help="7d / 2w / 3m / 2026-11-01 (default: 7d)")
    p.add_argument("--limit", type=int, default=20, help="max rows per section (default: 20)")
    p.add_argument("--json", action="store_true", help="print collected JSON instead of Markdown")
    p.add_argument("--out", help="write the Markdown to a file instead of stdout")
    args = p.parse_args(argv)

    repo = args.repo.strip().strip("/")
    if repo.count("/") != 1:
        fail("expected owner/repo, got %r" % args.repo)
    since = parse_since(args.since)
    until = datetime.now(timezone.utc)

    d = collect(repo, since)
    d["window"] = {"since": iso(since), "until": iso(until)}

    if args.json:
        text = json.dumps(d, indent=2, ensure_ascii=False)
    else:
        text = render_md(d, since, until, args.limit)

    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        print("wrote %s (%d bytes)" % (args.out, len(text.encode("utf-8"))), file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
