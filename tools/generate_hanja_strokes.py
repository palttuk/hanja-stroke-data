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
     (e.g., 娛 靈 驛 鹽 …) absent from both Korean and shinjitai datasets.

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
  si_bottom   {"type": "si_bottom", "start": s}: strokes s..s+5 must be a 糸
              (upper fold, lower fold, small dot, bottom dots L, M, R; see
              si_shape_problem). L and M are replaced by a straight centre
              stem (width SI_STEM_WIDTH, stopped SI_OTHER_CLEAR above another
              stroke under it) and a left pie from L's box; the strokes
              become stem, pie, R (same stroke count). The starts of an
              entry's si_bottom ops must be ints, strictly ascending and at
              least 6 apart. A shape, geometry or outline-gap failure is
              bad_si. May come at any position.
  add_dot     {"type": "add_dot", "start": s, "dot": name}: strokes s..s+7
              must be a 者 without its dot (short horizontal, vertical, long
              horizontal, pie, then the 日; see zhe_shape_problem). The dot
              of template ZHE_DOTS[name] is moved to the 日's top right
              corner (scaled down to fit the gap under the long horizontal,
              never below DOT_MIN_SCALE) and becomes stroke s+4 (one stroke
              more). A shape, template, geometry, range or outline-gap
              (DOT_MIN_GAP, or one outline inside another) failure is
              bad_dot. May come at any position.
  two_dots    {"type": "two_dots", "start": k, "scale": S}: strokes k, k+1,
              k+2 must be a 辶 with one dot (dot, bend, long tail; stroke
              k-1 is not a second dot; see one_dot_problem). The dot is
              replaced by the upper and lower dot of 過 (CHAK_DOTS), moved
              so that CHAK_ANCHOR lands on the bend's first median point and
              scaled by S (CHAK_MIN_SCALE <= S <= 1, int or float); they
              become strokes k and k+1 (one stroke more). A start, scale,
              shape, range or outline-gap (CHAK_MIN_GAP, or one outline
              inside another) failure is bad_two_dots. May come at any position.
  open_ba     {"type": "open_ba", "start": k, "form": F, "scale": S,
              "at": [x, y]}: strokes k, k+1 must be two dots leaning inward
              (丷; see inward_pair_problem). They are replaced by the two
              strokes of 八 of template BA_PAIRS[F] (閱, 勝, 半, 平 or 增), moved
              so that the first point of the template's left median lands on
              (x, y) (each an int or float in [0, 100]) and scaled by S about
              it (BA_MIN_SCALE <= S <= BA_MAX_SCALE, int or float); the stroke
              count stays. A start, form, scale, at, shape, range or
              outline-gap (BA_MIN_GAP, or one outline inside another) failure
              is bad_open_ba. May come at any position.
  lower_part  {"type": "lower_part", "start": a, "end": b, "scale": S}:
              strokes a..b (ints, both ends included, a <= b, at least one
              stroke left out) have every point (x, y) of their outline and
              median moved to (x, B - (B - y) * S), B the largest y written
              in them, so their bottom stays and the rest comes down
              (LOWER_MIN_SCALE <= S < 1, int or float); the stroke count
              stays. A start, end, scale, shape, range or outline-gap
              (BA_MIN_GAP from every stroke not lowered, unless the pair was
              already closer than BA_MIN_GAP before the move and the move
              took it farther apart; or one outline inside another, for
              every pair) failure is bad_lower_part. May come at any
              position (the table puts it before the character's open_ba).
  bar_dots    {"type": "bar_dots", "start": h, "scale": S, "at": [x, y]}:
              stroke h must be a bar across the short vertical h-1 (the 十
              in 曾's box; see crossed_bar_problem). It is replaced by the
              two dots of 增 (BAR_DOTS), left then right, moved so that the
              first point of the left dot's median lands on (x, y) (each an
              int or float in [0, 100]) and scaled by S about it
              (BA_MIN_SCALE <= S <= BA_MAX_SCALE, int or float); the strokes
              after it shift back by one (one stroke more). A start, scale,
              at, shape, range or outline-gap (BA_MIN_GAP, or one outline
              inside another) failure is bad_bar_dots. May come at any
              position (the table puts it after the character's open_ba).
  graft       {"type": "graft", "start": a, "end": b, "from": D,
              "strokes": [c, d], "scale": [sx, sy], "at": [x, y]}: strokes
              a..b (ints, both ends included, at least one stroke left) are
              replaced by strokes c..d of the donor character D, moved so
              that the first point of stroke c's median lands on (x, y)
              (each an int or float in [0, 100]) and scaled about it by sx
              across and sy down (GRAFT_MIN_SCALE to GRAFT_MAX_SCALE, int or
              float); the stroke count changes by (d - c) - (b - a). A
              start, end, from, strokes, scale, at, shape (the strokes are
              there already, or the entry cannot be read), range (of the
              drawn curve, not of its control points) or outline-gap
              (BA_MIN_GAP from every stroke left, or one outline inside
              another) failure is bad_graft. May come at any position.

Donors: `hanja_stroke_donors.json`, beside this script, holds the entries
graft takes strokes from, converted from the sources as DONOR_SOURCES pins
them. Only --write-donors writes it. An entry that does not match its sha256
is never used (bad_donor), and a generating or --check run compares the whole
file with the sources.

Usage:
  python3 tools/scripts/generate_hanja_strokes.py            # write strokes_*.json
  python3 tools/scripts/generate_hanja_strokes.py --check    # compare, write nothing
  python3 tools/scripts/generate_hanja_strokes.py --write-donors
                                           # write hanja_stroke_donors.json only

Exit codes: 0 ok, 1 unexpected missing characters, 2 source sha256 mismatch
(or a usage error), 3 fix guard failure, invalid / unimplemented fix operation
or a donor that is missing or not the pinned one, 4 --check found a
difference, 5 a grade input file listed in GRADE_TO_STROKE_FILE is missing
(in every mode but --write-donors). Nothing is written unless every file was
generated successfully.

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

# The entries graft takes strokes from (see DONOR_SOURCES); beside this script
# in the public repository too.
DONORS_PATH = Path(__file__).resolve().parent / "hanja_stroke_donors.json"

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
    unsupported_op, bad_reorder, bad_split, bad_si, bad_dot, bad_two_dots,
    bad_open_ba, bad_lower_part, bad_bar_dots, bad_graft, bad_donor.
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


# --- si_bottom: the 糸's three bottom dots become stem, pie and dot ---------
#
# Design §4.2 (2-3). App coordinates (y grows downward). Strokes s..s+5 of a
# 糸 are the upper fold, the lower fold, the small dot and the bottom dots L,
# M, R; L and M are replaced by a straight centre stem and a left pie (one
# stroke each, so the stroke count is unchanged) and the order becomes stem,
# pie, R. Formulas are evaluated exactly as written in the design; numbers are
# rounded only when written. Standard library only, in this file, for the
# same reason as split_cao.

# A dot's median box diagonal may not exceed this.
SI_DOT_MAX: float = 22
# Width of the centre stem; its lower end is a half circle of radius width/2.
SI_STEM_WIDTH: float = 4.7
# The stem reaches this far below the lowest bottom dot median point.
SI_STEM_EXTRA: float = 2.5
SI_STEM_MIN_LEN: float = 15
# The stem stops this far above another stroke under it, and looks for one in
# a band this much wider than the stem on each side.
SI_OTHER_CLEAR: float = 1.0
# Polyline flattening: a cubic piece is flat when both controls are within
# SI_FLAT_TOL of its chord; pieces are halved at most SI_FLAT_DEPTH times.
SI_FLAT_TOL: float = 0.02
SI_FLAT_DEPTH: int = 16
# The written stem and pie must stay this far from every other outline.
SI_MIN_GAP: float = 0.05
# Pie half widths at its start (upper right) and end (lower left).
SI_PIE_START_HALF: float = 2.4
SI_PIE_END_HALF: float = 0.6
SI_PIE_MIN_LEN: float = 6
# Two 糸 starts closer than this share a stroke (a 糸 is six strokes).
SI_MIN_START_GAP: int = 6
# Half the app's pen width (HanjaDimensions.penStrokeWidth 5.0); medians
# start or stop this far inside the outline.
SI_PEN_RADIUS: float = 2.5
# Control point factor of a quarter circle drawn as one cubic.
SI_ARC_K: float = 0.5523


def _si_flat_error(seg: list) -> float:
    """Largest distance of the two controls of `seg` from its chord line (from
    the start point when start and end are the same point)."""
    p0, p3 = seg[0], seg[3]
    dx = p3[0] - p0[0]
    dy = p3[1] - p0[1]
    length = math.sqrt(dx * dx + dy * dy)
    worst = 0.0
    for c in (seg[1], seg[2]):
        if length == 0:
            ex = c[0] - p0[0]
            ey = c[1] - p0[1]
            d = math.sqrt(ex * ex + ey * ey)
        else:
            d = abs(dx * (c[1] - p0[1]) - dy * (c[0] - p0[0])) / length
        worst = max(worst, d)
    return worst


def _si_flatten(seg: list, depth: int, out: list) -> None:
    if depth >= SI_FLAT_DEPTH or _si_flat_error(seg) <= SI_FLAT_TOL:
        out.append(seg[3])
        return
    front, back = _subdivide(seg, 0.5)
    _si_flatten(front, depth + 1, out)
    _si_flatten(back, depth + 1, out)


def polyline(path: str) -> list[tuple[float, float]]:
    """The outline `path` as a polyline (design §4.2-4): the first piece's
    start, then the end of every flat piece in path order, each cubic piece
    halved (front half first) until flat or SI_FLAT_DEPTH deep."""
    segs = _parse_cubics(path)
    if not segs:
        raise ValueError("outline has no segments")
    out: list = [segs[0][0]]
    for seg in segs:
        _si_flatten(seg, 0, out)
    return out


def _si_cross(o: tuple, p: tuple, q: tuple) -> float:
    return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])


def _si_point_segment(p: tuple, a: tuple, b: tuple) -> float:
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    length2 = dx * dx + dy * dy
    if length2 == 0:
        t = 0.0
    else:
        t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length2
        t = min(1.0, max(0.0, t))
    ex = p[0] - (a[0] + t * dx)
    ey = p[1] - (a[1] + t * dy)
    return math.sqrt(ex * ex + ey * ey)


def _si_segment_distance(a: tuple, b: tuple, c: tuple, d: tuple) -> float:
    d1 = _si_cross(c, d, a)
    d2 = _si_cross(c, d, b)
    d3 = _si_cross(a, b, c)
    d4 = _si_cross(a, b, d)
    if d1 * d2 < 0 and d3 * d4 < 0:
        return 0.0
    return min(
        _si_point_segment(a, c, d),
        _si_point_segment(b, c, d),
        _si_point_segment(c, a, b),
        _si_point_segment(d, a, b),
    )


def outline_distance(a: list, b: list) -> float:
    """Distance between two polylines (design §4.2-4): the least distance
    over every pair of their segments; 0 where two segments cross. Segment
    pairs whose boxes are farther apart than the best so far are skipped
    (the result is the same). An outline wholly inside the other is not seen."""
    best = math.inf
    for p0, p1 in zip(a, a[1:]):
        ax0, ax1 = min(p0[0], p1[0]), max(p0[0], p1[0])
        ay0, ay1 = min(p0[1], p1[1]), max(p0[1], p1[1])
        for q0, q1 in zip(b, b[1:]):
            if (
                ax0 - max(q0[0], q1[0]) > best
                or min(q0[0], q1[0]) - ax1 > best
                or ay0 - max(q0[1], q1[1]) > best
                or min(q0[1], q1[1]) - ay1 > best
            ):
                continue
            best = min(best, _si_segment_distance(p0, p1, q0, q1))
    return best


def _si_band_ys(a: tuple, b: tuple, lo: float, hi: float) -> list[float]:
    """y of segment `ab` at both ends of its part inside lo <= x <= hi."""
    if a[0] == b[0]:
        return [a[1], b[1]] if lo <= a[0] <= hi else []
    if a[0] > b[0]:
        a, b = b, a
    if b[0] < lo or a[0] > hi:
        return []
    return [
        a[1] + (x - a[0]) / (b[0] - a[0]) * (b[1] - a[1])
        for x in (max(a[0], lo), min(b[0], hi))
    ]


def _si_box(median: list) -> tuple[float, float, float, float]:
    """(min x, max x, min y, max y) of a median."""
    box = MedianBox(median)
    return box.min_x, box.max_x, box.min_y, box.max_y


def _si_frame(medians: list, s: int) -> dict:
    """xm, h, m, top and the lower fold's last segment p, q (design §4.2-4)."""
    p, q = medians[s + 1][-2], medians[s + 1][-1]
    px, py, qx, qy = float(p[0]), float(p[1]), float(q[0]), float(q[1])
    total = 0.0
    for point in medians[s + 4]:
        total += float(point[0])
    xm = total / len(medians[s + 4])
    h = SI_STEM_WIDTH / 2
    m = (qy - py) / (qx - px)
    top = py + (xm - px) / (qx - px) * (qy - py)
    return {"p": (px, py), "q": (qx, qy), "xm": xm, "h": h, "m": m, "top": top}


