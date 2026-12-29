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
  split_cao   {"type": "split_cao", "start": s}: strokes s, s+1, s+2 must be
              a three-stroke 艹 (long horizontal, left vertical, right
              vertical; see split_shape_problem). The long horizontal's
              outline is cut in two between the verticals (gap GAP, ends
              closed by a curve bulging BULGE into the gap) and its median
              is cut BULGE inside each cut line; the strokes become left
              horizontal, left vertical, right horizontal, right vertical
              (one stroke more). A shape or geometry failure is
              bad_split. May come at any position.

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
import copy
import hashlib
import json
import math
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
    unsupported_op, bad_reorder, bad_split.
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


# --- split_cao: cut the long horizontal of a three-stroke 艹 in two ---------
#
# Design §4.1 (2-2b). Coordinates are app coordinates (after _convert_entry,
# y grows downward). Everything here is standard library only and lives in
# this file because the public export copies this file alone.

# Shape rule: the long horizontal must be at least this wide.
CAO_MIN_WIDTH: float = 20
# Width of the gap cut out of the long horizontal between the two verticals.
GAP: float = 4.5
# How far each rounded end bulges past its cut line towards the gap; medians
# stop this far inside the cut line.
BULGE: float = 1.2
# A crossing this close to a segment end leaves a zero-length piece, which is
# not written.
_SPLIT_EPS_T = 1e-9
_SPLIT_BISECTIONS = 50


class MedianBox:
    """Extent of one median in app coordinates (y grows downward).

    Same fields as the fix builder's `_Box`. An empty median raises
    ValueError.
    """

    def __init__(self, median: list) -> None:
        if not median:
            raise ValueError("empty median")
        xs = [float(p[0]) for p in median]
        ys = [float(p[1]) for p in median]
        self.min_x, self.max_x = min(xs), max(xs)
        self.min_y, self.max_y = min(ys), max(ys)
        self.cx = (self.min_x + self.max_x) / 2
        self.cy = (self.min_y + self.max_y) / 2
        self.width = self.max_x - self.min_x
        self.height = self.max_y - self.min_y

    @property
    def is_vertical(self) -> bool:
        return self.height > self.width

    @property
    def is_horizontal(self) -> bool:
        return self.width > self.height

    def crosses(self, vertical: "MedianBox") -> bool:
        """This horizontal and `vertical` meet like a plus sign."""
        return (
            self.min_x <= vertical.cx <= self.max_x
            and vertical.min_y <= self.cy <= vertical.max_y
        )


def _monotone(values: list) -> bool:
    """Non-strictly increasing or non-strictly decreasing."""
    pairs = list(zip(values, values[1:]))
    return all(a <= b for a, b in pairs) or all(a >= b for a, b in pairs)


def _median_x_at_y(median: list, y: float) -> float:
    """x where `median` first passes height `y` (linear between points; a
    piece whose two ends have the same y is skipped). Without such a piece,
    the x of the point whose y is nearest."""
    for a, b in zip(median, median[1:]):
        ay, by = float(a[1]), float(b[1])
        if ay == by:
            continue
        if min(ay, by) <= y <= max(ay, by):
            t = (y - ay) / (by - ay)
            return float(a[0]) + t * (float(b[0]) - float(a[0]))
    best = min(median, key=lambda p: abs(float(p[1]) - y))
    return float(best[0])


def _split_cut_full(
    medians: list, s: int
) -> tuple[float, float, float, float, float]:
    """(xl, xr, yh, x1, x2) for the 艹 starting at stroke `s`, unrounded."""
    h, v1, v2 = medians[s], medians[s + 1], medians[s + 2]
    if not h:
        raise ValueError("empty median")
    yh = sum(float(p[1]) for p in h) / len(h)
    x1 = _median_x_at_y(v1, yh)
    x2 = _median_x_at_y(v2, yh)
    c = (x1 + x2) / 2
    return c - GAP / 2, c + GAP / 2, yh, x1, x2


def split_cut(medians: list, s: int) -> tuple[float, float, float]:
    """(xl, xr, yh): the left and right cut lines and the H median height for
    the 艹 starting at stroke `s` (design §4.1-4). Not rounded."""
    xl, xr, yh, _, _ = _split_cut_full(medians, s)
    return xl, xr, yh


def _is_point(p: object) -> bool:
    """A median point: two finite numbers (bool is not a number here)."""
    return (
        isinstance(p, (list, tuple))
        and len(p) == 2
        and all(type(v) in (int, float) and math.isfinite(v) for v in p)
    )


def _require_finite(values: object, what: str) -> None:
    """Raise ValueError unless every number in `values` (nested lists or
    tuples of numbers) is finite."""
    stack = [values]
    while stack:
        v = stack.pop()
        if isinstance(v, (list, tuple)):
            stack.extend(v)
        elif not math.isfinite(v):
            raise ValueError(f"{what} is not finite ({v!r})")


