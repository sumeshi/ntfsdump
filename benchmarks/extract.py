"""Measure ntfsdump extraction on the ntfs.raw test sample under Linux."""

import argparse
import hashlib
import json
import resource
import tempfile
import time
from pathlib import Path

from ntfsdump.image import ImageFile
from ntfsdump.logger import MetaData
from ntfsdump.sparse import SparseWriter

SPARSE = (
    "/System Volume Information/"
    "{779439c8-ce6a-11ea-8bd1-525400123456}{3808876b-c176-4e48-b7ae-04046e6cc752}"
)
# Repeating the same queries in distinct directories avoids collision handling.
CASES = {
    "small": ([f"/test_dir/file_{i}.txt" for i in range(1, 12)], 128),
    "tree": (["/System Volume Information/SPP"], 128),
    "flat": (["/System Volume Information/SPP"], 128),
    "ads": (["/$Extend/$UsnJrnl:$J"], 1024),
    "dense": (["/$LogFile"], 2),
    "sparse": ([SPARSE], 1),
}


def measure(image, case, root):
    MetaData.quiet = True
    volume = ImageFile(image).main_volume
    if case == "mixed":
        # Interleave eight 64 KiB holes with eight 64 KiB data regions.
        chunk = (b"x" * 65536 + bytes(65536)) * 8
    else:
        paths, repeat = CASES[case]
        targets = [root / str(i) for i in range(repeat)]
        for target in targets:
            target.mkdir()

    start = time.perf_counter()
    cpu = time.process_time()
    if case == "mixed":
        with (root / "mixed").open("wb") as file:
            writer = SparseWriter(file)
            for _ in range(256):
                writer.write(chunk)
            writer.finish(len(chunk) * 256)
    else:
        for target in targets:
            for path in paths:
                volume.dump_files(path, target, flat=case == "flat")
    cpu = time.process_time() - cpu
    wall = time.perf_counter() - start
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    digest = hashlib.sha256()
    count = logical = allocated = 0
    for output in sorted(root.rglob("*")):
        if output.is_file():
            stat = output.stat()
            count += 1
            logical += stat.st_size
            allocated += stat.st_blocks * 512
            digest.update(output.relative_to(root).as_posix().encode() + b"\0")
            with output.open("rb") as file:
                digest.update(hashlib.file_digest(file, "sha256").digest())
    return {
        "case": case,
        "seconds": wall,
        "cpu_seconds": cpu,
        "peak_kib": peak,
        "files": count,
        "logical_bytes": logical,
        "allocated_bytes": allocated,
        "sha256": digest.hexdigest(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("case", choices=[*CASES, "mixed"])
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
        print(json.dumps(measure(args.image, args.case, Path(temp))))
