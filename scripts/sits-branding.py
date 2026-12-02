r"""Applies the SITS "CyberSiege" branding to a running CTFd: the CYBERSIEGE
logo and favicon, the near-black navy navbar colour that matches the logo, a
CYBERSIEGE banner on the home page, and a Teams page showing every team's logo.

    cd sits
    docker compose run --rm --entrypoint python ctfcli ../scripts/sits-branding.py

or, from the repo root:

    scripts\sits.ps1 branding        (Windows)
    bash scripts/sits.sh branding    (Linux)

It reads the admin token from .ctf/config and the images from sits/branding/
(rebuilt from the raw logos in sits/branding/sources/ by
scripts/sits-branding-assets.py). Run it from the folder whose .ctf/config
points at the CTFd.

Safe to run again: it replaces its own uploaded images and rewrites its page
instead of piling up copies. SITS must be running first (scripts\sits.ps1 start).
"""
import configparser
import json
import mimetypes
import pathlib
import re
import sys

import requests

# The home page text, reused so the banner sits above the usual "How to play".
from home_page import PAGES

NAVY = "#0b1220"          # navbar + caption colour, matched to the logo's black
ROOT = pathlib.Path.cwd()
BRAND = ROOT / "branding"

# Injected into theme_header: when a player is logged into a team, recolour the
# navbar to that team's shade and show a slim team banner under it. __DATA__ is
# replaced with the team map. Markers let a re-run swap it cleanly.
TEAM_BLOCK = r'''<!-- sits-team:start -->
<style>
#sits-teamband{display:flex;align-items:center;gap:26px;justify-content:center;
  padding:20px;background:var(--theme-color);color:#fff;
  border-bottom:1px solid rgba(255,255,255,.14);}
#sits-teamband .sits-chip{display:inline-flex;align-items:center;justify-content:center;
  height:150px;min-width:150px;padding:10px 24px;border-radius:16px;background:var(--sits-bg,#0b1220);}
#sits-teamband .sits-chip img{height:134px;width:auto;max-width:600px;object-fit:contain;display:block;}
#sits-teamband .sits-tn{font-weight:700;letter-spacing:.4px;font-size:2.1rem;}
</style>
<script>window.SITS_TEAMS=__DATA__;</script>
<script>(function(){
 function norm(s){return (s||"").toLowerCase().replace(/[^a-z0-9]/g,"");}
 function esc(s){return (s||"").replace(/[&<>"]/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;"}[c];});}
 function go(){
  var init=window.init||{}, t=(window.SITS_TEAMS||{})[norm(init.teamName)];
  if(!t) return;
  document.documentElement.style.setProperty("--theme-color", t.navbar||"#0b1220");
  if(document.getElementById("sits-teamband")) return;
  var d=document.createElement("div"); d.id="sits-teamband";
  d.style.setProperty("--sits-bg", t.light ? (t.bg||"#ffffff") : "transparent");
  d.innerHTML='<span class="sits-chip"><img alt="" src="'+t.logo+'"></span><span class="sits-tn">'+esc(init.teamName)+'</span>';
  // The navbar is position:fixed, so put the band at the top of <main> (which is
  // padded to clear the navbar) -- not after the navbar, where it hides behind it.
  var main=document.querySelector("main")||document.querySelector("#content")||document.querySelector("[role=main]");
  if(main){main.insertBefore(d, main.firstChild);}
  else{var nav=document.querySelector("nav.navbar")||document.querySelector("nav"); if(nav&&nav.insertAdjacentElement){nav.insertAdjacentElement("afterend", d);}}
 }
 if(document.readyState!=="loading") go(); else document.addEventListener("DOMContentLoaded", go);
})();</script>
<!-- sits-team:end -->'''

config = configparser.ConfigParser()
config.read(ROOT / ".ctf" / "config")
if "config" not in config:
    sys.exit(f"No .ctf/config in {ROOT}. Run this from the sits folder, after setup.")
URL = config["config"]["url"].rstrip("/")
API = URL + "/api/v1"
TOKEN = config["config"]["access_token"]

api = requests.Session()
api.headers.update({"Authorization": f"Token {TOKEN}", "Content-Type": "application/json"})


def call(method, path, body=None):
    reply = api.request(method, API + path, json=body, timeout=30)
    if not reply.ok:
        sys.exit(f"CTFd refused {method} {path} ({reply.status_code}): {reply.text[:300]}")
    return reply.json().get("data")


def every(path):
    rows, page = [], 1
    while page:
        reply = api.get(API + path, params={"page": page, "view": "admin"}, timeout=30)
        reply.raise_for_status()
        rows += reply.json()["data"]
        page = reply.json()["meta"]["pagination"]["next"]
    return rows


def delete_files(names):
    """Remove our own earlier uploads so a re-run doesn't pile up copies.

    /files isn't a paginated list endpoint, so it has no meta.pagination."""
    reply = api.get(API + "/files", timeout=30)
    reply.raise_for_status()
    for row in reply.json()["data"]:
        if row.get("type") == "standard" and row["location"].rsplit("/", 1)[-1] in names:
            api.delete(f"{API}/files/{row['id']}", timeout=30)


def upload(path, name):
    """Upload one image as a standard file and return its /files location."""
    mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
    reply = requests.post(
        f"{API}/files",
        headers={"Authorization": f"Token {TOKEN}"},     # no JSON content-type here
        data={"type": "standard"},
        files={"file": (name, path.read_bytes(), mime)},
        timeout=60,
    )
    if not reply.ok:
        sys.exit(f"CTFd refused the upload of {name} ({reply.status_code}): {reply.text[:300]}")
    return reply.json()["data"][0]["location"]


