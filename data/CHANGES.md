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

## 2026-12-29 (艹 split)

Direct change of the outline and median of the long horizontal stroke of 艹
in the characters below, so that 艹 is drawn as four strokes in the Korean
stroke order. This is the first change in this data that edits an outline
itself instead of taking an upstream entry.

- Source. Each character keeps its default upstream entry from the first
  section (AnimCJK or makemeahanzi at the pinned commits); no entry was
  replaced.
- Cut. In `tools/hanja_stroke_fixes.json`, each character's entry has one
  `split_cao` op whose `start` is the index of the 艹 long horizontal. The
  generator cuts that stroke's outline at two vertical lines around the middle
  of the two 艹 verticals (gap 4.5 in the 0–100 app coordinate box), closes
  each cut end with a rounded cap that bulges 1.2 past the cut line into the
  gap, and ends each half of the median 1.2 before its cut line. This change
  also rewrites the path commands of the cut stroke, which the first section
  otherwise keeps: the outlines of its two halves are written with cubic
  curves only (`M C Z`), even where the upstream outline used `Q`. The shape is
  the same.
- Stroke order. The three 艹 strokes become four: left horizontal, left
  vertical, right horizontal, right vertical. Every other stroke keeps its
  relative order and data.
- 著 still lacks the dot of 者 (12 strokes; the exam counts 13).

글자: 勵 驚 警 萬 花 藥 英 敬 觀 舊 葉 權 難 蓄 護 勸 勤 模 墓 華 歡 寬 菊 菌 諾 茶 漠 莫 幕 慕 蒙 夢 茂 薄 芳 蘇 若 莊 葬 著 蒸 蒼 塔 荷 荒 獲 茫 暮 募 苗 蔬 薦 蔽 穫

## 2026-12-30 (糸 si_bottom)

Direct change of the three dots under 糸 in the characters below, so that the
bottom of 糸 is drawn as in the Korean exam form: a middle vertical, a left
falling stroke and the right dot.

- Shape. The left and middle dots become a straight vertical in the middle and
  a left falling stroke; their outlines and medians are built new and the two
  original dots are dropped. The right dot keeps its data.
- The vertical stops before any other stroke that lies below it.
- Stroke order. The bottom of 糸 is now drawn vertical, left falling stroke,
  right dot. The number of strokes does not change.
- Op. In `tools/hanja_stroke_fixes.json`, each character's entry has one
  `si_bottom` op per changed 糸 whose `start` is the index of the first stroke
  of 糸.

글자: 變 戀 緣 緩 編 緖 綿 紙 線 級 綠 結 練 約 給 終 經 羅 細 續 純 絶 總 統 繼 紀 納 絲 績 組 織 縮 紅 綱 絡 紋 紛 維 縱 絹 糾 緯 絃

## 2026-12-30 (者 add_dot)

The dot of 者 is added in the characters below, so that 者 is drawn with nine
strokes as in the Korean exam form.

- Shape. The outline and median of the dot are those of the dot stroke of 堵
  (for 者 都), 箸 (for 署 著 暑) or 緖 (for 諸) in the pinned AnimCJK Japanese
  file, moved to the corner of the 日 below it and made smaller where the gap
  under the long horizontal is smaller. No other stroke changes.
- Stroke order. The dot is the fifth stroke of 者, after the left falling
  stroke and before 日. Each character has one stroke more and now has the
  Korean exam stroke count.
- 著 is changed for the second time: its 艹 was split in the 2026-12-29
  section, and its dot is added here.
- Op. In `tools/hanja_stroke_fixes.json`, each character's entry ends with one
  `add_dot` op whose `start` is the index of the first stroke of 者 and whose
  `dot` names the character the dot is taken from.

글자: 者 都 署 著 諸 暑

## 2026-12-30 (辶 two_dots)

The single dot of 辶 in the characters below becomes two dots, so that 辶 is
drawn with four strokes as in the Korean exam form.

- Shape. The outlines and medians of the two dots are those of 過 in the pinned
  AnimCJK Korean file, placed by the start of the bent stroke under them. In 導
  they are scaled by 0.73 and in 蓮 by 0.7. The old dot is dropped. No other
  stroke of 辶 changes.
