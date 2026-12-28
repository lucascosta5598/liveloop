"""Replace project modules inside an existing PyInstaller one-file executable.

This is an offline build fallback for the workspace. It preserves the tested
bootloader and bundled Python runtime while rebuilding the embedded PYZ and
CArchive tables with freshly compiled project modules.
"""

from __future__ import annotations

import argparse
import marshal
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path


COOKIE_MAGIC = b"MEI\x0c\x0b\x0a\x0b\x0e"
COOKIE = struct.Struct("!8sIIII64s")
TOC_ENTRY = struct.Struct("!IIIIBc")


@dataclass
class Entry:
    name: str
    data: bytes
    uncompressed_length: int
    compressed: int
    typecode: bytes


def parse_archive(executable: bytes) -> tuple[bytes, list[Entry], int, bytes]:
    cookie_offset = executable.rfind(COOKIE_MAGIC)
    if cookie_offset < 0 or cookie_offset + COOKIE.size != len(executable):
        raise ValueError("PyInstaller cookie not found at end of executable")
    _, package_length, toc_offset, toc_length, python_version, python_dll = COOKIE.unpack_from(
        executable, cookie_offset
    )
    package_start = len(executable) - package_length
    toc = executable[package_start + toc_offset : package_start + toc_offset + toc_length]
    entries: list[Entry] = []
    cursor = 0
    while cursor < len(toc):
        entry_length, offset, compressed_length, uncompressed_length, compressed, typecode = (
            TOC_ENTRY.unpack_from(toc, cursor)
        )
        raw_name = toc[cursor + TOC_ENTRY.size : cursor + entry_length]
        name = raw_name.split(b"\0", 1)[0].decode("utf-8")
        data = executable[package_start + offset : package_start + offset + compressed_length]
        entries.append(Entry(name, data, uncompressed_length, compressed, typecode))
        cursor += entry_length
    if cursor != len(toc):
        raise ValueError("Invalid CArchive table length")
    return executable[:package_start], entries, python_version, python_dll


def rebuild_pyz(pyz: bytes, replacements: dict[str, Path]) -> bytes:
    if pyz[:4] != b"PYZ\0":
        raise ValueError("Embedded PYZ header is invalid")
    toc_offset = struct.unpack("!I", pyz[8:12])[0]
    old_toc = marshal.loads(pyz[toc_offset:])
    if not isinstance(old_toc, list):
        raise ValueError("Unsupported PYZ table format")
    first_data_offset = min(detail[1] for _, detail in old_toc)
    output = bytearray(pyz[:first_data_offset])
    new_toc = []
    replaced = set()
    for module_name, (module_type, position, length) in old_toc:
        if module_name in replacements:
            source_path = replacements[module_name]
            source = source_path.read_text(encoding="utf-8")
            code = compile(source, str(source_path.resolve()), "exec", dont_inherit=True, optimize=0)
            payload = zlib.compress(marshal.dumps(code))
            replaced.add(module_name)
        else:
            payload = pyz[position : position + length]
        new_position = len(output)
        output.extend(payload)
        new_toc.append((module_name, (module_type, new_position, len(payload))))
    missing = set(replacements) - replaced
    if missing:
        raise ValueError(f"Modules missing from embedded PYZ: {sorted(missing)}")
    new_toc_offset = len(output)
    output.extend(marshal.dumps(new_toc))
    struct.pack_into("!I", output, 8, new_toc_offset)
    return bytes(output)


def encode_toc(entries: list[Entry], offsets: list[int]) -> bytes:
    output = bytearray()
    for entry, offset in zip(entries, offsets):
        name = entry.name.encode("utf-8") + b"\0"
        entry_length = (TOC_ENTRY.size + len(name) + 15) // 16 * 16
        output.extend(
            TOC_ENTRY.pack(
                entry_length,
                offset,
                len(entry.data),
                entry.uncompressed_length,
                entry.compressed,
                entry.typecode,
            )
        )
        output.extend(name)
        output.extend(b"\0" * (entry_length - TOC_ENTRY.size - len(name)))
    return bytes(output)


def patch_executable(source: Path, destination: Path, replacements: dict[str, Path]) -> None:
    prefix, entries, python_version, python_dll = parse_archive(source.read_bytes())
    pyz_entry = next((entry for entry in entries if entry.name == "PYZ.pyz"), None)
    if pyz_entry is None or pyz_entry.compressed:
        raise ValueError("Expected an uncompressed PYZ.pyz entry")
    pyz_entry.data = rebuild_pyz(pyz_entry.data, replacements)
    pyz_entry.uncompressed_length = len(pyz_entry.data)

    offsets = []
    package_data = bytearray()
    for entry in entries:
        offsets.append(len(package_data))
        package_data.extend(entry.data)
    toc_offset = len(package_data)
    toc = encode_toc(entries, offsets)
    package_length = len(package_data) + len(toc) + COOKIE.size
    cookie = COOKIE.pack(
        COOKIE_MAGIC,
        package_length,
        toc_offset,
        len(toc),
        python_version,
        python_dll,
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(prefix + package_data + toc + cookie)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    project_root = Path(__file__).resolve().parents[1]
    replacements = {
        "liveloop.app": project_root / "liveloop" / "app.py",
        "liveloop.core": project_root / "liveloop" / "core.py",
        "liveloop.snake_robot": project_root / "liveloop" / "snake_robot.py",
    }
    patch_executable(args.source, args.destination, replacements)
    print(args.destination.resolve())


if __name__ == "__main__":
    main()
