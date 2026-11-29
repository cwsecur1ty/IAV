"""Defence-in-depth check for the cachecade-redis patched control (run in the labtest solver container on
the patched instance's network): even WITH the cache password, a rewritten or forged session must not
reach /admin, while a genuine guest session keeps working."""
import json
import os
import sys

import redis
import requests

web = "http://web:8080"
r = redis.Redis(host="cache", port=6379, password=os.environ["CACHE_PASSWORD"], decode_responses=True)
s = requests.Session()
s.post(f"{web}/login", data={"username": "guest", "password": "insert-coin"}, allow_redirects=False)
sid = s.cookies.get("cc_session")
stored = json.loads(r.get(f"session:{sid}"))
print("stored guest session fields:", sorted(stored), "| has sig:", "sig" in stored)
print("guest /:", s.get(f"{web}/").status_code, "| guest shown as viewer:", "Guest Player (viewer)" in s.get(f"{web}/").text)
print("guest /admin:", s.get(f"{web}/admin", allow_redirects=False).status_code)
stored["role"] = "admin"  # keep the old signature: it no longer matches
r.set(f"session:{sid}", json.dumps(stored), keepttl=True)
a = s.get(f"{web}/admin", allow_redirects=False)
print("rewritten session /admin:", a.status_code, a.headers.get("Location"), "| flag shown:", "IAV{" in a.text)
r.set("session:forged0001", json.dumps({"user": "admin", "name": "x", "role": "admin"}))
b = requests.get(f"{web}/admin", cookies={"cc_session": "forged0001"}, allow_redirects=False)
print("forged unsigned session /admin:", b.status_code, b.headers.get("Location"), "| flag shown:", "IAV{" in b.text)
sys.exit(0 if a.status_code == 302 and b.status_code == 302 else 1)
