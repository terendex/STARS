"""Rebuilds the SITS site images in sits/branding/ from the raw team logos in
sits/branding/sources/. Run on the host (it needs Pillow), not in the ctfcli
container:

    python -I scripts/sits-branding-assets.py

It writes:
  logo.png     the CYBERSIEGE logo, its pure-black background recoloured to the
               navbar navy so it sits seamlessly on the bar and its banner.
  favicon.png  the glowing cube, cropped square, for the browser tab.
  teams/*.png  each team logo flattened onto its own background colour, shrunk.
  teams.json   describes the team logos for the Teams page (name, bg, file).

scripts/sits-branding.py then uploads these to a running CTFd.
"""
import collections
import json
import pathlib

from PIL import Image, ImageDraw

REPO = pathlib.Path(__file__).resolve().parent.parent
OUT = REPO / "sits" / "branding"
SRC = OUT / "sources"
TEAMS_OUT = OUT / "teams"
TEAMS_OUT.mkdir(parents=True, exist_ok=True)

NAVY = (11, 18, 32)          # #0b1220
MAIN = "ctf main logo.jpg"

# CTFd team name (as created by make-sits-teams.py) -> (source file, slug).
TEAMS = [
    ("Almar and the Chipmunk", "Almar and the Chipmunks_CTF.png", "almar"),
    ("ASTRAL1S",               "ASTRAL1S_CTF.jpg",                "astral1s"),
    ("Chatgepete",             "Chatgepete_CTF.jpg",              "chatgepete"),
    ("FSOCIETY",               "FSOCIETY_CTF.jpg",                "fsociety"),
    ("MAD",                    "MAD_CTF.png",                     "mad"),
    ("Promp Pert",             "Prompt_pert_CTF.jpg",             "promppert"),
    ("Doomsday",               "Doomsday_CTF.jpg",                "doomsday"),
    ("Triad",                  "Triad_CTF.png",                   "triad"),
]


def border_bg(im):
    """Most common opaque colour around the border -> background (rgb, luma)."""
    im = im.convert("RGBA")
    w, h = im.size
    px = im.load()
    counts = collections.Counter()
    step = max(1, min(w, h) // 300)
    for x in range(0, w, step):
        for y in (0, h - 1):
            r, g, b, a = px[x, y]
            if a > 200:
                counts[(r, g, b)] += 1
    for y in range(0, h, step):
        for x in (0, w - 1):
            r, g, b, a = px[x, y]
            if a > 200:
                counts[(r, g, b)] += 1
    (r, g, b), _ = counts.most_common(1)[0]
    return (r, g, b), 0.2126 * r + 0.7152 * g + 0.0722 * b


def main_logo():
    im = Image.open(SRC / MAIN).convert("RGB")
    w, h = im.size
    # Flood the connected pure-black background to navy from each corner; the
    # cyan glow rings the art, so the fill stops before it reaches the cube.
    for corner in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]:
        ImageDraw.floodfill(im, corner, NAVY, thresh=60)
    im.save(OUT / "logo.png")
    print(f"logo.png     {w}x{h}")

    # Favicon: find the bright cube (skip the wordmark in the bottom ~38%),
    # crop tight, and letterbox it on a navy square.
    src = Image.open(SRC / MAIN).convert("RGB")
    px = src.load()
    minx, miny, maxx, maxy = w, h, 0, 0
    for y in range(0, int(h * 0.62)):
        for x in range(w):
            r, g, b = px[x, y]
            if 0.2126 * r + 0.7152 * g + 0.0722 * b > 110:
                minx, miny = min(minx, x), min(miny, y)
                maxx, maxy = max(maxx, x), max(maxy, y)
    pad = 14
    cube = src.crop((max(0, minx - pad), max(0, miny - pad),
                     min(w, maxx + pad), min(h, maxy + pad)))
    side = max(cube.size)
    canvas = Image.new("RGB", (side, side), NAVY)
    canvas.paste(cube, ((side - cube.width) // 2, (side - cube.height) // 2))
    canvas.thumbnail((256, 256), Image.LANCZOS)
    canvas.save(OUT / "favicon.png")
    print(f"favicon.png  {canvas.size[0]}x{canvas.size[1]}")


def team_logos():
    rows = []
    for name, fname, slug in TEAMS:
        im = Image.open(SRC / fname).convert("RGBA")
        bg, lum = border_bg(im)
        flat = Image.new("RGB", im.size, bg)
        flat.paste(im, mask=im.split()[3])
        flat.thumbnail((720, 720), Image.LANCZOS)
        flat.save(TEAMS_OUT / f"{slug}.png")
        rows.append({"slug": slug, "name": name, "file": f"teams/{slug}.png",
                     "bg": "#%02x%02x%02x" % bg, "light": lum > 140})
        print(f"teams/{slug}.png  bg=#{bg[0]:02x}{bg[1]:02x}{bg[2]:02x}  {name}")
    (OUT / "teams.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(f"teams.json   {len(rows)} teams")


if __name__ == "__main__":
    if not (SRC / MAIN).exists():
        raise SystemExit(f"Put the raw logos in {SRC} first (see that folder).")
    main_logo()
    team_logos()
    print("Rebuilt ->", OUT)
