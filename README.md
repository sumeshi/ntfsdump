# ntfsdump

[![MIT License](https://img.shields.io/badge/license-MIT-blue.svg?style=flat)](https://github.com/sumeshi/ntfsdump/blob/master/LICENSE)
[![PyPI Version](https://img.shields.io/pypi/v/ntfsdump)](https://pypi.org/project/ntfsdump/)
[![CI](https://img.shields.io/github/actions/workflow/status/sumeshi/ntfsdump/ci.yaml)](https://github.com/sumeshi/ntfsdump/actions/workflows/ci.yaml)

![ntfsdump logo](https://gist.githubusercontent.com/sumeshi/c2f430d352ae763273faadf9616a29e5/raw/baa85b045e0043914218cf9c0e1d1722e1e7524b/ntfsdump.svg)

## Overview

`ntfsdump` is a command-line tool and Python library for extracting files,
directories and alternate data streams (ADS) from NTFS disk images without
mounting them. Use it to collect Windows event logs, registry hives or
NTFS metadata from a disk or a specific virtual machine snapshot.

If you need to locate a file first, search with
[ntfsfind](https://github.com/sumeshi/ntfsfind) and pipe the matching
records to ntfsdump.

[Usage](#usage) | [Options](#options) | [Examples](#examples) | [Windows artifacts](#windows-artifacts) | [VMware](#vmware-snapshots) | [Python](#python-module)

## Features

- Extract a single file, several paths or a directory and its contents recursively.
- Select an alternate data stream by name or collect a group of files by prefix.
- Recreate the original folder structure or save everything in one folder.
- Read VMware snapshots, split VMDKs and Hyper-V checkpoints without merging disks.
- Read paths from standard input or extract specific records found by ntfsfind.
- Log the original queries, output paths and extraction failures.

## Installation

Download the Windows or Linux ZIP from [GitHub Releases](https://github.com/sumeshi/ntfsdump/releases)
and extract it. The executable runs without a separate Python installation.

- **Windows PowerShell** — Run `.\ntfsdump.exe --help`.
- **Linux** — Run `chmod +x ./ntfsdump`, then `./ntfsdump --help`.

With Python 3.13 or later, you can also install from PyPI.

```sh
python -m pip install ntfsdump
```

The Bash examples assume `ntfsdump` is on your `PATH`. If you use the ZIP,
substitute the path to the executable. In PowerShell, write wrapped commands
on one line and remove the trailing backslash (`\`).

## Supported Input

Replace `image.raw` with the path to your image. Examples using `ntfs.raw`
refer to the [public NTFS sample](https://github.com/msuhanov/ntfs-samples/blob/master/ntfs.tgz).

| Source | Examples |
| --- | --- |
| RAW or E01 image | `image.raw`, `evidence.E01` |
| Virtual hard disk or Hyper-V checkpoint | `disk.vhd`, `disk.vhdx`, `Disk_0.avhdx` |
| VMware disk, including split disks and snapshots | `disk.vmdk`, `Data-000005.vmdk` |
| VMware virtual machine | `./WindowsVM`, `WindowsVM.vmx`, `WindowsVM.vmsd` |

ntfsdump automatically detects the image format. It supports NTFS volumes on
GPT and MBR disks, including custom GPT partition names and images that
report 4,096-byte logical sectors. For a single NTFS partition without a
partition table, use volume address `0`.

## Usage

### Command Line Interface

```text
ntfsdump [OPTIONS] SOURCE [PATH...]
```

`SOURCE` is the image or virtual machine on your computer. Each `PATH`
refers to a file, folder or stream inside the NTFS volume. Use forward
slashes. In Bash and PowerShell, single-quote paths containing `$`, spaces
or `*` so that the shell passes them through unchanged.

```sh
ntfsdump -o ./dump image.raw '/Windows/System32/config/SYSTEM'
```

This creates `./dump/Windows/System32/config/SYSTEM`. Choose a separate
output directory for each image or snapshot to keep the results apart.

#### Options

| Option | Description |
| --- | --- |
| `-h`, `--help` | Show usage and examples, then exit. |
| `-V`, `--version` | Print the installed version and exit. |
| `--image-format FORMAT` | Override automatic detection with `raw`, `e01`, `vhd`, `vhdx` or `vmdk`. |
| `-n`, `--volume ADDRESS` | Select an NTFS partition by address. The default is to look for the system volume. |
| `--list-snapshots` | List VMware snapshots and their IDs, then exit. |
| `-s`, `--snapshot ID` | Read a VMware snapshot by ID. Omit this option for the current state. |
| `--list-disks` | List VMware virtual disks and their IDs, then exit. Add `-s ID` to list disks at a snapshot. |
| `-d`, `--disk ID` | Select a VMware virtual disk. Required when more than one disk is available. |
| `-o`, `--output PATH` | Set the output directory or select an existing file. Defaults to the current directory. |
| `--output-file` | Use `-o` as a filename, including a new one. Requires one file or ADS query. |
| `--flat` | Save files in one folder with the original directory names joined by underscores. |
| `--from-ntfsfind` | Read record references from `ntfsfind --output-format ntfsdump` on standard input. Omit positional paths. |
| `--log [FILE]` | Record results in a log file. Leave off the filename to generate one automatically. |
| `-q`, `--quiet` | Hide progress on standard output. Errors still go to standard error. |

#### Examples

Extract the Master File Table (`$MFT`) from a RAW image or a registry hive
from an E01 image. If detection fails, specify the image format explicitly.

```sh
ntfsdump -o ./metadata image.raw '/$MFT'
ntfsdump -o ./registry evidence.E01 '/Windows/System32/config/SYSTEM'
ntfsdump --image-format raw -o ./metadata-bin evidence.bin '/$MFT'
```

Choose how to save the results.

- **Keep the folder structure** with `-o ./dump` or `--output ./dump`.
  Without `-o`, files go under the current directory.
- **Put everything in one folder** with `--flat -o ./dump`.
  A path such as `/Windows/System32/cmd.exe` becomes `Windows_System32_cmd.exe`.
- **Choose a filename** with `--output-file` and `-o` for a single file or stream.

```sh
# Copy a complete directory and preserve its folder structure.
ntfsdump -o ./dump image.raw '/Windows/System32/winevt/Logs'

# Save the same logs in one folder.
ntfsdump --flat -o ./flat image.raw '/Windows/System32/winevt/Logs'

# Save a single file under a new name.
ntfsdump --output-file -o ./SYSTEM.bin image.raw '/Windows/System32/config/SYSTEM'
```

**An existing file passed to `-o` is a file destination.** A successful
extraction replaces it, even without `--output-file`. When writing to a
directory, ntfsdump adds a suffix to conflicting filenames. It may shorten
very long names. Use `--log` to trace each result back to its original path.

On filesystems that support sparse files, long runs of zeros may use less
disk space than they did on the source. The file length and contents stay
the same.

#### Sample Output

Extract a text file and the USN Journal's `$J` stream from the sample
image. This example uses `/cases/01` as the working directory.

```sh
ntfsdump -o ./dump ntfs.raw '/test_dir/file_1.txt' '/$Extend/$UsnJrnl:$J'
```

```text
[analyze] RAW Format Image
[analyze] 1 volumes were detected as NTFS volumes.
[analyze] NTFS Volume 2: NTFS / exFAT (0x07)
[analyze] Volume 2 was selected as the main partition.
[query] /test_dir/file_1.txt
[dumped] /cases/01/dump/test_dir/file_1.txt
[query] /$Extend/$UsnJrnl:$J
[dumped] /cases/01/dump/$Extend/$UsnJrnl_$J
```

The `[dumped]` lines show the saved paths. The stream is a separate file
named `$UsnJrnl_$J`. To select this volume explicitly on the same image,
use `--volume 2`.

#### Windows Artifacts

These examples use `image.raw` and save the original directory structure under
`./dump`. Replace `Alice` with the profile directory in your image. Quote paths
to preserve `$`, spaces, and wildcard queries when running from a shell.

```sh
# NTFS metadata including the MFT, transaction log, and USN Journal
ntfsdump -o ./dump image.raw '/$MFT' '/$LogFile' '/$Extend/$UsnJrnl:$J'

# System registry hives and their transaction logs
ntfsdump -o ./dump image.raw '/Windows/System32/config'

# User registry hives and their transaction logs (prefix expansion)
ntfsdump -o ./dump image.raw '/Users/Alice/NTUSER.DAT.*' \
  '/Users/Alice/AppData/Local/Microsoft/Windows/UsrClass.dat.*'

# Windows event logs
ntfsdump -o ./dump image.raw '/Windows/System32/winevt/Logs'

# Prefetch and Amcache
ntfsdump -o ./dump image.raw '/Windows/Prefetch' \
  '/Windows/AppCompat/Programs/Amcache.hve.*'

# System Resource Usage Monitor (SRUM)
ntfsdump -o ./dump image.raw '/Windows/System32/sru'

# User shortcuts and Jump Lists
ntfsdump -o ./dump image.raw '/Users/Alice/AppData/Roaming/Microsoft/Windows/Recent'
```

#### VMware Snapshots

Pass a VM directory, a `.vmx` or a `.vmsd`. In a folder with several VMs,
specify the file for the VM you want. Paired files must share a base name,
for example `WindowsVM.vmx` and `WindowsVM.vmsd`.

List the snapshots recorded in the VMSD file.

```sh
ntfsdump --list-snapshots ./WindowsVM
```

```text
ID  NAME          CREATED              PARENT
1   Initialized   2026-09-01 12:33:43  -
5   NetConnect    2026-09-02 02:25:08  1
6   PrepareTools  2026-09-10 17:46:35  5
7   SetConfigs    2026-09-25 00:51:39  5
```

Use the numeric `ID` with `--snapshot`. The `PARENT` column shows which
snapshot each one came from. Omit `--snapshot` to read the current state.
A VMSD alone can describe a snapshot. For the current state, use the VMX
or select a VMDK directly. If snapshot metadata is missing, open the
VMDK for the state you want to examine.

#### Virtual Disk Selection

List the current disks first if the VM has more than one.

```sh
ntfsdump --list-disks ./WindowsVM
```

```text
ID  NODE     SIZE     VMDK
0   scsi0:1  500 GiB  Data.vmdk
1   nvme0:0  100 GiB  Windows10_22H2(x64).vmdk
```

A single disk is selected automatically. With multiple disks, pass the desired
ID to `--disk`. A snapshot can have a different set of disks, so check its
listing before choosing one. Use `--volume` to select a partition on that disk.

```sh
ntfsdump -s 5 --list-disks ./WindowsVM
```

```text
ID  NODE     SIZE     VMDK
0   scsi0:1  500 GiB  Data-000005.vmdk
1   nvme0:0  100 GiB  Windows10_22H2(x64)-000005.vmdk
```

In this example the data disk is `0` and the Windows disk is `1`.

```sh
# Extract a folder from the current data disk.
ntfsdump -d 0 -o ./current ./WindowsVM '/Evidence'

# Extract the same folder and the SYSTEM hive from snapshot 5.
ntfsdump -s 5 -d 0 -o ./snapshot-5 ./WindowsVM '/Evidence'
ntfsdump -s 5 -d 1 -o ./snapshot-5 ./WindowsVM '/Windows/System32/config/SYSTEM'
```

#### Snapshot Delta VMDK Chains

You can open a delta VMDK directly without merging the chain.

```sh
ntfsdump -o ./dump ./WindowsVM/Data-000005.vmdk '/$MFT'
```

Keep parent disks and split files in the starting disk's directory or its
subdirectories. VMDK chains cannot use symbolic links or junctions. Disk
paths in VMX and VMSD files must stay inside the VM directory.

#### Hyper-V Checkpoints

Open the `.avhdx` for the checkpoint you want, or the base `.vhdx` for its
original state. Keep the parent disks available. For a copied VM, placing
the parents next to the child disk can help if the original paths have changed.
The `--snapshot` option applies only to VMware.

```sh
ntfsdump -o ./dump ./HyperVM/Disk_0.avhdx '/$MFT'
ntfsdump -o ./dump ./HyperVM/Disk_0.avhdx '/Windows/System32/config/SYSTEM'
```

#### Extracting search results from ntfsfind

**A deleted path may now belong to a different file.** Use
`--output-format ntfsdump` and `--from-ntfsfind` together so ntfsdump
can check the identity of each match before extracting it.

```sh
ntfsfind --deleted-only --files-only --no-ads -e evtx \
  --output-format ntfsdump image.raw \
  | ntfsdump --from-ntfsfind -o ./deleted-logs image.raw
```

Use the **same image, volume, disk and snapshot** in both commands. The
reference identifies the record and stream. The path supplies the output
name. A mismatch or a missing stream stops extraction. Completed files
remain in the output folder. Deleted data may already have been overwritten.

To extract named data streams, use `--ads-only` in ntfsfind. To copy an
entire folder, pass its path directly to ntfsdump. Keep `--verbose` off
when piping results.

For older versions that accept only plain paths, restrict the search to
allocated files.

```sh
ntfsfind --allocated-only --files-only --no-ads image.raw '\.evtx$' \
  | ntfsdump -o ./dump image.raw
```

To read a saved list of paths, supply one path per line on standard input.
This example uses Bash input redirection.

```sh
ntfsdump -o ./dump image.raw < paths.txt
```

### Python Module

Pass a sequence of paths even when extracting a single item.
`ntfsdump()` writes the files to disk and returns `None`.

```python
from ntfsdump import ntfsdump

# Extract the event logs from partition 2.
ntfsdump(
    source="image.raw",
    paths=["/Windows/System32/winevt/Logs"],
    output="./dump",
    volume=2,
)

# Read the SYSTEM hive from the Windows disk at snapshot 5.
ntfsdump(
    source="./WindowsVM",
    paths=["/Windows/System32/config/SYSTEM"],
    output="./snapshot-5",
    snapshot="5",
    disk=1,
)
```

| Parameter | Default | Description |
| --- | --- | --- |
| `source` | Required | Image, VM directory, VMX or VMSD path. |
| `paths` | Required | Sequence of NTFS paths or ntfsfind record references. |
| `output` | `"."` | Destination directory or file path. |
| `volume` | `None` | NTFS partition address, for example `2`. |
| `image_format` | `None` | Optional format override, for example `"raw"`. |
| `snapshot` | `None` | VMware snapshot ID, for example `"5"`. |
| `disk` | `None` | VMware disk ID, for example `1`. |
| `flat` | `False` | Save the results in one directory. |
| `quiet` | `False` | Suppress progress messages. |
| `output_file` | `False` | Treat `output` as a filename for one file or stream. |

## Query Syntax

Use the spelling and case from the image. The following examples show
what each path selects.

| Query | Result |
| --- | --- |
| `/$MFT` | The Master File Table. |
| `/$Extend/$UsnJrnl:$J` | The named `$J` stream of `$UsnJrnl`. |
| `/Windows/System32/winevt/Logs` | The directory and its contents, recursively. |
| `/Windows/Prefetch/.*` | All entries under the Prefetch directory. |
| `/Users/Alice/NTUSER.DAT.*` | Every name starting with `NTUSER.DAT`, including the hive itself and `NTUSER.DAT.LOG1`. |

A trailing `.*` selects names by prefix. If nothing matches, the command
can succeed without writing any files. Directory and prefix searches skip
deleted entries. Request each alternate data stream explicitly.

If a named data stream and a directory index share a name, ntfsdump
extracts the data stream. You can also request a named index such as
`$I30` when there is no data stream with that name.

## Logs

Logging is off by default. Add `--log` at the end of the command for an
automatically named log in the current directory, or specify a separate
log file. Keep it away from the input image and extracted files.

```sh
# Generate a timestamped log in the current directory.
ntfsdump -o ./dump image.raw '/$MFT' --log

# Record the extraction in a specific log file.
ntfsdump -o ./registry image.raw '/Windows/System32/config/SYSTEM' --log ./case.log
```

Use `--quiet` to hide progress while keeping the log. Setup errors that
occur before logging starts appear on standard error.

## Contributing

[Report an issue](https://github.com/sumeshi/ntfsdump/issues) or see the
[contributor guide](https://github.com/sumeshi/ntfsdump/blob/develop/CONTRIBUTING.md) for tests, benchmarks and releases.

## License

ntfsdump is available under the [MIT License](https://github.com/sumeshi/ntfsdump/blob/master/LICENSE).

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
