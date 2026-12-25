# /// script
# requires-python = ">=3.11"
# ///
"""Make the pictures and films the artwork page serves, from the originals.

    uv run scripts/web_pictures.py <originals> <out>

<originals> holds the files of one release under the names pieces.json gives
them (<name>.png, .jpg or .mp4). For each one this writes

    <out>/full/<name>.webp    the original size, WebP at quality 90
    <out>/thumb/<name>.webp   800 pixels wide, for the page's grid
    <out>/film/<name>.mp4     a film at 1280x720, or 864 pixels wide if upright

A piece marked "exact" in pieces.json is one that compression would spoil, as
one whose colours are equally bright or a film of noise: its picture is WebP
without loss, and its film is copied as it is.

The still of a film is artwork/<name>.jpg. Zip <out> as <tag>-web.zip, with
full/, thumb/ and film/ at its top, and attach it to the release: the Docs
workflow of zdepict fetches it from there. ImageMagick (magick) and ffmpeg must
be on the PATH.
"""

import json
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FILM = "scale='if(gt(iw,ih),1280,864)':-2"


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    originals, out = Path(sys.argv[1]), Path(sys.argv[2])
    pieces = json.loads((REPO / "pieces.json").read_text())
    by_file = {p["original"]: name for name, p in pieces.items() if "original" in p}
    files = sorted(p for p in originals.iterdir() if not p.name.startswith("."))
    if unknown := [p.name for p in files if p.name not in by_file]:
        raise SystemExit("not in pieces.json: " + ", ".join(unknown))
    for kind in ("full", "thumb", "film"):
        (out / kind).mkdir(parents=True, exist_ok=True)

    def convert(path: Path) -> None:
        name = by_file[path.name]
        picture = path
        exact = pieces[name].get("exact", False)
        if path.suffix == ".mp4":
            picture = REPO / "artwork" / f"{name}.jpg"
        if path.suffix == ".mp4" and exact:
            shutil.copyfile(path, out / "film" / path.name)
        elif path.suffix == ".mp4":
            subprocess.run(
                ["ffmpeg", "-v", "error", "-y", "-i", path, "-vf", FILM]
                + ["-c:v", "libx264", "-crf", "25", "-preset", "slow"]
                + ["-maxrate", "3M", "-bufsize", "6M"]
                + ["-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k"]
                + ["-movflags", "+faststart", out / "film" / f"{name}.mp4"],
                check=True,
            )
        webp = ["-define", "webp:method=6"]
        full = ["-define", "webp:lossless=true"] if exact else ["-quality", "90"]
        subprocess.run(
            ["magick", picture, *full, *webp, out / "full" / f"{name}.webp"],
            check=True,
        )
        subprocess.run(
            ["magick", picture, "-resize", "800x", "-quality", "84", *webp]
            + [out / "thumb" / f"{name}.webp"],
            check=True,
        )

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(convert, files))
    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file()) / 1e6
    print(f"{len(files)} pieces, {size:.0f} MB in {out}")


if __name__ == "__main__":
    main()
