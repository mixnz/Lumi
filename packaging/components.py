"""Write ``src/lumi/components.json``: what the optional components download, with checksums.

Run before building (needs network and ``uv``): ``python packaging/components.py``.
Each component lists the wheels it needs (resolved with ``uv pip compile`` for Windows,
Python 3.12, minus everything the core package already contains) and the model files it needs.
The checksums come from PyPI and from the model hosting, and Lumi refuses a download that does
not match them.
"""

import hashlib
import json
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "src" / "lumi" / "components.json"
PYTHON = "3.12"

# What the packaged core already contains (see build.py): the components get everything else.
CORE_REQUIREMENTS = [
    "numpy", "httpx", "fastapi", "uvicorn[standard]", "soundfile", "sounddevice", "pillow",
    "opencv-python-headless", "pedalboard", "windows-capture", "winrt-runtime",
    "winrt-Windows.Foundation", "winrt-Windows.Foundation.Collections", "winrt-Windows.Globalization",
    "winrt-Windows.Graphics.Imaging", "winrt-Windows.Media.Ocr", "winrt-Windows.Storage.Streams",
]

OCR_MODEL_URL = "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv6/rec/PP-OCRv6_rec_small.onnx"
OCR_MODEL_SHA256 = "6f327246b50388f3c176ae304bd95767ea6dc0c9ae92153ef8cbe210b3c14884"

COMPONENTS = [
    {
        "id": "ocr",
        "title": "RapidOCR (text recognition)",
        "description": "Accurate reading of subtitles on any background, about 100 ms per line, one CPU thread.",
        "requirements": ["onnxruntime"],
        "files": [{"name": "PP-OCRv6_rec_small.onnx", "url": OCR_MODEL_URL, "sha256": OCR_MODEL_SHA256, "target": "PP-OCRv6_rec_small.onnx"}],
    },
    {
        "id": "speech-cpu",
        "title": "Vietnamese speech on the CPU",
        "description": "Text to speech for the cpu and cpu-light engines. The voice models are downloaded when an engine is first loaded.",
        # vieneu itself asks for gradio (a web demo Lumi does not use), so it is installed without its dependencies
        "requirements": [
            "sea-g2p", "onnxruntime", "soxr", "kaldi-native-fbank", "tokenizers", "huggingface_hub", "PyYAML", "librosa",
        ],
        "no_deps": ["vieneu"],
    },
]


def compile_pins(requirements: list[str]) -> dict[str, str]:
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "in.txt"
        source.write_text("\n".join(requirements), encoding="utf-8")
        result = subprocess.run(
            ["uv", "pip", "compile", str(source), "--python-platform", "windows", "--python-version", PYTHON,
             "--no-header", "--no-annotate", "-q"],
            capture_output=True, text=True, check=True,
        )
    pins = {}
    for line in result.stdout.splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "==" in line:
            name, version = line.split("==", 1)
            pins[name.lower().replace("_", "-")] = version.split(";")[0].strip()
    return pins


def pick_wheel(name: str, version: str) -> dict:
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=60) as response:
        files = json.load(response)["urls"]
    wheels = [f for f in files if f["filename"].endswith(".whl") and not f.get("yanked")]

    def rank(item: dict) -> int:
        tag = item["filename"][:-4].split("-", 2)[-1]
        if tag.endswith("none-any"):
            return 1
        if f"cp{PYTHON.replace('.', '')}" in tag and "win_amd64" in tag:
            return 0
        if "abi3" in tag and "win_amd64" in tag:
            return 2
        return 9

    best = min(wheels, key=rank, default=None)
    if best is None or rank(best) == 9:
        raise SystemExit(f"No Windows wheel for {name}=={version}")
    return {"name": best["filename"], "url": best["url"], "sha256": best["digests"]["sha256"], "size": best["size"], "kind": "wheel", "target": ""}


def file_part(item: dict) -> dict:
    digest, size = hashlib.sha256(), 0
    with urllib.request.urlopen(item["url"], timeout=120) as response:
        while chunk := response.read(1 << 20):
            digest.update(chunk)
            size += len(chunk)
    if digest.hexdigest() != item["sha256"]:
        raise SystemExit(f"{item['name']}: the hosted file does not match the pinned checksum.")
    return {"name": item["name"], "url": item["url"], "sha256": item["sha256"], "size": size, "kind": "file", "target": item["target"]}


def main() -> None:
    core = set(compile_pins(CORE_REQUIREMENTS))
    manifest = []
    for component in COMPONENTS:
        pins = compile_pins(CORE_REQUIREMENTS + component["requirements"])
        names = sorted(name for name in pins if name not in core)
        parts = [pick_wheel(name, pins[name]) for name in names]
        for name in component.get("no_deps", []):
            version = compile_pins([name + "==" + _latest(name)]).get(name) or _latest(name)
            parts.append(pick_wheel(name, version))
        parts += [file_part(item) for item in component.get("files", [])]
        manifest.append({"id": component["id"], "title": component["title"], "description": component["description"], "parts": parts})
        print(f"{component['id']}: {len(parts)} parts, {sum(p['size'] for p in parts) / 2**20:.0f} MiB")
    OUT.write_text(json.dumps({"components": manifest}, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("wrote", OUT)


def _latest(name: str) -> str:
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/json", timeout=60) as response:
        return json.load(response)["info"]["version"]


if __name__ == "__main__":
    sys.exit(main())
