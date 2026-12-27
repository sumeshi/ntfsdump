# Contributing to ntfsdump

## Run the checks locally

Use Python 3.13 or 3.14 and uv 0.13.9. On Linux, building dependencies from
source requires a C compiler and the Python development headers.

```sh
uv sync --locked
uv run --locked black --check --workers 1 src
uv run --locked flake8 src
uv run --locked mypy src
uv run --locked pytest
uv build
```

The tests download and verify a public NTFS sample. See the
[extraction benchmarks](benchmarks/README.md)
for timings, output checks and reproduction steps.

To try the CLI with Docker Compose, put `sample.raw` in your working
directory. Compose mounts this directory at `/data`.

```sh
docker compose run --build --rm app -o /data/dump /data/sample.raw '/$MFT'
```

## Check a branch build

Pushes to `develop` and `master` run tests and build Linux and Windows ZIPs.
Pull requests run tests only. Markdown-only changes skip both workflows.
A new CI run cancels the previous run for the same ref. Once the workflow
is on the default branch, you can also run CI manually from GitHub Actions.

Download `binary-linux` or `binary-windows` from the run within seven days.
Fresh runners check each executable's version and bundled license notices,
then test file extraction on a small NTFS volume without installing the project.
Branch builds do not publish packages or releases.

## Prepare a release

For a coordinated release, publish **ntfsdump first**. Verify that PyPI
serves both the wheel and source distribution before updating the exact
dependency in [ntfsfind](https://github.com/sumeshi/ntfsfind/blob/develop/CONTRIBUTING.md).
If pytsk3 changed, pass along the updated version, source checksum and
license notices for the ntfsfind build.

A `v*` tag push can start publication from any branch. For an approved
release, tag the reviewed `master` commit with `v<version>` matching
`src/ntfsdump/__about__.py`. After the version check, the Python 3.13 and
3.14 tests, binary builds and Python package build run in parallel.
Publication waits for all checks to pass. The workflow uses the repository's
`PYPI_TOKEN` for PyPI and attaches the ZIPs with dependency notices to the
GitHub release.