def split_shape_problem(medians: list, s: object) -> str | None:
    """Why strokes `s`, `s+1`, `s+2` are not a three-stroke 艹 that split_cao
    can cut (design §4.1-3), or None when they are. Never raises: malformed
    input gives a reason too."""
    try:
        if type(s) is not int:
            return f"start {s!r} is not an int"
        if not isinstance(medians, list):
            return "medians is not a list"
        if s < 0 or s + 3 > len(medians):
            return f"start {s} does not leave three of {len(medians)} strokes"
        three = medians[s:s + 3]
        for k, median in enumerate(three):
            if not isinstance(median, list) or not median:
                return f"stroke {s + k} has an empty median"
            if not all(_is_point(p) for p in median):
                return (
                    f"stroke {s + k} has a malformed median "
                    "(each point must be two finite numbers)"
                )
        h, v1, v2 = (MedianBox(m) for m in three)
        if not h.width >= CAO_MIN_WIDTH:
            return f"H is narrower than CAO_MIN_WIDTH ({h.width:g})"
        if not h.height <= h.width / 4:
            return "H is not horizontal (height > width / 4)"
        if not (v1.is_vertical and v2.is_vertical):
            return "V1 or V2 is not vertical"
        if not (h.crosses(v1) and h.crosses(v2)):
            return "H does not cross V1 and V2"
        if not v1.cx < v2.cx:
            return "V1 is not left of V2"
        for median in three[1:]:
            if not _monotone([float(p[1]) for p in median]):
                return "V median y is not monotone"
        xl, xr, yh, x1, x2 = _split_cut_full(medians, s)
        if not all(math.isfinite(v) for v in (xl, xr, yh, x1, x2)):
            return "cut position is not finite"
        if xl - BULGE <= x1 or xr + BULGE >= x2:
            return "gap guard: a cut end would pass a vertical's centre"
        return None
    except Exception as e:  # malformed input must give a reason, not raise
        return f"malformed medians: {type(e).__name__}: {e}"


def find_split_starts(medians: list) -> list[int]:
    """Every stroke number `s` that passes split_shape_problem, ascending."""
    if not isinstance(medians, list):
        return []
    return [
        s for s in range(len(medians)) if split_shape_problem(medians, s) is None
    ]


_SPLIT_TOKEN = re.compile(r"[A-Za-z]|-?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?")
_SPLIT_ARGS = {"M": 2, "L": 2, "Q": 4, "C": 6, "Z": 0}


def _parse_cubics(path: str) -> list:
    """The outline as cubic segments: C as is, Q degree-raised, L and a Z
    whose end differs from the start as straight cubics (controls = ends)."""
    if not isinstance(path, str):
        raise TypeError("stroke path is not a string")
    rest = re.sub(_SPLIT_TOKEN, " ", path)
    if rest.replace(",", " ").strip():
        raise ValueError(f"unreadable path text {rest.strip()!r}")
    toks = _SPLIT_TOKEN.findall(path)
    segs: list = []
    cur = start = None
    moves = 0
    i = 0
    while i < len(toks):
        cmd = toks[i]
        if cmd not in _SPLIT_ARGS:
            raise ValueError(f"command {cmd!r} is not one of M C Q L Z")
        argc = _SPLIT_ARGS[cmd]
        args = toks[i + 1:i + 1 + argc]
        if len(args) != argc or any(a.isalpha() for a in args):
            raise ValueError(f"{cmd} needs {argc} numbers")
        nums = [float(a) for a in args]
        _require_finite(nums, f"a number of {cmd}")
        i += 1 + argc
        if cmd == "M":
            moves += 1
            if moves > 1:
                raise ValueError("path has more than one M")
            cur = start = (nums[0], nums[1])
            continue
        if cur is None:
            raise ValueError("path does not start with M")
        if cmd == "L":
            p = (nums[0], nums[1])
            segs.append([cur, cur, p, p])
            cur = p
        elif cmd == "Q":
            q = (nums[0], nums[1])
            p = (nums[2], nums[3])
            c1 = (cur[0] + 2 / 3 * (q[0] - cur[0]), cur[1] + 2 / 3 * (q[1] - cur[1]))
            c2 = (p[0] + 2 / 3 * (q[0] - p[0]), p[1] + 2 / 3 * (q[1] - p[1]))
            segs.append([cur, c1, c2, p])
            cur = p
        elif cmd == "C":
            p = (nums[4], nums[5])
            segs.append([cur, (nums[0], nums[1]), (nums[2], nums[3]), p])
            cur = p
        else:  # Z
            if cur != start:
                segs.append([cur, cur, start, start])
            cur = start
    if moves == 0:
        raise ValueError("path does not start with M")
    if segs and segs[-1][3] != segs[0][0]:
        # Without Z back to the M point the branch that wraps past the end
        # would join the last point to the first with an invented curve.
        raise ValueError("outline is not closed")
    _require_finite(segs, "an outline point")
    return segs


