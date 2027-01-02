# Hanja stroke data

Stroke order data for the hanja of the Korean hanja proficiency exam grades 3
to 8 (about 1,800 characters), used by the hanja tracing practice of the
dictionary app "도토리 사전". 한국어 한자 필순(획순) 데이터입니다.

Each `data/strokes_*.json` file maps a character to `strokes` (SVG outline
paths) and `medians` (the centre line of each stroke). Coordinates are in a
0-100 range with the origin at the top left. Every drawn stroke and median is
inside that range; a few control points of the curves in `strokes` lie
slightly outside it, so do not clip the path numbers. The data is derived from
the upstream datasets below, so the Arphic Public License applies; read
`ARPHICPL.TXT` and `data/CHANGES.md` (the notice of how and when the data was
changed).

## Upstream sources

Default sources, used in this priority order, each pinned to a commit:

| Name | File | Commit |
|---|---|---|
| animcjk-ko | `graphicsKo.txt` in https://github.com/parsimonhi/animCJK | `98186d55b22cf70e86a248502513c2148f2a6bdf` |
| animcjk-ja | `graphicsJa.txt` in https://github.com/parsimonhi/animCJK | `98186d55b22cf70e86a248502513c2148f2a6bdf` |
| makemeahanzi | `graphics.txt` in https://github.com/skishore/makemeahanzi | `618dbab8a8ddefb958763c8b4afbaa741a4460de` |

Sources named per character, used only for the characters whose entry in
`tools/hanja_stroke_fixes.json` names them (never in the default lookup). The
exceptions are three characters of animcjk-zhhant whose strokes are also put
into other characters: the two strokes of 八 in 閱, by the `open_ba` op below,
and strokes of 舞 and 抱, by the `graft` op below:

| Name | File | Commit |
|---|---|---|
| animcjk-zhhant | `graphicsZhHant.txt` in https://github.com/parsimonhi/animCJK | `5bcfadee2ecdea8f87bea22fef6985017b116191` |
| animcjk-ja-2026-12 | `graphicsJa.txt` in https://github.com/parsimonhi/animCJK | `5bcfadee2ecdea8f87bea22fef6985017b116191` |

The sha256 of each upstream file is pinned in `tools/generate_hanja_strokes.py`
(`SOURCES` and `OVERRIDE_SOURCES`); a file with another hash is rejected.

## Files

