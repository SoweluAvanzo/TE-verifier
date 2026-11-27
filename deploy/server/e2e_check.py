"""deploy/server/e2e_check.py — one real login + chat turn through our own Caddy.

Runs INSIDE a throw-away te-platform container attached to the project's edge
network, so it needs no published port and never passes the Cloudflare PIN:

  docker run --rm --network te-verifier_edge -e ORIGIN="$(sed 's#/chat$##' CURRENT_URL)" \
    -v "$PWD/../te-restore/e2e_code:/code:ro" -v "$PWD/deploy/server/e2e_check.py:/e2e.py:ro" \
    te-platform:f34d185 /app/.venv/bin/python /e2e.py

/code holds the access code of a TEMPORARY test account (created just before,
disabled right after). The code is read from that file and never printed.
Expected output: login page 200, /mcp 404, api docs 404, foreign origin 403,
login 200, and a stream with tool_started, tool_finished, sources_found,
text_delta... and done.
"""

import os
import time
from collections import Counter

import httpx

origin = os.environ["ORIGIN"]
with open("/code") as f:
    code = f.read().strip()
headers = {"Host": "localhost", "Origin": origin, "Content-Type": "application/json"}
client = httpx.Client(base_url="http://caddy:80", headers=headers, timeout=600)

print(
    "login page:", client.get("/chat").status_code,
    "| /mcp:", client.post("/mcp").status_code,
    "| api docs:", client.get("/agent/docs").status_code,
)
foreign = client.post(
    "/agent/login", json={"access_code": "x"}, headers={"Origin": "https://evil.example"}
)
print("foreign origin login:", foreign.status_code)
login = client.post("/agent/login", json={"access_code": code})
print("login:", login.status_code)
# The session cookie is Secure (HTTPS only); inside the network we speak HTTP,
# so pass it on explicitly.
client.headers["Cookie"] = login.headers["set-cookie"].split(";")[0]
session_id = client.post("/agent/sessions", json={}).json()["session_id"]

start, first, kinds = time.time(), None, []
question = (
    "Search the literature for evidence on the velocity trap in local currencies "
    "and give one source in one sentence."
)
with client.stream(
    "POST", f"/agent/sessions/{session_id}/messages", json={"text": question}
) as stream:
    for line in stream.iter_lines():
        if line.startswith("event: "):
            kinds.append(line[7:])
            first = first or round(time.time() - start, 1)
print(
    "stream:", dict(Counter(kinds)),
    "| first event", first, "s | done", round(time.time() - start, 1), "s",
)
