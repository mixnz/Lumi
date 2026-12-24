# OCR text handling (every engine)

Status: implemented (`ocr/base.py`, `ocr/readings/reader.py`, `ocr/readings/hold.py`, `ocr/text/spacing.py`, `ocr/readings/consensus.py`,
`ocr/text/vocabulary.py`, `languages.py`, `ocr/image/tracker.py`). Engines and line finding: `ocr.md`.

## Several readings of one line (`ocr/readings/consensus.py`, `ocr/readings/reader.py`)
`best_reading(readings)` picks the reading closest to all the others (medoid by normalized
similarity; ties go to the longer text). `read_region` takes up to 3 readings of the stable
region with crops shifted by a few pixels (as many as the engine's `readings`: Windows 3, RapidOCR 1), ends at once on
a blank first reading and early when two readings agree at >= 0.95. Windows OCR: 1 reading mean
94.9 (worst 49), 3 readings 96.9 (worst 75).
Each reading is first cut down to one copy of its sentence (`collapse_repeats`), then readings clearly worse by
`Language.quality` (`best_reading(readings, quality)`) are left out before the medoid is taken.

## Languages (`languages.py`)
The profile's `source_language` (`en` default, `vi`) chooses:
- the engine: `en` is read by the region's engine (RapidOCR reads English only), `vi` always by
  `vietocr` (`ocr.md`); the registry keeps one engine per (name, language);
- a tidy step run on the reading of any engine before the noise and dedupe checks. English:
  characters that look like English letters are replaced (`ocr/text/lookalikes.py`): letters of other
  alphabets always ("ß" -> "B", Greek capitals), math signs and shapes only inside a word, symbols
  real text uses ("$", "@", "|") only between two letters (an email address keeps its "@"); full-width forms become plain; an accent
  on a Latin letter is dropped ("Thé" -> "The"), a lone `|` or `l` becomes `I`, a 0 or 1 between
  lowercase letters becomes `o` or `l`; an unknown token made of a function word and a known word
  is split ("ofthe"). Words of the profile's never-translate list and glossary
  stay as read. Vietnamese: only glued English words are split ("Bookof"); tokens with a Vietnamese
  mark are never touched;
- whether the line is translated: `vi` is read-only, shown and spoken as read, no translator.

## Noise filter (`ocr/text/vocabulary.py`)
Grass, rocks and edges make an engine invent letters ("MIXXADNX", "AMN", "WA"). After the language
tidy step, a reading is kept only when it holds a real word (`Language.is_real`; English: about
43,000 common words in `ocr/text/words_en.txt`, from the SCOWL database, licence in the file header):
one known word of 3+ letters, or most of a short line known, or a lone interjection ("No.", "Oh!").
Words of the profile's never-translate list and glossary always count. A dropped reading is treated
as an empty one (it does not count as text on screen) and logged once per different text.
A sentence read twice in a row ("A b c. A b c.") is collapsed to one (`consensus.collapse_repeats`). So is a
line that starts with its own first three words again and holds a clearly worse copy ("A war from whidtnalordaose
A war from which no lord arose", a shadow or outline read as a second line): the better copy is kept. Copies that
are both read well and not near identical are left alone (a sentence can be said twice on purpose).
Vietnamese has no word list yet, so nothing is dropped there.

## Holding a doubtful reading (`ocr/readings/hold.py`)
Text still appearing reads wrong first and right a moment later, and a spoken line cannot be taken
back. A reading is sure when every word is known (quality 1.0; profile names count) and the
engine's confidence is at least 0.9; a sure one goes out at once. An engine without a confidence
(Windows) is trusted only after reading the same letters twice, both to speak a line at once and
to speak one that left the screen. Confidence alone is no
guide: a wrong word has scored higher than the right line. Otherwise the reading is held and the
region read again every 0.3 s, changed or not, until a sure reading of the same line (similarity
>= 0.6) arrives, or the readings stay unchanged for 1 s: then the best held one is spoken: the
letters (spaces and punctuation aside) read most often, then the highest quality; spaces other
readings of those letters have are put back when that gives more known words (`ocr/text/spacing.py`),
and a line that becomes sure that way goes out at once. When the text leaves (0.6 s empty), or after 6 s of changing
readings, the best is spoken only if its confidence reached 0.95. A different line releases the
held one the same way. A manual scan that ends speaks what it holds. The log shows `held`.

An engine whose scores run low (`keep_confidence`, `vietocr`) is never sure by its score: the same
letters twice go out once the line has been held 2 s (`VOTE_S`: readings of text still fading in are the
worst), and a line that left, or stayed unchanged that long, is spoken from its
most confident reading (at least `keep_confidence`), even if read only once. Its words are voted on by
all readings of the line (`ocr/readings/voting.py`): the best-supported reading gives the words and order, each
word is replaced by the one with the most confidence behind it, punctuation any reading saw stays.
On the 22 subtitles of a test video, exactly right when waiting 1.5 s: 13, 2-3 s: 15.

For such an engine a reading seen only once that is much like the line just spoken is dropped: it is that
line read garbled while fading out.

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
In developer mode only (off by default), every read is logged to the console and to `data/ocr_reads.log` (1 MB, one older file kept): each
line with its confidence (`-` without one), then the text with its quality and outcome (`new`, `held`,
`repeat`, `noise`), and `empty` when a line goes away. It holds text seen on screen and stays on this machine.

## Paragraphs
OCR text keeps one newline per paragraph break: a line whose centre is far below the previous one
(`join_lines`: the engine's `paragraph_factor`, Windows 1.9, RapidOCR 1.7, times the line height) starts a new paragraph; closer
lines join with a space. `OcrSource` then submits each paragraph on its own, so each is translated, spoken and shown separately
(the whole text is still deduped as one). A paragraph longer than six overlay rows is cut with "…".
