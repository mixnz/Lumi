# Setup

Status: verified 2026-12-23 (Windows, NVIDIA GPU with CUDA 12.8-compatible driver).

Short way: `uv run scripts/dev.py setup` (Node 20+ needed for the web page), then `dev`, `run`, `test`.
The long form:
```
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -e ".[dev,speed,capture,ocr-windows,ocr-rapidocr]"  # ocr-rapidocr = onnxruntime; the model: see below
uv pip install --python .venv\Scripts\python.exe vieneu
```
GPU engine only (NVIDIA; PyTorch must be the CUDA build, and transformers is pinned):
```
uv pip install --python .venv\Scripts\python.exe torch==2.8.0 torchaudio==2.8.0 --index-url https://download.pytorch.org/whl/cu128
uv pip install --python .venv\Scripts\python.exe "transformers==4.57.6"
```
- `.venv/`, `data/`, `spikes/` and `AGENTS.local.md` are git-ignored.
- Not needed: eSpeak NG, ffmpeg, Docker. Optional extras: `speed` (pedalboard, faster speech),
  `capture` (windows-capture, screen and window capture), `ocr-windows` (Windows OCR; also
  needs the English OCR language pack in Windows), `ocr-rapidocr` (ONNX Runtime for the RapidOCR engine; it also needs the recognition model: set
  `LUMI_OCR_MODEL` to the `PP-OCRv6_rec_small.onnx` file, or install the OCR component from the page).
  Without an extra the matching feature reports itself as unavailable in the page.
- Vietnamese OCR (profile language "Tiếng Việt"): users install the component on the Engines page
  (model, ONNX Runtime, and a syllable table counted on the machine; about a minute, 400 MB of memory).
  From source it needs ONNX Runtime and the exported model. Export
  it once (downloads PyTorch into a temporary environment). A packaged copy looks in `models/vietocr`
  beside `Lumi.exe`; `LUMI_OCR_VI_MODEL` names another folder.
  ```
  uv run scripts/export_vietocr.py models/vietocr
  ```
  Optional, corrects wrong marks: build the syllable table once on each machine (downloads about 64 MB;
  never publish the result). Without it lines are read as the model gives them.
  ```
  uv run scripts/build_syllables.py models/vietocr
  ```
- First load of an engine downloads its pinned files (400-600 MB) from Hugging Face.
  Set `HF_HUB_DISABLE_SYMLINKS_WARNING=1` to silence a Windows symlink warning.
- Run Python with `-X utf8` on Windows (voice names contain non-ASCII characters).

## Run
`uv run scripts/dev.py dev` runs with live reload (backend restart on Python changes, page hot reload through Vite;
needs `npm ci --ignore-scripts` in `frontend/`, done by `setup`). Or without watching:
```
.venv\Scripts\python.exe -X utf8 -m lumi
```
The terminal prints the address (default port 18765; the next free port if it is taken) and
opens the page. Add translation engines and API keys in the page, Thiết lập → Dịch; they are
saved in `data/engines.json`. Environment variables still work and the saved settings override
them: `LUMI_TRANSLATOR_PROVIDER`, `LUMI_<NAME>_API_KEY` / `_MODEL` / `_BASE_URL`, `LUMI_ENGINE`
(speech engine loaded at start), `LUMI_PORT`, `LUMI_NO_BROWSER`.
Without a translator model the page warns and lines are shown as translation errors.

## Tests
Lint: `.venv\Scripts\python.exe -m ruff check src tests scripts packaging`. CI (`.github/workflows/ci.yml`) runs lint,
both test suites and the web build on Windows.
`.venv\Scripts\python.exe -X utf8 -m pytest` (fast, no model). `-m slow` loads the real TTS
model (`LUMI_TEST_ENGINE=gpu|cpu|cpu-light`, default `cpu-light`), runs both OCR engines on a
rendered subtitle and captures a real monitor and window.

## Timing log
`data/timing.log` (5 MB, one older file kept; holds the dialogue text) records every step: each
recognition (audio length, time taken), each line sent and how long after its last word, and per line
(`#n`) the wait, translation, voice and playback times. `AUDIO READY` is the total from English text to audio.
