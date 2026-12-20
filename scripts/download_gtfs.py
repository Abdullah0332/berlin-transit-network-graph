"""Download the VBB GTFS static feed (CC BY 4.0, about 80 MB, no login) to data/raw/vbb-gtfs.zip."""

from __future__ import annotations

import argparse
import shutil
import urllib.request
from pathlib import Path

FEED_URL = "https://www.vbb.de/vbbgtfs"
DEFAULT_TARGET = Path(__file__).resolve().parents[1] / "data" / "raw" / "vbb-gtfs.zip"


def download(url: str, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "gtfs-downloader/1.0"})
    partial = target.with_suffix(".part")
    with urllib.request.urlopen(request, timeout=60) as response, open(partial, "wb") as out:
        shutil.copyfileobj(response, out)
    # Rename only after a complete download, so a broken one is never used.
    partial.replace(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=FEED_URL)
    parser.add_argument("--out", type=Path, default=DEFAULT_TARGET)
    args = parser.parse_args()
    download(args.url, args.out)
    print(f"saved {args.out} ({args.out.stat().st_size / 1e6:.1f} MB)")