def _si_stem_bottom(entry: dict, s: int, xm: float, h: float, top: float) -> float:
    """The stem's lower end: below the bottom dots, stopped SI_OTHER_CLEAR
    above the first other stroke under `top` in the band around the stem."""
    medians = entry["medians"]
    bottom = (
        max(float(point[1]) for k in (3, 4, 5) for point in medians[s + k])
        + SI_STEM_EXTRA
    )
    lo = xm - h - SI_OTHER_CLEAR
    hi = xm + h + SI_OTHER_CLEAR
    y_other = None
    for i, path in enumerate(entry["strokes"]):
        if s <= i <= s + 5:
            continue
        line = polyline(path)
        for a, b in zip(line, line[1:]):
            for y in _si_band_ys(a, b, lo, hi):
                if y > top and (y_other is None or y < y_other):
                    y_other = y
    if y_other is not None:
        bottom = min(bottom, y_other - SI_OTHER_CLEAR)
    return bottom


def si_geometry(entry: dict, s: int) -> dict:
    """{"xm", "top", "bottom", "h", "m"} of the 糸 starting at stroke `s`,
    unrounded; `bottom` is after the other-stroke clamp. Does not check the
    shape rule."""
    frame = _si_frame(entry["medians"], s)
    xm, h, top = frame["xm"], frame["h"], frame["top"]
    return {
        "xm": xm,
        "top": top,
        "bottom": _si_stem_bottom(entry, s, xm, h, top),
        "h": h,
        "m": frame["m"],
    }


def _si_line(a: tuple, b: tuple) -> list:
    return [a, a, b, b]


def _si_stem(xm: float, h: float, m: float, top: float, bottom: float) -> tuple:
    """(cubic segments, median) of the centre stem, unrounded."""
    k = SI_ARC_K
    start = (xm - h, top - h * m)
    left = (xm - h, bottom - h)
    low = (xm, bottom)
    right = (xm + h, bottom - h)
    right_top = (xm + h, top + h * m)
    segs = [
        _si_line(start, left),
        [left, (xm - h, bottom - h + k * h), (xm - k * h, bottom), low],
        [low, (xm + k * h, bottom), (xm + h, bottom - h + k * h), right],
        _si_line(right, right_top),
        _si_line(right_top, start),
    ]
    median = [(xm, top + SI_PEN_RADIUS), (xm, bottom - h)]
    return segs, median


def _si_pie_ends(median: list) -> tuple:
    """(p0, p1, d): the pie's start (upper right of L's median box), end
    (lower left) and length."""
    x0, x1, y0, y1 = _si_box(median)
    p0 = (x1, y0)
    p1 = (x0, y1)
    dx = p1[0] - p0[0]
    dy = p1[1] - p0[1]
    return p0, p1, math.sqrt(dx * dx + dy * dy)


def _si_pie(p0: tuple, p1: tuple, d: float) -> tuple:
    """(cubic segments, median) of the left pie, unrounded."""
    u = ((p1[0] - p0[0]) / d, (p1[1] - p0[1]) / d)
    n = (-u[1], u[0])
    a = SI_PIE_START_HALF
    b = SI_PIE_END_HALF
    pa = (p0[0] + n[0] * a, p0[1] + n[1] * a)
    pb = (p1[0] + n[0] * b, p1[1] + n[1] * b)
    pc = (p1[0] - n[0] * b, p1[1] - n[1] * b)
    pd = (p0[0] - n[0] * a, p0[1] - n[1] * a)
    end_cap = b * 4 / 3
    start_cap = a * 4 / 3
    segs = [
        _si_line(pa, pb),
        [
            pb,
            (pb[0] + u[0] * end_cap, pb[1] + u[1] * end_cap),
            (pc[0] + u[0] * end_cap, pc[1] + u[1] * end_cap),
            pc,
        ],
        _si_line(pc, pd),
        [
            pd,
            (pd[0] - u[0] * start_cap, pd[1] - u[1] * start_cap),
            (pa[0] - u[0] * start_cap, pa[1] - u[1] * start_cap),
            pa,
        ],
    ]
    median = [p0, (p1[0] - u[0] * SI_PEN_RADIUS, p1[1] - u[1] * SI_PEN_RADIUS)]
    return segs, median


def _si_round(v: object) -> float:
    """round(float(v), 2), never -0.0: how median numbers are written."""
    v = round(float(v), 2)
    return 0.0 if v == 0 else v


def _si_path(segs: list) -> str:
    """M x y, C and six numbers per segment, Z; numbers via _split_number."""
    out = ["M", _split_number(float(segs[0][0][0])), _split_number(float(segs[0][0][1]))]
    for seg in segs:
        out.append("C")
        for point in seg[1:]:
            out.append(_split_number(float(point[0])))
            out.append(_split_number(float(point[1])))
    out.append("Z")
    return " ".join(out)


def _si_build(entry: dict, s: int) -> dict:
    """The new entry for the 糸 at `s`, without checking the shape rule:
    strokes s+3..s+5 become [stem, pie, R]; every other stroke is kept as is
    and `entry` is not changed."""
    g = si_geometry(entry, s)
    stem, stem_median = _si_stem(g["xm"], g["h"], g["m"], g["top"], g["bottom"])
    pie, pie_median = _si_pie(*_si_pie_ends(entry["medians"][s + 3]))
    strokes = list(entry["strokes"])
    medians = copy.deepcopy(entry["medians"])
    strokes[s + 3:s + 6] = [_si_path(stem), _si_path(pie), entry["strokes"][s + 5]]
    medians[s + 3:s + 6] = [
        [[_si_round(x), _si_round(y)] for x, y in stem_median],
        [[_si_round(x), _si_round(y)] for x, y in pie_median],
        medians[s + 5],
    ]
    return {"strokes": strokes, "medians": medians}


def _si_repr(value: object) -> str:
    """repr(value) for a message; never raises (a huge int's repr can hit
    the int string limit, and a reason must still be written)."""
    try:
        return repr(value)
    except Exception:  # the message must not replace the real failure
        return f"<{type(value).__name__} that cannot be written>"


def _si_median_problem(entry: object, s: object) -> str | None:
    """The checks of design §4.2-3 that need only the start and the medians
    (start, medians, finite, points, dot size, dot order, last segment)."""
    strokes = entry["strokes"]
    medians = entry["medians"]
    if type(s) is not int:
        return f"start {_si_repr(s)} is not an int"
    # Not a list means no stroke or median count: the count rule (medians).
    if not isinstance(strokes, list):
        return "medians: strokes is not a list"
    if not isinstance(medians, list):
        return "medians: medians is not a list"
    if s < 0 or s + 6 > len(strokes):
        return f"start {_si_repr(s)} does not leave six of {len(strokes)} strokes"
    if len(strokes) != len(medians):
        return f"medians: {len(strokes)} strokes but {len(medians)} medians"
    for k, median in enumerate(medians):
        if not isinstance(median, list) or not median:
            return f"medians: stroke {k} has an empty median"
        for point in median:
            if not (
                isinstance(point, (list, tuple))
                and len(point) == 2
                and all(type(v) in (int, float) for v in point)
            ):
                return f"medians: stroke {k} has a point that is not two numbers"
    for k, median in enumerate(medians):
        if not all(math.isfinite(v) for point in median for v in point):
            return f"finite: stroke {k} has a value that is not finite"
    for k in (0, 1):
        if len(medians[s + k]) < 4:
            return f"points: stroke {s + k} median has fewer than 4 points"
    boxes = {}
    for k in (2, 3, 4, 5):
        x0, x1, y0, y1 = boxes[k] = _si_box(medians[s + k])
        w = x1 - x0
        h = y1 - y0
        diagonal = math.sqrt(w * w + h * h)
        if diagonal > SI_DOT_MAX:
            return f"dot size: stroke {s + k} box diagonal {diagonal:g} > SI_DOT_MAX"
    cx = [(boxes[k][0] + boxes[k][1]) / 2 for k in (3, 4, 5)]
    if not cx[0] < cx[1] < cx[2]:
        return "dot order: L, M, R box centres are not left to right"
    p, q = medians[s + 1][-2], medians[s + 1][-1]
    if not (q[0] > p[0] and q[1] < p[1]):
        return "last segment: the lower fold does not end rising to the right"
    return None


def _si_guard_problem(new: dict, s: int) -> str | None:
    """Outline guard of design §4.2-3 on the built entry `new`: the written
    stem (s+3) and pie (s+4) are at least SI_MIN_GAP from other outlines."""
    lines = [polyline(path) for path in new["strokes"]]
    stem, pie = lines[s + 3], lines[s + 4]
    gap = outline_distance(pie, stem)
    if gap < SI_MIN_GAP:
        return f"gap pie-stem {gap:.4g} < SI_MIN_GAP"
    gap = outline_distance(lines[s + 5], stem)
    if gap < SI_MIN_GAP:
        return f"gap R-stem {gap:.4g} < SI_MIN_GAP"
    for i, line in enumerate(lines):
        if i in (s + 1, s + 3, s + 4, s + 5):
            continue
        gap = outline_distance(stem, line)
        if gap < SI_MIN_GAP:
            return f"gap stem-other: stroke {i} {gap:.4g} < SI_MIN_GAP"
    for i, line in enumerate(lines):
        if i in (s + 3, s + 4):
            continue
        gap = outline_distance(pie, line)
        if gap < SI_MIN_GAP:
            return f"gap pie-other: stroke {i} {gap:.4g} < SI_MIN_GAP"
    return None


def _si_problem(entry: dict, s: object) -> str | None:
    """si_shape_problem without the exception net: every rule of design
    §4.2-3 in its order, then the outline guard on the built entry."""
    problem = _si_median_problem(entry, s)
    if problem is not None:
        return problem
    medians = entry["medians"]
    frame = _si_frame(medians, s)
    xm, h, top = frame["xm"], frame["h"], frame["top"]
    (px, _), (qx, _) = frame["p"], frame["q"]
    if not px <= xm <= qx:
        return f"xm {xm:g} is outside the lower fold's last segment"
    if qx - xm < SI_STEM_WIDTH / 2:
        return f"stem room: q.x - xm = {qx - xm:g} < SI_STEM_WIDTH / 2"
    if any(_si_box(medians[s + k])[2] <= top for k in (3, 4, 5)):
        return "dot above top: a bottom dot reaches the stem top"
    m = frame["m"]
    bottom = _si_stem_bottom(entry, s, xm, h, top)
    if bottom - top < SI_STEM_MIN_LEN:
        return f"stem length {bottom - top:g} < SI_STEM_MIN_LEN"
    if top - h * m >= bottom - h:
        return "corner: the stem's top left corner is below its lower arc"
    p0, p1, d = _si_pie_ends(medians[s + 3])
    if d < SI_PIE_MIN_LEN:
        return f"pie length {d:g} < SI_PIE_MIN_LEN"
    stem, stem_median = _si_stem(xm, h, m, top, bottom)
    pie, pie_median = _si_pie(p0, p1, d)
    (sx, sy), (ex, ey) = ([_si_round(x), _si_round(y)] for x, y in pie_median)
    if not (ex < sx and ey > sy):
        return "pie direction: the rounded pie median does not go down left"
    points = [pt for seg in stem + pie for pt in seg] + stem_median + pie_median
    if any(not 0 <= v <= 100 for pt in points for v in pt):
        return "range: a stem or pie point is outside [0, 100]"
    return _si_guard_problem(_si_build(entry, s), s)


def si_shape_problem(entry: dict, s: object) -> str | None:
    """Why the 糸 starting at stroke `s` of `entry` cannot be changed by
    si_bottom (design §4.2-3, building it and the outline guard included),
    or None when it can. The reason starts with the rule's word. Never
    raises: malformed input gives a reason too."""
    try:
        return _si_problem(entry, s)
    except Exception as e:  # malformed input must give a reason, not raise
        return f"malformed entry: {type(e).__name__}: {e}"


def find_si_starts(entry: dict) -> list[int]:
    """Every stroke number `s` that passes si_shape_problem, ascending.
    Overlapping starts are not filtered out."""
    if not isinstance(entry, dict) or not isinstance(entry.get("strokes"), list):
        return []
    return [
        s
        for s in range(len(entry["strokes"]))
        if si_shape_problem(entry, s) is None
    ]


def si_bottom(char: str, entry: dict, op: dict) -> dict:
    """Return a new entry whose 糸 at op["start"] has its bottom dots L, M
    replaced by a centre stem and a left pie, ordered stem, pie, R (design
    §4.2). `entry` is not changed. A shape-rule failure and every
    ValueError, IndexError, KeyError, TypeError or ZeroDivisionError raised
    on the way become FixError("bad_si"); any other exception is an internal
    bug and propagates."""
    start = op.get("start") if isinstance(op, dict) else None
    try:
        problem = si_shape_problem(entry, start)
        if problem is not None:
            raise FixError("bad_si", f"{char} start {_si_repr(start)}: {problem}")
        return _si_build(entry, start)
    except (ValueError, IndexError, KeyError, TypeError, ZeroDivisionError) as e:
        raise FixError(
            "bad_si", f"{char} start {_si_repr(start)}: {type(e).__name__}: {e}"
        ) from e


def si_close_starts(starts: list) -> tuple[int, int] | None:
    """The first neighbouring pair (a, b) of the ascending 糸 `starts` that
    is less than SI_MIN_START_GAP apart (two 糸 that share a stroke), or
    None. The one start-gap rule: the fix builder and the board and approval
    tool (hanja_stroke_source_compare.py) call it too."""
    for a, b in zip(starts, starts[1:]):
        if b - a < SI_MIN_START_GAP:
            return a, b
    return None


def _si_starts_problem(ops: list) -> str | None:
    """Why the starts of the si_bottom ops in `ops` are not ints, strictly
    ascending and at least SI_MIN_START_GAP apart, or None."""
    starts = [
        op.get("start") if isinstance(op, dict) else None
        for op in ops
        if _op_type(op) == "si_bottom"
    ]
    if any(type(v) is not int for v in starts):
        return f"{_si_repr(starts)} are not all ints"
    for a, b in zip(starts, starts[1:]):
        if b <= a:
            return f"{_si_repr(starts)} are not strictly ascending"
        if si_close_starts([a, b]) is not None:
            return f"{_si_repr(starts)} are closer than {SI_MIN_START_GAP} strokes"
    return None


