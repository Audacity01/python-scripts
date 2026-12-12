"""Sort the files in one folder into category sub-folders (Images, Documents, Code ...).

Only files directly inside SOURCE are moved; sub-folders, hidden files and files without an
extension are left alone. A file never overwrites another: if ``Images/photo.jpg`` exists,
the next one becomes ``Images/photo (1).jpg``. Use --dry-run to see the plan first.
"""

from __future__ import annotations

import shutil
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from _common import EXIT_FAILURE, EXIT_OK, ensure_utf8_output, fail, make_parser

CATEGORIES = {
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".svg", ".webp", ".heic"},
    "Documents": {".pdf", ".doc", ".docx", ".txt", ".md", ".xlsx", ".pptx", ".csv", ".odt"},
    "Videos": {".mp4", ".avi", ".mkv", ".mov", ".wmv", ".webm"},
    "Audio": {".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz"},
    "Code": {".py", ".js", ".ts", ".cs", ".java", ".cpp", ".h", ".html", ".css", ".json"},
}
OTHER = "Other"


@dataclass(frozen=True)
class Move:
    source: Path
    target: Path


def category_for(path: Path) -> str:
    suffix = path.suffix.lower()
    for category, extensions in CATEGORIES.items():
        if suffix in extensions:
            return category
    return OTHER


def unique_target(target: Path, taken: set[Path] | None = None) -> Path:
    """``target``, or ``name (1).ext``, ``name (2).ext`` ... if that path is in use."""
    taken = taken if taken is not None else set()
    candidate = target
    counter = 1
    while candidate.exists() or candidate in taken:
        candidate = target.with_name(f"{target.stem} ({counter}){target.suffix}")
        counter += 1
    return candidate


def plan_moves(source: Path, destination: Path) -> list[Move]:
    """Work out where each file in ``source`` would go, without touching anything."""
    moves: list[Move] = []
    taken: set[Path] = set()
    for path in sorted(source.iterdir(), key=lambda p: p.name.lower()):
        if not path.is_file() or path.name.startswith(".") or not path.suffix:
            continue
        target = unique_target(destination / category_for(path) / path.name, taken)
        taken.add(target)
        moves.append(Move(path, target))
    return moves


def apply_moves(moves: Iterable[Move]) -> tuple[list[Move], list[tuple[Move, OSError]]]:
    """Move the files. The target name is re-checked at move time, so nothing is overwritten
    even if a file appeared after planning."""
    done: list[Move] = []
    failed: list[tuple[Move, OSError]] = []
    for move in moves:
        try:
            move.target.parent.mkdir(parents=True, exist_ok=True)
            target = unique_target(move.target)
            shutil.move(move.source, target)
            done.append(Move(move.source, target))
        except OSError as error:
            failed.append((move, error))
    return done, failed


def main(argv: Sequence[str] | None = None) -> int:
    ensure_utf8_output()
    parser = make_parser(__file__, __doc__ or "")
    parser.add_argument("source", type=Path, help="folder whose files should be sorted")
    parser.add_argument(
        "--dest",
        type=Path,
        help="where the category folders are created (default: SOURCE itself)",
    )
    parser.add_argument(
        "-n", "--dry-run", action="store_true", help="show what would move, change nothing"
    )
    args = parser.parse_args(argv)

    source: Path = args.source
    destination: Path = args.dest or source
    if not source.is_dir():
        return fail(parser, f"not a directory: {source}")

    moves = plan_moves(source, destination)
    if args.dry_run:
        for move in moves:
            print(f"would move {move.source.name} -> {move.target.relative_to(destination)}")
        print(f"Dry run: {len(moves)} file(s) would be moved.")
        return EXIT_OK

    done, failed = apply_moves(moves)
    for move in done:
        print(f"moved {move.source.name} -> {move.target.relative_to(destination)}")
    for move, error in failed:
        print(f"failed {move.source.name}: {error}", file=sys.stderr)
    print(f"Organized {len(done)} file(s)" + (f", {len(failed)} failed." if failed else "."))
    return EXIT_FAILURE if failed else EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