- `data/strokes_*.json`: the data, one file per exam grade.
- `tools/generate_hanja_strokes.py`: the script that makes the data.
- `tools/hanja_stroke_fixes.json`: per-character corrections applied after the
  source entry is picked, each guarded by the source name and the sha256 of the
  upstream entry it was written for. Each entry is a list of ops, applied in
  order:
  - `use_source` (first op only): take the character's whole entry from the
    named per-character source instead of the default one.
  - `reorder`: put the strokes in a new order (new stroke `i` is old stroke
    `order[i]`); outlines and medians move together.
  - `split_cao`: cut the long horizontal of a three-stroke 艹 starting at
    stroke `start` in two between its verticals, closing each cut end with a
    rounded cap, so that 艹 is drawn as four strokes (left horizontal, left
    vertical, right horizontal, right vertical).
  - `si_bottom`: replace the left and middle of the three bottom dots of the
    糸 starting at stroke `start` with a straight centre vertical and a left
    falling stroke, built new, and keep the right dot, so that the bottom of
    糸 is drawn vertical, left falling stroke, right dot. The number of
    strokes does not change. An entry has one such op per changed 糸, in
    ascending `start` order.
  - `add_dot`: put the missing dot into the 者 whose first stroke is `start`,
    as its fifth stroke (after the left falling stroke, before 日). The dot's
    outline and median are taken from the dot stroke of the character named
    by `dot` (堵, 箸 or 緖, in the pinned AnimCJK Japanese file), moved to the
    corner of the 日 and scaled down, never up, to fit the gap under the long
    horizontal. Every other stroke is kept as it is; each stroke that came
    after the left falling stroke (the 日 and anything after it) moves one
    place later, so the entry has one stroke more.
  - `two_dots`: replace the single dot of the 辶 whose dot is stroke `start`
    with two dots, so that 辶 is drawn with four strokes (upper dot, lower
    dot, bent stroke, long final stroke). The outlines and medians of the two
    dots are those of 過 in the pinned AnimCJK Korean file, placed by the
    start of the bent stroke under them and scaled by `scale` (from 0.5 to 1).
    Every other stroke is kept as it is; each stroke after the old dot moves
    one place later, so the entry has one stroke more.
  - `open_ba`: replace the two dots that lean towards each other (丷) at
    strokes `start` and `start + 1` with the two strokes of 八 (left stroke,
    then right stroke), so that they open outwards as in the Korean exam
    form. The outlines and medians of the two strokes are those of the
    character named by `form` (閱 in the pinned AnimCJK Traditional Chinese
    file, 勝, 半 or 平 in the pinned AnimCJK Korean file, 增 in the pinned
    AnimCJK Japanese file: its fourth and fifth strokes), scaled by `scale`
    (from 0.5 to 1.5) and moved so that the left stroke starts at the point
    `at`. Every other stroke is kept as it is, and the entry keeps its
    stroke count.
  - `lower_part`: make room for an `open_ba` right after it by lowering
    strokes `start` to `end` (both included): every point (x, y) of their
    outlines and medians becomes (x, B - (B - y) * `scale`), B the largest y
    of those strokes, so that their bottom stays and their height becomes
    `scale` times as tall (from 0.85 to less than 1). Every other stroke is
    kept as it is.
  - `bar_dots`: replace the horizontal at stroke `start`, which crosses the
    short vertical before it (十 in the box of 曾), with two dots, so that
    the box holds the vertical with a dot on each side as in the Korean exam
    form (left dot, then right dot). The outlines and medians of the two
    dots are those of 增 in the pinned AnimCJK Japanese file (its ninth and
    tenth strokes), scaled by `scale` (from 0.5 to 1.5) and moved so that
    the left dot starts at the point `at`. Every other stroke is kept as it
    is; each stroke after the old horizontal moves one place later, so the
    entry has one stroke more.
  - `graft`: replace strokes `start` to `end` (both included), one part of
    the character, with strokes `strokes[0]` to `strokes[1]` of the character
    `from`, which already has that part in its Korean exam form: 淨, 巷 or 卷
    in the pinned AnimCJK Japanese file, 飮, 淸, 福, 海, 每, 令, 領, 所 or 消 in
    the pinned AnimCJK Korean file, 舞 or 抱 in the pinned AnimCJK Traditional
    Chinese file. The outlines and medians of the new strokes are scaled by
    `scale` (width, height; each from 0.4 to 1.5) and moved so that the first
    new stroke starts at the point `at`. Every other stroke is kept as it is.
    The new strokes take the place of the old ones in the order, and the
    stroke count changes by the difference of the two parts.
- `tools/hanja_stroke_donors.json`: the characters that `graft` takes strokes
  from, converted from the upstream files. The script writes it
  (`--write-donors`) and, before it uses it, checks it against the upstream
  files.
- `data/CHANGES.md`: how and when the data was changed from its upstream form,
  placed beside the modified files.
- `ARPHICPL.TXT`: the Arphic Public License text, as shipped with AnimCJK at
  the commit above.

## Regenerating

The script is kept here for reference. It does not run from this repository
alone: it reads the exam grade lists `grade_*.json` of the dictionary app and
resolves paths relative to that app's repository
(`apps/dictionary/assets/data/hanja/` and `tools/scripts/`), and neither is
part of this repository. (`--write-donors` alone runs here: it only reads the
upstream files and writes `tools/hanja_stroke_donors.json`.) In the app's
repository the commands are:

```
python3 tools/scripts/generate_hanja_strokes.py          # write strokes_*.json
python3 tools/scripts/generate_hanja_strokes.py --check  # compare, write nothing
```