# --- add_dot: put the missing dot into a 者 ---------------------------------
#
# Design §4.3 (2-4). App coordinates (y grows downward). Strokes s..s+7 of a
# 者 without its dot are the short horizontal a, the vertical b, the long
# horizontal c, the pie d, the 日's left vertical e, its fold f and its
# horizontals g and h. The dot of a similar character that has one is moved to
# the 日's top right corner, scaled down when the gap above the 日 is smaller,
# and becomes stroke s+4 (after the pie, before the 日). Formulas are
# evaluated exactly as written in the design; numbers are rounded only when
# written. Standard library only, in this file, for the same reason as
# split_cao.

# Shape rule slopes: a horizontal has |dy| < ZHE_H_SLOPE * dx, a vertical
# |dx| < ZHE_V_SLOPE * dy; the pie spans at least ZHE_PIE_RATIO of c in x.
ZHE_H_SLOPE: float = 0.5
ZHE_V_SLOPE: float = 0.6
ZHE_PIE_RATIO: float = 0.5
# The dot is never scaled below this.
DOT_MIN_SCALE: float = 0.7
# The written dot must stay this far from every other outline.
DOT_MIN_GAP: float = 0.25


class ZheDot(NamedTuple):
    """A dot template: the outline and median of the dot stroke of a
    character that has the dot, its anchor (that character's 日 fold corner)
    and gap G (from its long horizontal down to the corner)."""

    path: str
    median: tuple[tuple[float, float], ...]
    anchor: tuple[float, float]
    gap: float


# Path and median: stroke 7 of 堵, 10 of 箸 and 10 of 緖 (from 0) of the pinned
# AnimCJK Ja (graphicsJa.txt, sha256 2bcd1c6d186e...) after _convert_entry.
# Anchor and G: the table of design §4.3-3.
ZHE_DOTS: dict[str, ZheDot] = {
    "堵": ZheDot(
        path=(
            "M 77.64 54.1 C 78.61 54.88 79.88 54.2 80.18 52.54 C 80.66 48.44 "
            "77.93 47.75 72.85 46.0 C 70.12 45.02 70.12 46.39 70.8 47.46 C "
            "71.88 49.02 75.29 52.34 77.64 54.1 Z"
        ),
        median=((71.19, 46.48), (79.0, 53.91)),
        anchor=(73.14, 58.3),
        gap=16.525189,
    ),
    "箸": ZheDot(
        path=(
            "M 65.33 57.62 C 68.95 60.94 69.53 58.3 69.53 57.23 C 69.43 54.0 "
            "68.26 53.32 63.38 51.86 C 58.69 50.49 58.98 52.25 59.57 52.83 C "
            "60.94 54.2 63.96 56.25 65.33 57.62 Z"
        ),
        median=((59.96, 52.15), (68.65, 58.69)),
        anchor=(62.21, 62.6),
        gap=14.243607,
    ),
    "緖": ZheDot(
        path=(
            "M 74.22 47.75 C 75.2 48.73 76.07 49.9 77.15 51.27 C 77.73 51.95 "
            "78.42 52.25 79.3 52.25 C 79.69 52.25 80.27 51.95 80.57 51.37 C "
            "80.96 50.68 80.96 49.41 80.57 47.95 C 80.18 46.39 77.83 45.21 "
            "74.02 44.14 C 73.24 43.95 72.75 43.85 72.46 43.95 C 72.17 44.04 "
            "71.97 44.43 72.07 45.21 C 72.07 45.8 72.95 46.48 74.22 47.75 Z"
        ),
        median=((72.75, 44.82), (78.32, 48.73), (79.3, 51.76)),
        anchor=(76.07, 56.64),
        gap=16.570687,
    ),
}


class _DotRule(Exception):
    """A rule that a dot op (add_dot, two_dots, open_ba, bar_dots) or
    lower_part cannot meet; the text is the reason."""


def _dot_delta(median: list) -> tuple:
    """(dx, dy) of a median: last point minus first."""
    return median[-1][0] - median[0][0], median[-1][1] - median[0][1]


def _zhe_problem(entry: dict, s: object) -> str | None:
    """zhe_shape_problem without the exception net: the rules of design
    §4.3-2 in their order."""
    if type(s) is not int:
        return f"start {_si_repr(s)} is not an int"
    strokes = entry["strokes"]
    medians = entry["medians"]
    if not isinstance(strokes, list):
        return "medians: strokes is not a list"
    if not isinstance(medians, list):
        return "medians: medians is not a list"
    if s < 0 or s + 8 > len(strokes):
        return f"start {_si_repr(s)} does not leave eight of {len(strokes)} strokes"
    if len(strokes) != len(medians):
        return f"medians: {len(strokes)} strokes but {len(medians)} medians"
    eight = medians[s:s + 8]
    for k, median in enumerate(eight, s):
        if not isinstance(median, list) or len(median) < 2:
            return f"points: stroke {k} median has fewer than 2 points"
        for point in median:
            if not (
                isinstance(point, (list, tuple))
                and len(point) == 2
                and all(type(v) in (int, float) and math.isfinite(v) for v in point)
            ):
                return f"numbers: stroke {k} has a point that is not two finite numbers"
    a, b, c, d, e, f, g, h = eight
    for name, k, median in (("a", 0, a), ("c", 2, c), ("g", 6, g), ("h", 7, h)):
        dx, dy = _dot_delta(median)
        if not (dx > 0 and abs(dy) < ZHE_H_SLOPE * dx):
            return f"horizontal: {name} (stroke {s + k}) is not a horizontal"
    for name, k, median in (("b", 1, b), ("e", 4, e)):
        dx, dy = _dot_delta(median)
        if not (dy > 0 and abs(dx) < ZHE_V_SLOPE * dy):
            return f"vertical: {name} (stroke {s + k}) is not a vertical"
    dx, dy = _dot_delta(d)
    if not (dx < 0 and dy > 0):
        return "pie direction: d does not go down to the left"
    dx, dy = _dot_delta(f)
    if not (dx > 0 and dy > 0):
        return "fold direction: f does not go right and down"
    c_dx = _dot_delta(c)[0]
    if not c_dx > _dot_delta(a)[0]:
        return "long horizontal: c is not longer than a"
    if not d[0][1] < c[0][1] < d[-1][1]:
        return "pie height: d does not cross the height of c's start"
    if not e[0][1] > c[0][1]:
        return "box top: e does not start below c"
    if not b[0][1] < a[0][1]:
        return "vertical top: b does not start above a"
    if not d[0][0] - d[-1][0] >= ZHE_PIE_RATIO * c_dx:
        return "pie length: d spans less than ZHE_PIE_RATIO of c in x"
    if not d[0][0] > b[0][0]:
        return "pie start: d does not start right of b"
    if not d[-1][0] < e[0][0]:
        return "pie end: d does not end left of e"
    return None


def zhe_shape_problem(entry: dict, s: object) -> str | None:
    """Why strokes s..s+7 of `entry` are not a 者 without its dot (design
    §4.3-2), or None when they are. The reason starts with the rule's word.
    Never raises: malformed input gives a reason too."""
    try:
        return _zhe_problem(entry, s)
    except Exception as e:  # malformed input must give a reason, not raise
        return f"malformed entry: {type(e).__name__}: {e}"


def find_dot_starts(entry: dict) -> list[int]:
    """Every stroke number `s` that passes zhe_shape_problem, ascending."""
    if not isinstance(entry, dict) or not isinstance(entry.get("medians"), list):
        return []
    return [
        s
        for s in range(len(entry["medians"]))
        if zhe_shape_problem(entry, s) is None
    ]


def _dot_corner(fold: list) -> tuple:
    """The fold's corner: of its points but the last, the one with the
    largest x - y (the first of equals)."""
    best = None
    for point in fold[:-1]:
        if best is None or point[0] - point[1] > best[0] - best[1]:
            best = point
    return best


def _dot_cover_y(horizontal: list, x: float) -> float | None:
    """y of the median `horizontal` at `x` on its first segment (p, q) with
    p.x <= x <= q.x (p.y when the two x are equal), or None."""
    for p, q in zip(horizontal, horizontal[1:]):
        if p[0] <= x <= q[0]:
            if p[0] == q[0]:
                return p[1]
            return p[1] + (x - p[0]) / (q[0] - p[0]) * (q[1] - p[1])
    return None


def _dot_build(entry: dict, s: int, dot: ZheDot) -> tuple[str, list]:
    """The written path and median of the dot for the 者 at `s` (design
    §4.3-3), without the outline guard. Raises _DotRule when the corner,
    gap or scale rule fails."""
    medians = entry["medians"]
    cx, cy_corner = _dot_corner(medians[s + 5])
    cy = _dot_cover_y(medians[s + 2], cx)
    if cy is None:
        raise _DotRule(f"cover: the long horizontal does not reach the corner x {cx!r}")
    gap = cy_corner - cy
    if not gap > 0:
        raise _DotRule(f"gap: {gap!r} is not positive")
    scale = min(1, gap / dot.gap)
    if scale < DOT_MIN_SCALE:
        raise _DotRule(f"scale: {scale!r} < DOT_MIN_SCALE")
    ax, ay = dot.anchor
    m = dot.median
    mid = (m[0][1] + m[-1][1]) / 2 - ay
    shift = mid / dot.gap * gap - mid * scale

    def move(x: float, y: float) -> tuple:
        return cx + (x - ax) * scale, cy_corner + shift + (y - ay) * scale

    return _move_template(dot.path, m, move)


def _move_template(path: str, median: object, move: Callable) -> tuple[str, list]:
    """The template outline `path` and `median` with every point (x, y)
    replaced by move(x, y), as written: path commands kept, path numbers
    via _split_number, median numbers via _si_round."""
    tokens: list = []
    pending: list = []
    for tok in _SPLIT_TOKEN.findall(path):
        if tok.isalpha():
            tokens.append(tok)
            continue
        pending.append(float(tok))
        if len(pending) == 2:
            x, y = move(*pending)
            tokens += [_split_number(float(x)), _split_number(float(y))]
            pending = []
    moved = [[_si_round(x), _si_round(y)] for x, y in (move(*p) for p in median)]
    return " ".join(tokens), moved


def _written_in_range(path: str, median: list) -> bool:
    """Whether every number of the written `path` and `median` is in [0, 100]."""
    numbers = [float(tok) for tok in _SPLIT_TOKEN.findall(path) if not tok.isalpha()]
    numbers += [v for point in median for v in point]
    return all(0 <= v <= 100 for v in numbers)


def _dot_flat_error(seg: list) -> float:
    """Largest distance of the two controls of `seg` from its chord segment
    (not the chord's line, so a control beyond either end counts)."""
    return max(_si_point_segment(c, seg[0], seg[3]) for c in (seg[1], seg[2]))


def _dot_flatten(seg: list, depth: int, out: list) -> None:
    if depth >= SI_FLAT_DEPTH or _dot_flat_error(seg) <= SI_FLAT_TOL:
        out.append(seg[3])
        return
    front, back = _subdivide(seg, 0.5)
    _dot_flatten(front, depth + 1, out)
    _dot_flatten(back, depth + 1, out)


def _dot_polyline(path: str) -> list[tuple[float, float]]:
    """The outline `path` as a polyline for the dot guard: as polyline, but a
    piece is flat only when its controls are within SI_FLAT_TOL of the chord
    segment, so a curve that doubles back beyond its ends is followed."""
    segs = _parse_cubics(path)
    if not segs:
        raise ValueError("outline has no segments")
    out: list = [segs[0][0]]
    for seg in segs:
        _dot_flatten(seg, 0, out)
    return out


def _inside_outline(point: tuple, line: list) -> bool:
    """Whether `point` is inside the closed polyline `line` (the last point
    joined to the first) by the non-zero rule, as the app fills a stroke:
    the edges crossing the horizontal ray right of `point` are counted +1
    going down and -1 going up, and the point is inside when the sum (the
    winding number) is not 0. A part of an outline that crosses itself is
    inside when it is wound more times one way round than the other."""
    x, y = point
    winding = 0
    for a, b in zip(line, line[1:] + line[:1]):
        if (a[1] > y) != (b[1] > y):
            cross_x = a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
            if x < cross_x:
                winding += 1 if b[1] > a[1] else -1
    return winding != 0


def _dot_clearance(
    path: str, strokes: list, min_gap: float, skip: int | None = None
) -> tuple[int, float | None] | None:
    """The first stroke i of `strokes` (but number `skip`) that the dot
    outline `path` is not clear of, read with _dot_polyline: (i, distance)
    when the outlines are closer than `min_gap`; (i, None) when they are
    apart but one lies inside the other (the dot's first vertex inside the
    stroke's outline or the stroke's first vertex inside the dot's, by the
    non-zero rule of _inside_outline). None when the dot is clear of every
    stroke."""
    line = _dot_polyline(path)
    for i, other in enumerate(strokes):
        if i == skip:
            continue
        other_line = _dot_polyline(other)
        gap = outline_distance(line, other_line)
        if gap < min_gap:
            return i, gap
        if _inside_outline(line[0], other_line) or _inside_outline(other_line[0], line):
            return i, None
    return None


