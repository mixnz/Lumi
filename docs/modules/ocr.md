# OCR

Status: implemented (`src/lumi/ocr/`, `ocr_source.py`): engines, line locator, preprocessing,
consensus, change detection and dedupe. Tests: `tests/test_ocr_*.py`.

## Interface
`OcrEngine.recognize(image) -> str` (one block of text, lines joined with spaces).

## Engines
- **`rapidocr` (default once installed).** The PP-OCRv6 small recognition model run directly on
  ONNX Runtime, CPU, one thread (`ocr/recognizer.py`: NumPy + `onnxruntime`; the RapidOCR
  library itself is not used or shipped). Lumi finds the text lines itself (`ocr/locate.py`) and
  only the recognizer reads them. The library's detector was the cost: its default rescales a thin
  strip up to a 736 px short side (about 1.2 s, 12 CPU-seconds on 4 threads for one 4K crop).
  The model carries its character list; preprocessing and CTC decoding follow the reference and
  give identical output to the library (30 of 30 reads equal; a very long line is shrunk to at most
  2000 px first, as the library does, which also reads better than a plain resize).
  Needs the `ocr` component (model + `onnxruntime`, `ops/build.md`); without it the engine reports
  itself unavailable and new regions use Windows OCR. Portable to other platforms.
- **`windows`.** The OCR built into Windows (about 20 ms, no model; needs the English language
  pack), on a soft-whiteness image (below). Weaker on pale text over bright backgrounds.
Both stay behind `OcrEngine`; the region's `engine` field chooses (new regions: `rapidocr`).

## Line locator (`ocr/locate.py`)
`find_lines(rgb) -> [[box, ...], ...]`: one list of candidate boxes per text line, top to bottom.
- Text = edges packed closely on the minimum-colour channel, relative to local brightness.
  Two edge maps: *strict* (strongest 4% of the crop, never below a contrast floor) and *loose*
  (edge vs the strongest edge nearby, sees pale text on a bright sky). Loose only adds candidates
  to lines the strict map found, or stands alone when strict finds nothing.
- Rows first (the empty rows between lines), then columns per line; separate pieces become
  candidates: all text-like pieces, the pieces chained to the strongest, the strongest alone
  (texture next to the text can otherwise stretch the box). Near-identical boxes are dropped.
- 4K crops are located on a copy shrunk to 1200 px wide; boxes map back to full resolution.
- Sizes scale with crop height, so the region must be drawn around the subtitle. A region much
  taller than the text (text under ~1/8 of its height) is not located reliably.
- `RapidOcr.recognize` reads every candidate of a line and keeps the one with the highest
  `len(text) * score` (a cut-off line reads confidently but short; noise reads long but doubtful).
  A line scoring under 0.6 is dropped, as is a confident but implausible one (`ocr/plausible.py`: a word
  over 24 characters, a long word mixing letters and digits, an underscore), so empty regions give `""`. Crops are not recoloured: the raw
  pixels read best.

