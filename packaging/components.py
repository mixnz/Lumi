"""Write ``src/lumi/components.json``: what the optional components download, with checksums.

Run before building (needs network and ``uv``): ``python packaging/components.py``.
Each component lists the wheels it needs (resolved with ``uv pip compile`` for Windows,
Python 3.12, minus everything the core package already contains) and the model files it needs.
The checksums come from PyPI and from the model hosting, and Lumi refuses a download that does
not match them.

Versions are not floating: every package that the Linux speech server also installs keeps the version of
``deploy/linux/requirements.txt`` / ``requirements-vieneu.txt`` (``vieneu`` itself comes only from there), so Windows
and Linux run the same versions. Run this script when you upgrade on purpose (edit those files first), not before every build.
"""

import hashlib
import json
import re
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
    "windows-capture", "winrt-runtime",
    "winrt-Windows.Foundation", "winrt-Windows.Foundation.Collections", "winrt-Windows.Globalization",
    "winrt-Windows.Graphics.Imaging", "winrt-Windows.Media.Ocr", "winrt-Windows.Storage.Streams",
]

# llama.cpp build with the Vulkan backend (runs on NVIDIA, AMD and Intel GPUs); the checksum is the one GitHub publishes.
LLAMA_BUILD = "b13638"
LLAMA_URL = f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA_BUILD}/llama-{LLAMA_BUILD}-bin-win-vulkan-x64.zip"
LLAMA_SHA256 = "3fcf65cb3fcf67e4d8f5aef195891af0b5f789bd2da34deddda16f36cd773b05"
LLAMA_SIZE = 31158109
HF = "https://huggingface.co/tencent/{repo}/resolve/main/{name}"

OCR_MODEL_URL = "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv6/rec/PP-OCRv6_rec_small.onnx"
OCR_MODEL_SHA256 = "6f327246b50388f3c176ae304bd95767ea6dc0c9ae92153ef8cbe210b3c14884"

# VietOCR vgg_seq2seq (Apache-2.0), exported by scripts/export_vietocr.py and attached to a release of this project.
VI_MODEL = "https://github.com/mixnz/Lumi/releases/download/vietocr-model-1/{}"
# OpenSubtitles as packaged by OPUS; downloaded by the user's machine and counted there, never republished.
VI_CORPUS = "https://object.pouta.csc.fi/OPUS-OpenSubtitles/v2018/mono/vi.txt.gz"

# Parakeet TDT 0.6B v2 by NVIDIA (CC BY 4.0), in the ONNX export of the sherpa-onnx project; Silero VAD is MIT.
LISTEN_MODEL = ("https://huggingface.co/csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8/resolve/"
                "c71fb9dd741f3f98f5149db796c59affd29341f3/{}")
VAD_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx"

# Whisper (OpenAI, MIT) converted for CTranslate2 by Systran.
WHISPER_URL = "https://huggingface.co/Systran/faster-whisper-{}/resolve/{}/{}"
WHISPER_MODELS = {  # name: (revision, {file: (sha256, size or None for small files)})
    "base.en": ("3d3d5dee26484f91867d81cb899cfcf72b96be6c", {
        "config.json": ("f3bc3821e9fc76a27bae538e11ae5b677dcdd352b4600429ce7951d398569aeb", None),
        "model.bin": ("2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef", 145216508),
        "tokenizer.json": ("929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df", None),
        "vocabulary.txt": ("ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf", None),
    }),
    "small.en": ("d1d751a5f8271d482d14ca55d9e2deeebbae577f", {
        "config.json": ("666a9605530ac1f61fa8177f3702b4dacec9966749e42610839fcc32661d5fae", None),
        "model.bin": ("62b2a45b05ee59acb4a5341b33ee35e041395d378d418a18acfe4c9e768ee37a", 483545366),
        "tokenizer.json": ("929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df", None),
        "vocabulary.txt": ("ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf", None),
    }),
}