def _dot_guard_problem(entry: dict, path: str, median: list) -> str | None:
    """Outline guard of design §4.3-4 on the written dot: every number of
    its path and median is in [0, 100], and its outline is at least
    DOT_MIN_GAP from every stroke of `entry` and neither inside the other
    (stage 2-5 design section 4, read with _dot_polyline)."""
    if not _written_in_range(path, median):
        return "range: a dot number is outside [0, 100]"
    close = _dot_clearance(path, entry["strokes"], DOT_MIN_GAP)
    if close is not None:
        i, gap = close
        if gap is None:
            return f"clearance: stroke {i} and the dot: one is inside the other"
        return f"clearance: stroke {i} is {gap!r} from the dot (< DOT_MIN_GAP)"
    return None


def _dot_op_result(
    reason: str, char: str, start: object, build: Callable[[], dict]
) -> dict:
    """build(), with a _DotRule and every ValueError, IndexError, KeyError,
    TypeError or ZeroDivisionError raised in it turned into
    FixError(reason, "<char> start <start>: ..."); any other exception is an
    internal bug and propagates."""
    try:
        return build()
    except _DotRule as e:
        raise FixError(reason, f"{char} start {_si_repr(start)}: {e}") from None
    except (ValueError, IndexError, KeyError, TypeError, ZeroDivisionError) as e:
        raise FixError(
            reason, f"{char} start {_si_repr(start)}: {type(e).__name__}: {e}"
        ) from e


def _add_dot(entry: dict, s: object, name: object) -> dict:
    problem = zhe_shape_problem(entry, s)
    if problem is not None:
        raise _DotRule(problem)
    dot = ZHE_DOTS.get(name) if isinstance(name, str) else None
    if dot is None:
        raise _DotRule(f"dot: no dot template {_si_repr(name)}")
    path, median = _dot_build(entry, s, dot)
    problem = _dot_guard_problem(entry, path, median)
    if problem is not None:
        raise _DotRule(problem)
    strokes = list(entry["strokes"])
    medians = copy.deepcopy(entry["medians"])
    strokes.insert(s + 4, path)
    medians.insert(s + 4, median)
    return {"strokes": strokes, "medians": medians}


def add_dot(char: str, entry: dict, op: dict) -> dict:
    """Return a new entry with the dot of template ZHE_DOTS[op["dot"]] put
    into the 者 at op["start"] as stroke start + 4 (design §4.3); the
    strokes from there on shift back by one, every stroke is kept as is and
    `entry` is not changed. A rule failure and every ValueError,
    IndexError, KeyError, TypeError or ZeroDivisionError raised on the way
    become FixError("bad_dot"); any other exception is an internal bug and
    propagates."""
    start = op.get("start") if isinstance(op, dict) else None
    name = op.get("dot") if isinstance(op, dict) else None
    return _dot_op_result("bad_dot", char, start, lambda: _add_dot(entry, start, name))


# --- two_dots (stage 2-5) -----------------------------------------------------
#
# 辶 written with one dot: strokes k, k+1, k+2 are the dot d, the bend z and
# the long tail t (their medians; dx, dy are last point minus first). The
# dot is replaced by the upper and lower dot of 過, moved so that CHAK_ANCHOR
# (過's bend start) lands on z's first median point and scaled by the op's
# scale about it; they become strokes k and k+1 (one stroke more). Formulas
# are evaluated exactly as written in the stage 2-5 design (part 1 of its
# plan document, sections 3 to 5); numbers are rounded only when written.
# Standard library only, in this file, for the same reason as split_cao.

# Shape rule: d is a small dot (0 < dx < CHAK_DOT_MAX, 0 < dy < CHAK_DOT_MAX);
# z has CHAK_BEND_MIN_POINTS points or more and 0 < dx < dy; t has
# CHAK_TAIL_MIN_POINTS points or more, dx >= CHAK_TAIL_MIN_DX and
# |dy| < CHAK_TAIL_SLOPE * dx; z ends less than CHAK_TAIL_DROP below t's
# start; d starts less than CHAK_DOT_REACH right of z's start. Stroke k-1
# is a second dot when it is small and its start is
# 0 < x - d.x < CHAK_PAIR_DX right of d's start and
# CHAK_PAIR_DY[0] < d.y - y < CHAK_PAIR_DY[1] above it.
CHAK_DOT_MAX: float = 20
CHAK_DOT_REACH: float = 20
CHAK_BEND_MIN_POINTS: int = 5
CHAK_TAIL_MIN_POINTS: int = 4
CHAK_TAIL_MIN_DX: float = 50
CHAK_TAIL_SLOPE: float = 0.25
CHAK_TAIL_DROP: float = 8
CHAK_PAIR_DX: float = 10
CHAK_PAIR_DY: tuple[float, float] = (5, 20)
# 過's bend start: the template point put on z's first median point.
CHAK_ANCHOR: tuple[float, float] = (9.67, 44.73)
# Each written dot must stay this far from every other outline (and neither
# may lie inside the other by the non-zero rule; see _dot_clearance).
CHAK_MIN_GAP: float = 1.0
# The op's scale is from this to 1.
CHAK_MIN_SCALE: float = 0.5


class ChakDot(NamedTuple):
    """A template stroke: its outline and median (a dot of the 辶 template,
    or one side of a BaPair)."""

    path: str
    median: tuple[tuple[float, float], ...]


# Upper and lower dot: strokes 9 and 10 (from 0) of 過 in the pinned AnimCJK
# Ko (graphicsKo.txt, sha256 7e703f34df54...) after _convert_entry, the same
# as shipped.
CHAK_DOTS: tuple[ChakDot, ChakDot] = (
    ChakDot(
        path=(
            "M 31.74 16.89 C 32.62 17.58 33.5 17.87 34.67 17.77 C 35.35 17.58 "
            "35.84 17.19 36.13 16.31 C 36.23 15.33 35.94 13.96 35.16 12.11 C "
            "34.38 10.45 31.05 9.08 25.49 8.5 C 24.41 8.3 23.63 8.4 23.34 8.69 "
            "C 22.95 8.79 22.85 9.38 23.14 10.25 C 23.44 10.94 24.71 11.62 "
            "26.46 12.99 C 29.98 15.62 29.98 15.62 31.74 16.89 Z"
        ),
        median=((23.44, 9.38), (31.93, 13.09), (35.25, 17.19)),
    ),
    ChakDot(
        path=(
            "M 25.59 30.57 C 26.46 31.25 27.34 31.54 28.52 31.45 C 29.2 31.25 "
            "29.69 30.86 29.98 29.98 C 30.08 29.0 29.79 27.64 29.0 25.78 C "
            "28.22 24.12 24.9 22.75 19.34 22.17 C 18.26 21.97 17.48 22.07 "
            "17.19 22.36 C 16.8 22.46 16.7 23.05 16.99 23.93 C 17.29 24.61 "
            "18.55 25.29 20.31 26.66 C 23.83 29.3 23.83 29.3 25.59 30.57 Z"
        ),
        median=((17.29, 23.05), (25.78, 26.76), (29.1, 30.86)),
    ),
)
_CHAK_DOT_NAMES = ("upper", "lower")
_CHAK_MEDIAN_RULE = "median to be 2 or more points of two finite numbers"


def _chak_median_ok(median: object) -> bool:
    """A median of 2 points or more, each two finite numbers (not bool)."""
    return (
        isinstance(median, (list, tuple))
        and len(median) >= 2
        and all(_is_point(p) for p in median)
    )


def _chak_small(median: list) -> bool:
    dx, dy = _dot_delta(median)
    return 0 < dx < CHAK_DOT_MAX and 0 < dy < CHAK_DOT_MAX


def _start_leaves_problem(
    entry: object, k: object, count: int, count_word: str
) -> str | None:
    """The start rules of two_dots, open_ba, lower_part, bar_dots and graft:
    k is an int, not negative, and leaves `count` strokes (`count_word` in
    the reason) when the strokes are a list (otherwise the shape rule
    fails)."""
    if type(k) is not int:
        return f"start {_si_repr(k)} is not an int"
    if k < 0:
        return f"start {_si_repr(k)} is negative"
    strokes = entry.get("strokes") if isinstance(entry, dict) else None
    if isinstance(strokes, list) and k + count > len(strokes):
        return (
            f"start {_si_repr(k)} does not leave {count_word} of {len(strokes)} "
            "strokes"
        )
    return None


def _stroke_lists_problem(strokes: object, medians: object) -> str | None:
    """The first shape rule of two_dots, open_ba, lower_part, bar_dots and
    graft: an entry's strokes and medians are lists of one length."""
    if not isinstance(strokes, list) or not isinstance(medians, list):
        return "shape needs strokes and medians that are lists"
    if len(strokes) != len(medians):
        return (
            f"shape needs a median per stroke ({len(strokes)} strokes, "
            f"{len(medians)} medians)"
        )
    return None


def _chak_start_problem(entry: object, k: object) -> str | None:
    """The start rules: k is an int, not negative, and leaves three
    strokes (when the strokes are a list; otherwise the shape rule fails)."""
    return _start_leaves_problem(entry, k, 3, "three")


def _chak_shape_problem(entry: dict, k: int) -> str | None:
    """The shape rules after the start rules, in the design's order."""
    strokes = entry["strokes"]
    medians = entry["medians"]
    problem = _stroke_lists_problem(strokes, medians)
    if problem is not None:
        return problem
    for i in (k, k + 1, k + 2):
        if not _chak_median_ok(medians[i]):
            return f"shape needs stroke {i}'s {_CHAK_MEDIAN_RULE}"
    d, z, t = medians[k], medians[k + 1], medians[k + 2]
    if not _chak_small(d):
        return f"shape needs a small dot at stroke {k}"
    if len(z) < CHAK_BEND_MIN_POINTS:
        return (
            "shape needs a bend of CHAK_BEND_MIN_POINTS points or more at stroke "
            f"{k + 1}"
        )
    z_dx, z_dy = _dot_delta(z)
    if not 0 < z_dx < z_dy:
        return "shape needs the bend to go right less than down"
    if len(t) < CHAK_TAIL_MIN_POINTS:
        return (
            "shape needs a tail of CHAK_TAIL_MIN_POINTS points or more at stroke "
            f"{k + 2}"
        )
    t_dx, t_dy = _dot_delta(t)
    if not t_dx >= CHAK_TAIL_MIN_DX:
        return "shape needs the tail to run CHAK_TAIL_MIN_DX or more to the right"
    if not abs(t_dy) < CHAK_TAIL_SLOPE * t_dx:
        return "shape needs the tail flatter than CHAK_TAIL_SLOPE"
    if not d[-1][1] < z[0][1]:
        return "shape needs the dot to end above the bend start"
    if not z[0][0] < d[-1][0]:
        return "shape needs the dot to end right of the bend start"
    if not d[0][0] < z[0][0] + CHAK_DOT_REACH:
        return (
            "shape needs the dot to start less than CHAK_DOT_REACH right of the "
            "bend start"
        )
    if not t[0][0] < z[-1][0]:
        return "shape needs the tail to start left of the bend end"
    if not z[-1][1] < t[0][1] + CHAK_TAIL_DROP:
        return (
            "shape needs the bend to end less than CHAK_TAIL_DROP below the tail start"
        )
    if k > 0:
        a = medians[k - 1]
        if not _chak_median_ok(a):
            return f"shape needs stroke {k - 1}'s {_CHAK_MEDIAN_RULE}"
        if (
            _chak_small(a)
            and 0 < a[0][0] - d[0][0] < CHAK_PAIR_DX
            and CHAK_PAIR_DY[0] < d[0][1] - a[0][1] < CHAK_PAIR_DY[1]
        ):
            return f"shape needs one dot, but strokes {k - 1} and {k} are two dots"
    return None


def one_dot_problem(entry: dict, k: object) -> str | None:
    """Why strokes k, k+1, k+2 of `entry` are not a 辶 with one dot (stage
    2-5 design section 3), or None when they are. The reason's first word
    is "start" or "shape". Never raises: malformed input gives a shape
    reason."""
    try:
        return _chak_start_problem(entry, k) or _chak_shape_problem(entry, k)
    except Exception as e:  # malformed input must give a reason, not raise
        return f"shape cannot read the entry: {type(e).__name__}: {e}"


def find_one_dot_starts(entry: dict) -> list[int]:
    """Every stroke number `k` that passes one_dot_problem, ascending."""
    if not isinstance(entry, dict) or not isinstance(entry.get("medians"), list):
        return []
    return [
        k
        for k in range(len(entry["medians"]))
        if one_dot_problem(entry, k) is None
    ]


def _chak_build(entry: dict, k: int, scale: float) -> list[tuple[str, list]]:
    """The written path and median of the upper and lower dot for the 辶 at
    `k` (stage 2-5 design section 4), without the guard."""
    zx, zy = entry["medians"][k + 1][0]
    ax, ay = CHAK_ANCHOR

    def move(x: float, y: float) -> tuple:
        return zx + (x - ax) * scale, zy + (y - ay) * scale

    return [_move_template(dot.path, dot.median, move) for dot in CHAK_DOTS]


def _written_strokes_problem(
    strokes: list,
    k: int,
    written: list[tuple[str, list]],
    names: tuple[str, ...],
    noun: str,
    min_gap: float,
    gap_name: str,
    added: int,
) -> str | None:
    """The guard of two_dots and open_ba on the strokes written at k, k+1,
    ... of `strokes` (`written`: their path and median, named `names`, each
    "the <name> <noun>" in a reason). First range: every number of each
    written stroke is in [0, 100]. Then gap, in the same order: each is at
    least `min_gap` (`gap_name` in the reason) from every other stroke of
    `strokes` and neither lies inside the other (_dot_clearance). A stroke
    after them is numbered as before the op, which added `added` strokes."""
    for name, (path, median) in zip(names, written):
        if not _written_in_range(path, median):
            return f"range of the {name} {noun} leaves [0, 100]"
    for i, name in enumerate(names):
        close = _dot_clearance(strokes[k + i], strokes, min_gap, k + i)
        if close is not None:
            j, gap = close
            if k <= j < k + len(names):
                other = f"the {names[j - k]} {noun}"
            else:
                other = f"stroke {j if j < k else j - added}"
            if gap is None:
                return (
                    f"gap from the {name} {noun} to {other} is none: one is inside "
                    "the other"
                )
            return f"gap from the {name} {noun} to {other} is {gap!r} (< {gap_name})"
    return None


