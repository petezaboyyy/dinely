"""Measure PostgREST latency of the new Supabase project from this machine."""
import statistics
import time
import http.client
import urllib.request

env = {}
with open(".env") as f:
    for line in f:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")

project_url = env["SUPABASE_PROJECT_URL"].rstrip("/")
key = env["SUPABASE_SERVICE_ROLE_KEY"]
host = project_url.replace("https://", "")
hdrs = {"apikey": key, "Authorization": f"Bearer {key}"}


def fmt(ts):
    return f"min {min(ts)*1000:.0f}ms / median {statistics.median(ts)*1000:.0f}ms / max {max(ts)*1000:.0f}ms"


fresh = []
for _ in range(3):
    t0 = time.perf_counter()
    req = urllib.request.Request(f"{project_url}/rest/v1/", headers=hdrs)
    with urllib.request.urlopen(req) as r:
        r.read()
    fresh.append(time.perf_counter() - t0)
print(f"PostgREST FRESH connection : {fmt(fresh)}")

conn = http.client.HTTPSConnection(host)
warm = []
for _ in range(10):
    t0 = time.perf_counter()
    conn.request("GET", "/rest/v1/", headers=hdrs)
    resp = conn.getresponse()
    resp.read()
    warm.append(time.perf_counter() - t0)
conn.close()
print(f"PostgREST WARM  keep-alive : {fmt(warm)}  (status {resp.status})")
