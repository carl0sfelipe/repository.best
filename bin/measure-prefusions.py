#!/usr/bin/env python3
"""How much an agent reads with a pre-fusion, and without it.

A synthetic measure, not a run of an agent. "Without" is only what the study
quotes: the README, the files and the issues with their comments, once each.
A real research opens more than that, and has to find it first.

Usage:
    GITHUB_TOKEN=... uv run --with tiktoken bin/measure-prefusions.py [SITE]
"""
import json
import os
import re
import statistics
import sys
import time
import urllib.parse
import urllib.request

SITE = sys.argv[1] if len(sys.argv) > 1 else "https://repository.best"
ROUNDS = 200 if "127.0.0.1" in SITE else 20


def get(url: str, **headers: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "repository-best-measure"} | headers)
    with urllib.request.urlopen(request, timeout=60) as reply:
        return reply.read().decode("utf-8", "replace")


def source(url: str) -> str:
    """The text of one source, without the frame of its page."""
    issue = re.fullmatch(r"https://github\.com/([^/]+/[^/]+)/issues/(\d+)", url)
    if issue:
        api = f"https://api.github.com/repos/{issue[1]}/issues/{issue[2]}"
        token = {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"]}
        one = json.loads(get(api, **token))
        comments = json.loads(get(api + "/comments?per_page=100", **token))
        return "\n".join([one["title"], one["body"] or "", *(comment["body"] for comment in comments)])
    if "/blob/" in url:
        return get(url.replace("https://github.com/", "https://raw.githubusercontent.com/").replace("/blob/", "/"))
    return ""  # a page of a registry: left out, so "without" is not inflated


def tool(query: str) -> str:
    """The answer of the MCP tool, over the real protocol."""
    url, kind = SITE + "/mcp", {"User-Agent": "repository-best-measure", "Accept": "application/json, text/event-stream", "Content-Type": "application/json"}

    def post(body: dict, **more: str):
        return urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), kind | more), timeout=60)

    start = post({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "measure", "version": "1"}}})
    session = {"mcp-session-id": start.headers["mcp-session-id"]} if start.headers["mcp-session-id"] else {}
    text = post({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {
        "name": "list_pre_fusions", "arguments": {"query": query}}}, **session).read().decode()
    line = next((line[5:] for line in text.splitlines() if line.startswith("data:")), text)
    return json.loads(line)["result"]["content"][0]["text"]


def main() -> None:
    import tiktoken

    count = lambda text: len(tiktoken.get_encoding("o200k_base").encode(text, disallowed_special=()))
    for study in json.loads(get(SITE + "/api/pre-fusions")):
        urls = sorted({point["source"] for sides in study["projects"].values() for side in sides.values() for point in side})
        start = time.perf_counter()
        texts = {url: source(url) for url in urls}
        spent = time.perf_counter() - start
        start = time.perf_counter()
        answer = tool(study["question"])
        fast = time.perf_counter() - start
        before, after = sum(map(count, texts.values())), count(answer)
        print(f'{study["slug"]}: {before} tokens in {sum(1 for text in texts.values() if text)} sources ({spent:.1f} s to fetch)'
              f' against {after} tokens in one answer ({fast * 1000:.0f} ms): {before / after:.1f} times less, {100 * (1 - after / before):.0f}%')
    slug = json.loads(get(SITE + "/api/pre-fusions"))[0]["slug"]
    ask = "/pre-fusions/new?" + urllib.parse.urlencode({"question": study["question"], "repo": study["repos"]}, doseq=True)
    for path in ("/pre-fusions", f"/pre-fusions/{slug}", ask, "/api/pre-fusions"):
        times = []
        for _ in range(ROUNDS):
            start = time.perf_counter()
            get(SITE + path)
            times.append((time.perf_counter() - start) * 1000)
        times.sort()
        print(f"{path[:44]:44} median {statistics.median(times):.1f} ms, p95 {times[int(ROUNDS * .95) - 1]:.1f} ms")


if __name__ == "__main__":
    main()