def whisper_files() -> list[dict]:
    files = []
    for model, (revision, entries) in WHISPER_MODELS.items():
        for name, (sha256, size) in entries.items():
            item = {"name": name, "url": WHISPER_URL.format(model, revision, name), "sha256": sha256, "target": f"{model}/{name}"}
            files.append(item if size is None else {**item, "size": size})
    return files


COMPONENTS = [
    {
        "id": "ocr",
        "title": "RapidOCR (đọc chữ chính xác)",
        "description": "Đọc phụ đề trên mọi nền chính xác hơn OCR của Windows, khoảng 100 ms mỗi dòng, dùng 1 luồng CPU.",
        "requirements": ["onnxruntime"],
        "files": [{"name": "PP-OCRv6_rec_small.onnx", "url": OCR_MODEL_URL, "sha256": OCR_MODEL_SHA256, "target": "PP-OCRv6_rec_small.onnx"}],
    },
    {
        "id": "ocr-vi",
        "title": "Đọc tiếng Việt (VietOCR)",
        "description": "Đọc phụ đề tiếng Việt và sửa dấu sai. Khi cài, máy tải dữ liệu phụ đề rồi đếm vài phút để tạo bảng sửa dấu.",
        "requirements": [],
        "requires": ["ocr"],
        "files": [
            {"name": "encoder.onnx", "url": VI_MODEL.format("encoder.onnx"), "sha256": "4dee69e25615d27654ff7fed710e609420d651616f7e304b17a1a7c6b43579bc", "size": 84318322, "target": "encoder.onnx"},
            {"name": "decoder.onnx", "url": VI_MODEL.format("decoder.onnx"), "sha256": "b15c90d6e8b2eb97096dc188c2b58bada8223f343947cf6ce1fa37989fe16ffe", "size": 5141068, "target": "decoder.onnx"},
            {"name": "vi.txt.gz", "url": VI_CORPUS, "sha256": "1aae9970414129b76a4be17dd55f0b9ec6156c1ca0d7a6ec4bee852f453ae2a1", "size": 63689901, "kind": "syllables", "target": ""},
        ],
    },
    {
        "id": "llama-server",
        "title": "Máy chủ dịch trên máy (llama.cpp)",
        "description": "Chương trình chạy mô hình dịch trên GPU của bạn (Vulkan: NVIDIA, AMD, Intel). Tự tải cùng mô hình dịch.",
        "requirements": [],
        "files": [{"name": f"llama-{LLAMA_BUILD}-win-vulkan-x64.zip", "url": LLAMA_URL, "sha256": LLAMA_SHA256, "size": LLAMA_SIZE, "kind": "archive", "target": "server"}],
    },
    {
        "id": "translate-hymt3-1.8b",
        "title": "Dịch offline: Hy-MT3 1.8B (nhẹ)",
        "description": "Mô hình dịch chạy trên máy, cần khoảng 2,3 GB VRAM, ~150 ms mỗi câu. Dịch đúng, hơi cứng; theo bảng từ cố định.",
        "requirements": [],
        "requires": ["llama-server"],
        "files": [{"name": "Hy-MT3-1.8B-Q8_0.gguf", "url": HF.format(repo="Hy-MT3-1.8B-GGUF", name="Hy-MT3-1.8B-Q8_0.gguf"), "sha256": "03e246991a57d31fe01ac203331e032eabd327ffd0098e570411b811f6119af8", "size": 1908528448, "target": "model.gguf"}],
    },
    {
        "id": "translate-hymt3-7b",
        "title": "Dịch offline: Hy-MT3 7B (chất lượng cao)",
        "description": "Chất lượng dịch cục bộ tốt nhất, cần khoảng 5,5 GB VRAM, 0,25–0,6 s mỗi câu. Game cũng dùng VRAM nên cân nhắc.",
        "requirements": [],
        "requires": ["llama-server"],
        "files": [{"name": "Hy-MT3-7B-Q4_K_M.gguf", "url": HF.format(repo="Hy-MT3-7B-GGUF", name="Hy-MT3-7B-Q4_K_M.gguf"), "sha256": "e08a5098918c6615e1a84fbe714637237bfdc832e17761bdde4bb65878eb17c9", "size": 5145531232, "target": "model.gguf"}],
    },
    {
        "id": "speed",
        "title": "Đọc nhanh hơn (giữ nguyên cao độ)",
        "description": "Tăng tốc giọng khi có nhiều câu đang chờ mà không đổi cao độ.",
        "requirements": ["pedalboard"],
    },
    {
        "id": "speech-cpu",
        "title": "Giọng đọc tiếng Việt trên CPU",
        "description": "Cần cho giọng “CPU nhẹ” và “CPU chất lượng cao”. Mô hình giọng (~400 MB) được tải khi nạp giọng lần đầu.",
        # vieneu itself asks for gradio (a web demo Lumi does not use), so it is installed without its dependencies
        "requirements": [
            "sea-g2p", "onnxruntime", "soxr", "kaldi-native-fbank", "tokenizers<0.23", "huggingface_hub", "PyYAML", "librosa",
        ],
        "no_deps": ["vieneu"],
    },
    {
        "id": "listen",
        "title": "Nghe tiếng Anh từ ứng dụng (nhận giọng nói)",
        "description": "Cần cho hồ sơ đọc âm thanh. Mô hình Parakeet của NVIDIA (CC BY 4.0), chạy trên CPU với 2 luồng, thêm khoảng 0,9 GB RAM.",
        "requirements": ["sherpa-onnx==2.0.4"],
        "files": [
            {"name": "encoder.int8.onnx", "url": LISTEN_MODEL.format("encoder.int8.onnx"), "sha256": "928beda4b0aeebed5f577a60d7047a798228073fc3d32782ed3e7526f5760353", "size": 652282309, "target": "encoder.int8.onnx"},
            {"name": "decoder.int8.onnx", "url": LISTEN_MODEL.format("decoder.int8.onnx"), "sha256": "4d097bae3bac5c96018d5293ba39f1b657296102b142affda40378f38b020f41", "size": 7257753, "target": "decoder.int8.onnx"},
            {"name": "joiner.int8.onnx", "url": LISTEN_MODEL.format("joiner.int8.onnx"), "sha256": "77a29f3e5ac7d37074e0af465391b80f314015d5b97f0f90c6c7767f1d56f428", "size": 1739080, "target": "joiner.int8.onnx"},
            {"name": "tokens.txt", "url": LISTEN_MODEL.format("tokens.txt"), "sha256": "ec182b70dd42113aff6c5372c75cac58c952443eb22322f57bbd7f53977d497d", "size": 9384, "target": "tokens.txt"},
            {"name": "silero_vad.onnx", "url": VAD_URL, "sha256": "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6", "size": 643854, "target": "silero_vad.onnx"},
        ],
    },
    {
        "id": "listen-whisper",
        "title": "Nhận giọng nói bằng faster-whisper (để so sánh)",
        "description": "Cách nhận thứ hai cho hồ sơ đọc âm thanh: Whisper base.en và small.en của OpenAI (MIT), chạy trên CPU.",
        "requires": ["listen"],
        "requirements": ["faster-whisper==1.2.1", "ctranslate2==4.9.5"],
        "without": ["onnxruntime"],  # only faster-whisper's own voice filter needs it, which Lumi does not use
        "files": whisper_files(),
    },
    # For the recognition server package (LumiListen) only; it downloads its model itself.
    {
        "id": "listen-server",
        "title": "Recognition runtime",
        "description": "faster-whisper for the recognition server.",
        "server": True,
        "requirements": ["faster-whisper==1.2.1", "ctranslate2==4.9.5"],
        "without": ["onnxruntime"],
    },
    {
        "id": "listen-cuda",
        "title": "NVIDIA CUDA libraries",
        "description": "Lets the recognition server use an NVIDIA GPU.",
        "server": True,
        "requirements": ["nvidia-cublas-cu12==12.9.2.10"],  # the newest with Windows wheels
    },
]


