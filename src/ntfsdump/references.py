"""Validate ntfsfind references before extracting any data by MFT ID."""

import json
from dataclasses import dataclass

import pytsk3

from ntfsdump.errors import NtfsDumpError


@dataclass(frozen=True)
class MftReference:
    path: str
    entry_id: int
    sequence: int
    allocated: bool
    stream_name: str | None

    @classmethod
    def parse(cls, line: str, number: int) -> "MftReference":
        try:
            return cls(**json.loads(line))
        except (ValueError, TypeError) as exc:
            raise NtfsDumpError(
                f"Invalid ntfsfind reference on line {number}. "
                "Use ntfsfind --output-format ntfsdump."
            ) from exc

    def __post_init__(self) -> None:
        if (
            type(self.entry_id) is not int
            or not 0 <= self.entry_id < 1 << 48
            or type(self.sequence) is not int
            or not 0 <= self.sequence < 1 << 16
            or not isinstance(self.allocated, bool)
            or not isinstance(self.path, str)
        ):
            raise ValueError("Invalid MFT identity")
        base, colon, stream = self.path.partition(":")
        # A named stream on the root directory is represented as /:name.
        parts = [] if base == "/" and stream else base[1:].split("/")
        if (
            not base.startswith("/")
            or any(part in ("", ".", "..") for part in parts)
            or "\\" in self.path
            or "\0" in self.path
            or "/" in stream
            or (colon and not stream)
            or (stream or None) != self.stream_name
        ):
            raise ValueError("Invalid NTFS path or stream")

    def open_data(self, fs_info: pytsk3.FS_Info):
        """The path is an output label only. Never reopen it as a fallback."""
        file = fs_info.open_meta(inode=self.entry_id)
        meta = file.info.meta
        state = (
            pytsk3.TSK_FS_META_FLAG_ALLOC
            if self.allocated
            else pytsk3.TSK_FS_META_FLAG_UNALLOC
        )
        allocation_mask = (
            pytsk3.TSK_FS_META_FLAG_ALLOC | pytsk3.TSK_FS_META_FLAG_UNALLOC
        )
        if (
            meta is None
            or meta.addr != self.entry_id
            or meta.seq != self.sequence
            or (meta.flags & allocation_mask) != state
        ):
            raise NtfsDumpError(
                f"MFT reference mismatch for {self.path!r}: expected entry "
                f"{self.entry_id}, sequence {self.sequence}, "
                f"allocated={self.allocated}."
            )
        if self.stream_name is None and meta.type != pytsk3.TSK_FS_META_TYPE_REG:
            raise NtfsDumpError(f"Not a regular file: {self.path!r}")

        name = self.stream_name.encode("utf-8") if self.stream_name else None
        for attribute in file:
            if (
                attribute.info.type == pytsk3.TSK_FS_ATTR_TYPE_NTFS_DATA
                and (attribute.info.name or None) == name
            ):
                return file, attribute
        raise NtfsDumpError(f"No matching $DATA attribute for {self.path!r}.")
