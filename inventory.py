from pathlib import Path

import argparse
import json

from mutagen import MutagenError
from mutagen.flac import FLAC
from mutagen.wave import WAVE
from mutagen.mp3 import EasyMP3

parser = argparse.ArgumentParser(description="Inventory Jukebox audio files.")
parser.add_argument(
    "--output",
    type=Path,
    help="Save JSON to a new file in an existing directory."
)
args = parser.parse_args()

if args.output is not None:
    if args.output.exists():
        parser.error(f"Output already exists: {args.output}")
    if not args.output.parent.is_dir():
        parser.error(f"Output directory does not exist: {args.output.parent}")

music_root = Path("/mnt/juke/bandcamp")

print(f"Music directory exists: {music_root.is_dir()}")

scan_root = music_root

if not scan_root.is_dir():
    raise SystemExit(f"Scan directory does not exist: {scan_root}")

seen_tracks = set()

inventory = {
    "scan": {
        "music_root": music_root.as_posix(),
        "relative_scope": scan_root.relative_to(music_root).as_posix(),
        "included_formats": ["flac", "wav", "mp3"],
    },
    "files": [],
    "duplicate_candidates": [],
}

for file_path in sorted(scan_root.rglob("*")):
    if file_path.is_file() and file_path.suffix.lower() in {".flac", ".wav", ".mp3"}:
        record = {
            "path": file_path.relative_to(music_root).as_posix(),
            "format": file_path.suffix.lower().lstrip("."),
            "metadata": None,
            "duration_seconds": None,
            "error": None,
        }

        try:
            if record["format"] == "flac":
                audio = FLAC(file_path)
                record["metadata"] = dict(audio.tags or {})
                disc = audio.get("discnumber", [None])[0]
                track = audio.get("tracknumber", [None])[0]
                title = audio.get("title", [None])[0]

                track_key = (file_path.parent.relative_to(music_root).as_posix(),
                             disc,
                             track,
                             title
                            )

                if track_key in seen_tracks:
                    print("POTENTIAL DUPLICATE:", file_path.name)
                seen_tracks.add(track_key)
            elif record["format"] == "wav":
                audio = WAVE(file_path)
            elif record["format"] =="mp3":
                audio = EasyMP3(file_path)
                record["metadata"] = dict(audio.tags or {})
            record["duration_seconds"] = audio.info.length
        except (MutagenError, OSError) as error:
            record["error"] = f"{type(error).__name__}: {error}"
            print("READ ERROR:", record["path"], record["error"])
        inventory["files"].append(record)
        processed = len(inventory["files"])
        print(f"Processed {processed}: {record['path']}", flush=True)

files_by_stem = {}

for record in inventory["files"]:
    stem = Path(record["path"]).with_suffix("").as_posix()
    files_by_stem.setdefault(stem, []).append(record)

for records in files_by_stem.values():
    formats = {record["format"] for record in records}

    if len(formats) > 1:
        inventory["duplicate_candidates"].append({
            "paths": [record["path"] for record in records],
            "reason": "Same directory and filename stem, different formats",
            "review_status": "unreviewed",
        })

print(f"Cross-format candidates: {len(inventory['duplicate_candidates'])}")
print(f"Audio files inventoried: {len(inventory['files'])}")
error_count = sum(
    record["error"] is not None
    for record in inventory["files"]
)
print(f"Files with read errors: {error_count}")

if args.output is not None:
    json_text = json.dumps(inventory, indent=2, ensure_ascii=False)

    try:
        with args.output.open("x", encoding="utf-8") as output_file:
            output_file.write(json_text)
            output_file.write("\n")
    except OSError as error:
        raise SystemExit(f"Could not save inventory: {error}")
    print(f"Inventory saved to: {args.output.resolve()}")