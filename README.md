# ntfsdump

[![MIT License](https://img.shields.io/badge/license-MIT-blue.svg?style=flat)](https://github.com/sumeshi/ntfsdump/blob/master/LICENSE)
[![PyPI Version](https://img.shields.io/pypi/v/ntfsdump)](https://pypi.org/project/ntfsdump/)
[![CI](https://img.shields.io/github/actions/workflow/status/sumeshi/ntfsdump/ci.yaml)](https://github.com/sumeshi/ntfsdump/actions/workflows/ci.yaml)

![ntfsdump logo](https://gist.githubusercontent.com/sumeshi/c2f430d352ae763273faadf9616a29e5/raw/baa85b045e0043914218cf9c0e1d1722e1e7524b/ntfsdump.svg)

Extract files, folders and alternate data streams (ADS) from an NTFS disk
image without mounting it. If you need to locate a file first, search with
[ntfsfind](https://github.com/sumeshi/ntfsfind).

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
on a single line and remove the trailing backslash (`\`). Use `--version` to check your version.

## Extract files

Save the Windows SYSTEM registry hive and the event log folder in `./dump`.

```sh
ntfsdump -o ./dump image.raw '/Windows/System32/config/SYSTEM'
ntfsdump -o ./dump image.raw '/Windows/System32/winevt/Logs'
```

The first command creates `./dump/Windows/System32/config/SYSTEM`.
The second copies the folder and its contents recursively. Use a fresh
output directory for each image or snapshot so the results stay separate.

```text
ntfsdump [OPTIONS] SOURCE [PATH...]
```

Use forward slashes for paths inside the image. Match the original spelling
and case. In Bash and PowerShell, single-quote paths containing spaces,
`$` or `*` so the shell passes them through unchanged.

### Choose where files go

- **Keep the folder structure** with `-o ./dump` or `--output ./dump`.
  Without `-o`, files go under the current directory.
- **Put everything in one folder** with `--flat -o ./dump`.
  A path such as `/Windows/System32/cmd.exe` becomes `Windows_System32_cmd.exe`.
- **Choose a filename** with `--output-file` and `-o` for a single file or stream.

```sh
ntfsdump --output-file -o ./SYSTEM.bin evidence.E01 '/Windows/System32/config/SYSTEM'
```

**An existing file passed to `-o` is a file destination.** A successful
extraction replaces it, even without `--output-file`. For directory output,
conflicting filenames get a unique suffix. Very long names may be shortened.
Use `--log` to trace extracted files back to their original paths.

A file with long runs of zeros may use less space on disk if the destination
supports sparse files. Its contents and length stay the same.

### Select Windows artifacts

Pass several paths in one command to extract them together. Append a colon
and the stream name to select an ADS, as in `/$Extend/$UsnJrnl:$J`.

```sh
# Master File Table, transaction log and USN Journal
ntfsdump -o ./dump image.raw '/$MFT' '/$LogFile' '/$Extend/$UsnJrnl:$J'

# System registry hives and their logs
ntfsdump -o ./dump image.raw '/Windows/System32/config'

# User registry hives and their logs
ntfsdump -o ./dump image.raw '/Users/Alice/NTUSER.DAT.*' \
  '/Users/Alice/AppData/Local/Microsoft/Windows/UsrClass.dat.*'

# Prefetch, Amcache and System Resource Usage Monitor (SRUM)
ntfsdump -o ./dump image.raw '/Windows/Prefetch' \
  '/Windows/AppCompat/Programs/Amcache.hve.*'
ntfsdump -o ./dump image.raw '/Windows/System32/sru'

# Shortcuts and Jump Lists
ntfsdump -o ./dump image.raw '/Users/Alice/AppData/Roaming/Microsoft/Windows/Recent'
```

Replace `Alice` with the profile name in the image. A trailing `.*` selects
every name starting with the preceding text. For example, `NTUSER.DAT.*`
includes `NTUSER.DAT` itself and names such as `NTUSER.DAT.LOG1`.
Use this prefix syntax only at the end of a path. If no names match,
the command can finish successfully without writing any files.

Directory and prefix searches skip deleted entries. Request each alternate
data stream explicitly. For example, the USN Journal stream above is saved
as `./dump/$Extend/$UsnJrnl_$J`.

If a named data stream and a directory index share a name, ntfsdump
extracts the data stream. You can also request a named index such as
`$I30` when there is no data stream with that name.

### Extract search results from ntfsfind

Use `--output-format ntfsdump` to pass the exact records found by ntfsfind.
This matters for deleted files because another file may now use the same path.

```sh
ntfsfind --deleted-only --files-only --no-ads -e evtx \
  --output-format ntfsdump image.raw \
  | ntfsdump --from-ntfsfind -o ./deleted-logs image.raw
```

Use the **same image, disk, snapshot and volume** in both commands.
With `--from-ntfsfind`, supply only the piped records. Use `--ads-only`
in ntfsfind for named data streams. To copy an entire directory, pass
its path directly to ntfsdump.

A record mismatch or a missing stream stops extraction. Files already
extracted remain in the output directory. Deleted data may have been
overwritten even when the record still exists.

For a plain list of paths, omit the paths on the command line and pass
one per line on standard input. Limit this method to allocated files.
The following example uses Bash input redirection.

```sh
ntfsdump -o ./dump image.raw < paths.txt
```

### Keep an extraction log

Logging is off by default. Add `--log` at the end of the command for an
automatically named log in the current directory, or specify a separate
log file. Keep it away from the input image and extracted files.

```sh
ntfsdump -o ./dump image.raw '/$MFT' --log ./case.log
```

Use `-q` / `--quiet` to hide progress. Errors still appear on standard error,
including setup errors that occur before logging starts.

## Disk images and virtual machines

ntfsdump detects RAW, E01, VHD, VHDX and VMDK images. If detection fails,
specify `--image-format` with `raw`, `e01`, `vhd`, `vhdx` or `vmdk`.

On GPT or MBR disks, the default is to look for the system volume. Use
`-n` / `--volume` to select a specific NTFS partition by its address.
For an image of a single NTFS partition with no partition table, use address `0`.

### VMware

Pass a VM directory, a `.vmx` or a `.vmsd`. If the directory contains several
VMs, specify the file for the VM you want. Paired VMX and VMSD files must
share the same base name.

```sh
ntfsdump --list-snapshots ./WindowsVM
ntfsdump -s 5 --list-disks ./WindowsVM
ntfsdump -s 5 -d 1 -o ./dump ./WindowsVM '/Windows/System32/config/SYSTEM'
```

Replace `5` with the snapshot ID from `--list-snapshots` and `1` with the disk
ID from `--list-disks` for that snapshot. Omit `-s` / `--snapshot` for the
current state. Use `-d` / `--disk` when the VM has several disks. To select
a partition on that disk, add `--volume`.

A VMSD alone can describe a snapshot. For the current state, use the VMX
or point directly to the VMDK. You can open a delta VMDK without merging
the chain. Keep the parent disks and split files in the starting disk's
directory or its subdirectories. VMDK chains cannot use symbolic links or
junctions. Disk paths in VMX and VMSD files must stay inside the VM directory.

### Hyper-V

Open the `.avhdx` for the checkpoint you want, or the base `.vhdx` for its
original state. Keep the parent disks available. For a copied VM, placing
the parents next to the child disk can help if the original paths have changed.
The `--snapshot` option applies only to VMware.

```sh
ntfsdump -o ./dump ./HyperVM/Disk_0.avhdx '/$MFT'
```

## Use from Python

```python
from ntfsdump import ntfsdump

ntfsdump(
    source="image.raw",
    paths=["/Windows/System32/winevt/Logs"],
    output="./dump",
)
```

For a VMware snapshot, set `source` to the VM directory and pass the
IDs shown by the CLI, for example `snapshot="5"` and `disk=1`.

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
