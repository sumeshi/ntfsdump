"""Bound generated names before probing or creating them on the host."""

import hashlib
import os
from itertools import chain
from pathlib import Path, PurePosixPath

from ntfsdump.errors import NtfsDumpError


def _name_max(directory: Path) -> int:
    # The output tree may not exist yet. Its closest existing ancestor
    # determines the filesystem on which new components will be created.
    if hasattr(os, "pathconf"):
        for parent in chain((directory,), directory.parents):
            try:
                limit = os.pathconf(parent, "PC_NAME_MAX")
                if limit > 0:
                    return limit
                break
            except FileNotFoundError:
                continue
            except (OSError, ValueError):
                break
    return 255


def _units(name: str) -> int:
    if os.name == "nt":
        return len(name.encode("utf-16-le")) // 2
    return len(os.fsencode(name))


def output_name(directory: Path, name: str, tag: str = "") -> str:
    limit = _name_max(directory)
    path = PurePosixPath(name)
    stem, extension = path.stem, path.suffix
    if _units(name) + len(tag) <= limit:
        return stem + tag + extension

    # Leave room for the collision tag even when the extension alone is
    # too long. Keep complete characters on multibyte filesystems.
    digest = hashlib.sha256(name.encode("utf-8")).hexdigest()[:12]
    tail = "_" + digest + tag
    if len(tail) > limit:
        raise NtfsDumpError(f"Output filename limit is too small: {directory}")
    if len(tail) + _units(extension) < limit:
        tail += extension
    budget = limit - _units(tail)
    prefix = stem[:budget]
    while _units(prefix) > budget:
        prefix = prefix[:-1]
    return prefix + tail


def output_tree(root: Path, parts: tuple[str, ...]) -> Path:
    for part in parts:
        root = root / output_name(root, part)
    return root
