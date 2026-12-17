"""deploy/server/e2e_check.py — one real login + chat turn through our own Caddy.

Runs INSIDE a throw-away te-platform container attached to the project's edge
network, so it needs no published port and does not go through the front proxy:

  docker run --rm --network te-verifier_edge -e ORIGIN="$(sed 's#/chat$##' CURRENT_URL)" \
    -v "$PWD/../te-restore/e2e_code:/code:ro" -v "$PWD/../te-restore/site_login:/site_login:ro" \
    -v "$PWD/deploy/server/e2e_check.py:/e2e.py:ro" \
    te-platform:f34d185 /app/.venv/bin/python /e2e.py

/code holds the access code of a TEMPORARY test account (created just before,
disabled right after); /site_login holds the site password as "user:password"
(the account in secrets/caddy_site_auth). Both are read from their files and
never printed.
Expected output: no site password 401, login page 200, /mcp 404, api docs 404,
foreign origin 403, login 200, and a stream with tool_started, tool_finished,
sources_found, text_delta... and done.
"""

import os
import time
from collections import Counter

import httpx

origin = os.environ["ORIGIN"]
with open("/code") as f:
    code = f.read().strip()
with open("/site_login") as f:
    site_user, site_password = f.read().strip().split(":", 1)
headers = {"Host": "localhost", "Origin": origin, "Content-Type": "application/json"}
print(
    "no site password:",
    httpx.get("http://caddy:80/login", headers=headers, timeout=30).status_code,
)
client = httpx.Client(
    base_url="http://caddy:80", headers=headers, timeout=600,
    auth=httpx.BasicAuth(site_user, site_password),
)

print(
    "login page:", client.get("/login").status_code,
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
