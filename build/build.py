#!/usr/bin/env python3
"""Build pseudo-SJIS text files from UTF-8 sources.

The mapping table is maintained in ../mapping.txt.  This script parses the
Character Map section into mapping.json, then uses that JSON file to encode
every src/*.txt file into a same-name file in ../output.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import OrderedDict
from pathlib import Path


if getattr(sys, "frozen", False):
    ROOT_DIR = Path.cwd()
    SCRIPT_DIR = ROOT_DIR / "build"
else:
    SCRIPT_DIR = Path(__file__).resolve().parent
    ROOT_DIR = SCRIPT_DIR.parent
DEFAULT_MAPPING_TXT = ROOT_DIR / "mapping.txt"
DEFAULT_MAPPING_JSON = SCRIPT_DIR / "mapping.json"
DEFAULT_MAPPING_EXTRA = SCRIPT_DIR / "mapping.extra.json"
DEFAULT_SRC_DIR = ROOT_DIR / "src"
DEFAULT_OUT_DIR = ROOT_DIR / "output"
README_PATH = ROOT_DIR / "readme.md"
DISABLE_START = "<!-- disable-list:start -->"
DISABLE_END = "<!-- disable-list:end -->"


def parse_mapping_txt(path: Path) -> OrderedDict[str, list[str]]:
    """Return CN character -> candidate pseudo-SJIS hex byte strings."""
    mappings: OrderedDict[str, list[str]] = OrderedDict()
    in_character_map = False

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()

        if line == "## Character Map":
            in_character_map = True
            continue

        if not in_character_map:
            continue

        if line.startswith("## "):
            break

        if not line or line.startswith("HEX"):
            continue

        fields = line.split("\t")
        if len(fields) < 3:
            continue

        hex_bytes = " ".join(fields[0].upper().split())
        cn = fields[2]

        if len(cn) != 1:
            raise ValueError(f"CN field must be one character: {raw_line}")

        mappings.setdefault(cn, [])
        if hex_bytes not in mappings[cn]:
            mappings[cn].append(hex_bytes)

    if not mappings:
        raise ValueError(f"No Character Map entries found in {path}")

    return mappings


def normalize_hex(hex_bytes: str) -> str:
    return " ".join(part.upper() for part in hex_bytes.split())


def add_mapping_candidate(
    mappings: OrderedDict[str, list[str]],
    char: str,
    hex_bytes: str,
    *,
    replace: bool = False,
) -> None:
    if len(char) != 1:
        raise ValueError(f"Mapping character must be one Unicode character: {char!r}")

    normalized = normalize_hex(hex_bytes)
    if replace or char not in mappings:
        mappings[char] = []
    if normalized not in mappings[char]:
        mappings[char].append(normalized)


def load_mapping_extension(path: Path) -> OrderedDict[str, list[str]]:
    extension: OrderedDict[str, list[str]] = OrderedDict()
    if not path.exists():
        return extension

    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=OrderedDict)

    for char, hex_bytes in (data.get("mapping") or {}).items():
        add_mapping_candidate(extension, char, hex_bytes, replace=True)

    for char, values in (data.get("candidates") or {}).items():
        if isinstance(values, str):
            values = [values]
        for index, hex_bytes in enumerate(values):
            add_mapping_candidate(extension, char, hex_bytes, replace=index == 0)

    for entry in data.get("entries") or []:
        char = entry.get("char")
        if not char:
            raise ValueError(f"Extension entry is missing char: {entry!r}")

        values = []
        if entry.get("primary_hex"):
            values.append(entry["primary_hex"])
        if entry.get("hex"):
            values.append(entry["hex"])
        values.extend(entry.get("candidate_hex") or [])

        if not values:
            raise ValueError(f"Extension entry is missing hex bytes: {entry!r}")

        replace = bool(entry.get("replace", True))
        for index, hex_bytes in enumerate(values):
            add_mapping_candidate(extension, char, hex_bytes, replace=replace and index == 0)

    return extension


def merge_mapping_extension(
    mappings: OrderedDict[str, list[str]], extension: OrderedDict[str, list[str]]
) -> None:
    for char, values in extension.items():
        for index, hex_bytes in enumerate(values):
            add_mapping_candidate(mappings, char, hex_bytes, replace=index == 0)


def build_entries(candidates: OrderedDict[str, list[str]]) -> list[OrderedDict[str, object]]:
    return [
        OrderedDict(
            [
                ("char", char),
                ("primary_hex", values[0]),
                ("candidate_hex", values),
            ]
        )
        for char, values in candidates.items()
    ]


def write_mapping_json(mapping_txt: Path, mapping_json: Path, mapping_extra: Path) -> dict:
    candidates = parse_mapping_txt(mapping_txt)
    extension = load_mapping_extension(mapping_extra)
    merge_mapping_extension(candidates, extension)
    primary = OrderedDict((char, values[0]) for char, values in candidates.items())
    duplicates = OrderedDict(
        (char, values) for char, values in candidates.items() if len(values) > 1
    )

    data = OrderedDict(
        [
            ("schema_version", 1),
            ("format", "pseudo-sjis-cn-to-hex"),
            (
                "metadata",
                OrderedDict(
                    [
                        ("source", str(mapping_txt.relative_to(ROOT_DIR))),
                        ("extension", str(mapping_extra.relative_to(ROOT_DIR)) if mapping_extra.exists() else None),
                        ("mapping_entries", len(primary)),
                        ("candidate_entries", sum(len(values) for values in candidates.values())),
                    ]
                ),
            ),
            ("source", str(mapping_txt.relative_to(ROOT_DIR))),
            ("fallback", "ASCII bytes are preserved; CP932 is used for encodable unmapped non-ASCII characters."),
            ("mapping", primary),
            ("candidates", candidates),
            ("entries", build_entries(candidates)),
            ("duplicates", duplicates),
        ]
    )

    mapping_json.parent.mkdir(parents=True, exist_ok=True)
    mapping_json.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return data


def load_mapping_json(path: Path) -> dict[str, str]:
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=OrderedDict)
    mapping = data.get("mapping")
    if not isinstance(mapping, dict):
        raise ValueError(f"{path} does not contain a mapping object")
    return dict(mapping)


def hex_to_bytes(hex_bytes: str) -> bytes:
    return bytes(int(part, 16) for part in normalize_hex(hex_bytes).split())


def bytes_to_hex(data: bytes) -> str:
    return " ".join(f"{byte:02X}" for byte in data)


def encode_text(
    text: str,
    mapping: dict[str, str],
    source_name: str,
    disabled: OrderedDict[str, OrderedDict[str, int]],
) -> bytes:
    output = bytearray()
    missing: OrderedDict[str, list[int]] = OrderedDict()

    for index, char in enumerate(text):
        if char in mapping:
            output.extend(hex_to_bytes(mapping[char]))
            continue

        codepoint = ord(char)
        if codepoint < 0x80:
            output.append(codepoint)
            disabled.setdefault(char, OrderedDict()).setdefault(bytes_to_hex(bytes([codepoint])), 0)
            disabled[char][bytes_to_hex(bytes([codepoint]))] += 1
            continue

        try:
            encoded = char.encode("cp932")
            output.extend(encoded)
            hex_bytes = bytes_to_hex(encoded)
            disabled.setdefault(char, OrderedDict()).setdefault(hex_bytes, 0)
            disabled[char][hex_bytes] += 1
            continue
        except UnicodeEncodeError:
            missing.setdefault(char, []).append(index)

    if missing:
        preview = ", ".join(
            f"{char!r} at {positions[:5]}" for char, positions in missing.items()
        )
        raise ValueError(f"{source_name}: unmapped characters: {preview}")

    return bytes(output)


def replace_between(text: str, start: str, end: str, replacement: str) -> str:
    if start not in text or end not in text:
        return text
    before, rest = text.split(start, 1)
    _, after = rest.split(end, 1)
    return before + start + "\n" + replacement.rstrip() + "\n" + end + after


def parse_existing_unsupported(readme: str) -> list[str]:
    if DISABLE_START not in readme or DISABLE_END not in readme:
        return []

    block = readme.split(DISABLE_START, 1)[1].split(DISABLE_END, 1)[0]
    if "```text" not in block:
        return []

    chars = block.split("```text", 1)[1].split("```", 1)[0]
    return [char for char in chars.strip() if char not in "\r\n"]


def format_unsupported_block(chars: list[str]) -> str:
    unique_chars = "".join(OrderedDict.fromkeys(chars))
    return (
        f"`mapping.txt` 目前不支持的 {len(unique_chars)} 个字符如下：\n\n"
        "```text\n"
        f"{unique_chars}\n"
        "```"
    )


def ensure_disable_block(readme: str) -> str:
    if DISABLE_START in readme and DISABLE_END in readme:
        return readme

    block = f"{DISABLE_START}\n{format_unsupported_block([])}\n{DISABLE_END}\n\n"
    marker = "如果输入文本中出现既不在映射表中、也不能用 CP932 编码的字符"
    index = readme.find(marker)
    if index != -1:
        return readme[:index] + block + readme[index:]
    return readme.rstrip() + "\n\n" + block


def update_readme_unsupported(disabled: OrderedDict[str, OrderedDict[str, int]]) -> None:
    if not README_PATH.exists():
        return
    readme = ensure_disable_block(README_PATH.read_text(encoding="utf-8"))
    chars = parse_existing_unsupported(readme)
    chars.extend(disabled.keys())
    readme = replace_between(
        readme,
        DISABLE_START,
        DISABLE_END,
        format_unsupported_block(chars),
    )
    README_PATH.write_text(readme, encoding="utf-8")


def convert_sources(
    src_dir: Path, out_dir: Path, mapping_json: Path
) -> tuple[list[Path], OrderedDict[str, OrderedDict[str, int]]]:
    mapping = load_mapping_json(mapping_json)
    sources = sorted(src_dir.glob("*.txt"))
    out_dir.mkdir(parents=True, exist_ok=True)

    written: list[Path] = []
    disabled: OrderedDict[str, OrderedDict[str, int]] = OrderedDict()
    for source in sources:
        text = source.read_text(encoding="utf-8")
        encoded = encode_text(text, mapping, source.name, disabled)
        target = out_dir / source.name
        target.write_bytes(encoded)
        written.append(target)

    return written, disabled


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate mapping.json and encode src/*.txt as pseudo-SJIS."
    )
    parser.add_argument("--mapping-txt", type=Path, default=DEFAULT_MAPPING_TXT)
    parser.add_argument("--mapping-json", type=Path, default=DEFAULT_MAPPING_JSON)
    parser.add_argument("--mapping-extra", type=Path, default=DEFAULT_MAPPING_EXTRA)
    parser.add_argument("--src-dir", type=Path, default=DEFAULT_SRC_DIR)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument(
        "--mapping-only",
        action="store_true",
        help="Only regenerate mapping.json; do not encode source files.",
    )
    args = parser.parse_args()

    data = write_mapping_json(args.mapping_txt, args.mapping_json, args.mapping_extra)
    print(f"Wrote {args.mapping_json} ({len(data['mapping'])} entries)")

    if args.mapping_only:
        return 0

    written, disabled = convert_sources(args.src_dir, args.out_dir, args.mapping_json)
    update_readme_unsupported(disabled)
    if written:
        for path in written:
            print(f"Wrote {path}")
        print(f"Updated {README_PATH} unsupported character list ({len(disabled)} chars)")
    else:
        print(f"No UTF-8 .txt files found in {args.src_dir}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
