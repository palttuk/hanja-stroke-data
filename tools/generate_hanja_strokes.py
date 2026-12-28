#!/usr/bin/env python3
"""Regenerate strokes_*.json from AnimCJK (Korean first) with makemeahanzi fallback.

All sources use viewBox "0 -124 1024 1024" with Y-axis pointing up.
StrokeOrderWidget expects 0-100 range with top-left origin.

Transform each (x, y):
  x -> x * 100 / 1024
  y -> (900 - y) * 100 / 1024

Sources are pinned to upstream commits and verified by sha256 (see SOURCES);
a download or cache whose hash differs is rejected, never used.

Source priority per character:
  1. AnimCJK Ko (graphicsKo.txt, commit 98186d55) — Korean stroke order
     (sourced from Naver Hanja Dictionary + Korean Wiki Project per AnimCJK
     README). 535 chars at that commit, covers most of grades 8/7/6/5 + part
     of grade 4. Matches Korean stroke order convention (e.g. 學 starts
     top-left, not top-right like Ja).
  2. AnimCJK Ja (graphicsJa.txt) — Japanese shinjitai, matches CJK fonts.
     Fallback when a char is absent from the Korean dataset.
  3. makemeahanzi (graphics.txt) — fallback for traditional-only codepoints
     (e.g., 娛 屛 敎 淸 …) absent from both Korean and shinjitai datasets.

Corrections: `tools/scripts/hanja_stroke_fixes.json` lists per-character fixes
applied after the source data is picked. Each entry is guarded by the source
name and the sha256 of the raw source entry it was written against, so a
changed upstream entry fails loudly instead of being patched blindly.

Override sources (OVERRIDE_SOURCES) are never part of the default lookup. A
fix whose `source` names one and whose first op is `{"type": "use_source"}`
takes that character's entry from the override source instead (looked up by
the character exactly as written: no NFC, no VARIANT_MAP); this also fills a
character the default lookup did not find. Ops:
  use_source  first op only; replaces the entry with the override source's
  reorder     {"type": "reorder", "order": [...]}: new stroke i is old stroke
              order[i]; outlines and medians move together

Usage:
  python3 tools/scripts/generate_hanja_strokes.py            # write strokes_*.json
  python3 tools/scripts/generate_hanja_strokes.py --check    # compare, write nothing

Exit codes: 0 ok, 1 unexpected missing characters, 2 source sha256 mismatch,
3 fix guard failure or invalid / unimplemented fix operation, 4 --check found a
difference, 5 a grade input file listed in GRADE_TO_STROKE_FILE is missing
(in every mode). Nothing is written unless every file was generated
successfully.

License / attribution for the generated stroke data is recorded in
`apps/dictionary/THIRD_PARTY_NOTICES.md` — update that file whenever a new
upstream source is added to `SOURCES` or `OVERRIDE_SOURCES` below.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
import unicodedata
import urllib.request
from pathlib import Path
from typing import Callable, NamedTuple

REPO_ROOT = Path(__file__).resolve().parents[2]
HANJA_DIR = REPO_ROOT / "apps/dictionary/assets/data/hanja"

class Source(NamedTuple):
    name: str
    url: str
    sha256: str


class SourceHashError(Exception):
    """A downloaded upstream file does not match its pinned sha256."""


# Upstream files are pinned to a commit and verified by sha256 so a moved
# `master` can never change the generated data silently.
SOURCES: list[Source] = [
    Source(
        "animcjk-ko",
        "https://raw.githubusercontent.com/parsimonhi/animCJK/"
        "98186d55b22cf70e86a248502513c2148f2a6bdf/graphicsKo.txt",
        "7e703f34df54080281252a5c87a7106b85034b81fdbf93d37c07009a1448202e",
    ),
    Source(
        "animcjk-ja",
        "https://raw.githubusercontent.com/parsimonhi/animCJK/"
        "98186d55b22cf70e86a248502513c2148f2a6bdf/graphicsJa.txt",
        "2bcd1c6d186e5376c5f9202b4eae2eaeff13c2566675a55f1c9dd548a2ef31c8",
    ),
    Source(
        "makemeahanzi",
        "https://raw.githubusercontent.com/skishore/makemeahanzi/"
        "618dbab8a8ddefb958763c8b4afbaa741a4460de/graphics.txt",
        "a28c478b5178e98f67f510b2d52fde08a69dc664654ef43498253b9b764d46ee",
    ),
]

# Sources used only by per-character `use_source` fixes, never by the default
# lookup. Pinned the same way as SOURCES.
OVERRIDE_SOURCES: list[Source] = [
    Source(
        "animcjk-zhhant",
        "https://raw.githubusercontent.com/parsimonhi/animCJK/"
        "5bcfadee2ecdea8f87bea22fef6985017b116191/graphicsZhHant.txt",
        "0ef2ff93d3b9724b6bb12d2d8c805bf075e911bd0c11e69b774339808e02c7c8",
    ),
    Source(
        "animcjk-ja-2026-12",
        "https://raw.githubusercontent.com/parsimonhi/animCJK/"
        "5bcfadee2ecdea8f87bea22fef6985017b116191/graphicsJa.txt",
        "60d53220b3b09935c912a8cf1b7d3ba256af0803b7b0abb3b1bb1ba5f1c3e795",
    ),
]

GRADE_TO_STROKE_FILE = {
    "grade_3.json": "strokes_3.json",
    "grade_3_ii.json": "strokes_3_ii.json",
    "grade_4.json": "strokes_4.json",
    "grade_4_ii.json": "strokes_4_ii.json",
    "grade_5.json": "strokes_5.json",
    "grade_5_ii.json": "strokes_5_ii.json",
    "grade_6.json": "strokes_6.json",
    "grade_6_ii.json": "strokes_6_ii.json",
    "grade_7.json": "strokes_7.json",
    "grade_7_ii.json": "strokes_7_ii.json",
    "grade_8.json": "strokes_8.json",
}

DEFAULT_FIXES_PATH = REPO_ROOT / "tools/scripts/hanja_stroke_fixes.json"

# 畓 (U+7553) is Korean-only and absent from every upstream source; it is the
# one character allowed to be missing without failing the run.
EXPECTED_MISSING = frozenset({"畓"})

EXIT_OK = 0
EXIT_UNEXPECTED_MISSING = 1
EXIT_SOURCE_HASH = 2
EXIT_FIX_FAILED = 3
EXIT_CHECK_DIFFERS = 4
EXIT_GRADE_FILE_MISSING = 5

SCALE = 100.0 / 1024.0
Y_ORIGIN = 900.0  # top of character in source coords

# Korean hanja dictionaries use traditional codepoints that differ from the
# standard Unicode codepoints in AnimCJK / makemeahanzi. Map each traditional
# form to the equivalent stroke-data codepoint so the lookup succeeds.
# 畓 (U+7553) is a Korean-only character absent from all CJK stroke databases.
VARIANT_MAP: dict[str, str] = {
    "敎": "教",  # U+654E → U+6559
    "飮": "飲",  # U+98EE → U+98F2
    "淸": "清",  # U+6DF8 → U+6E05
    "鄕": "鄉",  # U+9115 → U+9109
    "鑛": "礦",  # U+945B → U+7926
    "鬪": "鬥",  # U+9B2A → U+9B25
    "槪": "概",  # U+69EA → U+6982
    "屛": "屏",  # U+5C5B → U+5C4F
    "玆": "茲",  # U+7386 → U+8332
}


def transform_x(x: float) -> float:
    return round(x * SCALE, 2)


def transform_y(y: float) -> float:
    return round((Y_ORIGIN - y) * SCALE, 2)


_NUM = re.compile(r"-?\d+(?:\.\d+)?")
_CMD = re.compile(r"[MLQCZ][^MLQCZ]*", re.IGNORECASE)


def transform_svg_path(path: str) -> str:
    out: list[str] = []
    for match in _CMD.finditer(path):
        segment = match.group(0)
        cmd = segment[0]
        nums = [float(m.group(0)) for m in _NUM.finditer(segment)]
        if cmd in ("Z", "z"):
            out.append(cmd)
            continue
        # Even-indexed = x, odd-indexed = y
        transformed = [
            transform_x(n) if i % 2 == 0 else transform_y(n)
            for i, n in enumerate(nums)
        ]
        out.append(cmd + " " + " ".join(f"{v}" for v in transformed))
    return " ".join(out)


def transform_median(median: list[list[float]]) -> list[list[float]]:
    return [[transform_x(p[0]), transform_y(p[1])] for p in median]


def _urlretrieve(url: str, path: Path) -> None:
    urllib.request.urlretrieve(url, path)


def _sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch_source(
    source: Source,
    cache_dir: Path,
    download: Callable[[str, Path], None] = _urlretrieve,
) -> Path:
    """Return a local copy of `source` whose sha256 matches the pinned value.

    The cache file name carries the first 12 hex digits of the pinned hash, so
    a cache from another version is never picked up. A cached file with the
    wrong content is deleted and downloaded again; a download with the wrong
    content is deleted and raises SourceHashError.
    """
    cache = cache_dir / f"{source.name}-{source.sha256[:12]}.txt"
    if cache.exists():
        if _sha256_of(cache) == source.sha256:
            print(f"[{source.name}] using cache: {cache}")
            return cache
        print(f"[{source.name}] cache hash mismatch, discarding: {cache}")
        cache.unlink()
    print(f"[{source.name}] downloading {source.url}")
    download(source.url, cache)
    actual = _sha256_of(cache)
    if actual != source.sha256:
        cache.unlink()
        raise SourceHashError(
            f"[{source.name}] sha256 mismatch for {source.url}: "
            f"expected {source.sha256}, got {actual}"
        )
    print(f"[{source.name}] saved: {cache} ({cache.stat().st_size:,} bytes)")
    return cache


def build_index(path: Path) -> dict[str, dict]:
    index: dict[str, dict] = {}
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            entry = json.loads(line)
            ch = entry.get("character")
            if ch:
                index[ch] = entry
    return index


def load_indexes(cache_dir: Path) -> list[tuple[str, dict[str, dict]]]:
    indexes: list[tuple[str, dict[str, dict]]] = []
    for source in SOURCES:
        path = fetch_source(source, cache_dir)
        idx = build_index(path)
        print(f"[{source.name}] indexed {len(idx):,} characters")
        indexes.append((source.name, idx))
    return indexes


def load_override_indexes(cache_dir: Path) -> dict[str, dict[str, dict]]:
    """Return override source name -> character -> raw entry.

    Raises SourceHashError (via fetch_source) when a file's hash is wrong.
    """
    indexes: dict[str, dict[str, dict]] = {}
    for source in OVERRIDE_SOURCES:
        path = fetch_source(source, cache_dir)
        idx = build_index(path)
        print(f"[{source.name}] indexed {len(idx):,} characters (override only)")
        indexes[source.name] = idx
    return indexes


def collect_characters(grade_file: Path) -> list[str]:
    with grade_file.open("r", encoding="utf-8") as f:
        data = json.load(f)
    return [item["character"] for item in data if "character" in item]


def _convert_entry(raw: dict) -> dict:
    """A raw upstream entry as one strokes_*.json value (coordinates converted)."""
    strokes = [transform_svg_path(p) for p in raw.get("strokes", [])]
    medians = [transform_median(m) for m in raw.get("medians", [])]
    return {"strokes": strokes, "medians": medians}


def generate_stroke_data(
    characters: list[str], indexes: list[tuple[str, dict[str, dict]]]
) -> tuple[
    dict[str, dict], list[str], dict[str, int], dict[str, tuple[str, dict]]
]:
    """Return (output, missing, source counts, chosen).

    `chosen` maps each found character to (source name, raw source entry) so
    fixes can be guarded against the exact upstream data they were written for.
    """
    output: dict[str, dict] = {}
    chosen: dict[str, tuple[str, dict]] = {}
    missing: list[str] = []
    source_counts: dict[str, int] = {name: 0 for name, _ in indexes}
    for char in characters:
        entry = None
        chosen_source = None
        # CJK Compatibility Ideographs (U+F900–FAFF) used in Korean hanja data
        # normalize to their unified equivalents via NFC.
        # Also add VARIANT_MAP fallback for traditional Korean codepoints that
        # differ from the standard CJK codepoints in the stroke databases.
        lookup_keys = [char]
        normalized = unicodedata.normalize("NFC", char)
        if normalized != char:
            lookup_keys.append(normalized)
        if char in VARIANT_MAP:
            lookup_keys.append(VARIANT_MAP[char])
        for name, idx in indexes:
            for key in lookup_keys:
                entry = idx.get(key)
                if entry is not None:
                    chosen_source = name
                    break
            if entry is not None:
                break
        if entry is None:
            missing.append(char)
            continue
        output[char] = _convert_entry(entry)
        source_counts[chosen_source] += 1
        chosen[char] = (chosen_source, entry)
    return output, missing, source_counts, chosen


def _dumps(value: object, **kwargs: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, separators=(",", ":"), **kwargs
    ).encode("utf-8")


def source_entry_sha256(raw: dict) -> str:
    """sha256 of a raw upstream entry, independent of its key order."""
    return hashlib.sha256(_dumps(raw, sort_keys=True)).hexdigest()


def serialize(data: dict) -> bytes:
    """Bytes of one strokes_*.json file."""
    return _dumps(data)


class GradeFileMissingError(Exception):
    """A grade input file listed in GRADE_TO_STROKE_FILE is not on disk."""


def check_grade_files() -> None:
    """Raise GradeFileMissingError naming every missing grade input file."""
    absent = [
        grade_name
        for grade_name in GRADE_TO_STROKE_FILE
        if not (HANJA_DIR / grade_name).exists()
    ]
    if absent:
        raise GradeFileMissingError(
            "missing grade file(s) in "
            f"{HANJA_DIR}: {' '.join(absent)}"
        )


class FixError(Exception):
    """A correction entry failed its guard or cannot be applied.

    `reason` is one of: missing_char, unknown_source, use_source_default,
    source_mismatch, override_missing_char, source_hash_mismatch, empty_ops,
    unsupported_op, bad_reorder.
    """

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(f"{reason}: {message}")
        self.reason = reason


def _op_type(op: object) -> object:
    return op.get("type") if isinstance(op, dict) else None


def _reorder(char: str, entry: dict, op: dict) -> dict:
    """Return `entry` with strokes and medians permuted by op["order"]."""
    strokes = entry["strokes"]
    medians = entry["medians"]
    order = op.get("order")
    count = len(strokes)
    if (
        not isinstance(order, list)
        or any(type(i) is not int for i in order)
        or sorted(order) != list(range(count))
    ):
        raise FixError(
            "bad_reorder",
            f"order {order!r} for {char!r} is not a permutation of "
            f"range({count})",
        )
    if len(medians) != count:
        raise FixError(
            "bad_reorder",
            f"{char!r} has {count} strokes but {len(medians)} medians",
        )
    return {
        "strokes": [strokes[i] for i in order],
        "medians": [medians[i] for i in order],
    }


def apply_fixes(
    output: dict[str, dict],
    chosen: dict[str, tuple[str, dict]],
    fixes: list[dict],
    override_indexes: dict[str, dict[str, dict]] | None = None,
    wanted: frozenset[str] | None = None,
) -> dict[str, dict]:
    """Apply correction entries to the merged map of all grade files.

    `wanted` is every character of the grade files (default: the keys of
    `output`); `override_indexes` maps override source name -> character ->
    raw entry. A `use_source` fix replaces `output[char]` and records
    `chosen[char] = (override source name, raw entry)`.

    Checks per entry, in order: character wanted (missing_char), source name
    known (unknown_source), use_source not on a default source
    (use_source_default), an override source starts with use_source
    (source_mismatch), the override source has the character
    (override_missing_char), the default lookup found the character
    (missing_char), the default source is the one picked (source_mismatch),
    source entry hash (source_hash_mismatch), non-empty ops (empty_ops), then
    the ops in order (unsupported_op, bad_reorder).
    """
    if override_indexes is None:
        override_indexes = {}
    if wanted is None:
        wanted = frozenset(output)
    default_names = {source.name for source in SOURCES}
    override_names = {source.name for source in OVERRIDE_SOURCES}
    for fix in fixes:
        char = fix["char"]
        source = fix["source"]
        ops = fix["ops"]
        first_type = _op_type(ops[0]) if ops else None
        if char not in wanted:
            raise FixError("missing_char", f"{char!r} is not in any grade file")
        if source not in default_names and source not in override_names:
            raise FixError("unknown_source", f"{source!r} is not a known source")
        is_override = source in override_names
        if not is_override and first_type == "use_source":
            raise FixError(
                "use_source_default",
                f"use_source for {char!r} names default source {source}",
            )
        if is_override:
            if first_type != "use_source":
                raise FixError(
                    "source_mismatch",
                    f"fix for {char!r} names override source {source} "
                    "but does not start with use_source",
                )
            raw = override_indexes.get(source, {}).get(char)
            if raw is None:
                raise FixError(
                    "override_missing_char", f"{char!r} is not in {source}"
                )
        else:
            if char not in chosen:
                raise FixError(
                    "missing_char", f"{char!r} is not in the generated data"
                )
            source_name, raw = chosen[char]
            if source != source_name:
                raise FixError(
                    "source_mismatch",
                    f"{char!r} comes from {source_name}, fix expects {source}",
                )
        if fix["source_sha256"] != source_entry_sha256(raw):
            raise FixError(
                "source_hash_mismatch",
                f"{char!r} source entry changed since the fix was written",
            )
        if not ops:
            raise FixError("empty_ops", f"fix for {char!r} has no ops")
        entry = output.get(char)
        for position, op in enumerate(ops):
            op_type = _op_type(op)
            if op_type == "use_source" and position == 0:
                entry = _convert_entry(raw)
            elif op_type == "reorder":
                entry = _reorder(char, entry, op)
            else:
                raise FixError(
                    "unsupported_op",
                    f"op {op_type!r} at position {position} is not supported",
                )
        output[char] = entry
        if is_override:
            chosen[char] = (source, raw)
    return output


def _build_all(
    indexes: list[tuple[str, dict[str, dict]]],
    fixes: list[dict],
    override_indexes: dict[str, dict[str, dict]] | None = None,
) -> tuple[dict[str, bytes], list[str], dict[str, int], list[str]]:
    """Generate every strokes file in memory. Returns files, missing, source
    counts and per-file summary lines. Never writes.

    Characters filled by a `use_source` fix are not reported missing, and
    source counts follow the source each written character finally came from.
    """
    check_grade_files()
    per_file: list[tuple[str, list[str]]] = []
    merged: dict[str, dict] = {}
    chosen: dict[str, tuple[str, dict]] = {}
    missing: list[str] = []
    counts: dict[str, int] = {name: 0 for name, _ in indexes}
    for grade_name, stroke_name in GRADE_TO_STROKE_FILE.items():
        grade_file = HANJA_DIR / grade_name
        characters = collect_characters(grade_file)
        out, miss, _, file_chosen = generate_stroke_data(characters, indexes)
        merged.update(out)
        chosen.update(file_chosen)
        missing.extend(miss)
        per_file.append((stroke_name, characters))
    wanted = frozenset(c for _, characters in per_file for c in characters)
    fixed = apply_fixes(merged, chosen, fixes, override_indexes, wanted)
    missing = [c for c in missing if c not in fixed]
    files: dict[str, bytes] = {}
    lines: list[str] = []
    for stroke_name, characters in per_file:
        data = {c: fixed[c] for c in characters if c in fixed}
        for c in characters:
            if c in fixed:
                name = chosen[c][0]
                counts[name] = counts.get(name, 0) + 1
        files[stroke_name] = serialize(data)
        lines.append(f"  {stroke_name}: {len(data)}/{len(characters)}")
    return files, missing, counts, lines


def generate_all(
    indexes: list[tuple[str, dict[str, dict]]],
    fixes: list[dict],
    override_indexes: dict[str, dict[str, dict]] | None = None,
) -> tuple[dict[str, bytes], list[str]]:
    """Return (file name -> bytes, missing characters). Writes nothing.

    All grade files are generated as one merged map so fixes are applied once.
    """
    files, missing, _, _ = _build_all(indexes, fixes, override_indexes)
    return files, missing


def _load_fixes(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)["fixes"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--check",
        action="store_true",
        help="compare generated bytes with the files on disk; write nothing",
    )
    parser.add_argument("--fixes", type=Path, default=DEFAULT_FIXES_PATH)
    parser.add_argument("--cache-dir", type=Path, default=None)
    args = parser.parse_args(argv)
    cache_dir = args.cache_dir or Path(tempfile.gettempdir())

    try:
        check_grade_files()
    except GradeFileMissingError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return EXIT_GRADE_FILE_MISSING
    try:
        fixes = _load_fixes(args.fixes)
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"ERROR: cannot read fixes {args.fixes}: {e}", file=sys.stderr)
        return EXIT_FIX_FAILED
    try:
        indexes = load_indexes(cache_dir)
        override_indexes = load_override_indexes(cache_dir)
    except SourceHashError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return EXIT_SOURCE_HASH
    try:
        files, missing, counts, lines = _build_all(indexes, fixes, override_indexes)
    except (FixError, KeyError, TypeError) as e:
        print(f"ERROR: fix failed: {e!r}", file=sys.stderr)
        return EXIT_FIX_FAILED

    print("\n".join(lines))
    print("Source breakdown (totals):")
    for name, cnt in counts.items():
        print(f"  {name}: {cnt:,}")
    unexpected = sorted(set(missing) - EXPECTED_MISSING)
    if unexpected:
        print(
            f"ERROR: unexpected missing characters: {' '.join(unexpected)}",
            file=sys.stderr,
        )
        return EXIT_UNEXPECTED_MISSING
    if missing:
        print(f"Expected missing: {' '.join(sorted(set(missing)))}")

    if args.check:
        differing = [
            name
            for name, data in files.items()
            if not (HANJA_DIR / name).exists()
            or (HANJA_DIR / name).read_bytes() != data
        ]
        if differing:
            print(f"DIFFERENT: {' '.join(differing)}")
            return EXIT_CHECK_DIFFERS
        print(f"OK: {len(files)} files identical")
        return EXIT_OK

    for name, data in files.items():
        (HANJA_DIR / name).write_bytes(data)
    print(f"Done. Wrote {len(files)} files.")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
