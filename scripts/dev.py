"""One entry point for developing Lumi: ``uv run scripts/dev.py <command>``.

Standard library only, so it runs before anything is installed.
"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
NPM = shutil.which("npm") or "npm"
EXTRAS = "dev,speed,capture,ocr-windows,ocr-rapidocr,listen,build"
BACKEND_URL = "http://127.0.0.1:18765"


def run(command: list[str], cwd: Path = ROOT, env: dict | None = None, check: bool = True) -> int:
    print("+", " ".join(str(part) for part in command), flush=True)
    result = subprocess.run(command, cwd=cwd, env={**os.environ, **(env or {})})
    if check and result.returncode:
        sys.exit(result.returncode)
    return result.returncode


def py(*args: str, **kwargs) -> int:
    return run([str(PYTHON), "-X", "utf8", *args], **kwargs)


def cmd_setup(_: argparse.Namespace) -> None:
    run(["uv", "venv", "--python", "3.12", str(ROOT / ".venv")])
    run(["uv", "pip", "install", "--python", str(PYTHON), "-e", f".[{EXTRAS}]"])
    run(["uv", "pip", "install", "--python", str(PYTHON), "vieneu"])
    run([NPM, "ci", "--ignore-scripts"], cwd=FRONTEND)


def cmd_run(_: argparse.Namespace) -> None:
    py("-m", "lumi")


def cmd_dev(_: argparse.Namespace) -> None:
    """Backend restarts when Python changes; the page hot-reloads through Vite."""
    env = {"LUMI_DEV": "1", "LUMI_NO_BROWSER": "1"}
    watch = [
        str(PYTHON), "-X", "utf8", "-m", "watchfiles",
        f"{PYTHON.as_posix()} -X utf8 -m lumi",  # no quotes: watchfiles keeps them on Windows (so the path must have no spaces)
        "src/lumi", "--filter", "python", "--ignore-paths", "src/lumi/web",
    ]
    backend = subprocess.Popen(watch, cwd=ROOT, env={**os.environ, **env})
    vite = subprocess.Popen([NPM, "run", "dev"], cwd=FRONTEND)
    print(f"\nOpen {BACKEND_URL}  (Ctrl+C stops both)\n", flush=True)
    try:
        import webbrowser

        webbrowser.open(BACKEND_URL)
        backend.wait()
    except KeyboardInterrupt:
        pass
    finally:
        for process in (backend, vite):
            if process.poll() is None:
                process.terminate()
        for process in (backend, vite):
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()


def cmd_test(args: argparse.Namespace) -> None:
    pytest = ["-m", "pytest", "-q"]
    if args.slow:
        pytest += ["-m", "slow"]
    py("-m", "ruff", "check", "src", "tests", "scripts", "packaging")
    py(*pytest, *args.rest)
    run([NPM, "run", "typecheck"], cwd=FRONTEND)
    run([NPM, "test"], cwd=FRONTEND)


def cmd_build_web(_: argparse.Namespace) -> None:
    if not (FRONTEND / "node_modules").is_dir():
        run([NPM, "ci", "--ignore-scripts"], cwd=FRONTEND)
    run([NPM, "run", "build"], cwd=FRONTEND)


def cmd_stop(_: argparse.Namespace) -> None:
    if os.name != "nt":
        run(["pkill", "-f", "lumi"], check=False)
        return
    for image in ("Lumi.exe", "LumiSpeech.exe", "LumiListen.exe"):
        run(["taskkill", "/F", "/IM", image], check=False)


def cmd_build(args: argparse.Namespace) -> None:
    cmd_stop(args)
    if not args.server:
        cmd_build_web(args)
    py("packaging/build.py", *([args.server] if args.server else []))


def cmd_build_speech(args: argparse.Namespace) -> None:
    args.server = "speech"
    cmd_build(args)


def cmd_build_listen(args: argparse.Namespace) -> None:
    args.server = "listen"
    cmd_build(args)


def cmd_components(_: argparse.Namespace) -> None:
    py("packaging/components.py")


COMMANDS = {
    "setup": (cmd_setup, "create .venv, install Python and web dependencies"),
    "run": (cmd_run, "run the app from source"),
    "dev": (cmd_dev, "run with live reload (backend restart + Vite)"),
    "test": (cmd_test, "Python tests, web typecheck and web tests (--slow: real models)"),
    "build": (cmd_build, "build the web parts, then dist/Lumi"),
    "build-speech": (cmd_build_speech, "build dist/LumiSpeech"),
    "build-listen": (cmd_build_listen, "build dist/LumiListen"),
    "build-web": (cmd_build_web, "build only the web parts"),
    "stop": (cmd_stop, "stop built apps left running"),
    "components": (cmd_components, "upgrade pinned component versions on purpose"),
}


def parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="dev.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, (handler, help_text) in COMMANDS.items():
        p = sub.add_parser(name, help=help_text)
        p.set_defaults(handler=handler, server=None)
        if name == "test":
            p.add_argument("--slow", action="store_true")
            p.add_argument("rest", nargs="*", help="extra pytest arguments")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse(sys.argv[1:] if argv is None else argv)
    args.handler(args)


if __name__ == "__main__":
    main()