def _two_dots(entry: dict, k: object, scale: object) -> dict:
    problem = _chak_start_problem(entry, k)
    if problem is not None:
        raise _DotRule(problem)
    if type(scale) not in (int, float):
        raise _DotRule(f"scale {_si_repr(scale)} is not a number")
    if not CHAK_MIN_SCALE <= scale <= 1:
        raise _DotRule(f"scale {_si_repr(scale)} is not from CHAK_MIN_SCALE to 1")
    problem = one_dot_problem(entry, k)
    if problem is not None:
        raise _DotRule(problem)
    dots = _chak_build(entry, k, scale)
    strokes = list(entry["strokes"])
    medians = copy.deepcopy(entry["medians"])
    strokes[k:k + 1] = [path for path, _ in dots]
    medians[k:k + 1] = [median for _, median in dots]
    problem = _written_strokes_problem(
        strokes, k, dots, _CHAK_DOT_NAMES, "dot", CHAK_MIN_GAP, "CHAK_MIN_GAP", 1
    )
    if problem is not None:
        raise _DotRule(problem)
    return {"strokes": strokes, "medians": medians}


def two_dots(char: str, entry: dict, op: dict) -> dict:
    """Return a new entry with the one dot of the 辶 at op["start"] replaced
    by the two dots of 過 (CHAK_DOTS) scaled by op["scale"] (stage 2-5
    design sections 3 to 5); the strokes after it shift back by one, every
    other stroke is kept as is and `entry` is not changed. Checks, in order:
    start, scale, shape (one_dot_problem), range, gap; the reason's first
    word names the check, and a stroke in a gap reason is numbered as in
    `entry`. A rule failure and every ValueError, IndexError, KeyError,
    TypeError or ZeroDivisionError raised on the way become
    FixError("bad_two_dots"); any other exception is an internal bug and
    propagates."""
    start = op.get("start") if isinstance(op, dict) else None
    scale = op.get("scale") if isinstance(op, dict) else None
    return _dot_op_result(
        "bad_two_dots", char, start, lambda: _two_dots(entry, start, scale)
    )


# --- open_ba (stage 2-6) ------------------------------------------------------
#
# 八 written as two dots leaning inward (丷): strokes k, k+1 are the left
# stroke a and the right stroke b (their medians; dx, dy are last point minus
# first). They are replaced by the two strokes of 八 of a template character
# (BA_PAIRS[form]), moved so that the first point of the template's left
# median lands on the op's `at` and scaled by the op's scale about it; the
# stroke count stays. The template, scale and `at` are written in the op (they
# were picked for the room beside the other strokes, not by a rule). Formulas
# are evaluated exactly as written in the stage 2-6 design (part 1 of its plan
# document, sections 3 to 5); numbers are rounded only when written. Standard
# library only, in this file, for the same reason as split_cao.

# Shape rule: a goes right and down, each 0 < d < BA_LEFT_MAX; b goes left
# (-BA_RIGHT_DX < dx < 0) and down (0 < dy < BA_RIGHT_DY); the two ends meet:
# b's end is 0 < x < BA_TAIL_DX right of a's end and less than BA_TAIL_DY
# above or below it.
BA_LEFT_MAX: float = 15
BA_RIGHT_DX: float = 15
BA_RIGHT_DY: float = 25
BA_TAIL_DX: float = 25
BA_TAIL_DY: float = 8
# The op's scale is from BA_MIN_SCALE to BA_MAX_SCALE.
BA_MIN_SCALE: float = 0.5
BA_MAX_SCALE: float = 1.5
# Each written stroke must stay this far from every other outline (and
# neither may lie inside the other by the non-zero rule; see _dot_clearance).
BA_MIN_GAP: float = 1.0


class BaPair(NamedTuple):
    """The two strokes of 八 of a template character: left and right."""

    left: ChakDot
    right: ChakDot


# The two strokes of 八 (stroke numbers from 0 in brackets) after
# _convert_entry, the same as shipped: 閱 (8, 9) of the pinned AnimCJK ZhHant
# (graphicsZhHant.txt, sha256 0ef2ff93d3b9...), 勝 (4, 5), 半 (0, 1) and 平
# (1, 2) of the pinned AnimCJK Ko (graphicsKo.txt, sha256 7e703f34df54...),
# and 增 (3, 4) of the pinned AnimCJK Ja (graphicsJa.txt, sha256
# 2bcd1c6d186e...; stage 2-7). The template point moved to the op's `at` is
# left.median[0].
BA_PAIRS: dict[str, BaPair] = {
    "閱": BaPair(
        left=ChakDot(
            path=(
                "M 43.65 36.43 C 42.87 40.14 38.96 43.46 34.67 47.27 C 31.15 "
                "50.29 33.4 50.1 35.64 48.83 C 40.62 46.09 44.14 43.95 48.05 "
                "41.11 C 49.51 40.04 48.54 38.87 47.56 37.6 C 46.58 36.33 44.14 "
                "34.28 43.65 36.43 Z"
            ),
            median=((44.63, 36.04), (45.61, 39.75), (33.59, 49.12)),
        ),
        right=ChakDot(
            path=(
                "M 52.25 37.7 C 56.45 41.89 61.23 45.7 62.79 47.07 C 64.26 "
                "48.44 66.6 48.54 65.72 43.85 C 65.23 41.6 62.79 39.65 53.91 "
                "36.33 C 51.76 35.55 50.29 35.84 52.25 37.7 Z"
            ),
            median=((52.15, 36.62), (62.89, 43.65), (64.84, 47.27)),
        ),
    ),
    "勝": BaPair(
        left=ChakDot(
            path=(
                "M 46.0 19.53 C 45.12 21.39 43.65 23.73 41.6 26.66 C 41.21 "
                "27.05 41.21 27.44 41.6 27.83 C 41.99 27.93 42.38 27.83 42.87 "
                "27.54 C 47.17 24.32 50.39 22.17 52.54 21.0 C 53.52 20.7 53.81 "
                "20.21 53.61 19.63 C 53.22 18.65 52.44 17.68 51.27 16.7 C 50.2 "
                "15.82 48.93 15.23 47.66 15.23 C 46.78 15.23 46.39 15.82 46.48 "
                "16.99 C 46.68 17.77 46.48 18.55 46.0 19.53 Z"
            ),
            median=((47.27, 15.72), (49.8, 19.82), (42.09, 27.25)),
        ),
        right=ChakDot(
            path=(
                "M 67.29 15.53 C 69.43 18.95 71.19 21.09 72.75 21.78 C 73.54 "
                "22.07 74.32 21.88 75.0 21.09 C 75.39 20.41 75.59 19.53 75.59 "
                "18.55 C 75.2 16.02 72.95 13.87 68.85 12.3 C 67.87 11.91 67.19 "
                "11.72 66.6 11.91 C 66.21 12.01 66.02 12.4 66.02 13.09 C 66.02 "
                "13.77 66.41 14.65 67.29 15.53 Z"
            ),
            median=((66.7, 12.79), (74.02, 21.48)),
        ),
    ),
    "半": BaPair(
        left=ChakDot(
            path=(
                "M 23.14 32.23 C 22.36 33.4 22.85 34.28 24.02 33.59 C 30.86 "
                "28.71 33.98 25.78 38.18 22.95 C 39.55 21.88 39.84 20.9 38.96 "
                "19.82 C 37.89 18.46 36.62 17.58 34.67 16.8 C 32.71 15.92 31.54 "
                "15.62 30.57 16.02 C 29.59 16.11 29.59 16.7 29.79 17.68 C 30.18 "
                "22.95 25.2 28.61 23.14 32.23 Z"
            ),
            median=((30.47, 16.89), (34.28, 21.68), (23.34, 33.11)),
        ),
        right=ChakDot(
            path=(
                "M 65.62 18.95 C 67.29 20.51 69.34 23.14 71.09 25.2 C 71.88 "
                "26.07 72.85 26.66 74.02 26.66 C 74.8 26.66 75.39 26.17 75.78 "
                "25.29 C 76.17 24.32 76.46 22.75 75.98 20.7 C 75.68 19.43 74.22 "
                "17.29 72.17 16.31 C 67.48 14.06 64.06 13.38 63.18 13.77 C 62.7 "
                "13.96 62.5 14.55 62.7 15.43 C 62.79 16.21 63.87 17.29 65.62 "
                "18.95 Z"
            ),
            median=((63.09, 14.75), (70.8, 19.43), (74.9, 25.98)),
        ),
    ),
    "平": BaPair(
        left=ChakDot(
            path=(
                "M 29.69 28.22 C 28.61 30.08 25.88 33.98 21.68 40.14 C 20.9 "
                "41.21 21.39 42.09 22.46 41.41 C 30.37 35.94 35.16 31.54 38.57 "
                "29.59 C 39.94 28.71 40.23 27.64 39.45 26.66 C 38.48 25.29 36.91 "
                "24.51 35.16 23.63 C 33.4 22.75 32.23 22.46 31.35 22.75 C 30.47 "
                "22.95 30.27 23.34 30.57 24.41 C 30.86 25.49 30.37 26.86 29.69 "
                "28.22 Z"
            ),
            median=((31.15, 23.24), (34.47, 28.52), (21.97, 40.82)),
        ),
        right=ChakDot(
            path=(
                "M 63.48 25.68 C 65.14 27.64 67.68 31.05 69.53 33.69 C 70.12 "
                "34.67 70.9 35.25 72.07 35.45 C 72.56 35.45 73.93 35.16 74.51 "
                "34.47 C 75.0 33.59 75.1 32.03 75.0 30.08 C 74.9 28.52 73.93 "
                "26.95 71.97 25.59 C 67.29 22.36 63.38 20.12 62.5 20.41 C 62.01 "
                "20.51 61.23 21.09 61.23 21.97 C 61.23 22.75 62.01 23.83 63.48 "
                "25.68 Z"
            ),
            median=((61.91, 21.29), (70.7, 29.1), (73.14, 34.96)),
        ),
    ),
    "增": BaPair(
        left=ChakDot(
            path=(
                "M 48.83 9.57 C 48.83 14.94 43.85 19.43 36.52 26.56 C 36.04 "
                "26.95 36.91 27.64 37.7 27.34 C 45.02 23.34 50.29 19.14 54.79 "
                "15.23 C 57.32 13.09 58.4 12.01 57.42 10.84 C 55.96 9.08 53.52 "
                "7.32 51.95 6.84 C 49.8 6.15 48.73 6.84 48.83 9.57 Z"
            ),
            median=((49.9, 7.32), (52.73, 12.7), (37.4, 26.56)),
        ),
        right=ChakDot(
            path=(
                "M 61.72 6.15 C 60.35 5.96 59.86 6.64 60.64 7.13 C 61.43 7.62 "
                "62.11 8.01 62.89 8.59 C 66.7 11.23 69.82 14.06 72.85 17.87 C "
                "73.73 18.95 74.51 20.41 75.78 21.48 C 77.34 22.85 79.88 22.75 "
                "81.84 22.56 C 83.69 22.36 85.64 22.17 87.4 21.29 C 89.36 20.12 "
                "87.11 19.04 85.84 18.65 C 80.66 16.7 77.44 15.04 73.83 12.4 C "
                "70.7 9.96 67.48 7.32 63.77 6.45 C 62.89 6.25 62.3 6.15 61.72 "
                "6.15 Z"
            ),
            median=((60.84, 6.54), (77.83, 18.85), (87.6, 20.61)),
        ),
    ),
}
_BA_SIDE_NAMES = ("left", "right")


def _ba_start_problem(entry: object, k: object) -> str | None:
    """The start rules: k is an int, not negative, and leaves two strokes
    (when the strokes are a list; otherwise the shape rule fails)."""
    return _start_leaves_problem(entry, k, 2, "two")


def _ba_shape_problem(entry: dict, k: int) -> str | None:
    """The shape rules after the start rules, in the design's order."""
    strokes = entry["strokes"]
    medians = entry["medians"]
    problem = _stroke_lists_problem(strokes, medians)
    if problem is not None:
        return problem
    for i in (k, k + 1):
        if not _chak_median_ok(medians[i]):
            return f"shape needs stroke {i}'s {_CHAK_MEDIAN_RULE}"
    a, b = medians[k], medians[k + 1]
    a_dx, a_dy = _dot_delta(a)
    b_dx, b_dy = _dot_delta(b)
    if not 0 < a_dx < BA_LEFT_MAX:
        return f"shape needs the left stroke {k} to go right less than BA_LEFT_MAX"
    if not 0 < a_dy < BA_LEFT_MAX:
        return f"shape needs the left stroke {k} to go down less than BA_LEFT_MAX"
    if not -BA_RIGHT_DX < b_dx < 0:
        return (
            f"shape needs the right stroke {k + 1} to go left less than BA_RIGHT_DX"
        )
    if not 0 < b_dy < BA_RIGHT_DY:
        return (
            f"shape needs the right stroke {k + 1} to go down less than BA_RIGHT_DY"
        )
    if not 0 < b[-1][0] - a[-1][0] < BA_TAIL_DX:
        return (
            "shape needs the right stroke to end less than BA_TAIL_DX right of the "
            "left stroke's end"
        )
    if not abs(b[-1][1] - a[-1][1]) < BA_TAIL_DY:
        return (
            "shape needs the two ends less than BA_TAIL_DY above or below each other"
        )
    return None