LOCK_FILES = ("requirements.txt", "requirements-vieneu.txt")


def locked_versions() -> dict[str, str]:
    """``{name: version}`` of the versions chosen on purpose for the Linux speech server.

    The lock holds several versions of a package when they differ by Python version or platform
    (``name==1.0 ; python_full_version < '3.13'``); only the ones that apply to this Python and system count.
    """
    from packaging.markers import Marker

    pins: dict[str, str] = {}
    for name in LOCK_FILES:
        for line in (ROOT / "deploy" / "linux" / name).read_text(encoding="utf-8").splitlines():
            match = re.match(r"^([A-Za-z0-9][A-Za-z0-9_.-]*)==([^\s;\\]+)\s*(?:;\s*([^\\]+?))?\s*\\?$", line)
            if match and (match.group(3) is None or Marker(match.group(3)).evaluate()):
                pins[match.group(1).lower().replace("_", "-")] = match.group(2)
    return pins


def compile_pins(requirements: list[str], without: tuple[str, ...] | list[str] = ()) -> dict[str, str]:
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "in.txt"
        source.write_text("\n".join(requirements), encoding="utf-8")
        constraints = Path(folder) / "constraints.txt"
        constraints.write_text("".join(f"{name}=={version}\n" for name, version in locked_versions().items()), encoding="utf-8")
        overrides = Path(folder) / "overrides.txt"  # a marker that never holds removes a package
        overrides.write_text("".join(f"{name}; sys_platform == 'never'\n" for name in without), encoding="utf-8")
        result = subprocess.run(
            ["uv", "pip", "compile", str(source), "--constraint", str(constraints), "--override", str(overrides),
             "--python-platform", "windows",
             "--python-version", PYTHON, "--no-header", "--no-annotate", "-q"],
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
        if tag == "py3-none-win_amd64":
            return 2
        return 9

    best = min(wheels, key=rank, default=None)
    if best is None or rank(best) == 9:
        raise SystemExit(f"No Windows wheel for {name}=={version}")
    return {"name": best["filename"], "url": best["url"], "sha256": best["digests"]["sha256"], "size": best["size"], "kind": "wheel", "target": ""}


def file_part(item: dict) -> dict:
    if "size" in item:  # large files: the checksum is published by the host, so nothing is downloaded here
        return {"name": item["name"], "url": item["url"], "sha256": item["sha256"], "size": item["size"], "kind": item.get("kind", "file"), "target": item["target"]}
    digest, size = hashlib.sha256(), 0
    with urllib.request.urlopen(item["url"], timeout=120) as response:
        while chunk := response.read(1 << 20):
            digest.update(chunk)
            size += len(chunk)
    if digest.hexdigest() != item["sha256"]:
        raise SystemExit(f"{item['name']}: the hosted file does not match the pinned checksum.")
    return {"name": item["name"], "url": item["url"], "sha256": item["sha256"], "size": size, "kind": item.get("kind", "file"), "target": item["target"]}


def main() -> None:
    core = set(compile_pins(CORE_REQUIREMENTS))
    manifest = []
    for component in COMPONENTS:
        pins = {}
        if component["requirements"]:
            pins = compile_pins(CORE_REQUIREMENTS + component["requirements"], component.get("without", []))
        names = sorted(name for name in pins if name not in core)
        parts = [pick_wheel(name, pins[name]) for name in names]
        for name in component.get("no_deps", []):
            version = locked_versions().get(name)
            if version is None:
                raise SystemExit(f"{name} has no pinned version in deploy/linux/requirements-vieneu.txt")
            parts.append(pick_wheel(name, version))
        parts += [file_part(item) for item in component.get("files", [])]
        entry = {"id": component["id"], "title": component["title"], "description": component["description"], "requires": component.get("requires", []), "parts": parts}
        if component.get("server"):
            entry["server"] = True
        manifest.append(entry)
        print(f"{component['id']}: {len(parts)} parts, {sum(p['size'] for p in parts) / 2**20:.0f} MiB")
    OUT.write_text(json.dumps({"components": manifest}, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("wrote", OUT)


if __name__ == "__main__":
    sys.exit(main())