## Measured (14 single-line 4K crops + 2 two-line 5K images, several region sizes)
| Setup | Mean | Worst | Time (wall = CPU, 1 thread) |
|---|---|---|---|
| RapidOCR library defaults (detector + recognizer) | 92 | 0 (some lines lost) | ~1.2 s, ~12 CPU-s |
| recognizer only, whole strip | 78 | 54 | 34 ms |
| **Lumi locator + recognizer (current)** | **99.5** | 94 (hard line) | **~125-220 ms** (locator ~25 ms, ~2 reads per line at 50-100 ms, load-dependent) |
| same, two-line images, tight to 50%-high regions | 99-100 | 99 | 220-320 ms |
| Windows OCR, whiteness, medoid of 3 scales | 97.4 | 71 | ~60 ms |
On a 62 s clip (4K, 30 fps, five subtitle lines fading in and out, a region 0.84-0.96 of the
height), reading every third frame: 100% exact on all frames of 'The fallen leaves tell a story.'
(53 frames), the hard 'The great Elden Ring was shattered.' (33 frames), and 'In our home...'
(88 of 89; one frame misread one character); 99.4 mean for the two long lines (a missing space in
some frames); the medoid over the frames is 100% for all five lines. Only 2 of 619 reads were
garbage, during fades. The hard still image above is a bad frame; real playback reads it.
Empty or smooth regions return `""`. Two-line subtitles are read line by line. The locator is
the cost: reading a line is about 30-50 ms. The one weak case is a small serif line with a thin shadow
over fire texture (reads "The grear Elden Ring was shantered.", 94). A margin of one line height
beside the text helps the recognizer (86 -> 94; 0.7 and 1.5-3 line heights are worse); vertical
margin is small (1/8 line) because it shrinks the text in the recognizer's fixed 48 px input.
Tried to reach 100 on that line, none helped: other recognition models (v6 tiny 97.5, v6 medium
99.1 at 7 s, v5/v4 English or Latin 92-98), resizing the crop, unsharp, whiteness map (alone 99.4;
raw + whiteness voting 99.5), fewer duplicate boxes (faster but 86). The recognizer's input height is
fixed at 48 px, so the speed cannot be raised by shrinking the crop; 2 threads save ~30% wall time
for ~40% more CPU.
Tried and rejected as slower or worse: library detector on a shrunk copy (127-240 ms, lines
missed on thin strips), 2-4 threads (saves ~30 ms, costs 30-60% more CPU), a gap-ratio row split.

## Windows OCR preprocessing (`preprocess.py`)
- Soft whiteness map: `w = (min(R, G, B) / 255) ** gamma` (gamma 2), rescaled to 0..1 over the
  crop, output `255 * (1 - w)` as gray (dark text on white). A pixel counts as text only when all
  three channels are bright, so coloured bright backgrounds stay out. Numpy only.
- Downscaling to 0.75 / 0.5 helps (97.0 / 97.3 vs 94.9): small text suits the engine.
- Medoid of scales 1.0, 0.75, 0.5 gives 97.4 mean / 71 worst (~60 ms). The scales disagree
  (< 0.9) on the hard line (0.72) and agree (>= 0.95) on the rest.
- No better: gamma 1.5/3, upscaling, CLAHE (60-71), RGB/HSV thresholds (0-30), top-hat (13-96,
  fails the hard lines), Sobel/Laplacian edges, adaptive and Sauvola threshold, Otsu, colour mask,
  cropping to the text, sliding windows, black-hat, dictionary plausibility (95-96, worst 49).
  Windows OCR consistently misses words in white text with a thin dark shadow on near-white
  background; no rendering fixed it (best 82 with settings tuned on that image).

## Several readings of one line (`ocr/consensus.py`, `ocr/reader.py`)
`best_reading(readings)` picks the reading closest to all the others (medoid by normalized
similarity; ties go to the longer text). `read_region` takes up to 3 readings of the stable
region with crops shifted by a few pixels (Windows OCR only; RapidOCR reads once), ends at once on
a blank first reading and early when two readings agree at >= 0.95. Windows OCR: 1 reading mean
94.9 (worst 49), 3 readings 96.9 (worst 75).
Each reading is first cut down to one copy of its sentence (`collapse_repeats`), then readings clearly worse by
`Language.quality` (`best_reading(readings, quality)`) are left out before the medoid is taken.

## Languages (`languages.py`)
The profile's `source_language` (`en` default, `vi`) chooses:
- the Windows OCR language pack (`en-US`, `vi`); RapidOCR reads English only and reports itself
  unavailable for other languages; the registry keeps one engine per (name, language);
- a tidy step run on the reading of either engine before the noise and dedupe checks. English:
  characters that look like English letters are replaced (`ocr/lookalikes.py`): letters of other
  alphabets always ("ß" -> "B", Greek capitals), math signs and shapes only inside a word, symbols
  real text uses ("$", "@", "|") only between two letters (an email address keeps its "@"); full-width forms become plain; an accent
  on a Latin letter is dropped ("Thé" -> "The"), a lone `|` or `l` becomes `I`, a 0 or 1 between
  lowercase letters becomes `o` or `l`; an unknown token made of a function word and a known word
  is split ("ofthe"). Words of the profile's never-translate list and glossary
  stay as read. Vietnamese: no change;
