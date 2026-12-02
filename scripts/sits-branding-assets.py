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
from colorsys import hsv_to_rgb, rgb_to_hsv

from PIL import Image, ImageDraw

REPO = pathlib.Path(__file__).resolve().parent.parent
OUT = REPO / "sits" / "branding"
SRC = OUT / "sources"
TEAMS_OUT = OUT / "teams"
TEAMS_OUT.mkdir(parents=True, exist_ok=True)

NAVY = (11, 18, 32)          # #0b1220
MAIN = "ctf main logo.jpg"

# Hand-picked header palette per team: (bright accent, dark navbar shade). This
# overrides the auto-extracted colour so every team's header is on-brand, clean
# and distinct (the navy fallbacks all looked alike). Each navbar shade is dark
# enough for white text. A team not listed falls back to team_colours().
PALETTE = {
    "almar":      ("#2f7fd6", "#1e4f87"),  # badge blue
    "astral1s":   ("#a83a63", "#5e1a39"),  # space wine
    "chatgepete": ("#19c39c", "#0f6b58"),  # ChatGPT teal
    "fsociety":   ("#cf2b2b", "#7c1d1d"),  # fsociety red
    "mad":        ("#f4a62a", "#934711"),  # lightbulb orange
    "promppert":  ("#f2c044", "#7a5a12"),  # gold arrow
    "doomsday":   ("#cfe312", "#4f5a10"),  # neon lime
    "triad":      ("#7a68d6", "#342a63"),  # indigo
}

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
    # Make the connected black background transparent, keyed in from each
    # corner, so the dark faces inside the cube are kept. The cyan/white glow
    # rings the art, so the fill stops before it reaches the cube or wordmark.
    sentinel = (255, 0, 255)
    keyed = im.copy()
    for corner in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]:
        ImageDraw.floodfill(keyed, corner, sentinel, thresh=80)
    rgba = im.convert("RGBA")
    src_px, out_px = keyed.load(), rgba.load()
    for y in range(h):
        for x in range(w):
            if src_px[x, y] == sentinel:
                r, g, b, _ = out_px[x, y]
                out_px[x, y] = (r, g, b, 0)
    rgba.save(OUT / "logo.png")
    print(f"logo.png     {w}x{h} (black bg -> transparent)")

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


NAVY_HEX = "#0b1220"


def team_colours(im):
    """The logo's main accent colour and a dark shade of it for the navbar.

    Looks only at saturated pixels, so black/white/cream backgrounds are
    ignored. A logo with no strong hue (black-and-white art) falls back to the
    default navy, so its header just stays navy."""
    small = im.convert("RGB")
    small.thumbnail((220, 220))
    small = small.quantize(colors=64).convert("RGB")
    buckets, saturated, total = {}, 0, 0
    for count, (r, g, b) in (small.getcolors(220 * 220) or []):
        total += count
        h, s, v = rgb_to_hsv(r / 255, g / 255, b / 255)
        if s > 0.33 and v > 0.28:
            saturated += count
            e = buckets.setdefault(int(h * 18) % 18, [0, 0, 0, 0])
            e[0] += count; e[1] += r * count; e[2] += g * count; e[3] += b * count
    if not buckets or saturated / max(total, 1) < 0.006:
        return NAVY_HEX, NAVY_HEX
    e = max(buckets.values(), key=lambda c: c[0])
    accent = (e[1] // e[0], e[2] // e[0], e[3] // e[0])
    h, s, v = rgb_to_hsv(*[x / 255 for x in accent])
    r, g, b = hsv_to_rgb(h, min(s, 0.82), 0.36)   # darkened: white text stays readable
    navbar = (int(r * 255), int(g * 255), int(b * 255))
    return "#%02x%02x%02x" % accent, "#%02x%02x%02x" % navbar


def key_dark_bg(im):
    """Make the connected dark background transparent, from each corner, so the
    logo floats on the navy tile / the team's coloured banner (no black box)."""
    rgb = im.convert("RGB")
    w, h = rgb.size
    sentinel = (255, 0, 255)
    keyed = rgb.copy()
    for corner in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]:
        ImageDraw.floodfill(keyed, corner, sentinel, thresh=70)
    out = im.convert("RGBA")
    src_px, out_px = keyed.load(), out.load()
    for y in range(h):
        for x in range(w):
            if src_px[x, y] == sentinel:
                r, g, b, _ = out_px[x, y]
                out_px[x, y] = (r, g, b, 0)
    return out


def team_logos():
    rows = []
    for name, fname, slug in TEAMS:
        im = Image.open(SRC / fname).convert("RGBA")
        bg, lum = border_bg(im)
        flat = Image.new("RGB", im.size, bg)
        flat.paste(im, mask=im.split()[3])
        if lum < 120:
            # Dark background: key it out so the logo floats, no black box.
            out = key_dark_bg(im)
            tile_bg, light = NAVY_HEX, False
        else:
            # Light background (dark art): keep it, on its own light chip/tile.
            out = flat.convert("RGBA")
            tile_bg, light = "#%02x%02x%02x" % bg, True
        out.thumbnail((720, 720), Image.LANCZOS)
        out.save(TEAMS_OUT / f"{slug}.png")
        colour, navbar = PALETTE.get(slug) or team_colours(flat)
        rows.append({"slug": slug, "name": name, "file": f"teams/{slug}.png",
                     "bg": tile_bg, "light": light,
                     "color": colour, "navbar": navbar})
        print(f"teams/{slug}.png  tile={tile_bg:8} {'light' if light else 'keyed':5} "
              f"accent={colour} header={navbar}  {name}")
    (OUT / "teams.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(f"teams.json   {len(rows)} teams")


if __name__ == "__main__":
    if not (SRC / MAIN).exists():
        raise SystemExit(f"Put the raw logos in {SRC} first (see that folder).")
    main_logo()
    team_logos()
    print("Rebuilt ->", OUT)
