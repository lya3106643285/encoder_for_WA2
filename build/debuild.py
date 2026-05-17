#!/usr/bin/env python3
"""Decode pseudo-SJIS text files back to UTF-8 text.

The decoder reads pseudo-SJIS files from ../output by default, uses
mapping.json for all known pseudo-SJIS tokens, falls back to CP932 for tokens
outside the mapping table, and writes UTF-8 text files to ../debuild.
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
DEFAULT_MAPPING_JSON = SCRIPT_DIR / "mapping.json"
DEFAULT_SRC_DIR = ROOT_DIR / "output"
DEFAULT_OUT_DIR = ROOT_DIR / "debuild"
README_PATH = ROOT_DIR / "readme.md"
DISABLE_START = "<!-- disable-list:start -->"
DISABLE_END = "<!-- disable-list:end -->"


def load_inverse_mapping(path: Path) -> dict[bytes, str]:
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=OrderedDict)
    candidates = data.get("candidates") or data.get("mapping")
    if not candidates and isinstance(data.get("entries"), list):
        candidates = OrderedDict()
        for entry in data["entries"]:
            char = entry.get("char")
            values = entry.get("candidate_hex") or []
            if entry.get("primary_hex") and entry["primary_hex"] not in values:
                values = [entry["primary_hex"], *values]
            if char and values:
                candidates[char] = values
    if not isinstance(candidates, dict):
        raise ValueError(f"{path} does not contain mapping data")

    inverse: dict[bytes, str] = {}
    for char, values in candidates.items():
        if isinstance(values, str):
            values = [values]
        for hex_bytes in values:
            token = hex_to_bytes(hex_bytes)
            inverse.setdefault(token, char)
    return inverse


def hex_to_bytes(hex_bytes: str) -> bytes:
    return bytes(int(part, 16) for part in hex_bytes.split())


def bytes_to_hex(data: bytes) -> str:
    return " ".join(f"{byte:02X}" for byte in data)


def is_sjis_lead(byte: int) -> bool:
    return 0x81 <= byte <= 0x9F or 0xE0 <= byte <= 0xFC


def decode_token(
    token: bytes,
    inverse: dict[bytes, str],
    source_name: str,
    offset: int,
    disabled: OrderedDict[str, OrderedDict[str, int]],
) -> str:
    if token in inverse:
        return inverse[token]

    try:
        char = token.decode("cp932")
    except UnicodeDecodeError as exc:
        hex_bytes = bytes_to_hex(token)
        raise ValueError(f"{source_name}: undecodable bytes {hex_bytes} at {offset}") from exc

    hex_bytes = bytes_to_hex(token)
    disabled.setdefault(hex_bytes, OrderedDict()).setdefault(char, 0)
    disabled[hex_bytes][char] += 1
    return char


def decode_bytes(
    data: bytes,
    inverse: dict[bytes, str],
    source_name: str,
    disabled: OrderedDict[str, OrderedDict[str, int]],
) -> str:
    chars: list[str] = []
    index = 0

    while index < len(data):
        byte = data[index]
        if is_sjis_lead(byte) and index + 1 < len(data):
            token = data[index : index + 2]
            index += 2
        else:
            token = data[index : index + 1]
            index += 1

        chars.append(decode_token(token, inverse, source_name, index - len(token), disabled))

    return "".join(chars)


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
    for char_counts in disabled.values():
        chars.extend(char_counts.keys())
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
    inverse = load_inverse_mapping(mapping_json)
    sources = sorted(src_dir.glob("*.txt"))
    out_dir.mkdir(parents=True, exist_ok=True)

    written: list[Path] = []
    disabled: OrderedDict[str, OrderedDict[str, int]] = OrderedDict()
    for source in sources:
        decoded = decode_bytes(source.read_bytes(), inverse, source.name, disabled)
        target = out_dir / source.name
        target.write_text(decoded, encoding="utf-8")
        written.append(target)

    return written, disabled


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Decode pseudo-SJIS output/*.txt files back to UTF-8."
    )
    parser.add_argument("--mapping-json", type=Path, default=DEFAULT_MAPPING_JSON)
    parser.add_argument("--src-dir", type=Path, default=DEFAULT_SRC_DIR)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args()

    written, disabled = convert_sources(args.src_dir, args.out_dir, args.mapping_json)
    update_readme_unsupported(disabled)

    if written:
        for path in written:
            print(f"Wrote {path}")
        print(f"Updated {README_PATH} unsupported character list ({len(disabled)} byte tokens)")
    else:
        print(f"No pseudo-SJIS .txt files found in {args.src_dir}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