def inward_pair_problem(entry: dict, k: object) -> str | None:
    """Why strokes k, k+1 of `entry` are not two dots leaning inward (stage
    2-6 design section 3), or None when they are. The reason's first word is
    "start" or "shape". Never raises: malformed input gives a shape reason.
    The rule only checks the place: a 丷 that is right as it is (前) passes
    too, and a 八 does not, so open_ba cannot be applied twice."""
    try:
        return _ba_start_problem(entry, k) or _ba_shape_problem(entry, k)
    except Exception as e:  # malformed input must give a reason, not raise
        return f"shape cannot read the entry: {type(e).__name__}: {e}"


def _ba_op_problem(form: object, scale: object, at: object) -> str | None:
    """The form, scale and at rules of the op, in that order."""
    if not isinstance(form, str) or form not in BA_PAIRS:
        return f"form {_si_repr(form)} is not one of {' '.join(BA_PAIRS)}"
    return _ba_scale_at_problem(scale, at)


def _ba_scale_at_problem(scale: object, at: object) -> str | None:
    """The scale and at rules of open_ba and bar_dots, in that order."""
    if type(scale) not in (int, float):
        return f"scale {_si_repr(scale)} is not a number"
    if not BA_MIN_SCALE <= scale <= BA_MAX_SCALE:  # NaN fails here
        return f"scale {_si_repr(scale)} is not from BA_MIN_SCALE to BA_MAX_SCALE"
    return _ba_at_problem(at)


def _ba_at_problem(at: object) -> str | None:
    """The at rule of open_ba, bar_dots and graft."""
    if not isinstance(at, list) or len(at) != 2:
        return f"at {_si_repr(at)} is not a list of two numbers"
    # In [0, 100] also means finite (NaN and infinities fail).
    if not all(type(v) in (int, float) and 0 <= v <= 100 for v in at):
        return f"at {_si_repr(at)} is not two numbers from 0 to 100"
    return None


def _ba_build(form: str, scale: float, at: list) -> list[tuple[str, list]]:
    """The written path and median of the left and right stroke: every point
    (x, y) of BA_PAIRS[form] moved to (at.x + (x - X) * scale,
    at.y + (y - Y) * scale), (X, Y) the template's left median's first point
    (stage 2-6 design section 4), without the guard."""
    return _pair_build(BA_PAIRS[form], scale, at)


def _pair_build(pair: BaPair, scale: float, at: list) -> list[tuple[str, list]]:
    """The written path and median of the two strokes of `pair`, every point
    (x, y) moved to (at.x + (x - X) * scale, at.y + (y - Y) * scale), (X, Y)
    the first point of the left stroke's median; open_ba and bar_dots."""
    base_x, base_y = pair.left.median[0]
    at_x, at_y = at

    def move(x: float, y: float) -> tuple:
        return at_x + (x - base_x) * scale, at_y + (y - base_y) * scale

    return [_move_template(stroke.path, stroke.median, move) for stroke in pair]


def _open_ba(entry: dict, k: object, form: object, scale: object, at: object) -> dict:
    problem = (
        _ba_start_problem(entry, k)
        or _ba_op_problem(form, scale, at)
        or inward_pair_problem(entry, k)
    )
    if problem is not None:
        raise _DotRule(problem)
    written = _ba_build(form, scale, at)
    strokes = list(entry["strokes"])
    medians = copy.deepcopy(entry["medians"])
    strokes[k:k + 2] = [path for path, _ in written]
    medians[k:k + 2] = [median for _, median in written]
    problem = _written_strokes_problem(
        strokes, k, written, _BA_SIDE_NAMES, "stroke", BA_MIN_GAP, "BA_MIN_GAP", 0
    )
    if problem is not None:
        raise _DotRule(problem)
    return {"strokes": strokes, "medians": medians}


def open_ba(char: str, entry: dict, op: dict) -> dict:
    """Return a new entry with the two dots leaning inward at op["start"]
    replaced by the two strokes of 八 of BA_PAIRS[op["form"]], scaled by
    op["scale"] and placed at op["at"] (stage 2-6 design sections 3 to 5);
    the stroke count stays, every other stroke is kept as is and `entry` is
    not changed. Checks, in order: start, form, scale, at, shape
    (inward_pair_problem), range, gap; the reason's first word names the
    check. A rule failure and every ValueError, IndexError, KeyError,
    TypeError or ZeroDivisionError raised on the way become
    FixError("bad_open_ba"); any other exception is an internal bug and
    propagates."""
    start = op.get("start") if isinstance(op, dict) else None
    form = op.get("form") if isinstance(op, dict) else None
    scale = op.get("scale") if isinstance(op, dict) else None
    at = op.get("at") if isinstance(op, dict) else None
    return _dot_op_result(
        "bad_open_ba", char, start, lambda: _open_ba(entry, start, form, scale, at)
    )


# --- lower_part (stage 2-6) ---------------------------------------------------
#
# Where a 八 has too little room above the strokes under it (尊 遵 廉 兼), those
# strokes are squeezed down a little first: strokes a..b (both ends included)
# have every point (x, y) of their outline and median moved to
# (x, B - (B - y) * S), B the largest y written in their paths and medians
# before the move, so the bottom stays and the higher a point the further it
# comes down. The table puts it just before the character's open_ba. The
# formula is evaluated exactly as written in the stage 2-6 design (part 1 of
# its plan document, section 4-2); numbers are rounded only when written.

# The op's scale is from LOWER_MIN_SCALE to less than 1. The lowered strokes
# must stay BA_MIN_GAP from every stroke that is not lowered, unless the two
# were already closer than that before the move and the move took them
# farther apart (stage 2-7: 層's stroke 5 touches its stroke 2 in the source).
LOWER_MIN_SCALE: float = 0.85


def _end_problem(entry: object, a: int, b: object, verb: str) -> str | None:
    """The end rules of lower_part and graft: b is an int, not before a, a
    stroke, and a..b is not every stroke (one stroke has to stay; `verb` says
    in the reason what the op does to a..b); the count rules only when the
    strokes are a list (otherwise the shape rule fails)."""
    if type(b) is not int:
        return f"end {_si_repr(b)} is not an int"
    if b < a:
        return f"end {_si_repr(b)} is before start {_si_repr(a)}"
    strokes = entry.get("strokes") if isinstance(entry, dict) else None
    if isinstance(strokes, list):
        if b >= len(strokes):
            return f"end {_si_repr(b)} is not one of the {len(strokes)} strokes"
        if a == 0 and b == len(strokes) - 1:
            return f"end {_si_repr(b)} with start 0 {verb} every stroke"
    return None


def _lower_scale_problem(scale: object) -> str | None:
    if type(scale) not in (int, float):
        return f"scale {_si_repr(scale)} is not a number"
    if not LOWER_MIN_SCALE <= scale < 1:  # NaN fails here
        return f"scale {_si_repr(scale)} is not from LOWER_MIN_SCALE to less than 1"
    return None


def _path_numbers(path: str) -> list[float]:
    """Every number written in `path`, in order, read as _move_template
    reads them."""
    return [float(tok) for tok in _SPLIT_TOKEN.findall(path) if not tok.isalpha()]


def _lower_shape_problem(entry: object, a: int, b: int) -> str | None:
    """The shape rules after the start, end and scale rules: a median per
    stroke, and each lowered stroke's median 2 or more points of two finite
    numbers and its path a string with an even count of numbers that
    _dot_polyline can read. Never raises: malformed input gives a shape
    reason."""
    try:
        strokes = entry["strokes"]
        medians = entry["medians"]
        problem = _stroke_lists_problem(strokes, medians)
        if problem is not None:
            return problem
        for i in range(a, b + 1):
            if not _chak_median_ok(medians[i]):
                return f"shape needs stroke {i}'s {_CHAK_MEDIAN_RULE}"
            path = strokes[i]
            if not isinstance(path, str):
                return f"shape needs stroke {i}'s path to be a string"
            if len(_path_numbers(path)) % 2:
                return f"shape needs stroke {i}'s path to have an even count of numbers"
            try:
                _dot_polyline(path)
            except Exception as e:  # an unreadable outline is a shape failure
                return f"shape cannot read stroke {i}'s path: {type(e).__name__}: {e}"
    except Exception as e:  # malformed input must give a reason, not raise
        return f"shape cannot read the entry: {type(e).__name__}: {e}"
    return None


def _lower_build(entry: dict, a: int, b: int, scale: float) -> list[tuple[str, list]]:
    """The written path and median of strokes a..b with every point (x, y)
    moved to (x, B - (B - y) * scale), B the largest y written in their paths
    and medians (stage 2-6 design section 4-2), without the guard."""
    ys: list = []
    for i in range(a, b + 1):
        ys += _path_numbers(entry["strokes"][i])[1::2]
        ys += [point[1] for point in entry["medians"][i]]
    bottom = max(ys)

    def move(x: float, y: float) -> tuple:
        return x, bottom - (bottom - y) * scale

    return [
        _move_template(entry["strokes"][i], entry["medians"][i], move)
        for i in range(a, b + 1)
    ]


def _lower_guard_problem(
    strokes: list, medians: list, a: int, b: int, before: list
) -> str | None:
    """The guard on the lowered strokes a..b of `strokes` and `medians`
    (`before`: the strokes before the move). First range: every number of
    each lowered stroke (path and median) is in [0, 100]. Then gap, pair by
    pair in the order of the lowered strokes and, for each, of the strokes
    not lowered (before and after them): the gap (read with _dot_polyline,
    as _dot_clearance reads it), then cover (neither lies inside the other,
    as in _dot_clearance). A gap under BA_MIN_GAP passes only when the two
    strokes were already closer than BA_MIN_GAP before the move and the move
    took them farther apart (stage 2-7 design section 4-2; the gaps are
    compared as measured, not rounded); cover is still seen for that pair,
    and the pairs after it are seen too. The lowered strokes are not
    measured against each other."""
    lowered = range(a, b + 1)
    for i in lowered:
        if not _written_in_range(strokes[i], medians[i]):
            return f"range of the lowered stroke {i} leaves [0, 100]"
    kept = [j for j in range(len(strokes)) if j < a or j > b]
    kept_lines: dict = {}
    for i in lowered:
        line = _dot_polyline(strokes[i])
        before_line = None
        for j in kept:
            if j not in kept_lines:
                kept_lines[j] = _dot_polyline(strokes[j])
            other = kept_lines[j]
            gap = outline_distance(line, other)
            if gap < BA_MIN_GAP:
                if before_line is None:
                    before_line = _dot_polyline(before[i])
                was = outline_distance(before_line, other)
                if not (was < BA_MIN_GAP and gap > was):
                    return (
                        f"gap from the lowered stroke {i} to stroke {j} is {gap!r} "
                        "(< BA_MIN_GAP)"
                    )
            if _inside_outline(line[0], other) or _inside_outline(other[0], line):
                return (
                    f"gap from the lowered stroke {i} to stroke {j} is none: "
                    "one is inside the other"
                )
    return None


def _lower_part(entry: dict, a: object, b: object, scale: object) -> dict:
    problem = (
        _start_leaves_problem(entry, a, 1, "one")
        or _end_problem(entry, a, b, "lowers")
        or _lower_scale_problem(scale)
        or _lower_shape_problem(entry, a, b)
    )
    if problem is not None:
        raise _DotRule(problem)
    written = _lower_build(entry, a, b, scale)
    strokes = list(entry["strokes"])
    medians = copy.deepcopy(entry["medians"])
    strokes[a:b + 1] = [path for path, _ in written]
    medians[a:b + 1] = [median for _, median in written]
    problem = _lower_guard_problem(strokes, medians, a, b, entry["strokes"])
    if problem is not None:
        raise _DotRule(problem)
    return {"strokes": strokes, "medians": medians}


def lower_part(char: str, entry: dict, op: dict) -> dict:
    """Return a new entry with strokes op["start"]..op["end"] (both ends
    included) lowered: every point (x, y) of their outlines and medians
    moved to (x, B - (B - y) * op["scale"]), B the largest y written in them
    (stage 2-6 design sections 4-2 and 5); x and the bottom stay, the stroke
    count stays, every other stroke is kept as is and `entry` is not changed.
    Checks, in order: start, end, scale, shape, range, gap; the reason's
    first word names the check. A rule failure and every ValueError,
    IndexError, KeyError, TypeError or ZeroDivisionError raised on the way
    become FixError("bad_lower_part"); any other exception is an internal
    bug and propagates."""
    start = op.get("start") if isinstance(op, dict) else None
    end = op.get("end") if isinstance(op, dict) else None
    scale = op.get("scale") if isinstance(op, dict) else None
    return _dot_op_result(
        "bad_lower_part", char, start, lambda: _lower_part(entry, start, end, scale)
    )


# --- bar_dots (stage 2-7) -----------------------------------------------------
#
# Where 曾 is drawn with a 十 in its box (層 僧 憎 贈), the bar across the
# short vertical (stroke h; stroke h-1 is the vertical) is replaced by the
# two dots of 增 (BAR_DOTS): the left dot, then the right dot, so the strokes
# after it shift back by one. The dots are moved so that the first point of
# the left dot's median lands on the op's `at` and scaled by the op's scale
# about it: the move, the scale and `at` rules and the guard are open_ba's.
# There is one template, so the op has no form. Formulas are evaluated
# exactly as written in the stage 2-7 design (part 1 of its plan document,
# sections 3 to 5); numbers are rounded only when written.

