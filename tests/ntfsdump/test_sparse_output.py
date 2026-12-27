"""Check extracted bytes, logical length and allocation for sparse output."""

import os
from unittest.mock import Mock

import pytest
from test_volume import FakeAttribute, FakeFSInfo, make_volume

from ntfsdump import sparse
from ntfsdump.errors import NtfsDumpError
from ntfsdump.volume import BUFF_SIZE


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(bytes(2 * BUFF_SIZE), id="entirely-zero"),
        pytest.param(
            b"start" + bytes(2 * BUFF_SIZE + 123) + b"end" + bytes(BUFF_SIZE),
            id="unaligned-interior-and-trailing-holes",
        ),
        pytest.param(
            bytes(BUFF_SIZE) + b"first" + bytes(131072) + b"second",
            id="leading-and-intra-chunk-holes",
        ),
    ],
)
@pytest.mark.parametrize("ads", [False, True])
def test_sparse_output(tmp_path, data, ads):
    fs = FakeFSInfo()
    query = "/$UsnJrnl:$J" if ads else "/sparse.bin"
    fs.add(
        query,
        size=0 if ads else len(data),
        data=data,
        attributes=[FakeAttribute(b"$J", len(data))] if ads else [],
    )
    target = tmp_path / "output.bin"
    make_volume(tmp_path, fs).dump_files(query, target, output_file=True)

    assert target.stat().st_size == len(data)
    assert target.read_bytes() == data
    assert all(args == ((1, 4) if ads else ()) for _, _, args in fs.read_log)

    # Check physical allocation only where the filesystem supports holes.
    probe = tmp_path / "probe"
    with probe.open("wb") as output:
        output.truncate(len(data))
    blocks = getattr(probe.stat(), "st_blocks", None)
    if blocks is not None and blocks * 512 < len(data) // 2:
        assert target.stat().st_blocks * 512 < len(data) // 2


@pytest.mark.parametrize("length", [4096, 65535, 65536, 65536 + 4096 + 1])
def test_sparse_short_zero_runs_before_and_after_a_hole(tmp_path, monkeypatch, length):
    monkeypatch.setattr(sparse, "_enable_sparse", lambda fd: True)
    data = bytes(4095) + b"x" + bytes(length) + b"y" + bytes(256)
    target = tmp_path / "mixed.bin"
    with target.open("wb") as stream:
        output = Mock(wraps=stream)
        writer = sparse.SparseWriter(output)
        writer.write(data)
        writer.finish(len(data))

    output.seek.assert_called_once_with(length // 4096 * 4096, os.SEEK_CUR)
    assert target.read_bytes() == data


def test_sparse_unsupported_writes_all_bytes(tmp_path, monkeypatch):
    unsupported = Mock(return_value=False)
    monkeypatch.setattr(sparse, "_enable_sparse", unsupported)
    data = bytes(2 * BUFF_SIZE) + b"tail"
    target = tmp_path / "output.bin"
    with target.open("wb") as stream:
        output = Mock(wraps=stream)
        writer = sparse.SparseWriter(output)
        writer.write(data[:BUFF_SIZE])
        writer.write(data[BUFF_SIZE:])
        writer.finish(len(data))
    unsupported.assert_called_once()
    output.seek.assert_not_called()
    assert target.read_bytes() == data


def test_eof_after_hole_preserves_existing_destination(tmp_path):
    target = tmp_path / "existing.bin"
    target.write_bytes(b"existing evidence")
    fs = FakeFSInfo()
    fs.add("/incomplete", size=2 * BUFF_SIZE, data=bytes(BUFF_SIZE))
    with pytest.raises(NtfsDumpError, match="Unexpected EOF"):
        make_volume(tmp_path, fs).dump_files("/incomplete", target, output_file=True)
    assert target.read_bytes() == b"existing evidence"
    assert list(tmp_path.iterdir()) == [target]