- Stroke order. 辶 is drawn upper dot, lower dot, bent stroke, long final
  stroke. The part inside 辶 keeps its place in the order.
- Each character has the Korean exam stroke count now.
- 蓮 also gets the four-stroke 艹 of the 2026-12-29 (艹 split) section, with one
  `split_cao` op before its `two_dots` op.
- 送 遂 遵 遍 still have another part that differs from the exam form (八, 戶).
- Op. In `tools/hanja_stroke_fixes.json`, each character's entry ends with one
  `two_dots` op whose `start` is the index of the old dot and whose `scale` is
  the size of the new dots.

글자: 達 導 連 送 逆 造 進 退 逃 迎 遇 遊 遺 適 避 途 蓮 迫 巡 述 逸 追 透 還 遣 迷 返 逝 遂 遵 逮 逐 遍

## 2026-12-31 (八 open_ba)

The two dots that lean towards each other at the top of a part (丷) become
two strokes that open outwards (八) in the characters below, as in the Korean
exam form.

- Shape. The outlines and medians of the two strokes are those of another
  character in the pinned AnimCJK files, moved and scaled as a pair: 閱
  (Traditional Chinese file) for 隊 送 益 尊 脫 兼 謙 悅 猶 廉 遂 銳 遵 嫌, 勝
  (Korean file) for 券 拳 弊 騰 幣, 半 (Korean file) for 判 伴 and 平 (Korean
  file) for 評.
- Room for the two strokes. In 尊 遵 廉 兼 the strokes under them are first
  made 4 to 8 percent shorter from the bottom up, so that they start lower.
  Only their heights change. No other stroke changes in any character.
- Stroke order and stroke count do not change: the left stroke, then the right
  stroke, at the places of the two dots.
- 送 遂 遵 were also changed in the 2026-12-30 (辶 two_dots) section. Their
  entries now have the ops of this section after the `two_dots` op, and the
  part that section left (八) has the exam form now.
- Ops. In `tools/hanja_stroke_fixes.json`, each character's entry ends with one
  `open_ba` op: `start` is the index of the left stroke, `form` the character
  the two strokes come from, `scale` their size and `at` the point where the
  left stroke starts. In 尊 遵 廉 兼 a `lower_part` op comes right before it:
  `start` and `end` are the first and last stroke that are lowered and `scale`
  is their new height.

글자: 隊 送 益 尊 券 脫 判 評 兼 謙 拳 悅 猶 弊 騰 廉 伴 遂 銳 遵 幣 嫌

## 2026-12-31 (曾 bar_dots)

曾 inside the characters below takes the Korean exam form: the two strokes at
its top open outwards (八) instead of leaning towards each other (丷), and its
upper box holds a short vertical with a dot on each side instead of a cross
(十). Each character has one stroke more.

- Shape. The outlines and medians of the four new strokes are those of 增 in
  the pinned AnimCJK Japanese file (its fourth and fifth strokes for 八, its
  ninth and tenth for the two dots), each pair moved and scaled as a whole.
- Room for the strokes. In 層 the strokes under 八 are first made 8 percent
  shorter from the bottom up, so that they start lower. Only their heights
  change. No other stroke changes in any character.
- Stroke order. The left stroke of 八, then the right stroke, at the places of
  the two strokes they replace. In the box, the vertical, then the left dot,
  then the right dot: the two dots take the place of the horizontal of the
  cross, and every stroke after it moves one place later.
- Ops. In `tools/hanja_stroke_fixes.json`, each character's entry ends with an
  `open_ba` op whose `form` is 增 and a `bar_dots` op: its `start` is the index
  of the horizontal that is replaced, `scale` the size of the dots and `at` the
  point where the left dot starts. In 層 a `lower_part` op comes before them.

글자: 層 僧 憎 贈

## 2027-01-01 (爫 飠 靑 示 每 令 graft)

One part of each character below takes the Korean exam form. The strokes of
the part are replaced by the strokes of the same part in another character
that already has the exam form.

- 爫 in 暖 援 乳 採 浮 彩 妥, from 淨: the short left stroke falls to the left
  and the right stroke to the right, instead of leaning towards each other.
  Order: top stroke, left, middle, right.
