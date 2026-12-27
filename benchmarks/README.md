# Extraction benchmarks for 3.4.1

Each pair shows 3.4.0 (pytsk3 20260715) → 3.4.1 (pytsk3 20261210).
Values are medians over five fresh processes per case and version, alternating
the order of the versions between trials. Tests used Linux x86-64 on an Intel Xeon
Platinum 8573C VM, CPython 3.13.5, one pinned CPU and a warm filesystem cache.

| Case | Wall ms | CPU ms | Peak RSS MiB | Files/s | MiB/s | Logical bytes | Allocated bytes |
|---|---:|---:|---:|---:|---:|---:|---:|
| small | 1396.1 → 1094.9 | 1359.7 → 1083.3 | 20.2 → 20.0 | 1009 → 1286 | 0.002 → 0.002 | 2,304 | 1,572,864 |
| tree | 354.8 → 298.7 | 354.6 → 298.6 | 20.2 → 20.2 | 722 → 857 | 2.444 → 2.903 | 909,312 | 1,048,576 |
| flat | 220.5 → 248.5 | 218.2 → 248.4 | 20.0 → 20.2 | 1161 → 1030 | 3.934 → 3.489 | 909,312 | 1,048,576 |
| ads | 1840.6 → 1852.4 | 1809.7 → 1849.3 | 20.4 → 20.3 | 556 → 553 | 10.777 → 10.708 | 20,799,488 | 20,971,520 |
| dense | 384.8 → 268.8 | 384.8 → 268.8 | 21.7 → 21.9 | 5 → 7 | 332.598 → 476.114 | 134,217,728 | 134,217,728 |
| sparse | 71.4 → 57.4 | 71.3 → 57.4 | 21.8 → 22.1 | 14 → 17 | 8969.453 → 11157.419 | 671,088,640 | 0 |
| mixed | 268.3 → 148.6 | 267.5 → 148.6 | 20.5 → 20.6 | 4 → 7 | 954.195 → 1722.764 | 268,435,456 | 134,217,728 |

The small-file and sparse tests finished sooner in all five pairs. ADS medians
were within 1%. Timings varied considerably on the shared filesystem. Two
64 MiB copies took 95–1,351 ms on 3.4.0. Flat mode took longer in the first
set, then a further ten pairs gave medians of 296.9 → 232.8 ms. Treat these
figures as measurements of this VM and sample, especially for disk writes.

## Method

The timer covers `NtfsVolume.dump_files` with quiet logging on an open image.
It excludes startup, image discovery, creating the empty destination directories,
verification and cleanup. Each repetition uses a distinct directory.
Peak RSS includes interpreter startup and image discovery. Logical throughput
counts extracted bytes per second including holes. The filesystem can defer
physical writes, and cached reads can exceed disk speed. Allocation sums
`st_blocks * 512` over output files only.

| Case | Workload |
|---|---|
| small | 128 passes over `/test_dir/file_1.txt` through `file_11.txt`, 1,408 extractions |
| tree | 128 recursive extractions of `/System Volume Information/SPP` |
| flat | Same directory and count with flattened names |
| ads | 1,024 extractions of `/$Extend/$UsnJrnl:$J` |
| dense | Two 64 MiB extractions of `/$LogFile` |
| sparse | One 640 MiB all-zero file in `/System Volume Information` |
| mixed | Isolated `SparseWriter` test using 256 MiB of alternating 64 KiB data and zero regions in 1 MiB chunks |

## Reproduction

