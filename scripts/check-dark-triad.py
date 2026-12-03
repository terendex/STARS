"""Read-only check: is DARK TRIAD present in the live CTFd, with its members?"""
import configparser
import pathlib

import requests

config = configparser.ConfigParser()
config.read(pathlib.Path.cwd() / ".ctf" / "config")
API = config["config"]["url"].rstrip("/") + "/api/v1"
api = requests.Session()
api.headers.update({"Authorization": f"Token {config['config']['access_token']}",
                    "Content-Type": "application/json"})


def every(path):
    rows, page = [], 1
    while page:
        r = api.get(API + path, params={"page": page, "view": "admin"}, timeout=30)
        r.raise_for_status()
        rows += r.json()["data"]
        page = r.json()["meta"]["pagination"]["next"]
    return rows


teams = every("/teams")
match = [t for t in teams if t["name"].lower() == "dark triad"]
if not match:
    print("DARK TRIAD: NOT FOUND in CTFd.")
    raise SystemExit(1)

team = match[0]
tid = team["id"]
detail = api.get(API + f"/teams/{tid}", params={"view": "admin"}, timeout=30).json()["data"]
members = detail.get("members", [])
captain = detail.get("captain_id")

print(f"DARK TRIAD found  (team id {tid})")
print(f"Members: {len(members)}")
users = {u["id"]: u for u in every("/users")}
for uid in members:
    u = users.get(uid, {})
    tag = "  (captain)" if uid == captain else ""
    print(f"  - {u.get('name','?')}  [user id {uid}]  email={u.get('email') or '(none)'}{tag}")
