# coding: utf-8
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from ntfsdump.errors import NtfsDumpError
from ntfsdump.image_paths import confined_image_path

MULTIPLE_DISKS_MESSAGE = (
    "Multiple virtual disks were found.\n"
    "Use --list-disks and --disk to select a disk."
)
NO_SNAPSHOT_METADATA_MESSAGE = "No VMware snapshot metadata was found."
NO_DISKS_MESSAGE = "No VMware virtual disks were found."


@dataclass
class VirtualDiskInfo:
    id: int
    node: str
    path: Path
    size: Optional[int] = None


@dataclass
class SnapshotDiskInfo:
    index: int
    node: Optional[str]
    filename: str

    def path(self, directory: Path) -> Path:
        return confined_image_path(directory, self.filename)


@dataclass
class SnapshotInfo:
    id: str
    name: str = ""
    description: str = ""
    created_at: Optional[datetime] = None
    parent_id: Optional[str] = None
    disks: List[SnapshotDiskInfo] = field(default_factory=list)
    disk_metadata_complete: bool = True

    def disk_for_node(self, node: Optional[str]) -> Optional[SnapshotDiskInfo]:
        if node is None:
            return None
        for disk in self.disks:
            if disk.node == node:
                return disk
        return None


_VMX_DISK_RE = re.compile(
    r"^(?P<ctrl>[A-Za-z]+)(?P<ctrlno>\d+):(?P<unit>\d+)\.(?P<key>\w+)$"
)
_CONTROLLER_PRIORITY = {"scsi": 0, "sata": 1, "nvme": 2, "ide": 3}


def _parse_key_values(path: Path) -> Dict[str, str]:
    """Parse a VMware VMX/VMSD style ``key = "value"`` file."""
    result: Dict[str, str] = {}
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return result

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
            value = value[1:-1]
        result[key] = value
    return result


