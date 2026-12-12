"""Extraction of ntfsfind references against a real NTFS volume."""

import io
import json
import struct
import tarfile

import pytsk3
import pytest

from ntfsdump import cli
from ntfsdump.references import MftReference

LIVE = dict(
    path="/test_dir/file_1.txt",
    entry_id=52,
    sequence=1,
    allocated=True,
    stream_name=None,
)
DELETED = dict(LIVE, entry_id=100, sequence=9, allocated=False)


def test_root_stream_reference():
    ref = dict(LIVE, path="/:named", stream_name="named", entry_id=5)
    assert MftReference.parse(json.dumps(ref), 1).stream_name == "named"


@pytest.fixture(scope="module")
def reused_path(prepare_ntfsfile, tmp_path_factory):
    # Modify only a private sparse copy. The sample stores both FILE records
    # in the first run of $MFT. Keep the directory index pointing to entry 52.
    directory = tmp_path_factory.mktemp("reused")
    with tarfile.open(prepare_ntfsfile.parent / "ntfs.tgs", "r:gz") as archive:
        archive.extract("ntfs.raw", directory, filter="data")
    image = directory / "ntfs.raw"
    native = pytsk3.Img_Info(str(image))
    volumes = pytsk3.Volume_Info(native)
    partition = next(v for v in volumes if v.desc.startswith(b"NTFS"))
    offset = partition.start * volumes.info.block_size
    boot = native.read(offset, 512)
    native.close()
    cluster_size = struct.unpack_from("<H", boot, 11)[0] * boot[13]
    mft_offset = offset + struct.unpack_from("<Q", boot, 48)[0] * cluster_size
    with image.open("r+b") as disk:
        disk.seek(mft_offset + 52 * 1024)
        record = bytearray(disk.read(1024))
        assert record[:4] == b"FILE" and record.count(b"file_1") == 1
        struct.pack_into("<H", record, 16, DELETED["sequence"])
        struct.pack_into("<H", record, 22, 0)
        struct.pack_into("<I", record, 44, DELETED["entry_id"])
        disk.seek(mft_offset + 100 * 1024)
        disk.write(record.replace(b"file_1", b"OLD!!!"))
    return image


def pipe(monkeypatch, source, output, *records, options=()):
    lines = "".join(json.dumps(record) + "\n" for record in records)
    monkeypatch.setattr(cli.sys, "stdin", io.StringIO(lines))
    return cli.main(["--from-ntfsfind", "-q", "-o", str(output), *options, str(source)])


def test_reused_path_extracts_both_records(monkeypatch, reused_path, tmp_path):
    log = tmp_path / "run.log"
    assert (
        pipe(
            monkeypatch,
            reused_path,
            tmp_path,
            LIVE,
            DELETED,
            options=["--log", str(log)],
        )
        == 0
    )
    folder = tmp_path / "test_dir"
    assert (folder / "file_1.txt").read_bytes() == b"file_1"
    assert (folder / "file_1_100.txt").read_bytes() == b"OLD!!!"
    assert "entry=100, sequence=9" in log.read_text()


@pytest.mark.parametrize("override", [{"sequence": 10}, {"allocated": True}])
def test_stale_reference_never_falls_back_to_path(
    monkeypatch, reused_path, tmp_path, capsys, override
):
    output = tmp_path / "evidence.bin"
    output.write_bytes(b"original")
    assert pipe(monkeypatch, reused_path, output, dict(DELETED, **override)) == 1
    assert "reference mismatch" in capsys.readouterr().err
    assert output.read_bytes() == b"original"
    assert list(tmp_path.iterdir()) == [output]


def test_reference_selects_exact_data_stream(monkeypatch, prepare_ntfsfile, tmp_path):
    ref = dict(
        path="/$Extend/$UsnJrnl:$J",
        entry_id=42,
        sequence=1,
        allocated=True,
        stream_name="$J",
    )
    assert pipe(monkeypatch, prepare_ntfsfile, tmp_path, ref, options=["--flat"]) == 0
    expected = tmp_path / "expected"
    assert (
        cli.main(
            [
                "-q",
                "--output-file",
                "-o",
                str(expected),
                str(prepare_ntfsfile),
                ref["path"],
            ]
        )
        == 0
    )
    assert (tmp_path / "$Extend_$UsnJrnl_$J").read_bytes() == expected.read_bytes()
    assert expected.stat().st_size == 20312


@pytest.mark.parametrize("stream", [None, "$I30"])
def test_reference_rejects_directory_and_index(
    monkeypatch, prepare_ntfsfile, tmp_path, stream
):
    ref = dict(
        path="/test_dir" + (":$I30" if stream else ""),
        entry_id=50,
        sequence=2,
        allocated=True,
        stream_name=stream,
    )
    assert pipe(monkeypatch, prepare_ntfsfile, tmp_path, ref) == 1
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "invalid",
    [
        LIVE["path"],
        {"path": LIVE["path"], "entry_id": 52},
        dict(LIVE, path="/../escaped"),
        dict(LIVE, path="/"),
        dict(LIVE, path="/test_dir/file_1.txt:zone"),
        dict(LIVE, sequence=True),
        dict(LIVE, allocated=1),
        dict(LIVE, entry_id=-1),
    ],
)
def test_invalid_reference_rejected_before_extraction(
    monkeypatch, prepare_ntfsfile, tmp_path, invalid, capsys
):
    assert pipe(monkeypatch, prepare_ntfsfile, tmp_path, LIVE, invalid) == 1
    assert "line 2" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())
