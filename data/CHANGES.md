# Changes

This file is the modification notice required by section 2(a) of the Arphic
Public License (see `ARPHICPL.TXT`). The stroke data in `data/` is derived from
the upstream stroke datasets named in `README.md`. Each section below states
when and how the data was changed from its upstream form. Sections are in time
order. Paths are relative to the repository root.

## 2026-04-12 ~ 2026-05-28

First conversion of the upstream stroke data into `data/strokes_*.json`.

- Coordinate transform. The upstream outlines and medians use the viewBox
  `0 -124 1024 1024` with the Y axis pointing up. Every point `(x, y)` was
  converted to a 0-100 range with a top-left origin:
  `x' = x * 100 / 1024` and `y' = (900 - y) * 100 / 1024`
  (`SCALE = 100 / 1024`, `Y_ORIGIN = 900` in `tools/generate_hanja_strokes.py`),
  rounded to two decimals. The path commands (`M L Q C Z`) are kept.
- Characters. Only the characters of the Korean hanja proficiency exam grades
  3 to 8 (11 grade lists, one `strokes_*.json` file each) were kept; the rest
  of each upstream dataset was dropped.
- Source priority, per character: AnimCJK Korean (`graphicsKo.txt`), then
  AnimCJK Japanese (`graphicsJa.txt`), then makemeahanzi (`graphics.txt`). The
  first source that has the character is used; entries are not mixed.
- Variant map. Korean hanja lists use some traditional code points that the
  upstream data stores under another code point. Within each source, in the
  priority order above, the character is tried as written, then in its NFC
  form (this covers compatibility code points), then as its pair below, before
  the next source is tried. Pairs (Korean code point to upstream code point):
  敎 to 教, 飮 to 飲, 淸 to 清, 硏 to 研, 鄕 to 鄉, 鑛 to 礦, 鬪 to 鬥,
  槪 to 概, 屛 to 屏, 玆 to 茲.
- 畓 is Korean-only and absent from every upstream source, so it has no entry.

## 2026-12-28

Replacement of the stroke data of 37 characters with the Korean-form stroke
data of other upstream files, so that the strokes follow the Korean standard
form and stroke order. Nothing else in the data changed.

- Sources. The entry of each character below was replaced as a whole (not
  mixed with the previous entry) by the entry of one of two pinned upstream
  files, both from https://github.com/parsimonhi/animCJK at commit
  `5bcfadee2ecdea8f87bea22fef6985017b116191`:
  `graphicsZhHant.txt` (34 characters) and `graphicsJa.txt` (3 characters:
  今 念 硏). The coordinate transform is the one of the first section.
- How. Each replacement is a `use_source` entry of
  `tools/hanja_stroke_fixes.json`, applied by `tools/generate_hanja_strokes.py`
  after the default source is picked. For every character the file lists the
  source name and the sha256 of that character's upstream entry (computed by
  `source_entry_sha256` in the script: the entry as compact JSON with sorted
  keys); the script refuses a fix whose entry does not match.
- 硏 (U+784F) no longer falls back to 研 through the variant map; the variant
  pair 硏 to 研 listed in the first section was removed and 硏 is drawn from
  its own entry.

글자: 之 今 免 勉 包 卑 及 叫 吸 器 堅 孤 念 房 抱 捨 極 欄 次 砲 硏 稅 程 突 臥 臨 臭 舞 覽 誤 讀 資 賓 鑑 閱 降 麻

## 2026-12-28 (艹 stroke order)

Replacement of the stroke data of 6 characters that contain the component 艹,
so that 艹 is drawn as four strokes in the Korean stroke order. Nothing else
in the data changed.

- Source. The entry of each character below was replaced as a whole (not
  mixed with the previous entry) by its entry in `graphicsZhHant.txt` of
  https://github.com/parsimonhi/animCJK at commit
  `5bcfadee2ecdea8f87bea22fef6985017b116191`, the same pinned file as in the
  previous section. The coordinate transform is the one of the first section.
- Stroke order. In `tools/hanja_stroke_fixes.json`, each character's entry has a
  `reorder` op after its `use_source` op (new stroke `i` is upstream stroke
  `order[i]`). It changes only the order of the four 艹 strokes, to left
  horizontal, left vertical, right horizontal, right vertical; every other
  stroke keeps its upstream position. Outlines and medians move together and are
  the upstream ZhHant ones, unchanged.

글자: 草 苦 落 藝 蓋 苟
