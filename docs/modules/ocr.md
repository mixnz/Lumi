# OCR

Status: implemented (`src/lumi/ocr/`, `screen/ocr_source.py`): engines (Windows, RapidOCR, VietOCR), line locator, preprocessing,
consensus, change detection and dedupe. Tests: `tests/test_ocr_*.py`.

## Interface
Layout of `ocr/`: `base.py` (shared by all engines), `engines/` (one file per engine, their model
runners and the registry), `image/` (locator, preprocessing, change tracker), `readings/` (several
readings, voting, holding, read log), `text/` (words, noise, look-alikes, Vietnamese marks).

An engine subclasses `ocr/base.py` `BaseOcr` and implements one method,
`read_lines(rgb) -> [OcrLine(text, top, bottom, confidence or None)]`. The base class turns that
into `read(rgb) -> OcrReading(text, confidence)` (score minimum, noise filter `ocr/text/plausible.py`,
paragraphs) and `recognize(rgb) -> str`. Everything in `ocr-text.md` then applies.

To add an engine: subclass `BaseOcr` (or pass a one-line recognizer to `LocatedLinesOcr`, which
uses the line locator below), set `name`, `readings`, `min_confidence`, `paragraph_factor`, and
register it in `EngineRegistry.default`.

## Engines
- **`rapidocr` (default once installed).** The PP-OCRv6 small recognition model run directly on
  ONNX Runtime, CPU, one thread (`ocr/engines/rapidocr_model.py`: NumPy + `onnxruntime`; the RapidOCR
  library itself is not used or shipped). Lumi finds the text lines itself (`ocr/image/locate.py`) and
  only the recognizer reads them. The library's detector was the cost: its default rescales a thin
  strip up to a 736 px short side (about 1.2 s, 12 CPU-seconds on 4 threads for one 4K crop).
  The model carries its character list; preprocessing and CTC decoding follow the reference and
  give identical output to the library (30 of 30 reads equal; a very long line is shrunk to at most
  2000 px first, as the library does, which also reads better than a plain resize).
  Needs the `ocr` component (model + `onnxruntime`, `ops/build.md`); without it the engine reports
  itself unavailable and new regions use Windows OCR. Portable to other platforms.
- **`windows`.** The OCR built into Windows (about 20 ms, no model; needs the English language
  pack), on a soft-whiteness image (below). Weaker on pale text over bright backgrounds.
All stay behind `OcrEngine`; the region's `engine` field chooses (new regions: `rapidocr`), except for a
language with its own engine (below).

## Vietnamese engine (`vietocr`, `ocr/engines/vietocr_model.py`)
VietOCR `vgg_seq2seq` on ONNX Runtime, CPU, one thread, without PyTorch; lines found by `ocr/image/locate.py`.
Reason: Windows OCR offers no Vietnamese pack and the RapidOCR model lacks most Vietnamese letters.
- A Vietnamese profile always reads with it, whatever the region's engine says, and the region
  editor hides the engine choice. English profiles cannot pick it.
- Model files: `encoder.onnx` + `decoder.onnx` in `models/vietocr` beside the program (or the folder
  `LUMI_OCR_VI_MODEL`), written by
  `scripts/export_vietocr.py` (`ops/setup.md`). No downloadable component yet (`plan/README.md`).
  Without them the engine reports itself unavailable.
- Preprocessing (Pillow Lanczos, height 32, width 32-512) and greedy decoding follow the reference:
  the export gave the same text as the PyTorch original on 79 of 79 lines.
- A line wider than 14 times its height is cut at word gaps and read in parts: the model drops words
  from denser lines. Long rendered subtitles right (>= 97% of characters): 51 of 60 at 14, 31 at 18.
- Confidence (mean character probability; for a line read in parts, of its weakest part): right lines score 0.7-0.9, text-free areas at most 0.39
  (60 samples), so the shared 0.6 minimum drops noise. It is too low for the hold's "sure" mark, so
  the engine sets `keep_confidence = 0.6` for the hold, which also votes word by word (`ocr-text.md`).
- A candidate box scoring under 0.6 never competes with another: on busy backgrounds the model loops into
  very long junk, which would win the choice by length and take the right line with it.
- Limits: heavy outlined italic capitals are not read (dropped or wrong); confusions such as
  "vỡ" -> "với" happen; a trailing full stop is often lost; 0.3-1.5 s per line (several candidate
  boxes, long lines in parts).

Model comparison on 7 real screenshots (cropped lines, % characters right): VietOCR transformer
(GPU) 94, seq2seq (CPU) 88, PP-OCR Latin 84, Tesseract 79.

### Mark correction (`ocr/text/syllables.py`)
The model's mistakes are mostly marks, and its weakest-character probability separates them well
(AUC 0.91-0.92 on two test videos). A syllable under 0.9 may be swapped for one with the same letters;
a Viterbi pass picks each clause from syllable-pair counts. Names and English words are left alone.
The table `models/vietocr/syllables.npz` is optional and built on the machine that uses it
(component `ocr-vi`, or `scripts/build_syllables.py`), from OpenSubtitles (terms for passing it on unclear:
never commit or publish it). On the two videos, exact subtitles without / with it: 13 -> 18 of 22 and
9 -> 19 of 27. Wikipedia counts did worse on the second (12): no dialogue words.

### Words from the margin
A box keeps a margin beside the text, and a textured one can read as a word. A first or last word whose
weakest character is under 0.3 is checked by reading again with 0.7 box heights cut off that end (less
than the margin); if it is gone, it was not text. A side on the region's edge has no margin: no cut.

## Line locator (`ocr/image/locate.py`)
`find_lines(rgb) -> [[box, ...], ...]`: one list of candidate boxes per text line, top to bottom.
- Text = edges packed closely on the minimum-colour channel, relative to local brightness.
  Two edge maps: *strict* (strongest 4% of the crop, never below a contrast floor) and *loose*
  (edge vs the strongest edge nearby, sees pale text on a bright sky). Loose only adds candidates
  to lines the strict map found, or stands alone when strict finds nothing.
- Rows first (the empty rows between lines), then columns per line; separate pieces become
  candidates: all text-like pieces, the pieces chained to the strongest, the strongest alone
  (texture next to the text can otherwise stretch the box). Near-identical boxes are dropped.
- A third *sharp* map (steepest 2% of edges, absolute) is used only when the other two smear text and a
  textured background into one line over 1.8x taller than the sharp lines inside it (blown-out glare);
  those lines then replace the tall one.
- 4K crops are located on a copy shrunk to 1200 px wide; boxes map back to full resolution.
- Sizes scale with crop height, so the region must be drawn around the subtitle. A region much
  taller than the text (text under ~1/8 of its height) is not located reliably.
- `RapidOcr.recognize` reads every candidate of a line and keeps the one with the highest
  `len(text) * score` (a cut-off line reads confidently but short; noise reads long but doubtful).
  A line scoring under 0.6 is dropped, as is a confident but implausible one (`ocr/text/plausible.py`: a word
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

## Windows OCR preprocessing (`ocr/image/preprocess.py`)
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

## Tests
Table tests for cleanup, dedupe, holding, preprocessing and the locator (synthetic subtitles);
`RapidOcr` with a stand-in recognizer; real engines on rendered subtitles are slow tests.