def _cubic_x(seg: list, t: float) -> float:
    """x of the cubic at t, with multiplications (no powers)."""
    u = 1 - t
    return (
        u * u * u * seg[0][0]
        + 3 * u * u * t * seg[1][0]
        + 3 * u * t * t * seg[2][0]
        + t * t * t * seg[3][0]
    )


def _dx_roots(seg: list) -> list[float]:
    """t in (0, 1) where dx/dt = 0, ascending. dx/dt = 3 (a t² + b t + c)."""
    d0 = seg[1][0] - seg[0][0]
    d1 = seg[2][0] - seg[1][0]
    d2 = seg[3][0] - seg[2][0]
    a = d0 - 2 * d1 + d2
    b = 2 * (d1 - d0)
    c = d0
    roots: list[float] = []
    if a == 0:
        if b != 0:
            roots = [-c / b]
    else:
        disc = b * b - 4 * a * c
        if disc == 0:
            roots = [-b / (2 * a)]
        elif disc > 0:
            r = math.sqrt(disc)
            roots = [(-b - r) / (2 * a), (-b + r) / (2 * a)]
    return sorted(t for t in roots if 0 < t < 1)


def _crossings(segs: list, x: float) -> list[tuple[int, float]]:
    """(segment index, t) of every crossing of the vertical line `x`, in path
    order. Each segment is cut where dx/dt = 0 into pieces on which x is
    monotone; a piece whose end values differ in sign (0 counts as positive)
    holds one crossing, found by bisection."""
    out: list[tuple[int, float]] = []
    for index, seg in enumerate(segs):
        ts = [0.0] + _dx_roots(seg) + [1.0]
        for lo0, hi0 in zip(ts, ts[1:]):
            if (_cubic_x(seg, lo0) - x < 0) == (_cubic_x(seg, hi0) - x < 0):
                continue
            lo, hi = lo0, hi0
            for _ in range(_SPLIT_BISECTIONS):
                mid = (lo + hi) / 2
                if (_cubic_x(seg, lo) - x < 0) == (_cubic_x(seg, mid) - x < 0):
                    lo = mid
                else:
                    hi = mid
            out.append((index, (lo + hi) / 2))
    return out


def _lerp(a: tuple, b: tuple, t: float) -> tuple:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def _subdivide(seg: list, t: float) -> tuple[list, list]:
    """de Casteljau: the cubic split at t into [front, back]."""
    p01 = _lerp(seg[0], seg[1], t)
    p12 = _lerp(seg[1], seg[2], t)
    p23 = _lerp(seg[2], seg[3], t)
    a = _lerp(p01, p12, t)
    b = _lerp(p12, p23, t)
    m = _lerp(a, b, t)
    return [seg[0], p01, a, m], [m, b, p23, seg[3]]


def _split_branch(segs: list, a: int, ta: float, b: int, tb: float) -> list:
    """Segments from crossing (a, ta) to crossing (b, tb) along the path,
    wrapping past the end. Zero-length end pieces are left out."""
    chain = []
    if ta < 1 - _SPLIT_EPS_T:
        chain.append(_subdivide(segs[a], ta)[1])
    i = (a + 1) % len(segs)
    while i != b:
        chain.append(segs[i])
        i = (i + 1) % len(segs)
    if tb > _SPLIT_EPS_T:
        chain.append(_subdivide(segs[b], tb)[0])
    if not chain:
        raise ValueError("a branch between the crossings is empty")
    return chain


def _mean_x(chain: list) -> float:
    return sum(p[0] for seg in chain for p in seg) / (4 * len(chain))


def _split_piece(segs: list, x: float, keep_left: bool) -> list:
    """The outline part on one side of the line `x`, closed by a cubic cap
    that bulges BULGE towards the gap."""
    found = _crossings(segs, x)
    if len(found) != 2:
        raise ValueError(f"cut line x={x} crosses the outline {len(found)} times")
    (sp, tp), (sq, tq) = found
    if sp == sq:
        raise ValueError("both crossings are on one segment")
    branch_ga = _split_branch(segs, sp, tp, sq, tq)
    branch_na = _split_branch(segs, sq, tq, sp, tp)
    if keep_left:
        chain = min((branch_ga, branch_na), key=_mean_x)
    else:
        chain = max((branch_ga, branch_na), key=_mean_x)
    end, start = chain[-1][3], chain[0][0]
    k = BULGE / 0.75 * (1 if keep_left else -1)
    cap = [end, (end[0] + k, end[1]), (start[0] + k, start[1]), start]
    return chain + [cap]


