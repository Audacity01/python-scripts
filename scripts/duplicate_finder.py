"""Find files with identical content under a folder.

Files are grouped by size first, and only files that share a size are hashed (BLAKE2b), so
most files are never read. Symlinks are skipped, symlinked folders and Windows junctions are
not followed, and extra hard links to a file already seen are ignored (they take no extra
space). Nothing is deleted.
"""

from __future__ import annotations

import hashlib
import os
import stat
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from _common import EXIT_OK, ensure_utf8_output, fail, format_size, int_range, make_parser

CHUNK_SIZE = 1024 * 1024


@dataclass(frozen=True)
class DuplicateGroup:
    size: int
    digest: str
    paths: tuple[Path, ...]

    @property
    def reclaimable(self) -> int:
        return self.size * (len(self.paths) - 1)


def hash_file(path: Path) -> str | None:
    """BLAKE2b hex digest of the file, or None if it cannot be read."""
    digest = hashlib.blake2b()
    try:
        with path.open("rb") as handle:
            while chunk := handle.read(CHUNK_SIZE):
                digest.update(chunk)
    except OSError:
        return None
    return digest.hexdigest()


def files_by_size(root: Path, min_size: int = 1) -> dict[int, list[Path]]:
    by_size: dict[int, list[Path]] = defaultdict(list)
    seen_inodes: set[tuple[int, int]] = set()
    for directory, dirs, names in os.walk(root):  # os.walk does not follow symlinks...
        # ...but it does descend into Windows junctions, and a junction that points back up
        # the tree made the walk run until the paths got too long. Prune them in place.
        dirs[:] = [name for name in dirs if not os.path.isjunction(os.path.join(directory, name))]
        for name in names:
            path = Path(directory, name)
            try:
                info = path.lstat()
            except OSError:
                continue
            if not stat.S_ISREG(info.st_mode) or info.st_size < min_size:
                continue
            inode = (info.st_dev, info.st_ino)
            if info.st_ino and inode in seen_inodes:
                continue
            seen_inodes.add(inode)
            by_size[info.st_size].append(path)
    return by_size


def find_duplicates(root: Path, min_size: int = 1) -> list[DuplicateGroup]:
    """Groups of identical files, largest reclaimable space first."""
    groups: list[DuplicateGroup] = []
    for size, paths in files_by_size(root, min_size).items():
        if len(paths) < 2:
            continue
        by_digest: dict[str, list[Path]] = defaultdict(list)
        for path in paths:
            digest = hash_file(path)
            if digest is not None:
                by_digest[digest].append(path)
        for digest, same in by_digest.items():
            if len(same) > 1:
                groups.append(DuplicateGroup(size, digest, tuple(sorted(same))))
    return sorted(groups, key=lambda group: (-group.reclaimable, group.paths[0]))


def main(argv: Sequence[str] | None = None) -> int:
    ensure_utf8_output()
    parser = make_parser(__file__, __doc__ or "")
    parser.add_argument("folder", nargs="?", default=".", type=Path, help="default: .")
    parser.add_argument(
        "--min-size",
        type=int_range(0, 2**63 - 1),
        default=1,
        metavar="BYTES",
        help="ignore files smaller than this (default: 1, so empty files are ignored)",
    )
    args = parser.parse_args(argv)

    if not args.folder.is_dir():
        return fail(parser, f"not a directory: {args.folder}")

    groups = find_duplicates(args.folder, args.min_size)
    if not groups:
        print("No duplicates found.")
        return EXIT_OK

    for number, group in enumerate(groups, start=1):
        print(
            f"Group {number}: {len(group.paths)} files, {format_size(group.size)} each, "
            f"blake2b {group.digest[:12]}"
        )
        for path in group.paths:
            print(f"  {path}")
    total = sum(group.reclaimable for group in groups)
    print(f"\n{len(groups)} group(s); {format_size(total)} could be reclaimed.")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