# Shape rule (v the median of stroke h-1, b of stroke h; dx, dy are last point
# minus first): v goes down a little, |dx| < BAR_STEM_DX and BAR_STEM_DY_MIN <
# dy < BAR_STEM_DY_MAX; b goes right, BAR_DX_MIN < dx < BAR_DX_MAX and
# |dy| < BAR_DY; and they cross: every x of v is between b's first and last
# x, every y of b between v's first and last y.
BAR_STEM_DX: float = 5
BAR_STEM_DY_MIN: float = 10
BAR_STEM_DY_MAX: float = 25
BAR_DX_MIN: float = 15
BAR_DX_MAX: float = 30
BAR_DY: float = 5

# The two dots in the box of 增 (8, 9; stroke numbers from 0) of the pinned
# AnimCJK Ja (graphicsJa.txt, sha256 2bcd1c6d186e...) after _convert_entry,
# the same as shipped. The template point moved to the op's `at` is
# left.median[0].
BAR_DOTS: BaPair = BaPair(
    left=ChakDot(
        path=(
            "M 49.12 38.77 C 51.66 42.58 52.93 44.82 54.3 45.02 C 54.79 45.02 "
            "55.66 44.73 56.05 43.75 C 56.25 43.07 56.05 42.09 55.57 41.02 C "
            "54.49 38.96 52.64 37.5 49.61 36.72 C 49.02 36.52 48.83 36.72 48.73 "
            "37.4 C 48.63 37.79 48.73 38.18 49.12 38.77 Z"
        ),
        median=((49.22, 37.4), (55.27, 44.14)),
    ),
    right=ChakDot(
        path=(
            "M 69.24 35.45 C 68.26 37.21 66.99 39.45 64.94 42.29 C 64.55 42.58 "
            "64.45 43.16 64.94 43.46 C 65.23 43.55 65.72 43.36 66.11 43.16 C "
            "70.41 40.14 72.85 37.89 75.0 37.01 C 75.88 36.52 76.27 36.33 76.07 "
            "35.74 C 75.78 34.86 75.0 33.98 74.02 33.11 C 72.85 32.13 71.88 "
            "31.54 70.7 31.54 C 69.92 31.54 69.53 32.03 69.73 33.11 C 69.73 "
            "33.59 69.73 34.47 69.24 35.45 Z"
        ),
        median=((70.7, 31.84), (72.56, 35.74), (65.33, 42.58)),
    ),
)


def _bar_start_problem(entry: object, h: object) -> str | None:
    """The start rules: h is an int, 1 or more (stroke h-1 is the vertical),
    and leaves one stroke, the bar (when the strokes are a list; otherwise
    the shape rule fails)."""
    problem = _start_leaves_problem(entry, h, 1, "one")
    if problem is None and h < 1:
        return f"start {_si_repr(h)} leaves no vertical before it"
    return problem


def _bar_shape_problem(entry: dict, h: int) -> str | None:
    """The shape rules after the start rules, in the design's order."""
    strokes = entry["strokes"]
    medians = entry["medians"]
    problem = _stroke_lists_problem(strokes, medians)
    if problem is not None:
        return problem
    for i in (h - 1, h):
        if not _chak_median_ok(medians[i]):
            return f"shape needs stroke {i}'s {_CHAK_MEDIAN_RULE}"
    v, b = medians[h - 1], medians[h]
    v_dx, v_dy = _dot_delta(v)
    b_dx, b_dy = _dot_delta(b)
    if not abs(v_dx) < BAR_STEM_DX:
        return (
            f"shape needs the vertical stroke {h - 1} to go left or right less "
            "than BAR_STEM_DX"
        )
    if not BAR_STEM_DY_MIN < v_dy:
        return (
            f"shape needs the vertical stroke {h - 1} to go down more than "
            "BAR_STEM_DY_MIN"
        )
    if not v_dy < BAR_STEM_DY_MAX:
        return (
            f"shape needs the vertical stroke {h - 1} to go down less than "
            "BAR_STEM_DY_MAX"
        )
    if not BAR_DX_MIN < b_dx:
        return f"shape needs the bar {h} to go right more than BAR_DX_MIN"
    if not b_dx < BAR_DX_MAX:
        return f"shape needs the bar {h} to go right less than BAR_DX_MAX"
    if not abs(b_dy) < BAR_DY:
        return f"shape needs the bar {h} to go up or down less than BAR_DY"
    if not all(b[0][0] < p[0] < b[-1][0] for p in v):
        return "shape needs the vertical stroke between the ends of the bar"
    if not all(v[0][1] < p[1] < v[-1][1] for p in b):
        return "shape needs the bar between the ends of the vertical stroke"
    return None


def crossed_bar_problem(entry: dict, h: object) -> str | None:
    """Why stroke h of `entry` is not a bar across the short vertical h-1
    (stage 2-7 design section 3), or None when it is. The reason's first
    word is "start" or "shape". Never raises: malformed input gives a shape
    reason. The rule only checks the place: a 十 that is right as it is (胃,
    異, 留) passes too, so the op table, not the rule, picks the characters;
    a dot does not pass, so bar_dots cannot be applied twice."""
    try:
        return _bar_start_problem(entry, h) or _bar_shape_problem(entry, h)
    except Exception as e:  # malformed input must give a reason, not raise
        return f"shape cannot read the entry: {type(e).__name__}: {e}"


def _bar_build(scale: float, at: list) -> list[tuple[str, list]]:
    """The written path and median of the left and right dot: every point
    (x, y) of BAR_DOTS moved to (at.x + (x - X) * scale,
    at.y + (y - Y) * scale), (X, Y) the left dot's median's first point
    (stage 2-7 design section 4-1), without the guard."""
    return _pair_build(BAR_DOTS, scale, at)


def _bar_dots(entry: dict, h: object, scale: object, at: object) -> dict:
    problem = (
        _bar_start_problem(entry, h)
        or _ba_scale_at_problem(scale, at)
        or crossed_bar_problem(entry, h)
    )
    if problem is not None:
        raise _DotRule(problem)
    written = _bar_build(scale, at)
    strokes = list(entry["strokes"])
    medians = copy.deepcopy(entry["medians"])
    strokes[h:h + 1] = [path for path, _ in written]
    medians[h:h + 1] = [median for _, median in written]
    problem = _written_strokes_problem(
        strokes, h, written, _BA_SIDE_NAMES, "dot", BA_MIN_GAP, "BA_MIN_GAP", 1
    )
    if problem is not None:
        raise _DotRule(problem)
    return {"strokes": strokes, "medians": medians}


def bar_dots(char: str, entry: dict, op: dict) -> dict:
    """Return a new entry with the bar at op["start"] (across the short
    vertical before it) replaced by the two dots of 增 (BAR_DOTS), scaled by
    op["scale"] and placed at op["at"] (stage 2-7 design sections 3 to 5);
    the strokes after it shift back by one, every other stroke is kept as is
    and `entry` is not changed. Checks, in order: start, scale, at, shape
    (crossed_bar_problem), range, gap; the reason's first word names the
    check, and a stroke in a gap reason is numbered as in `entry`. A rule
    failure and every ValueError, IndexError, KeyError, TypeError or
    ZeroDivisionError raised on the way become FixError("bad_bar_dots"); any
    other exception is an internal bug and propagates."""
    start = op.get("start") if isinstance(op, dict) else None
    scale = op.get("scale") if isinstance(op, dict) else None
    at = op.get("at") if isinstance(op, dict) else None
    return _dot_op_result(
        "bad_bar_dots", char, start, lambda: _bar_dots(entry, start, scale, at)
    )


# --- graft (stage 2-8) --------------------------------------------------------
#
# Where a part is drawn in another form than the exam's (爫 飠 靑 示 每 令 in
# stage 2-8; 戶 巳 㔾 小 舛 and 爫 in stage 2-9), its strokes a..b are replaced
# by strokes c..d of a donor character that has the part in the exam's form,
# moved and scaled across and down separately. The op does not know parts, so
# it has no shape rule for the place: the source sha256 of the fix entry, the
# op table and the approval hashes hold it. Formulas are evaluated exactly as
# written in the stage 2-8 design (part 1 of its plan document, sections 3 and
# 4); numbers are rounded only when written. Stage 2-9 (part 1 of its plan
# document, section 3) adds donors only, two of them (舞 抱) from the override
# source animcjk-zhhant.


class DonorSource(NamedTuple):
    """Where a donor comes from and what it must be: `source` a name of
    SOURCES or OVERRIDE_SOURCES, `source_sha256` the source_entry_sha256 of
    its raw entry, `entry_sha256` the sha256 of serialize(converted entry)."""

    source: str
    source_sha256: str
    entry_sha256: str


# The donors, in the order of hanja_stroke_donors.json. A donor stays here
# even when no fix uses it.
DONOR_SOURCES: dict[str, DonorSource] = {
    "淨": DonorSource(
        "animcjk-ja",
        "994c4795a1919cdceb88700afcbc9435cad14229cf90c87032332d9dc3816dc8",
        "d9a8897ab6fc65a6bbcd606157306ecc4ba2ee64c5dac42fc70736f36dd1710a",
    ),
    "飮": DonorSource(
        "animcjk-ko",
        "f907d20307a011d5e3e6913a44ddfec3a78800318bd22a5cac2ae9b2614aa8e2",
        "6561f17b5aba2718190db835283a35a4567c68332ec0760e0f28d7de31cd1b6d",
    ),
    "淸": DonorSource(
        "animcjk-ko",
        "54d2e2532de26d7e293ee6f012c802fbb08b49c562bbc7583f018f94b265c06e",
        "77792faac0a54fbf4d9fa0e4255fd6bf852fc071627c4ef5b061b53e9e3d05ee",
    ),
    "福": DonorSource(
        "animcjk-ko",
        "09932f74700274bab75dfd522b561f559ba3a2b86086b67273a29d66da7cf6a4",
        "f3cb38dac60fe58efc9ecf151333bcc6fb5c602a37200fd89ddef6ce7d81132e",
    ),
    "海": DonorSource(
        "animcjk-ko",
        "acfe07e08e1f937a9b71a16f85a5dfda217b6a712a11951cdf49a2b669cd825d",
        "488746bb39f4c9c5b21db35a926a1e3a090128ebf0198cb0a53730eace353eb1",
    ),
    "每": DonorSource(
        "animcjk-ko",
        "8f0aca476a892a204aace51e682b02685d84586a05fababd8abac2bc9c8aab86",
        "5081caa5f1ec4411cdbe1fe84d3c01e8ba3c4ccbf55a7e36757c4e147f0ff284",
    ),
    "令": DonorSource(
        "animcjk-ko",
        "06944ac45a73688bf2efa07a024c87bc6da388c6b2ef80b22355d89cf590f73a",
        "4557367183abf5d63c75e94634514c9114ed91e6733c8de5e5885d8dc6e7e256",
    ),
    "領": DonorSource(
        "animcjk-ko",
        "7b4d843b046ba49687c3e2fdeea15460d434288fed9d469d10bf9d4f7e5b14b0",
        "6f5210918ceded59228d520d009c238329d613108f68b53c9b93b0bdf7f55882",
    ),
    "巷": DonorSource(
        "animcjk-ja",
        "0d4b4a5054753ce9d2d9848239d0b3c9c617f1bc739da5b580b82e97d62f851e",
        "49be3f81182b64ff76fc5b9f81770bc71f3fd2e78b31933b7aea422a1411bc2f",
    ),
    "舞": DonorSource(
        "animcjk-zhhant",
        "09d90da9a83a0115cdc9a34ddbcfefdc90bd0775e5744f4da277a3b57e64f49a",
        "9aeebdc8e47b900282a1d78bc1ce570447e9bc3ed7cb5e9d2b3a92b6f1c0f651",
    ),
    "抱": DonorSource(
        "animcjk-zhhant",
        "13fa4b2fa37eace1df456d5a650c04db3ac1d8ebd5e3b47e38fbad5a402dc45d",
        "fbedfd38b3bfb3e85fbf10fd82a49b54d917b9920e2765e29e3651385ab083a8",
    ),
    "所": DonorSource(
        "animcjk-ko",
        "342cff1916f27c6f557fe94b4ab7f070af5f242bb875eeb3d0835be703be74a9",
        "7b89021f81077d2db625087bee000d1a1023d53cd45e5aa9826d0ce2ffe63fbf",
    ),
    "消": DonorSource(
        "animcjk-ko",
        "2692e7e206c2d55630d263f8d752c073756e4681a5d4d725b1a7cd3d9a60d107",
        "a76f8f8f46c8b226ead4d51155d1f7e6b47fa3e70064504a8c89ed11835a4e1d",
    ),
    "卷": DonorSource(
        "animcjk-ja",
        "268ded8836e713c1f628b5cc9440750b321e6e67cb56869725fd3f8a48f198fe",
        "75278701f3eabcaf39db7c120dcabe4d9dcc562a2ac10bff2ed081f0f08497b1",
    ),
}

# The op's two scales are each from GRAFT_MIN_SCALE to GRAFT_MAX_SCALE. The new
# strokes keep BA_MIN_GAP from every stroke left, as open_ba's do.
GRAFT_MIN_SCALE: float = 0.4
GRAFT_MAX_SCALE: float = 1.5


def _entry_sha256(entry: object) -> str:
    return hashlib.sha256(serialize(entry)).hexdigest()


