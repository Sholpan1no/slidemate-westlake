#!/usr/bin/env python3
"""Create a clean ZIP that can be uploaded to an Overleaf free project."""
from __future__ import annotations

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


EXCLUDED_DIRS = {".git", ".cache", "__pycache__"}
EXCLUDED_SUFFIXES = {".aux", ".log", ".out", ".toc", ".synctex.gz", ".fls", ".fdb_latexmk"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path, default=Path(".paper-draft"))
    parser.add_argument("-o", "--output", type=Path, default=Path("build/overleaf-upload.zip"))
    args = parser.parse_args()
    source = args.source.resolve()
    output = args.output.resolve()
    if not (source / "main.tex").is_file():
        raise SystemExit(f"main.tex not found in {source}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for path in sorted(source.rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(source)
            if any(part in EXCLUDED_DIRS for part in relative.parts):
                continue
            if any(str(relative).endswith(suffix) for suffix in EXCLUDED_SUFFIXES):
                continue
            archive.write(path, relative.as_posix())
    print(output)


if __name__ == "__main__":
    main()
