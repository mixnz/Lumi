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
opens the page. Add translation engines and API keys in the page, section "Engines"; they are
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
