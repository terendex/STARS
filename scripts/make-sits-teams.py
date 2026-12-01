"""Adds the SITS 2026 teams from the submitted roster: real team names, each
player's codename as their CTFd login name, and their school email attached.
Unlike make-teams.py (random NATO call-sign teams), the names here are fixed.

    cd sits
    docker compose run --rm --entrypoint python ctfcli ../scripts/make-sits-teams.py

Safe to run again: a team whose name already exists in CTFd is skipped, so a
second run only adds what is missing. Each new team gets a random team password
and each player a random password; all of them go in sits/LOGINS.txt and are
never printed. The first player listed is the team's captain. Run it from the
folder whose .ctf/config points at the CTFd, because it reads the admin token
there.

Note on the roster: FSOCIETY and STAR{J4K3_M4Z4} were submitted with the same
three students (same emails). CTFd ties each account to one team, so only
FSOCIETY is created here; STAR{J4K3_M4Z4} is intentionally left out.
"""
import configparser
import datetime
import pathlib
import secrets
import sys

import requests

# Passwords: two easy-to-spell words and a number, like make-teams.py. No team
# or codename words, so a password never looks like a name.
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

# One team per entry: the team name, then its players as
# (codename, "Surname, First", email). The first player is the captain.
DOMAIN = "slc-sflu.edu.ph"
ROSTER = [
    ("Almar and the Chipmunk", [
        ("Shinra",          "Acopra, John Alvin P.",      "25200035"),
        ("Daneshie",        "Dajao, Naomi Danielle D.",   "25100913"),
        ("Marvs",           "Cariaso, John Marvin B.",    "25200052"),
    ]),
    ("ASTRAL1S", [
        ("loafbreadmatcha", "Tibayan, Sofia Lois M.",     "25100062"),
        ("sushi",           "Narceda, Michael Julian D.", "25100075"),
        ("kabaneri",        "Guloy, Jherwin Christian S.","25100270"),
    ]),
    ("Chatgepete", [
        ("AI",              "Is-isa, Zendrix",            "24100834"),
        ("Claude",          "Santillana",                 "25100982"),
        ("Chatgpt",         "Arguelles, Lawrence",        "24100039"),
    ]),
    ("FSOCIETY", [
        ("L",               "Dictaan, Carl Vincent B.",   "26100947"),
        ("MR YOSO",         "Bio, Ifan James C.",         "26100861"),
        ("Rey",             "Felipe, Rey Lawrence N.",    "25100297"),
    ]),
    ("MAD", [
        ("D",               "Bugayong, David Raphael N.", "24100401"),
        ("A",               "Oblero, Antonio",            "24100008"),
        ("M",               "Lomboy, Marc Romulus",       "23150072"),
    ]),
    ("ParaKayVonh", [
        ("Fishda",          "Figueroa, Michael Shinlee C.","24100148"),
        ("Batute",          "Valentino, Eric Ace S.",     "24100205"),
        ("Zue",             "Aquino, Justine D.",         "24100276"),
    ]),
    ("Team Vonh", [
        ("Neo",             "Malnes, Arckiel Dominique G.","24100911"),
        ("swift",           "Castro, Rhonwell N.",        "24101105"),
        ("Exia",            "Obiacoro, Jeremiah C.",      "24100233"),
    ]),
    ("Triad", [
        ("Primo",           "Fernandez, John Angelo Lawrence G.","24100009"),
        ("Tong",            "Fontanilla, Angeline Franchelle C.","24100303"),
        ("Karug",           "Vendillo, Irvin T.",         "24100313"),
    ]),
]


def new_password():
    return f"{secrets.choice(WORDS)}-{secrets.choice(WORDS)}-{100 + secrets.randbelow(900)}"


class Refused(Exception):
    pass


config = configparser.ConfigParser()
config.read(pathlib.Path.cwd() / ".ctf" / "config")
API = config["config"]["url"].rstrip("/") + "/api/v1"
api = requests.Session()
# CTFd only accepts the token on JSON requests.
api.headers.update({"Authorization": f"Token {config['config']['access_token']}",
                    "Content-Type": "application/json"})


def call(method, path, body=None):
    reply = api.request(method, API + path, json=body, timeout=30)
    if not reply.ok:
        raise Refused(f"CTFd refused {method} {path} ({reply.status_code}): {reply.text[:300]}")
    return reply.json().get("data")


def every(path):
    """Every row of a CTFd list, including hidden and banned ones."""
    rows, page = [], 1
    while page:
        reply = api.get(API + path, params={"page": page, "view": "admin"}, timeout=30)
        reply.raise_for_status()
        rows += reply.json()["data"]
        page = reply.json()["meta"]["pagination"]["next"]
    return rows


size = int(call("GET", "/configs/team_size")["value"] or 3)
taken_teams = {team["name"].lower() for team in every("/teams")}
taken_names = {user["name"].lower() for user in every("/users")}
taken_emails = {(user.get("email") or "").lower() for user in every("/users")}

# Stop before touching CTFd if the roster would clash with accounts already
# there (other than whole teams we skip), so a half-made run can't happen.
problems = []
for team, members in ROSTER:
    if team.lower() in taken_teams:
        continue
    for codename, real, sid in members:
        email = f"{sid}@{DOMAIN}"
        if codename.lower() in taken_names:
            problems.append(f"login name '{codename}' ({team}) is already in CTFd")
        if email.lower() in taken_emails:
            problems.append(f"email {email} ({team}) is already in CTFd")
if problems:
    sys.exit("Nothing was changed. Fix these first:\n  - " + "\n  - ".join(problems))

LOGINS = pathlib.Path.cwd() / "LOGINS.txt"
added = 0
with LOGINS.open("a", encoding="utf-8") as logins:
    if logins.tell() == 0:
        logins.write("CTFd logins. Keep this file to yourself.\n")
    logins.write(f"\nMade by scripts/make-sits-teams.py on {datetime.date.today()}. Each player logs in "
                 "with their codename (or email) and password.\nThey're already on their team, so they "
                 "don't need its password.\n")
    for team, members in ROSTER:
        if team.lower() in taken_teams:
            print(f"Team {team} already exists; skipped.")
            continue
        made = []
        try:
            team_password = new_password()
            team_id = call("POST", "/teams", {"name": team, "password": team_password})["id"]
            made.append(f"/teams/{team_id}")
            lines = ["", f"{team} (team password {team_password})"]
            for index, (codename, real, sid) in enumerate(members):
                email = f"{sid}@{DOMAIN}"
                password = new_password()
                user = call("POST", "/users", {"name": codename, "email": email, "password": password})
                made.append(f"/users/{user['id']}")
                # CTFd's user-create can ignore the email field, so set it explicitly.
                call("PATCH", f"/users/{user['id']}", {"email": email})
                call("POST", f"/teams/{team_id}/members", {"user_id": user["id"]})
                if index == 0:
                    call("PATCH", f"/teams/{team_id}", {"captain_id": user["id"]})
                tag = "   (captain)" if index == 0 else ""
                lines.append(f"  {codename} / {password}{tag}   -  {real} - {email}")
            taken_teams.add(team.lower())
        except Refused as error:
            # Undo this team, so running the script again is safe.
            for path in reversed(made):
                api.delete(API + path, timeout=30)
            sys.exit(f"{error}\nUndid team {team}. Any teams listed above it were made.")
        logins.write("\n".join(lines) + "\n")
        logins.flush()
        print(f"Made team {team}: {', '.join(c for c, _, _ in members)}")
        added += 1

print(f"Added {added} team(s). Their passwords are in LOGINS.txt.")
