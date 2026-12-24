# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy"]
# ///
"""Build the syllable table that corrects Vietnamese marks, from Vietnamese film subtitles.

    uv run scripts/build_syllables.py models/vietocr

Downloads about 64 MB (or reads ``--corpus``, an already downloaded ``vi.txt.gz``) and takes a few
minutes. The corpus is OpenSubtitles as packaged by OPUS (https://opus.nlpl.eu). Its terms for passing
the data on are not clear, so the table is built on the machine that uses it: do not commit or publish it.
"""

import argparse
import sys
import tempfile
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lumi.ocr.text.syllables import TABLE_FILE, build_table  # noqa: E402

SOURCE = "https://object.pouta.csc.fi/OPUS-OpenSubtitles/v2018/mono/vi.txt.gz"
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output", type=Path, help="the model folder, for example models/vietocr")
    parser.add_argument("--corpus", type=Path, help="an already downloaded vi.txt.gz")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        corpus = args.corpus
        if corpus is None:
            corpus = Path(temporary) / "vi.txt.gz"
            print("downloading the subtitle corpus", flush=True)
            urllib.request.urlretrieve(SOURCE, corpus)
        build_table(corpus, args.output)
    print(f"{args.output / TABLE_FILE} ({(args.output / TABLE_FILE).stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
