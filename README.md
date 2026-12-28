# Hanja stroke data

Stroke order data for the hanja of the Korean hanja proficiency exam grades 3
to 8 (about 1,800 characters), used by the hanja tracing practice of the
dictionary app "도토리 사전". 한국어 한자 필순(획순) 데이터입니다.

Each `data/strokes_*.json` file maps a character to `strokes` (SVG outline
paths) and `medians` (the centre line of each stroke). Coordinates are in a
0-100 range with the origin at the top left. The data is derived from the
upstream datasets below, so the Arphic Public License applies; read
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
`tools/hanja_stroke_fixes.json` names them (never in the default lookup):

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
  upstream entry it was written for.
- `data/CHANGES.md`: how and when the data was changed from its upstream form,
  placed beside the modified files.
- `ARPHICPL.TXT`: the Arphic Public License text, as shipped with AnimCJK at
  the commit above.

## Regenerating

The script is kept here for reference. It does not run from this repository
alone: it reads the exam grade lists `grade_*.json` of the dictionary app and
resolves paths relative to that app's repository
(`apps/dictionary/assets/data/hanja/` and `tools/scripts/`), and neither is
part of this repository. In the app's repository the commands are:

```
python3 tools/scripts/generate_hanja_strokes.py          # write strokes_*.json
python3 tools/scripts/generate_hanja_strokes.py --check  # compare, write nothing
```
