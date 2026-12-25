"""Build the portable Windows package: ``python packaging/build.py``.

Output: ``dist/Lumi/`` (run ``Lumi.exe``) and ``dist/Lumi-<version>-win64.zip``.
``python packaging/build.py speech`` builds the speech server for another PC instead:
``dist/LumiSpeech/`` (run ``LumiSpeech.exe``) and ``dist/LumiSpeech-<version>-win64.zip``;
``python packaging/build.py listen`` does the same for the recognition server (``dist/LumiListen/``).
One small package: Lumi without the speech runtime and the text-recognition model. Those are
optional components that Lumi downloads when the user asks (``src/lumi/components.py``);
``components.json`` is committed; run ``python packaging/components.py`` only to upgrade on purpose (see its docstring).
Needs the project installed with its extras and ``pyinstaller`` (``pip install .[build]``).
"""

import shutil
import sys
import zipfile
from pathlib import Path

import PyInstaller.__main__

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from lumi import __version__  # noqa: E402

# Packages that carry data files or native libraries PyInstaller cannot see by itself.
COLLECT_ALL = ["windows_capture", "sounddevice", "soundfile", "winrt", "pycaw", "comtypes"]
HIDDEN = ["lumi.speech.ducking_windows", "uvicorn.logging", "uvicorn.loops.auto", "uvicorn.protocols.http.auto", "uvicorn.protocols.websockets.auto", "uvicorn.lifespan.on"]
# Left out of the package: they are downloaded as components, or are not used at all.
EXCLUDE = [
    "onnxruntime", "rapidocr", "vieneu", "sea_g2p", "soxr", "kaldi_native_fbank", "tokenizers", "huggingface_hub",
    "librosa", "numba", "llvmlite", "scipy", "sklearn", "pandas", "joblib", "shapely", "pyclipper",
    "torch", "torchaudio", "torchvision", "transformers", "triton",
    "gradio", "gradio_client", "pytest", "tkinter", "matplotlib", "cv2", "pedalboard", "sherpa_onnx",
    "faster_whisper", "ctranslate2", "av",
]


# What a user keeps beside the program. PyInstaller empties dist/Lumi, so a rebuild must put these back.
USER_FOLDERS = ("data", "components", "models")


SPEECH_EXCLUDE = [
    name for name in EXCLUDE if name not in ("huggingface_hub", "tokenizers")
] + ["PIL", "sounddevice", "windows_capture", "winrt", "pycaw", "comtypes"]
SPEECH_COLLECT_ALL = ["soundfile", "zeroconf"]
SPEECH_HIDDEN = [name for name in HIDDEN if name != "lumi.speech.ducking_windows"]
# The recognition server downloads faster-whisper and what it needs, hub client included.
LISTEN_EXCLUDE = EXCLUDE + [name for name in SPEECH_EXCLUDE if name not in EXCLUDE]


def build_server(server: str, entry: str, readme: str, excluded: list[str]) -> None:
    """A server for another PC: a small console program; its engine is downloaded on first start."""
    dist, work = ROOT / "dist", ROOT / "build"
    keep = ROOT / "dist-keep"
    shutil.rmtree(keep, ignore_errors=True)
    for name in USER_FOLDERS:
        if (dist / server / name).is_dir():
            keep.mkdir(exist_ok=True)
            shutil.move(str(dist / server / name), str(keep / name))
    args = [
        str(ROOT / "packaging" / entry),
        "--name", server, "--distpath", str(dist), "--workpath", str(work / server), "--specpath", str(work),
        "--noconfirm", "--clean", "--paths", str(ROOT / "src"),
        "--add-data", f"{ROOT / 'src' / 'lumi' / 'components.json'};lumi",
    ]
    for name in SPEECH_COLLECT_ALL:
        args += ["--collect-all", name]
    for name in SPEECH_HIDDEN:
        args += ["--hidden-import", name]
    for name in excluded:
        args += ["--exclude-module", name]
    PyInstaller.__main__.run(args)
    target = dist / server
    for name in USER_FOLDERS:
        if (keep / name).is_dir():
            shutil.move(str(keep / name), str(target / name))
    shutil.rmtree(keep, ignore_errors=True)
    (target / "README.txt").write_text(
        (ROOT / "packaging" / readme).read_text(encoding="utf-8").replace("{version}", __version__),
        encoding="utf-8",
        newline="\n",
    )
    archive = dist / f"{server}-{__version__}-win64.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in sorted(target.rglob("*")):
            if path.is_file() and path.relative_to(target).parts[0] not in USER_FOLDERS:
                zf.write(path, Path(server) / path.relative_to(target))
    print(f"Built {archive} ({archive.stat().st_size / 2**20:.0f} MiB)")


def main() -> None:
    if sys.argv[1:] == ["speech"]:
        build_server("LumiSpeech", "speech_entry.py", "README-speech.txt", SPEECH_EXCLUDE)
        return
    if sys.argv[1:] == ["listen"]:
        build_server("LumiListen", "listen_entry.py", "README-listen.txt", LISTEN_EXCLUDE)
        return
    if not (ROOT / "src" / "lumi" / "web" / "react" / "page.js").is_file():
        sys.exit("The web parts are not built. Run: uv run scripts/dev.py build-web")
    dist, work = ROOT / "dist", ROOT / "build"
    keep = ROOT / "dist-keep"  # outside build/ and dist/, which PyInstaller cleans
    shutil.rmtree(keep, ignore_errors=True)
    for name in USER_FOLDERS:
        if (dist / "Lumi" / name).is_dir():
            keep.mkdir(exist_ok=True)
            shutil.move(str(dist / "Lumi" / name), str(keep / name))
    args = [
        str(ROOT / "packaging" / "lumi_entry.py"),
        "--name", "Lumi",
        "--distpath", str(dist),
        "--workpath", str(work),
        "--specpath", str(work),
        "--noconfirm", "--clean",
        "--paths", str(ROOT / "src"),
        "--add-data", f"{ROOT / 'src' / 'lumi' / 'web'};lumi/web",
        "--add-data", f"{ROOT / 'src' / 'lumi' / 'components.json'};lumi",
        "--add-data", f"{ROOT / 'src' / 'lumi' / 'ocr' / 'text' / 'words_en.txt'};lumi/ocr/text",
    ]
    for name in COLLECT_ALL:
        args += ["--collect-all", name]
    for name in HIDDEN:
        args += ["--hidden-import", name]
    for name in EXCLUDE:
        args += ["--exclude-module", name]
    PyInstaller.__main__.run(args)

    target = dist / "Lumi"
    for name in USER_FOLDERS:  # the user's profiles, downloaded components and models survive a rebuild
        if (keep / name).is_dir():
            shutil.move(str(keep / name), str(target / name))
    shutil.rmtree(keep, ignore_errors=True)
    for unused in ("_avif", "_imagingcms", "_imagingtk"):  # image codecs Lumi never loads
        for path in target.rglob(f"PIL/{unused}.*.pyd"):
            path.unlink()
    (target / "README.txt").write_text(
        (ROOT / "packaging" / "README.txt").read_text(encoding="utf-8").replace("{version}", __version__),
        encoding="utf-8",
        newline="\n",
    )
    archive = dist / f"Lumi-{__version__}-win64.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in sorted(target.rglob("*")):
            if path.is_file() and path.relative_to(target).parts[0] not in USER_FOLDERS:  # never ship the builder's own data
                zf.write(path, Path("Lumi") / path.relative_to(target))
    print(f"Built {archive} ({archive.stat().st_size / 2**20:.0f} MiB)")


if __name__ == "__main__":
    main()