def donor_entries(
    indexes: list[tuple[str, dict[str, dict]]],
    override_indexes: dict[str, dict[str, dict]],
) -> dict[str, dict]:
    """The converted entry of every donor, in the order of DONOR_SOURCES,
    from the sources (`indexes` and `override_indexes` as load_indexes and
    load_override_indexes return them). A donor is looked up exactly as
    written (no NFC, no VARIANT_MAP). An unknown source, a character it does
    not have or either sha256 differing is FixError("bad_donor")."""
    known = {source.name for source in SOURCES + OVERRIDE_SOURCES}
    by_name = {**dict(indexes), **override_indexes}
    entries: dict[str, dict] = {}
    for char, spec in DONOR_SOURCES.items():
        if spec.source not in known:
            raise FixError(
                "bad_donor", f"{spec.source!r} for {char} is not a known source"
            )
        raw = by_name.get(spec.source, {}).get(char)
        if raw is None:
            raise FixError("bad_donor", f"{char} is not in {spec.source}")
        if source_entry_sha256(raw) != spec.source_sha256:
            raise FixError(
                "bad_donor", f"the source entry of {char} is not the pinned one"
            )
        entry = _convert_entry(raw)
        if _entry_sha256(entry) != spec.entry_sha256:
            raise FixError(
                "bad_donor", f"the converted {char} does not have the pinned sha256"
            )
        entries[char] = entry
    return entries


def load_donors() -> dict[str, dict]:
    """The donors of DONORS_PATH, checked against DONOR_SOURCES: the same
    characters in the same order, each with its entry_sha256, and nothing
    else in the file: its bytes are serialize(donors), so a second entry of
    a key, which json drops, is seen too. The file is read and checked on
    every call, so every caller (the fix builder, the board and approval
    tool and the data tests too) sees a changed one. A file that is missing,
    cannot be read or differs is FixError("bad_donor")."""
    try:
        data = DONORS_PATH.read_bytes()
        donors = json.loads(data.decode("utf-8"))
        if not isinstance(donors, dict) or list(donors) != list(DONOR_SOURCES):
            raise FixError(
                "bad_donor",
                f"{DONORS_PATH.name} does not hold {' '.join(DONOR_SOURCES)} in order",
            )
        for char, spec in DONOR_SOURCES.items():
            if _entry_sha256(donors[char]) != spec.entry_sha256:
                raise FixError(
                    "bad_donor",
                    f"{char} in {DONORS_PATH.name} does not have the pinned sha256",
                )
        if serialize(donors) != data:
            raise FixError(
                "bad_donor", f"{DONORS_PATH.name} is not as --write-donors writes it"
            )
    except (OSError, ValueError, RecursionError) as e:
        raise FixError(
            "bad_donor", f"cannot read {DONORS_PATH.name}: {type(e).__name__}: {e}"
        ) from e
    return donors


def _graft_strokes_problem(span: object, count: int) -> str | None:
    """The strokes rule: [c, d], ints, 0 <= c <= d < `count`, the donor's
    stroke count."""
    if (
        not isinstance(span, list)
        or len(span) != 2
        or any(type(i) is not int for i in span)
    ):
        return f"strokes {_si_repr(span)} is not a list of two ints"
    if not 0 <= span[0] <= span[1] < count:
        return f"strokes {_si_repr(span)} is not a range of the donor's {count} strokes"
    return None


def _graft_scale_problem(scale: object) -> str | None:
    """The scale rule: [sx, sy], each an int or float (not bool) from
    GRAFT_MIN_SCALE to GRAFT_MAX_SCALE."""
    if (
        not isinstance(scale, list)
        or len(scale) != 2
        or any(type(v) not in (int, float) for v in scale)
    ):
        return f"scale {_si_repr(scale)} is not a list of two numbers"
    # NaN fails here.
    if not all(GRAFT_MIN_SCALE <= v <= GRAFT_MAX_SCALE for v in scale):
        return (
            f"scale {_si_repr(scale)} is not two numbers from GRAFT_MIN_SCALE to "
            "GRAFT_MAX_SCALE"
        )
    return None


def _graft_shape_problem(entry: object) -> str | None:
    """The entry has a list of strokes and as many medians. The contents are
    not looked at: the op's own rules cannot tell the right place."""
    strokes = entry.get("strokes") if isinstance(entry, dict) else None
    medians = entry.get("medians") if isinstance(entry, dict) else None
    return _stroke_lists_problem(strokes, medians)


def _graft_build(donor: dict, c: int, d: int, scale: list, at: list) -> list:
    """The written path and median of strokes c..d of the entry `donor`:
    every point (p, q) moved to (x + (p - X) * sx, y + (q - Y) * sy), (X, Y)
    the first point of stroke c's median (stage 2-8 design section 4),
    without the guard."""
    base_x, base_y = donor["medians"][c][0]
    scale_x, scale_y = scale
    at_x, at_y = at

    def move(p: float, q: float) -> tuple:
        return at_x + (p - base_x) * scale_x, at_y + (q - base_y) * scale_y

    return [
        _move_template(donor["strokes"][i], donor["medians"][i], move)
        for i in range(c, d + 1)
    ]


def _drawn_in_range(path: str, median: list) -> bool:
    """Whether the median and the drawn outline are in [0, 100]: every number
    of `median` and every point of `path` flattened by _dot_polyline (so a
    curve may pass by less than SI_FLAT_TOL). Unlike _written_in_range, a
    control point may lie outside: 淸's long bar has one in the source."""
    numbers = [v for point in median for v in point]
    numbers += [v for point in _dot_polyline(path) for v in point]
    return all(0 <= v <= 100 for v in numbers)


def _graft_gap_problem(
    strokes: list, a: int, b: int, written: list, c: int, donor: str
) -> str | None:
    """The gap rule: each stroke of `written` (donor strokes c, c+1, ...) is
    at least BA_MIN_GAP from every stroke of `strokes` but a..b, and neither
    lies inside the other (_dot_clearance). The new strokes are not measured
    against each other: they already touch in the donor."""
    kept = [j for j in range(len(strokes)) if j < a or j > b]
    for i, (path, _) in enumerate(written, c):
        close = _dot_clearance(path, [strokes[j] for j in kept], BA_MIN_GAP)
        if close is not None:
            k, gap = close
            pair = f"gap from stroke {i} of {donor} to stroke {kept[k]}"
            if gap is None:
                return f"{pair} is none: one is inside the other"
            return f"{pair} is {gap!r} (< BA_MIN_GAP)"
    return None


def _graft(
    entry: dict, a: object, b: object, donor: object, span: object, scale: object,
    at: object,
) -> dict:
    problem = _start_leaves_problem(entry, a, 1, "one") or _end_problem(
        entry, a, b, "takes out"
    )
    if problem is not None:
        raise _DotRule(problem)
    template = load_donors().get(donor) if isinstance(donor, str) else None
    if template is None:
        raise _DotRule(f"from {_si_repr(donor)} is not one of {' '.join(DONOR_SOURCES)}")
    problem = (
        _graft_strokes_problem(span, len(template["strokes"]))
        or _graft_scale_problem(scale)
        or _ba_at_problem(at)
        or _graft_shape_problem(entry)
    )
    if problem is not None:
        raise _DotRule(problem)
    c, d = span
    written = _graft_build(template, c, d, scale, at)
    new_strokes = [path for path, _ in written]
    new_medians = [median for _, median in written]
    strokes, medians = entry["strokes"], entry["medians"]
    if strokes[a:b + 1] == new_strokes and medians[a:b + 1] == new_medians:
        raise _DotRule(f"shape has the new strokes at {a} to {b} already")
    for i, (path, median) in enumerate(written, c):
        if not _drawn_in_range(path, median):
            raise _DotRule(f"range of stroke {i} of {donor} leaves [0, 100]")
    try:
        problem = _graft_gap_problem(strokes, a, b, written, c, donor)
    except (ValueError, IndexError, KeyError, TypeError, ZeroDivisionError) as e:
        # The new strokes were read above, so a stroke left is the cause.
        problem = f"shape cannot read the entry: {type(e).__name__}: {e}"
    if problem is not None:
        raise _DotRule(problem)
    return {
        "strokes": strokes[:a] + new_strokes + strokes[b + 1:],
        "medians": copy.deepcopy(medians[:a])
        + new_medians
        + copy.deepcopy(medians[b + 1:]),
    }


def graft(char: str, entry: dict, op: dict) -> dict:
    """Return a new entry with strokes op["start"]..op["end"] replaced by
    strokes op["strokes"] = [c, d] of the donor op["from"], scaled by
    op["scale"] = [sx, sy] and placed at op["at"] (stage 2-8 design section
    4); the stroke count changes by (d - c) - (end - start), every other
    stroke is kept as is and `entry` is not changed. Checks, in order: start,
    end, from, strokes, scale, at, shape, range (every new stroke), gap; the
    reason's first word names the check, a new stroke is numbered as in the
    donor and one left as in `entry`. A rule failure and every ValueError,
    IndexError, KeyError, TypeError or ZeroDivisionError raised on the way
    become FixError("bad_graft"); the FixError("bad_donor") of load_donors
    and any other exception (an internal bug) go through as they are."""
    fields = op if isinstance(op, dict) else {}
    start = fields.get("start")
    return _dot_op_result(
        "bad_graft",
        char,
        start,
        lambda: _graft(
            entry,
            start,
            fields.get("end"),
            fields.get("from"),
            fields.get("strokes"),
            fields.get("scale"),
            fields.get("at"),
        ),
    )


def apply_op(char: str, entry: dict, op: dict, position: int) -> dict:
    """Apply one op other than a leading use_source to `entry` (`position`
    is its index in the fix's ops, for the message). reorder, split_cao,
    si_bottom, add_dot, two_dots, open_ba, lower_part, bar_dots and graft;
    anything else is unsupported_op."""
    op_type = _op_type(op)
    if op_type == "reorder":
        return _reorder(char, entry, op)
    if op_type == "split_cao":
        return split_cao(char, entry, op)
    if op_type == "si_bottom":
        return si_bottom(char, entry, op)
    if op_type == "add_dot":
        return add_dot(char, entry, op)
    if op_type == "two_dots":
        return two_dots(char, entry, op)
    if op_type == "open_ba":
        return open_ba(char, entry, op)
    if op_type == "lower_part":
        return lower_part(char, entry, op)
    if op_type == "bar_dots":
        return bar_dots(char, entry, op)
    if op_type == "graft":
        return graft(char, entry, op)
    raise FixError(
        "unsupported_op", f"op {op_type!r} at position {position} is not supported"
    )


def _check_si_starts(char: str, ops: list) -> None:
    problem = _si_starts_problem(ops)
    if problem is not None:
        raise FixError("bad_si", f"{char} starts: {problem}")


def apply_ops(char: str, entry: dict, ops: list[dict]) -> dict:
    """Apply `ops` (no use_source: here it is unsupported_op) to `entry` in
    order, after the si_bottom start check of apply_fixes. The fix builder,
    the board and approval tool and the data tests use it."""
    _check_si_starts(char, ops)
    for position, op in enumerate(ops):
        entry = apply_op(char, entry, op, position)
    return entry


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
    source entry hash (source_hash_mismatch), non-empty ops (empty_ops), the
    starts of the entry's si_bottom ops (ints, strictly ascending, at least 6
    apart; bad_si), then the ops in order (unsupported_op, bad_reorder,
    bad_split, bad_si, bad_dot, bad_two_dots, bad_open_ba, bad_lower_part,
    bad_bar_dots, bad_graft, and bad_donor when graft's donors file is not
    the pinned one). `reorder`, `split_cao`, `si_bottom`, `add_dot`,
    `two_dots`, `open_ba`, `lower_part`, `bar_dots` and `graft` may come at
    any position; each applies to the entry as left by the ops before it
    (the default lookup entry, or use_source's). Every op but a leading
    use_source goes through apply_op, and the start check is the one
    apply_ops makes.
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
        _check_si_starts(char, ops)
        entry = output.get(char)
        for position, op in enumerate(ops):
            if position == 0 and _op_type(op) == "use_source":
                entry = _convert_entry(raw)
            else:
                entry = apply_op(char, entry, op, position)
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


def _check_donors_file(
    indexes: list[tuple[str, dict[str, dict]]],
    override_indexes: dict[str, dict[str, dict]],
) -> None:
    """FixError("bad_donor") unless DONORS_PATH holds exactly the bytes
    --write-donors writes from these sources."""
    expected = serialize(donor_entries(indexes, override_indexes))
    try:
        actual = DONORS_PATH.read_bytes()
    except OSError as e:
        raise FixError("bad_donor", f"cannot read {DONORS_PATH}: {e}") from e
    if actual != expected:
        raise FixError(
            "bad_donor", f"{DONORS_PATH} differs from the sources (--write-donors)"
        )


def _write_donors(cache_dir: Path) -> int:
    """--write-donors: write DONORS_PATH from the sources and nothing else."""
    try:
        entries = donor_entries(load_indexes(cache_dir), load_override_indexes(cache_dir))
    except SourceHashError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return EXIT_SOURCE_HASH
    except FixError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return EXIT_FIX_FAILED
    DONORS_PATH.write_bytes(serialize(entries))
    print(f"Done. Wrote {len(entries)} donors to {DONORS_PATH}.")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check",
        action="store_true",
        help="compare generated bytes with the files on disk; write nothing",
    )
    mode.add_argument(
        "--write-donors",
        action="store_true",
        help=f"write {DONORS_PATH.name} from the sources and nothing else",
    )
    parser.add_argument("--fixes", type=Path, default=DEFAULT_FIXES_PATH)
    parser.add_argument("--cache-dir", type=Path, default=None)
    args = parser.parse_args(argv)
    cache_dir = args.cache_dir or Path(tempfile.gettempdir())
    if args.write_donors:
        return _write_donors(cache_dir)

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
        _check_donors_file(indexes, override_indexes)
    except FixError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return EXIT_FIX_FAILED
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