- 飠 in 餘 館 飯 飾 飢 餓 飽, from 飮: the bottom ends in two horizontals
  instead of a rising stroke and a dot. One stroke more.
- 靑 in 情 精 請 晴, from 淸: the lower box holds a short vertical and one
  horizontal instead of two horizontals. In 精 請 晴 the order of the top
  changes from horizontal, vertical, horizontal, horizontal to horizontal,
  horizontal, vertical, horizontal, as in the other characters with 靑.
- 示 in 視 祈 禍 祥, from 福: two horizontals, a vertical, a left and a right
  stroke (示) instead of the four-stroke 礻. One stroke more.
- 每 in 悔 侮 敏 梅, from 海, and in 繁, from 每; the 母 of 毒, also from 每: two
  dots inside instead of one long stroke, drawn before the long horizontal.
  One stroke more.
- 令 in 嶺, from 領, and the part under 人 in 冷 零, from 令: a short horizontal
  and 卩 instead of a dot and マ.
- Shape. The outlines and medians are those of the pinned AnimCJK files: 淨 of
  the Japanese file, 飮 淸 福 海 每 令 領 of the Korean file. Each part is moved
  and scaled as a whole, its width and its height separately. No other stroke
  changes, and the new strokes take the place of the old ones in the order.
- Each character has the Korean exam stroke count now.
- 飽 still has another part that differs from the exam form (the 巳 in 包).
- Ops. In `tools/hanja_stroke_fixes.json`, each character's entry has one
  `graft` op: strokes `start` to `end` are replaced by strokes `strokes[0]` to
  `strokes[1]` of the character `from`, `scale` is the width and height they
  are scaled by, and `at` the point where the first new stroke starts. The
  characters they are taken from are in `tools/hanja_stroke_donors.json`.

글자: 情 冷 暖 毒 視 餘 精 請 援 乳 採 館 祈 嶺 梅 飯 繁 浮 飾 彩 禍 悔 飢 零 侮 敏 祥 餓 晴 妥 飽

## 2027-01-01 (戶 巳 㔾 小 舛 爫 graft)

One part of each character below takes the Korean exam form, in the same way
as in the section before: its strokes are replaced by the strokes of the same
part in another character that already has the exam form.

- 戶 in 啓 偏 肩 顧 遍 編, from 所: the first stroke falls from the upper right
  to the lower left instead of running level from left to right.
- 巳 in 港, from 巷, and in 胞 飽, from 抱: the upper left is closed (巳)
  instead of open (己). Order: the folded stroke, the horizontal, then the
  stroke that comes down the left side and turns along the bottom.
- 遷: its lower part becomes 㔾, two strokes from 卷, instead of 己, three
  strokes, and the single dot of its 辶 becomes two dots, as in the 2026-12-30
  (辶 two_dots) section. The stroke count stays 15.
- 小 in 削 鎖 肖, from 消: the strokes on both sides of the vertical fall
  outwards instead of leaning towards it. The vertical does not change.
- The right half of 舛 in 瞬 憐 隣 傑, from 舞: three strokes (a short
  horizontal, a stroke that comes down and turns right, a long vertical)
  instead of four. One stroke less.
- 爫 in 緩, from 淨, as in the 爫 characters of the section before.
- Shape. The outlines and medians are those of the pinned AnimCJK files: 所 消
  of the Korean file, 巷 卷 淨 of the Japanese file, 舞 抱 of the Traditional
  Chinese file. Each part is moved and scaled as a whole, its width and its
  height separately. No other stroke changes, and the new strokes take the
  place of the old ones in the order.
- Each character has the Korean exam stroke count now.
- 飽 遍 編 緩 were also changed in earlier sections. Their entries now have the
  op of this section after the earlier ones, and the parts those sections left
  have the exam form now.
- Ops. In `tools/hanja_stroke_fixes.json`, each character's entry ends with one
  `graft` op. In 遷 a `two_dots` op comes before it.

글자: 港 傑 胞 啓 削 鎖 瞬 緩 遷 肖 編 偏 肩 顧 憐 隣 遍 飽
