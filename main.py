#!/usr/bin/env python3
"""
Convert FLAC files in the current working directory.

Behavior:
- First looks for .flac files directly in the current working directory.
- If none are found, searches subdirectories recursively up to MAX_DEPTH.
- Converts files in parallel.
- Preserves metadata and embedded cover art.
- Preserves folder structure relative to the working directory.
- Saves output to:
      ~/Downloads/<working directory name> - <format>

Supported output formats:
- mp3  : High-quality VBR MP3 (lossy, smaller files)
- alac : Apple Lossless in .m4a (lossless, iPod Classic compatible)
- aiff : Uncompressed AIFF (lossless, very large files)

Requirements:
- ffmpeg must be installed and available on PATH.

Usage:
    python3 flac_convert.py                 # defaults to ALAC
    python3 flac_convert.py --format mp3
    python3 flac_convert.py --format alac
    python3 flac_convert.py --format aiff
"""

from pathlib import Path
import argparse
import subprocess
import sys
import os
from concurrent.futures import ThreadPoolExecutor, as_completed


MAX_DEPTH = 2  # Search depth used only if no FLACs exist in the top-level directory.


FORMAT_CONFIG = {
    "mp3": {
        "extension": ".mp3",
        "ffmpeg_args": [
            "-codec:a", "libmp3lame",
            "-qscale:a", "2",      # high-quality VBR
            "-id3v2_version", "3",
        ],
    },
    "alac": {
        "extension": ".m4a",
        "ffmpeg_args": [
            "-codec:a", "alac",
        ],
    },
    "aiff": {
        "extension": ".aiff",
        "ffmpeg_args": [
            "-codec:a", "pcm_s16be",
        ],
    },
}


def find_flacs(base_dir: Path, max_depth: int):
    """Find FLAC files recursively up to max_depth."""
    flacs = []

    def _search(dir_path: Path, depth: int):
        if depth > max_depth:
            return

        try:
            for item in dir_path.iterdir():
                if item.is_file() and item.suffix.lower() == ".flac":
                    flacs.append(item)
                elif item.is_dir():
                    _search(item, depth + 1)
        except PermissionError:
            pass

    _search(base_dir, 0)
    return sorted(flacs)


def convert_file(flac_file: Path, base_dir: Path, output_root: Path, fmt: str):
    """Convert one FLAC file to the selected format."""
    config = FORMAT_CONFIG[fmt]

    relative_path = flac_file.relative_to(base_dir)
    output_file = output_root / relative_path.with_suffix(config["extension"])
    output_file.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        "ffmpeg",
        "-y",
        "-i", str(flac_file),
        "-map", "0",               # include cover art streams
        "-map_metadata", "0",      # preserve metadata
        *config["ffmpeg_args"],
        "-c:v", "copy",            # copy cover art
        "-threads", "0",
        str(output_file),
    ]

    try:
        subprocess.run(
            cmd,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return flac_file, True, None
    except FileNotFoundError:
        return flac_file, False, "ffmpeg not found in PATH"
    except subprocess.CalledProcessError as e:
        return flac_file, False, f"ffmpeg exited with code {e.returncode}"


def main():
    parser = argparse.ArgumentParser(
        description="Convert FLAC files to MP3, ALAC, or AIFF."
    )
    parser.add_argument(
        "--format",
        "-f",
        choices=sorted(FORMAT_CONFIG.keys()),
        default="alac",
        help="Output format (default: alac)",
    )
    args = parser.parse_args()
    fmt = args.format

    base_dir = Path.cwd()

    # Output root: ~/Downloads/<working directory name> - <FORMAT>
    output_root = Path.home() / "Downloads" / f"{base_dir.name} - {fmt}"
    output_root.mkdir(parents=True, exist_ok=True)

    # First search top-level directory only
    flac_files = sorted(
        p for p in base_dir.iterdir()
        if p.is_file() and p.suffix.lower() == ".flac"
    )

    # If none found, search shallow recursion
    if not flac_files:
        print("No FLAC files in root directory. Searching subdirectories...")
        flac_files = find_flacs(base_dir, MAX_DEPTH)

    if not flac_files:
        print(f"No .flac files found in: {base_dir}")
        return

    print(f"Found {len(flac_files)} FLAC file(s).")
    print(f"Output format: {fmt}")
    print(f"Output directory: {output_root}")

    max_workers = min(os.cpu_count() or 4, len(flac_files))
    print(f"Using {max_workers} parallel worker(s).\n")

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(
                convert_file, flac_file, base_dir, output_root, fmt
            ): flac_file
            for flac_file in flac_files
        }

        for future in as_completed(futures):
            file_path, success, error = future.result()
            rel = file_path.relative_to(base_dir)

            if success:
                print(f"✓ {rel}")
            else:
                print(f"✗ {rel}: {error}")
                if error == "ffmpeg not found in PATH":
                    sys.exit(1)

    print("\nDone.")


if __name__ == "__main__":
    main()
