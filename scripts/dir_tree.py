"""Print a folder as a tree with file sizes, then totals and the most common extensions.

Symlinks and Windows junctions are shown (``name -> target``) but never followed, so a link
loop cannot recurse forever. Folders that cannot be read are marked and skipped. Like
``tree -L``, the totals count what is shown.
"""

from __future__ import annotations

import os
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from _common import EXIT_OK, ensure_utf8_output, fail, format_size, int_range, make_parser

BRANCH, LAST, PIPE, SPACE = "├── ", "└── ", "│   ", "    "


@dataclass
class TreeStats:
    directories: int = 0
    files: int = 0
    total_bytes: int = 0
    extensions: Counter[str] = field(default_factory=Counter)


def _link_target(entry: os.DirEntry[str]) -> str:
    try:
        target = os.readlink(entry.path)
    except OSError:
        return "?"
    # Windows link targets can come back in the extended-length form \\?\C:\... or
    # \\?\UNC\server\share; show the usual path instead.
    if target.startswith("\\\\?\\UNC\\"):
        return "\\\\" + target[len("\\\\?\\UNC\\") :]
    return target.removeprefix("\\\\?\\")


def _walk(
    directory: str,
    prefix: str,
    depth: int,
    max_depth: int | None,
    show_hidden: bool,
    lines: list[str],
    stats: TreeStats,
) -> None:
    if max_depth is not None and depth >= max_depth:
        return
    try:
        with os.scandir(directory) as scan:
            entries = [e for e in scan if show_hidden or not e.name.startswith(".")]
    except PermissionError:
        lines.append(f"{prefix}{LAST}[permission denied]")
        return
    except OSError as error:
        lines.append(f"{prefix}{LAST}[cannot read: {error.strerror or error}]")
        return

    def is_link(entry: os.DirEntry[str]) -> bool:
        return entry.is_symlink() or entry.is_junction()

    folders: list[os.DirEntry[str]] = []
    others: list[os.DirEntry[str]] = []
    for entry in entries:
        is_folder = not is_link(entry) and entry.is_dir(follow_symlinks=False)
        (folders if is_folder else others).append(entry)
    folder_names = {entry.name for entry in folders}
    items = sorted(folders, key=lambda e: e.name.lower()) + sorted(
        others, key=lambda e: e.name.lower()
    )
    for index, entry in enumerate(items):
        last = index == len(items) - 1
        connector = LAST if last else BRANCH
        if is_link(entry):
            stats.files += 1
            lines.append(f"{prefix}{connector}{entry.name} -> {_link_target(entry)}")
        elif entry.name in folder_names:
            stats.directories += 1
            lines.append(f"{prefix}{connector}{entry.name}/")
            child_prefix = prefix + (SPACE if last else PIPE)
            _walk(entry.path, child_prefix, depth + 1, max_depth, show_hidden, lines, stats)
        else:
            try:
                size = entry.stat(follow_symlinks=False).st_size
            except OSError:
                size = 0
            stats.files += 1
            stats.total_bytes += size
            stats.extensions[Path(entry.name).suffix.lower() or "(none)"] += 1
            lines.append(f"{prefix}{connector}{entry.name} ({format_size(size)})")


def build_tree(
    root: Path, max_depth: int | None = None, show_hidden: bool = False
) -> tuple[list[str], TreeStats]:
    """The tree as printable lines, plus totals for what the tree shows."""
    lines = [f"{root.resolve().name or root.resolve()}/"]
    stats = TreeStats()
    _walk(str(root), "", 0, max_depth, show_hidden, lines, stats)
    return lines, stats


def main(argv: Sequence[str] | None = None) -> int:
    ensure_utf8_output()
    parser = make_parser(__file__, __doc__ or "")
    parser.add_argument("folder", nargs="?", default=".", type=Path, help="default: .")
    parser.add_argument(
        "-L", "--max-depth", type=int_range(1, 1000), metavar="N", help="descend at most N levels"
    )
    parser.add_argument("-a", "--all", action="store_true", help="include hidden (dot) entries")
    args = parser.parse_args(argv)

    if not args.folder.is_dir():
        return fail(parser, f"not a directory: {args.folder}")

    lines, stats = build_tree(args.folder, args.max_depth, args.all)
    print("\n".join(lines))
    print(
        f"\n{stats.directories} directories, {stats.files} files, "
        f"{format_size(stats.total_bytes)} total"
    )
    if stats.extensions:
        top = ", ".join(f"{ext} ({count})" for ext, count in stats.extensions.most_common(5))
        print(f"Top extensions: {top}")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