def upsert_page(route, title, content):
    existing = next((p for p in call("GET", "/pages") if p["route"] == route), None)
    body = {"title": title, "route": route, "content": content,
            "draft": False, "hidden": False, "auth_required": False, "format": "html"}
    if existing:
        call("PATCH", f"/pages/{existing['id']}", body)
    else:
        call("POST", "/pages", body)


def norm(name):
    return "".join(ch for ch in name.lower() if ch.isalnum())


# --- images -------------------------------------------------------------------
teams = json.loads((BRAND / "teams.json").read_text(encoding="utf-8"))
asset_names = {"logo.png", "favicon.png"} | {pathlib.Path(t["file"]).name for t in teams}
delete_files(asset_names)

logo_loc = upload(BRAND / "logo.png", "logo.png")
icon_loc = upload(BRAND / "favicon.png", "favicon.png")
for t in teams:
    t["loc"] = upload(BRAND / t["file"], pathlib.Path(t["file"]).name)
print(f"Uploaded the logo, the favicon and {len(teams)} team logos.")

# --- site config --------------------------------------------------------------
# The navbar colour lives in theme_header, a cached HTML snippet CTFd builds at
# setup, not only in theme_color -- so update both, or the bar keeps its old
# colour. Preserve any other header HTML an admin may have added.
header = call("GET", "/configs/theme_header")["value"] or ""
if "--theme-color:" in header:
    header = re.sub(r"(--theme-color:\s*)#[0-9a-fA-F]{3,6}", r"\g<1>" + NAVY, header)
else:
    header = (f'<style id="theme-color">\n:root {{--theme-color: {NAVY};}}\n'
              ".navbar{background-color: var(--theme-color) !important;}\n"
              ".jumbotron{background-color: var(--theme-color) !important;}\n</style>")
# Per-team navbar colour + banner. Replace any previous block (between markers).
team_map = {norm(t["name"]): {"navbar": t["navbar"], "bg": t["bg"], "light": t["light"],
                              "logo": "/files/" + t["loc"]} for t in teams}
header = re.sub(r"<!-- sits-team:start -->.*?<!-- sits-team:end -->", "", header, flags=re.S).rstrip()
header += "\n" + TEAM_BLOCK.replace("__DATA__", json.dumps(team_map))
call("PATCH", "/configs", {"theme_color": NAVY, "theme_header": header,
                           "ctf_logo": logo_loc, "ctf_small_icon": icon_loc})
print(f"Set the logo, favicon, navbar colour ({NAVY}) and per-team header/banner.")

# --- home page: CYBERSIEGE banner above the usual guide ------------------------
banner = (
    '<div class="row"><div class="col-md-10 offset-md-1" style="padding-top:5vh;">'
    f'<div style="background:{NAVY};border-radius:16px;padding:34px 24px;text-align:center;'
    'box-shadow:0 12px 34px rgba(5,12,28,.30);">'
    f'<img src="/files/{logo_loc}" alt="CYBERSIEGE" '
    'style="width:min(440px,82%);height:auto;display:inline-block;"></div></div></div>'
)
home = banner + PAGES["sits"].replace("padding-top: 10vh;", "padding-top: 4vh;")
index = next(p for p in call("GET", "/pages") if p["route"] == "index")
name = call("GET", "/configs/ctf_name")["value"]
call("PATCH", f"/pages/{index['id']}", {"content": home, "title": name, "format": "html"})
print("Put the CYBERSIEGE banner on the home page.")

# --- Teams page ---------------------------------------------------------------
live = {norm(t["name"]): t["name"] for t in every("/teams") if not t.get("hidden")}
cards = []
for t in teams:
    display = live.get(norm(t["name"]), t["name"])
    cards.append(
        '    <figure class="sits-card">'
        f'<div class="sits-logo" style="background:{t["bg"]}">'
        f'<img src="/files/{t["loc"]}" alt="{display}" loading="lazy"></div>'
        f'<figcaption>{display}</figcaption></figure>'
    )
# Any live team we don't have a logo for still gets a name-only tile.
known = {norm(t["name"]) for t in teams}
for key, display in live.items():
    if key not in known:
        cards.append(
            '    <figure class="sits-card">'
            f'<div class="sits-logo" style="background:{NAVY};color:#8fb4e6;'
            f'font-size:1.3rem;font-weight:700;">{display}</div>'
            f'<figcaption>{display}</figcaption></figure>'
        )

page = f"""<div class="sits-teams">
  <div class="row"><div class="col-12 text-center" style="padding-top:4vh;">
    <h1 class="mb-1">Teams</h1>
    <p class="lead text-muted">The squads of SITS CTF 2026.</p>
  </div></div>
  <div class="sits-grid">
{chr(10).join(cards)}
  </div>
  <p class="text-center text-muted small" style="margin-top:3vh;">Made by Axel Jonas C. Tangalin</p>
</div>
<style>
.sits-teams .sits-grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(230px,1fr));
  gap:20px; margin:24px auto 0; max-width:1100px; }}
.sits-teams .sits-card {{ border-radius:14px; overflow:hidden; background:{NAVY};
  border:1px solid rgba(96,152,230,.30); box-shadow:0 8px 20px rgba(5,10,25,.18); }}
.sits-teams .sits-logo {{ height:172px; display:flex; align-items:center; justify-content:center;
  padding:18px; text-align:center; }}
.sits-teams .sits-logo img {{ max-width:100%; max-height:100%; object-fit:contain; display:block; }}
.sits-teams .sits-card figcaption {{ background:{NAVY}; color:#e9effa; text-align:center;
  font-weight:600; letter-spacing:.3px; padding:12px 10px; border-top:1px solid rgba(96,152,230,.22); }}
</style>"""
upsert_page("roster", "Teams", page)
print(f"Built the Teams page ({len(cards)} teams) at /roster.")
print("Done. Open the site to see it.")