def _parse_creation_time(high: Optional[str], low: Optional[str]) -> Optional[datetime]:
    if high is None and low is None:
        return None
    try:
        high_value = int(high) if high else 0
        low_value = int(low) if low else 0
        if low_value < 0:
            low_value += 1 << 32
        if high_value < 0:
            high_value += 1 << 32
        microseconds = (high_value << 32) | (low_value & 0xFFFFFFFF)
        if microseconds <= 0:
            return None
        return datetime.fromtimestamp(microseconds / 1_000_000, tz=timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None


def _disk_sort_key(node: str) -> tuple:
    match = re.match(r"^(?P<ctrl>[A-Za-z]+)(?P<ctrlno>\d+):(?P<unit>\d+)$", node)
    if not match:
        return (99, 99, 99, node)
    ctrl = match.group("ctrl").lower()
    return (
        _CONTROLLER_PRIORITY.get(ctrl, 50),
        int(match.group("ctrlno")),
        int(match.group("unit")),
    )


_VMDK_EXTENT_OR_DELTA_RE = re.compile(
    r"-(?:s|f)\d+\.vmdk$|-\d{6}\.vmdk$|-flat\.vmdk$", re.IGNORECASE
)


def _looks_like_vmdk_descriptor(path: Path) -> bool:
    try:
        with path.open("rb") as f:
            head = f.read(64)
    except OSError:
        return False
    return head.startswith(b"# Disk DescriptorFile") or head.startswith(b"KDMV")


def discover_vmdk_disks(directory: Path) -> List[VirtualDiskInfo]:
    """Fallback disk discovery for a directory without VMX/VMSD.

    Split extent and snapshot delta files are ignored so that only the base
    descriptor is treated as a disk.
    """
    directory = Path(directory)
    if not directory.is_dir():
        return []

    candidates = [
        entry
        for entry in sorted(directory.iterdir())
        if entry.suffix.lower() == ".vmdk"
        and not _VMDK_EXTENT_OR_DELTA_RE.search(entry.name)
        and confined_image_path(directory, entry.name).is_file()
        and _looks_like_vmdk_descriptor(entry)
    ]
    return [
        VirtualDiskInfo(id=index, node=f"disk{index}", path=entry)
        for index, entry in enumerate(candidates)
    ]


def parse_vmx(path: Path) -> List[VirtualDiskInfo]:
    """Parse the virtual disk layout from a VMX file."""
    path = Path(path)
    directory = path.parent
    values = _parse_key_values(path)

    devices: Dict[str, Dict[str, str]] = {}
    for key, value in values.items():
        match = _VMX_DISK_RE.match(key)
        if not match:
            continue
        node = f"{match.group('ctrl')}{match.group('ctrlno')}:{match.group('unit')}"
        devices.setdefault(node, {})[match.group("key").lower()] = value

    disks: List[VirtualDiskInfo] = []
    for node in sorted(devices, key=_disk_sort_key):
        device = devices[node]
        if device.get("present", "TRUE").lower() == "false":
            continue
        filename = device.get("filename")
        if not filename:
            continue
        device_type = device.get("devicetype", "").lower()
        if "cdrom" in device_type:
            continue
        disk_path = confined_image_path(directory, filename)
        disks.append(VirtualDiskInfo(id=0, node=node, path=disk_path))

    for index, disk in enumerate(disks):
        disk.id = index
    return disks


_VMSD_SNAPSHOT_RE = re.compile(r"^snapshot(\d+)\.")


def parse_vmsd(path: Path) -> List[SnapshotInfo]:
    """Parse snapshot metadata from a VMSD file.

    VMware does not renumber ``snapshotN`` entries when a snapshot is deleted,
    so indices may be non-contiguous (e.g. ``snapshot1`` and ``snapshot3``).
    They are discovered from the keys rather than assumed to be ``0..N-1``.
    """
    values = _parse_key_values(Path(path))

    indices = {
        int(match.group(1)) for key in values if (match := _VMSD_SNAPSHOT_RE.match(key))
    }
    if not indices:
        try:
            count = int(values.get("snapshot.numSnapshots", "0"))
        except ValueError:
            count = 0
        indices = set(range(count))

    snapshots: List[SnapshotInfo] = []
    for index in sorted(indices):
        prefix = f"snapshot{index}."
        uid = values.get(prefix + "uid")
        if uid is None:
            continue

        parent = values.get(prefix + "parent")
        if parent in (None, "", "0", uid):
            parent = None

        try:
            num_disks = int(values.get(prefix + "numDisks", "0"))
        except ValueError:
            num_disks = 0

        disks: List[SnapshotDiskInfo] = []
        for disk_index in range(num_disks):
            disk_prefix = f"{prefix}disk{disk_index}."
            filename = values.get(disk_prefix + "fileName")
            node = values.get(disk_prefix + "node")
            if not filename:
                continue
            disks.append(
                SnapshotDiskInfo(index=disk_index, node=node, filename=filename)
            )

        snapshots.append(
            SnapshotInfo(
                id=uid,
                name=values.get(prefix + "displayName", ""),
                description=values.get(prefix + "description", ""),
                created_at=_parse_creation_time(
                    values.get(prefix + "createTimeHigh"),
                    values.get(prefix + "createTimeLow"),
                ),
                parent_id=parent,
                disks=disks,
                disk_metadata_complete=len(disks) == num_disks,
            )
        )
    return snapshots


class VmwareVM:
    """Resolve disks and snapshots for a VMware VM directory."""

    def __init__(
        self,
        directory: Path,
        vmx_path: Optional[Path] = None,
        vmsd_path: Optional[Path] = None,
    ):
        self.directory = Path(directory)
        self.vmx_path, self.vmsd_path = self._metadata_paths(vmx_path, vmsd_path)

        self.disks: List[VirtualDiskInfo] = (
            parse_vmx(self.vmx_path) if self.vmx_path else []
        )
        if self.vmx_path is None and self.vmsd_path is None:
            # A loose descriptor can belong to an entirely different VM.
            self.disks = discover_vmdk_disks(self.directory)
        self.snapshots: List[SnapshotInfo] = (
            parse_vmsd(self.vmsd_path) if self.vmsd_path else []
        )
        self.current_uid = self._parse_current_uid()

    def _metadata_paths(
        self, vmx_path: Optional[Path], vmsd_path: Optional[Path]
    ) -> tuple[Optional[Path], Optional[Path]]:
        """Pair metadata by basename, never by directory listing order."""
        entries = sorted(self.directory.iterdir()) if self.directory.is_dir() else []
        candidates = [
            entry
            for entry in entries
            if entry.suffix.lower() in (".vmx", ".vmsd")
            and confined_image_path(self.directory, entry.name).is_file()
        ]

        def select(
            suffix: str, path: Optional[Path], partner: Optional[Path]
        ) -> Optional[Path]:
            if path is not None:
                return Path(path)
            files = [entry for entry in candidates if entry.suffix.lower() == suffix]
            if not files:
                return None
            if partner is not None:
                stem = Path(partner).stem
                files = [entry for entry in files if entry.stem == stem]
            if len(files) != 1:
                raise NtfsDumpError(
                    "Ambiguous VMware metadata: "
                    + ", ".join(entry.name for entry in candidates)
                    + ". Select a VMX or VMSD with a matching basename."
                )
            return files[0]

        vmx = select(".vmx", vmx_path, vmsd_path)
        vmsd = select(".vmsd", vmsd_path, vmx_path)
        if vmx and vmsd and vmx.stem != vmsd.stem:
            raise NtfsDumpError(
                f"Ambiguous VMware metadata: {vmx.name}, {vmsd.name}. "
                "VMX and VMSD basenames must match."
            )
        return vmx, vmsd

    def _parse_current_uid(self) -> Optional[str]:
        if not self.vmsd_path:
            return None
        values = _parse_key_values(self.vmsd_path)
        return values.get("snapshot.current")

    def get_snapshot(self, snapshot_id) -> Optional[SnapshotInfo]:
        for snapshot in self.snapshots:
            if str(snapshot.id) == str(snapshot_id):
                return snapshot
        return None

    def _snapshot_disks(self, snapshot: SnapshotInfo) -> List[VirtualDiskInfo]:
        if not snapshot.disks or not snapshot.disk_metadata_complete:
            raise NtfsDumpError(
                f"Disk metadata was not found for snapshot {snapshot.id}."
            )

        node_to_id = {disk.node: disk.id for disk in self.disks}
        used_ids = set()
        disks: List[VirtualDiskInfo] = []
        for position, snapshot_disk in enumerate(snapshot.disks):
            disk_id = (
                node_to_id.get(snapshot_disk.node)
                if snapshot_disk.node is not None
                else None
            )
            if disk_id is None or disk_id in used_ids:
                disk_id = position
                while disk_id in used_ids:
                    disk_id += 1
            used_ids.add(disk_id)
            disks.append(
                VirtualDiskInfo(
                    id=disk_id,
                    node=snapshot_disk.node or f"disk{position}",
                    path=snapshot_disk.path(self.directory),
                )
            )
        return sorted(disks, key=lambda disk: disk.id)

    def current_disks(self) -> List[VirtualDiskInfo]:
        """Disks of the VM's current state.

        ``.vmsd``'s ``snapshot.current`` is the LEAF UID of the snapshot
        tree, not a guarantee that the VM is currently running on those
        delta files (snapshots may have been deleted or reverted since).
        The VM's current state is what the .vmx references, so the VMX
        disks always take priority; snapshot-specific disks are only
        selected via ``disks_for()`` when a snapshot is requested
        explicitly.
        """
        return list(self.disks)

    def disks_for(self, snapshot_id) -> List[VirtualDiskInfo]:
        snapshot = self.get_snapshot(snapshot_id)
        if snapshot is None:
            raise NtfsDumpError(f"Snapshot ID {snapshot_id} was not found.")
        return self._snapshot_disks(snapshot)

    def resolve_disk(self, snapshot=None, disk=None) -> Path:
        """Return the VMDK descriptor path for the requested snapshot/disk."""
        if snapshot is not None:
            disks = self.disks_for(snapshot)
        else:
            disks = self.current_disks()

        if not disks:
            raise NtfsDumpError(NO_DISKS_MESSAGE)

        if disk is None:
            if len(disks) == 1:
                selected = disks[0]
            else:
                raise NtfsDumpError(MULTIPLE_DISKS_MESSAGE)
        else:
            matches = [candidate for candidate in disks if candidate.id == disk]
            if not matches:
                raise NtfsDumpError(f"Disk ID {disk} was not found.")
            selected = matches[0]

        return selected.path
