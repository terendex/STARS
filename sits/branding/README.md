# SITS site branding (CyberSiege)

The images that dress up the SITS CTFd: the CYBERSIEGE event logo and the eight
team logos from the submitted roster.

| File | What it is |
|---|---|
| `sources/` | The raw logos as submitted (`ctf main logo.jpg` and one `*_CTF` file per team). The inputs — edit or replace these. |
| `logo.png` | The CYBERSIEGE logo, its pure-black background recoloured to the navbar navy (`#0b1220`) so it sits seamlessly on the bar and its home-page banner. |
| `favicon.png` | The glowing cube, cropped square, for the browser tab. |
| `teams/<slug>.png` | Each team logo, flattened onto its own background colour and shrunk to 720 px. |
| `teams.json` | Maps each team (its exact CTFd name) to its logo file and background colour, for the Teams page. |

## Rebuilding

`logo.png`, `favicon.png`, `teams/` and `teams.json` are generated from
`sources/`. After changing a source image (or adding a team), rebuild them on
the host (needs Python + Pillow):

```
python -I scripts/sits-branding-assets.py
```

To add a team, drop its `<Name>_CTF.png` in `sources/` and add a line to the
`TEAMS` list in [scripts/sits-branding-assets.py](../../scripts/sits-branding-assets.py),
using the team's exact CTFd name.

## Applying to the running site

```
scripts\sits.ps1 branding        # Windows
bash scripts/sits.sh branding    # Linux
```

This uploads the images to CTFd, sets the navbar logo, favicon and colour, puts
the CYBERSIEGE banner on the home page, and (re)builds the **Teams** page at
`/roster`. Safe to run again. SITS must be running first (`scripts\sits.ps1 start`).
The fresh-install setup already sets the logo, favicon and colour; the branding
command adds the banner and the Teams page, which need the teams to exist.