- whether the line is translated: `vi` is read-only, shown and spoken as read, no translator.

## Noise filter (`ocr/vocabulary.py`)
Grass, rocks and edges make an engine invent letters ("MIXXADNX", "AMN", "WA"). After the language
tidy step, a reading is kept only when it holds a real word (`Language.is_real`; English: about
43,000 common words in `ocr/words_en.txt`, from the SCOWL database, licence in the file header):
one known word of 3+ letters, or most of a short line known, or a lone interjection ("No.", "Oh!").
Words of the profile's never-translate list and glossary always count. A dropped reading is treated
as an empty one (it does not count as text on screen) and logged once per different text.
A sentence read twice in a row ("A b c. A b c.") is collapsed to one (`consensus.collapse_repeats`). So is a
line that starts with its own first three words again and holds a clearly worse copy ("A war from whidtnalordaose
A war from which no lord arose", a shadow or outline read as a second line): the better copy is kept. Copies that
are both read well and not near identical are left alone (a sentence can be said twice on purpose).
Vietnamese has no word list yet, so nothing is dropped there.

## Holding a doubtful reading (`ocr/hold.py`)
Text still appearing reads wrong first and right a moment later, and a spoken line cannot be taken
back. A reading is sure when every word is known (quality 1.0; profile names count) and, for
RapidOCR, its confidence is at least 0.9; a sure one goes out at once. Confidence alone is no
guide: a wrong word has scored higher than the right line. Otherwise the reading is held and the
region read again every 0.3 s, changed or not, until a sure reading of the same line (similarity
>= 0.6) arrives, or the readings stay unchanged for 1 s: then the best held one is spoken: the
letters (spaces and punctuation aside) read most often, then the highest quality; spaces other
readings of those letters have are put back when that gives more known words (`ocr/spacing.py`),
and a line that becomes sure that way goes out at once. When the text leaves (0.6 s empty), or after 6 s of changing
readings, the best is spoken only if its confidence reached 0.95. A different line releases the
held one the same way. A manual scan that ends speaks what it holds. The log shows `held`.

## Cleanup and dedupe
- Join wrapped lines, collapse spaces. Text with fewer than 2 letters is noise and is ignored.
- Per region, `Deduper(threshold=0.9, memory=5, quality)`: a line is ignored when, normalized (lowercase,
  punctuation and spacing dropped), it is a copy of one of the last 5 accepted lines: at least 0.9 similar;
  or a part of it (>= 12 letters, 90% inside it: a cut-off reading); or it said twice or more in a row; or at
  least 0.8 similar but clearly worse by `Language.quality`. A line that only grew ("Welcome" then "Welcome back,
  traveler") is new. A better reading that follows a worse accepted one is also new (known limit).
  A blank read clears that memory, so a line can come back after the region emptied.
- `Language.quality(text, keep)`: 0..1, the share of letters in known words (English: `known_letter_share` with the
  word list; other languages: always 1, so nothing is called worse there). It only compares readings of one text.

## Read log
Every read is logged to the console and to `data/ocr_reads.log` (1 MB, one older file kept): each
RapidOCR line with its confidence, then the text with its quality and outcome (`new`, `held`,
`repeat`, `noise`), and `empty` when a line goes away. It holds text seen on screen and stays on this machine.

## Tests
Table tests for cleanup, dedupe, holding, preprocessing and the locator (synthetic subtitles);
`RapidOcr` with a stand-in recognizer; real engines on rendered subtitles are slow tests.

## Paragraphs
OCR text keeps one newline per paragraph break: a line whose centre is far below the previous one
(`join_lines`: Windows factor 1.9, RapidOCR 1.7, times the line height) starts a new paragraph; closer
lines join with a space. `OcrSource` then submits each paragraph on its own, so each is translated, spoken and shown separately
(the whole text is still deduped as one). A paragraph longer than six overlay rows is cut with "…".