Run from the 3.4.1 repository root with the public
[NTFS sample](https://github.com/msuhanov/ntfs-samples/blob/master/ntfs.tgz)
extracted as a sparse file. The archive SHA-256 is
`06d69d832f911bd3e09b8331d8d48e1d44a0ad82fdf034addf7d14811ed57db0`.

```sh
git worktree add --detach ../ntfsdump-340 v3.4.0
uv sync --locked --python 3.13
uv sync --project ../ntfsdump-340 --locked --python 3.13
for trial in 1 2 3 4 5; do
    for workload in small tree flat ads dense sparse mixed; do
        order="../ntfsdump-340 ."
        if [ $((trial % 2)) = 0 ]; then order=". ../ntfsdump-340"; fi
        for repo in $order; do
            printf '%s %s ' "$trial" "$repo"
            PYTHONPATH="$repo/src" taskset -c 3 "$repo/.venv/bin/python" \
                benchmarks/extract.py ntfs.raw "$workload"
        done
    done
done
```

## Output verification

All trials matched in file count, logical size, allocation and SHA-256.
The digest covers sorted relative output paths, each encoded in UTF-8 and
followed by a NUL byte and the binary SHA-256 digest of the file contents.

| Case | SHA-256 |
|---|---|
| small | `e36ac2ed4f122a3f7e286046aee878940d2bc388735cd8a0b1363f79b8abdf01` |
| tree | `62b520af6add2b1c17c18505c766d8154842dfa2d68c1fab4d8fe2152a100f0c` |
| flat | `01e729ba8883236cec247bf41bc9934fca24f1e9badf3f0b58dae38bae2c1df8` |
| ads | `8928c136650f3c994267f68ca72f9a8330025600980798c8dfe39fe84caec374` |
| dense | `e0d2dfb8353c787577e83d652c41f5a0ac88a1b94524f19c561f900c90e27397` |
| sparse | `244e497bf0585f89aa80e9f80a45e0dfeb6981faf27e4eb0e4d3c5399c282fa6` |
| mixed | `6e97c9918caaf8a2d98b687362415ede10a811deba5a3c0022746b9b90fc338b` |

## Sparse detection CPU cost

A separate Linux test sent 1 GiB to `/dev/null` to isolate the writer from
storage. With five trials per version, median process CPU time fell from
56.8 to 37.2 ms on nonzero data, 62.6 to 25.3 ms on zeros and 515.4 to
56.8 ms on alternating regions. This times calls to `write` only. The
extraction tests above verify the final on-disk contents.

```python
import os
import time
from ntfsdump.sparse import SparseWriter

for mode, data in {
    "dense": b"x" * 2**20,
    "zero": bytes(2**20),
    "mixed": (b"x" * 65536 + bytes(65536)) * 8,
}.items():
    with open(os.devnull, "wb") as output:
        writer = SparseWriter(output)
        start = time.process_time()
        for _ in range(1024):
            writer.write(data)
        print(mode, time.process_time() - start)
```

## Parallel extraction experiment

A separate prototype compared sequential extraction with two and four
threads or processes. Each worker used its own raw image handle. The parent
published temporary files in request order to unique destinations.
The 102 batch runs agreed on file counts, SHA-256 digests, logical sizes and
allocated sizes. These tests covered the raw sample only.

| Workload | Serial ms | Two threads ms | Four threads ms | Runs per mode |
|---|---:|---:|---:|---:|
| 128 passes over 11 small files | 1,047 | 1,747 | 2,160 | 3 |
| 512 copies of the journal data stream | 416 | 573 | 895 | 3 |
| Eight copies of the same cached 64 MiB log file | 262 | 198 | 271 | 9 |

Values are medians on the shared Linux VM. The last row uses a follow-up
with rotating execution order after high variability in the initial trials.
Two threads improved seven of nine log-file runs and used 26% more CPU time.
The process pool also took longer than serial extraction for the small files
and journal stream. Prefetching blocks slowed down both dense and sparse
single-file copies. Extraction remains sequential. The repeated log-file
case does not predict throughput for distinct files on cold storage.

## Linux binary build

Two local onefile builds with automatic link-time optimization took 136.7 s
with a fresh Nuitka cache and 67.6 s with a warm cache. All 29 compiler
invocations hit ccache on the second run. Both binaries were 11,393,816 bytes.
The second binary extracted `/test_dir/file_1.txt` with the expected SHA-256
`a7be244085e5f6c392ddae2bd069d95fe2c4caacf7357e0fb13b9d3cddeb848f`.

This is one pair on a shared Linux VM using two CPUs, CPython 3.13.18,
Nuitka 4.4.4, GCC 14 and ccache 4.12.2. Each run used a new output directory
and the same `NUITKA_CACHE_DIR`. Hosted builds share only the compiler
objects and include cache transfer time. The local results do not estimate
end-to-end release time.