def _split_number(v: float) -> str:
    """round(v, 2) written like transform_svg_path; never "-0.0". A value
    that is not finite (overflow on the way) raises ValueError."""
    if not math.isfinite(v):
        raise ValueError(f"outline number is not finite ({v!r})")
    v = round(v, 2)
    if v == 0:
        v = 0.0
    return f"{v}"


def _cubic_path(chain: list) -> str:
    out = [f"M {_split_number(chain[0][0][0])} {_split_number(chain[0][0][1])}"]
    for seg in chain:
        out.append("C " + " ".join(_split_number(v) for p in seg[1:] for v in p))
    return " ".join(out) + " Z"


def _split_outline(path: str, x: float, keep_left: bool) -> str:
    """The written outline of one half of the long horizontal `path`."""
    return _cubic_path(_split_piece(_parse_cubics(path), x, keep_left))


def _split_median(median: list, x: float, keep_left: bool) -> list:
    """The H median cut at `x`: left keeps points with x <= `x` then the
    point interpolated at `x`; right the interpolated point then points with
    x >= `x`. Points are rounded to 2 places; a rounded point equal to the
    one before it is dropped."""
    pts = [[float(p[0]), float(p[1])] for p in median]
    if pts[0][0] > pts[-1][0]:
        pts = pts[::-1]
    if not all(a[0] <= b[0] for a, b in zip(pts, pts[1:])):
        raise ValueError("H median x is not monotone")
    cut = None
    for a, b in zip(pts, pts[1:]):
        if a[0] < x < b[0]:
            t = (x - a[0]) / (b[0] - a[0])
            cut = [x, a[1] + t * (b[1] - a[1])]
            break
    if keep_left:
        kept = [p for p in pts if p[0] <= x] + ([cut] if cut else [])
    else:
        kept = ([cut] if cut else []) + [p for p in pts if p[0] >= x]
    out: list = []
    for p in kept:
        q = [round(p[0], 2), round(p[1], 2)]
        if not out or out[-1] != q:
            out.append(q)
    _require_finite(out, "a split median point")
    if len(out) < 2:
        raise ValueError(f"split median at x={x} has fewer than 2 points")
    return out


def _split_cao(entry: dict, op: dict) -> dict:
    strokes = entry["strokes"]
    medians = entry["medians"]
    if not isinstance(strokes, list) or not isinstance(medians, list):
        raise TypeError("strokes and medians must be lists")
    if not medians or any(not m for m in medians):
        raise ValueError("entry has an empty median")
    if len(strokes) != len(medians):
        raise ValueError(f"{len(strokes)} strokes but {len(medians)} medians")
    s = op["start"]
    problem = split_shape_problem(medians, s)
    if problem is not None:
        raise ValueError(f"start {s!r}: {problem}")
    xl, xr, _ = split_cut(medians, s)
    left = _split_outline(strokes[s], xl, True)
    right = _split_outline(strokes[s], xr, False)
    left_median = _split_median(medians[s], xl - BULGE, True)
    right_median = _split_median(medians[s], xr + BULGE, False)
    new_strokes = list(strokes)
    new_medians = copy.deepcopy(medians)
    new_strokes[s:s + 3] = [left, strokes[s + 1], right, strokes[s + 2]]
    new_medians[s:s + 3] = [
        left_median,
        new_medians[s + 1],
        right_median,
        new_medians[s + 2],
    ]
    return {"strokes": new_strokes, "medians": new_medians}


def split_cao(char: str, entry: dict, op: dict) -> dict:
    """Return a new entry whose three-stroke 艹 at op["start"] has its long
    horizontal cut into two strokes between the verticals (design §4.1).

    Strokes s..s+2 become [left horizontal, V1, right horizontal, V2]; every
    other stroke is kept as is and `entry` is not changed. A shape-rule
    failure and every ValueError, IndexError, KeyError, TypeError or
    ZeroDivisionError raised on the way become FixError("bad_split"); any
    other exception is an internal bug and propagates.
    """
    try:
        return _split_cao(entry, op)
    except (ValueError, IndexError, KeyError, TypeError, ZeroDivisionError) as e:
        raise FixError(
            "bad_split", f"split_cao for {char!r} failed: {type(e).__name__}: {e}"
        ) from e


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
    the ops in order (unsupported_op, bad_reorder, bad_split). `reorder` and
    `split_cao` may come at any position; each applies to the entry as left
    by the ops before it (the default lookup entry, or use_source's).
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
            elif op_type == "split_cao":
                entry = split_cao(char, entry, op)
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
