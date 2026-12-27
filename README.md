# ntfsdump

[![MIT License](http://img.shields.io/badge/license-MIT-blue.svg?style=flat)](LICENSE)
[![PyPI Version](https://img.shields.io/pypi/v/ntfsdump)](https://pypi.org/project/ntfsdump/)
[![CI](https://img.shields.io/github/actions/workflow/status/sumeshi/ntfsdump/ci.yaml)](https://github.com/sumeshi/ntfsdump/actions/workflows/ci.yaml)

![ntfsdump logo](https://gist.githubusercontent.com/sumeshi/c2f430d352ae763273faadf9616a29e5/raw/baa85b045e0043914218cf9c0e1d1722e1e7524b/ntfsdump.svg)

A command-line tool for efficiently extracting files, directories, and alternate data streams directly from NTFS image files.

## Overview

`ntfsdump` is a command-line tool and Python library for extracting files, directories, and alternate data streams from NTFS volumes in disk images without mounting them.

It supports common forensic image formats such as RAW, E01, VHD/VHDX, and VMDK through `pytsk3` and libraries from the `libyal` project.


## Features

- Extract files directly from NTFS volumes in disk images
- Dump a single file, multiple files, or an entire directory recursively
- Extract alternate data streams (ADS)
- Reconstruct the original directory structure in the output directory
- Supports `RAW`, `E01`, `VHD`, `VHDX`, and `VMDK ` image formats
- Automatically detects the input image format by signature
- Accepts a VMware VM directory, VMX or VMSD directly, without converting images
- Lists and reads VMware snapshots (`--list-snapshots`, `--snapshot`)
- Selects a virtual disk when a VM has more than one (`--list-disks`, `--disk`)
- Reads split VMDK extents and VMDK snapshot/delta chains without merging them
- Reads Hyper-V checkpoint chains (`VHDX`/`AVHDX` differencing disks) without merging or converting them
- Read paths from standard input for integration with tools such as `ntfsfind`
- Use as a command-line tool or Python library


## Installation

```bash
# From PyPI
pip install ntfsdump

# From GitHub Releases (Precompiled Binaries)
chmod +x ./ntfsdump
./ntfsdump --help
```


## Supported Input

- Image formats: `RAW`, `E01`, `VHD`, `VHDX` (including Hyper-V `AVHDX` differencing disks), `VMDK` (auto-detected), plus VMware VM directories, VMX and VMSD
- File system: `NTFS`
- Partition tables: GPT and MBR are both supported
- GPT partition names can be customized. Logical sector sizes stored in image
  metadata, including 4096-byte sectors, are preserved during partition parsing.
- NTFS partition-only images without a partition table are also supported. The
  filesystem is verified at offset zero and uses volume address `0` with `--volume`.


## Usage

### Command Line Interface

You can pass arguments directly to the CLI. The output path can be either a file path or a directory path.

```bash
ntfsdump [OPTIONS] SOURCE [PATH...]
```

`SOURCE` may be an image file, a VMware VM directory, a VMX or a VMSD:

```text
disk.raw
evidence.E01
disk.vhd
disk.vhdx
disk.avhdx
disk.vmdk
vm.vmsd
/path/to/vm/
```

**Options**:
- `--help`, `-h`: Show help message.
- `--version`, `-V`: Display program version.
- `--quiet`, `-q`: Suppress normal stdout output. Errors are still written to stderr.
- `--flat`: Extract all artifacts purely into a single folder without reconstructing directories. Directory names are joined into the filename with `_` (e.g. `/Windows/System32/cmd.exe` -> `Windows_System32_cmd.exe`) so that same-name files from different directories stay apart.
- `--volume`, `-n`: Target the NTFS partition address shown in analysis logs (default: auto-detects main OS volume).
- `--snapshot`, `-s`: Read the NTFS as it was at the given VMware snapshot. The ID is the snapshot UID shown by `--list-snapshots`. Without it, the VM's current state is read.
- `--disk`, `-d`: Read a specific VMware virtual disk by ID (default: auto-select when unique).
- `--list-snapshots`: List VMware snapshots found in the SOURCE and exit.
- `--list-disks`: List VMware virtual disks found in the SOURCE and exit.
- `--image-format`: Force the image format instead of auto-detection. Options: `raw`, `e01`, `vhd`, `vhdx`, `vmdk`.
- `--log [FILE]`: Enable logging. Optionally specify a log file path.
- `--output`, `-o`: Output directory (default: current directory). An existing file is used as a file output.
- `--output-file`: Save one file or ADS to the path given by `-o`, including a new filename.
- `--from-ntfsfind`: Read MFT references from standard input using `ntfsfind --output-format ntfsdump`. Omit positional paths.

In directory output, conflicting filenames receive a unique suffix. Generated
names that exceed the destination's component limit are shortened with a
12-digit SHA-256 prefix, retaining the extension when it fits. Use `--log`
to keep the original queries and their output paths. An explicit output
filename stays as supplied. Replacement happens only after extraction succeeds.

Long runs of zero bytes can become holes in the output on filesystems that
support sparse files. Logical offsets, length and bytes are preserved. This
also applies to zero-filled data that was allocated on the source. The
extractor still reads the entire stream to detect incomplete reads.


#### Examples

Dump a single file (format is auto-detected):

```bash
ntfsdump -o ./dump /path/to/your/image.raw '/$MFT'
ntfsdump -o ./dump /path/to/your/evidence.E01 /Windows/System32/config/SYSTEM
```

Save a single file under a different name:

```bash
ntfsdump --output-file -o ./SYSTEM.bin /path/to/your/image.raw /Windows/System32/config/SYSTEM
```

Dump an entire directory recursively:

```bash
ntfsdump -o ./dump /path/to/your/image.raw /Windows/System32/winevt/Logs
```

Force the format for a file without a recognizable signature:

```bash
ntfsdump --image-format raw /path/to/your/evidence.bin '/$MFT'
```

#### Windows Artifacts

These examples use `image.raw` and save the original directory structure under
`./dump`. Replace `Alice` with the profile directory in your image. Quote paths
to preserve `$`, spaces, and wildcard queries when running from a shell.

```bash
# NTFS metadata: MFT, transaction log, and USN Journal
ntfsdump -o ./dump image.raw '/$MFT' '/$LogFile' '/$Extend/$UsnJrnl:$J'

# System registry hives and their transaction logs
ntfsdump -o ./dump image.raw '/Windows/System32/config'

# User registry hives and their transaction logs (prefix expansion)
ntfsdump -o ./dump image.raw '/Users/Alice/NTUSER.DAT.*' \
  '/Users/Alice/AppData/Local/Microsoft/Windows/UsrClass.dat.*'

# Windows event logs
ntfsdump -o ./dump image.raw '/Windows/System32/winevt/Logs'

# Prefetch and Amcache
ntfsdump -o ./dump image.raw '/Windows/Prefetch' '/Windows/AppCompat/Programs/Amcache.hve.*'

# System Resource Usage Monitor (SRUM)
ntfsdump -o ./dump image.raw '/Windows/System32/sru'

# User shortcuts and Jump Lists
ntfsdump -o ./dump image.raw '/Users/Alice/AppData/Roaming/Microsoft/Windows/Recent'
```

#### VMware Snapshots (`--list-snapshots`, `-s/--snapshot`)

`ntfsdump` can read the NTFS volume **as it was at a specific VMware snapshot**, directly from the delta VMDK chain — without reverting the VM, cloning disks, or merging snapshots.

In a shared folder, specify the VM explicitly, for example `./VMs/B.vmx`
or `./VMs/B.vmsd`. The two files must have the same basename. Ambiguous
directories report the candidate filenames. A standalone VMSD can supply
snapshot disks. For the current state, select a VMX or the VMDK itself.
Automatic discovery of loose VMDKs applies only to folders without VM metadata.

First, list the snapshots recorded in the VM's `VMSD` metadata:

```bash
ntfsdump ./WindowsVM --list-snapshots
ID  NAME          CREATED              PARENT
1   Initialized   2026-09-01 12:33:43  -
5   NetConnect    2026-09-02 02:25:08  1
6   PrepareTools  2026-09-10 17:46:35  5
7   SetConfigs    2026-09-25 00:51:39  5
```

- `ID` is VMware's own snapshot UID. Always take it from this listing — it is the only valid identifier.
- `PARENT` shows the snapshot lineage, so you can follow the history of the VM.

Then pass the ID with `-s` / `--snapshot` to read any point in time:

```bash
# Read the SYSTEM registry hive as it was at snapshot 5.
ntfsdump ./WindowsVM -s 5 /Windows/System32/config/SYSTEM

# Snapshot 5, second virtual disk (see disk selection below).
ntfsdump ./WindowsVM -s 5 -d 1 /Evidence
```

Notes:

- Without `-s`, the VM's **current state** is read (which may itself already be a delta chain after taking a snapshot).
- Only snapshot **IDs** are accepted; selecting by display name is not supported.
- If the VM directory has no `VMSD` (no snapshot metadata), a plain `--list-snapshots` reports `No VMware snapshot metadata was found.` rather than pretending the VMDK chain is a snapshot list.

#### Virtual Disk Selection (`--list-disks`, `-d/--disk`)

For VMs with more than one virtual disk, list them first:

```bash
ntfsdump ./WindowsVM --list-disks
ID  NODE     SIZE     VMDK
0   nvme0:0  100 GiB  Windows10_22H2(x64).vmdk
1   scsi0:1  500 GiB  Data.vmdk
```

Then select a disk with `-d` / `--disk`:

```bash
# Read the second virtual disk.
ntfsdump ./WindowsVM -d 1 /Evidence
```

- With a **single** disk, it is selected automatically.
- With **multiple** disks, `ntfsdump` refuses to guess and asks you to choose with `--list-disks` + `-d`.

#### Snapshot Delta VMDK Chains

Even a bare VMDK inside the VM directory is understood: parents are resolved automatically from the descriptors, so pointing at a delta file reads the whole chain (base + deltas) as one logical disk:

```bash
ntfsdump ./WindowsVM/Windows-000003.vmdk '/$MFT'
```

Keep VMDK parents and data files within the initial disk's directory and its
subdirectories; symlinks and junctions are not followed. VMX/VMSD disk references
must stay within the VM directory. Update copied metadata to use local paths
when necessary.

#### Extracting search results from [ntfsfind](https://github.com/sumeshi/ntfsfind)

For a path-only pipe, limit the search to allocated files. A deleted path can
now point to a different file. Plain text carries no MFT identity.

```bash
ntfsfind --allocated-only --files-only ./image.raw '\.evtx$' | ntfsdump -o ./dump ./image.raw
```

With matching versions of both tools, use MFT references to extract specific
records, including deleted ones. Choose the same image, volume, disk and
snapshot in both commands. Entry numbers are local to a volume.

```bash
ntfsfind --deleted-only --files-only --output-format ntfsdump ./image.raw '\.evtx$' \
  | ntfsdump --from-ntfsfind -o ./dump ./image.raw
```

This mode opens each MFT entry directly, checks the sequence number and
allocation state, and reads the selected `$DATA` stream. The path determines
the output name only. A mismatch or missing stream stops extraction, keeping
any previously completed files. Deleted data may already have been overwritten.
Directories require an explicit named data stream. For recursive directory
extraction, supply a path instead.

Plain path input preserves spaces in filenames and stream names. By default
ntfsdump recreates the folder hierarchy under the output directory.

#### Hyper-V checkpoints (VHDX/AVHDX)

`ntfsdump` can read Hyper-V checkpoint (differencing disk) chains directly. Both a base `VHDX` and an `AVHDX` differencing disk are auto-detected, and either can be passed as `SOURCE`:

```bash
ntfsdump ./HyperVM/Disk_0.avhdx '/$MFT'
ntfsdump ./HyperVM/Disk_0.avhdx /Windows/System32/config/SYSTEM
```

- The parent chain is resolved automatically from the VHDX metadata (parent locator), so pointing at any disk in the chain reads the whole chain as one logical disk.
- Parents can use relative or absolute paths. For copied Windows images, place parents next to the child to use the filename fallback.
- Images are never merged or converted — nothing is written to the source directory.
- Checkpoint listing (`--list-checkpoints`) is not yet available, and `-s` / `--snapshot` remains VMware-only.


### Python Module

You can incorporate `ntfsdump` logic into your own scripts.

```python
from ntfsdump import ntfsdump

# Image format is auto-detected. Pass image_format='raw' to force it.
ntfsdump(
    source='./path/to/your/image.raw',
    paths=['/Windows/System32/winevt/Logs'],
    output='./dump',
    volume=2,
)

# VMware VM directory, snapshot and disk selection.
ntfsdump(
    source='./WindowsVM',
    paths=['/Windows/System32/config/SYSTEM'],
    output='./dump',
    snapshot='3',
    disk=1,
)
```


## Query Syntax

`ntfsdump` uses UNIX-like path separators (`/`) for queries. Depending on the image and backend behavior, path matching may be case-sensitive.

- **File**: `/$MFT` -> extracts `$MFT`
- **ADS**: `/$Extend/$UsnJrnl:$J` -> extracts the `$J` ADS file from `$UsnJrnl`.
- **Directory**: `/Windows/System32/winevt/Logs` -> extracts all event logs recursively.
- **Prefix Expansion**: `/Windows/Prefetch/.*` -> extracts all files located in the `Prefetch` directory.

For a named stream, a matching `$DATA` attribute takes priority over other
attributes with the same name, including directory indexes such as `$I30`.
If no matching `$DATA` exists, named index attributes can still be extracted.


## Logs

Logging is disabled by default and no log file is created. To record which files were successfully dumped or failed, enable it explicitly:

```bash
# Auto-generated name in the current directory (e.g. ntfsdump_20260921_153000.log)
ntfsdump image.raw '/$MFT' --log

# Explicit log path
ntfsdump image.raw '/$MFT' --log ./case.log
```

Use a log path separate from the input images and extracted files. Extraction
failures are recorded once the image has been opened safely; earlier setup
errors are reported on stderr.


## Development and releases

Install Python 3.13 or 3.14 and `uv==0.13.9`, then run `uv sync --locked` and
`uv run --locked pytest`. Linux source builds require a C compiler and Python
development headers. The tests download and verify a small public NTFS sample.
See the [extraction benchmarks](benchmarks/README.md) for timings, output checksums and reproduction steps.

For Docker, run `docker build -t ntfsdump .` and
`docker compose run --rm app /data/sample.raw '/$MFT'`.
The current directory is mounted at `/data`; the image keeps its own dependencies
at `/app/.venv`. Pass `--output /data/dump` to ntfsdump to retain extracted files.

Pushes to `develop` and `master` run the tests and build Windows and Linux
binaries. Pull requests run the tests only. CI skips pushes and pull requests
that change only Markdown files. New runs cancel older checks on the same ref.
You can also run CI manually for a branch from GitHub Actions once the workflow
is on the default branch.

The `binary-windows` and `binary-linux` artifacts contain the packaged ZIPs
and are available for seven days. Fresh runners check the version and license
notices and exercise file extraction on a small NTFS volume without installing the
project. Branch builds do not publish to PyPI or GitHub Releases.

Releases are triggered by an explicit `v<version>` tag matching
`src/ntfsdump/__about__.py`. After version validation, the tests, Windows and Linux
binary builds, and Python package build run in parallel. Publication requires
every job to pass, including the Python 3.13 and 3.14 tests.
The release workflow uses the repository's `PYPI_TOKEN` secret for PyPI and
attaches versioned dependency license notices to both binary archives.

## Contributing

We welcome bug reports, issues, and feature requests. Please submit them on the [GitHub repository](https://github.com/sumeshi/ntfsdump). :sushi: :sushi: :sushi:


## License

ntfsdump is released under the [MIT](LICENSE) License.


### Third-party licenses

The standalone binaries distributed via GitHub Releases bundle the following third-party libraries.


#### LGPL-3.0-or-later

The following libyal libraries are licensed under the [GNU Lesser General Public License v3.0 or later (LGPL-3.0-or-later)](https://www.gnu.org/licenses/lgpl-3.0.html).
You may obtain, modify, and rebuild them from their upstream sources in accordance with the LGPL.

- [libewf / libewf-python](https://github.com/libyal/libewf)
  - Bundled version: [`libewf-python==20260924`](https://pypi.org/project/libewf-python/20260924/) (source: https://github.com/libyal/libewf/releases/tag/20260924)
  - License text: https://github.com/libyal/libewf/blob/main/COPYING.LESSER
- [libvhdi / libvhdi-python](https://github.com/libyal/libvhdi)
  - Bundled version: [`libvhdi-python==20260901`](https://pypi.org/project/libvhdi-python/20260901/) (source: https://github.com/libyal/libvhdi/releases/tag/20260901)
  - License text: https://github.com/libyal/libvhdi/blob/main/COPYING.LESSER
- [libvmdk / libvmdk-python](https://github.com/libyal/libvmdk)
  - Bundled version: [`libvmdk-python==20260714`](https://pypi.org/project/libvmdk-python/20260714/) (source: https://github.com/libyal/libvmdk/releases/tag/20260714)
  - License text: https://github.com/libyal/libvmdk/blob/main/COPYING.LESSER


#### Apache-2.0

- [pytsk / pytsk3](https://github.com/py4n6/pytsk) — licensed under the [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0).
  - Bundled version: [`pytsk3==20261210`](https://pypi.org/project/pytsk3/20261210/)
  - License text: https://github.com/py4n6/pytsk/blob/master/LICENSE
