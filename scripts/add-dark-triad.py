"""Adds the one late-submitted SITS team, DARK TRIAD, with no school emails.

    cd sits
    docker compose run --rm --entrypoint python ctfcli ../scripts/add-dark-triad.py

Unlike make-sits-teams.py, this team's players gave codenames only, no student
IDs, so no @slc-sflu.edu.ph email is attached. CTFd still needs the email field
to be present and unique, so if it refuses an email-less account the script
falls back to a non-deliverable internal placeholder (<codename>@dark-triad.local).

Safe to run again: if the team already exists in CTFd it is skipped. A random
team password and a random per-player password go in sits/LOGINS.txt and are
never printed. The first player listed (Neon) is the captain. Run it from the
folder whose .ctf/config points at the CTFd, because it reads the admin token
there.
"""
import configparser
import datetime
import pathlib
import re
import secrets
import sys

import requests

TEAM = "DARK TRIAD"
# (codename / CTFd login, "Surname, First"). First player is the captain.
MEMBERS = [
    ("Neon", "Umawing, Anatin P."),
    ("YORU", "Mkato, Siet Rhanoe A."),
    ("Jeff", "Acosta, Alexandra Louise A."),
]
# Used only if CTFd refuses an email-less account. Not a real mailbox.
PLACEHOLDER_DOMAIN = "dark-triad.local"

# Same password style as make-sits-teams.py: two easy words and a number, none
# of them a team or codename word.
WORDS = """
    amber anchor anvil apple arrow aspen autumn bamboo basil beacon berry birch
    blossom breeze bright brook button cactus candle canoe canyon cedar cherry
    cider clover cobalt compass cookie coral cotton crystal daisy dune ember
    feather fern flint forest fossil frost garden ginger glacier granite harbor
    harvest hazel honey island ivory jasmine juniper kettle lagoon lantern lemon
    lily lotus magnet maple marble meadow melon mint moss nectar ocean olive
    orchid pebble pencil pepper pillow pine plum prairie quartz reef ribbon
    river rocket saddle sage spruce summit sunny thunder timber topaz tulip
    valley velvet violet walnut willow winter acorn cloud mango copper
""".split()


def new_password():
    return f"{secrets.choice(WORDS)}-{secrets.choice(WORDS)}-{100 + secrets.randbelow(900)}"


def placeholder_email(codename):
    slug = re.sub(r"[^a-z0-9]+", "-", codename.lower()).strip("-")
    return f"{slug}@{PLACEHOLDER_DOMAIN}"


class Refused(Exception):
    pass


config = configparser.ConfigParser()
config.read(pathlib.Path.cwd() / ".ctf" / "config")
API = config["config"]["url"].rstrip("/") + "/api/v1"
api = requests.Session()
api.headers.update({"Authorization": f"Token {config['config']['access_token']}",
                    "Content-Type": "application/json"})


def call(method, path, body=None):
    reply = api.request(method, API + path, json=body, timeout=30)
    if not reply.ok:
        raise Refused(f"CTFd refused {method} {path} ({reply.status_code}): {reply.text[:300]}")
    return reply.json().get("data")


def every(path):
    rows, page = [], 1
    while page:
        reply = api.get(API + path, params={"page": page, "view": "admin"}, timeout=30)
        reply.raise_for_status()
        rows += reply.json()["data"]
        page = reply.json()["meta"]["pagination"]["next"]
    return rows


def create_user(codename, password):
    """Try with no email; fall back to a placeholder only if CTFd insists.
    Returns (user_data, email_or_None)."""
    reply = api.post(API + "/users", json={"name": codename, "password": password}, timeout=30)
    if reply.ok:
        return reply.json().get("data"), None
    email = placeholder_email(codename)
    reply = api.post(API + "/users",
                     json={"name": codename, "email": email, "password": password}, timeout=30)
    if reply.ok:
        data = reply.json().get("data")
        # CTFd's user-create can ignore the email field, so set it explicitly.
        call("PATCH", f"/users/{data['id']}", {"email": email})
        return data, email
    raise Refused(f"CTFd refused creating user '{codename}' ({reply.status_code}): {reply.text[:300]}")


taken_teams = {team["name"].lower() for team in every("/teams")}
taken_names = {user["name"].lower() for user in every("/users")}
taken_emails = {(user.get("email") or "").lower() for user in every("/users")}

if TEAM.lower() in taken_teams:
    sys.exit(f"Team {TEAM} already exists in CTFd. Nothing to do.")

# Stop before touching CTFd if anything would clash.
problems = []
for codename, real in MEMBERS:
    if codename.lower() in taken_names:
        problems.append(f"login name '{codename}' is already in CTFd")
    if placeholder_email(codename) in taken_emails:
        problems.append(f"placeholder email {placeholder_email(codename)} is already in CTFd")
if problems:
    sys.exit("Nothing was changed. Fix these first:\n  - " + "\n  - ".join(problems))

LOGINS = pathlib.Path.cwd() / "LOGINS.txt"
made = []
try:
    team_password = new_password()
    team_id = call("POST", "/teams", {"name": TEAM, "password": team_password})["id"]
    made.append(f"/teams/{team_id}")
    lines = ["", f"{TEAM} (team password {team_password})"]
    used_placeholder = False
    for index, (codename, real) in enumerate(MEMBERS):
        password = new_password()
        user, email = create_user(codename, password)
        made.append(f"/users/{user['id']}")
        call("POST", f"/teams/{team_id}/members", {"user_id": user["id"]})
        if index == 0:
            call("PATCH", f"/teams/{team_id}", {"captain_id": user["id"]})
        tag = "   (captain)" if index == 0 else ""
        shown_email = email if email else "(no email)"
        if email:
            used_placeholder = True
        lines.append(f"  {codename} / {password}{tag}   -  {real} - {shown_email}")
except Refused as error:
    for path in reversed(made):
        api.delete(API + path, timeout=30)
    sys.exit(f"{error}\nUndid team {TEAM}; nothing was left half-made.")

with LOGINS.open("a", encoding="utf-8") as logins:
    if logins.tell() == 0:
        logins.write("CTFd logins. Keep this file to yourself.\n")
    logins.write(f"\nMade by scripts/add-dark-triad.py on {datetime.date.today()}. Each player logs in "
                 "with their codename and password.\nThey're already on their team, so they don't need "
                 "its password.\n")
    logins.write("\n".join(lines) + "\n")

print(f"Made team {TEAM}: {', '.join(c for c, _ in MEMBERS)} (captain {MEMBERS[0][0]}).")
if used_placeholder:
    print(f"CTFd required an email, so each account got a non-deliverable "
          f"{PLACEHOLDER_DOMAIN} placeholder.")
else:
    print("Accounts were created with no email.")
print("Passwords are in sits/LOGINS.txt.")
