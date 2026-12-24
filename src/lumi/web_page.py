"""The web page: its HTML with the tags that load the React app, and its static files."""

import os
from pathlib import Path

from fastapi.staticfiles import StaticFiles

WEB_DIR = Path(__file__).parent / "web"

SCRIPTS_MARKER = "<!--SCRIPTS-->"
VITE_DEV_URL = "http://127.0.0.1:5173"
SCRIPTS_MISSING = (
    '<p class="message bad" role="alert">The web page is not built. '
    "Run: uv run scripts/dev.py build-web</p>"
)


def script_tags(web_dir: Path, dev: bool) -> str:
    """The tags that load the React app: the Vite dev server in dev mode, the built bundle otherwise."""
    if dev:
        return (
            '<script type="module">import RefreshRuntime from "%s/@react-refresh";'
            "RefreshRuntime.injectIntoGlobalHook(window);window.$RefreshReg$=()=>{};"
            "window.$RefreshSig$=()=>(type)=>type;window.__vite_plugin_react_preamble_installed__=true;</script>"
            '<script type="module" src="%s/@vite/client"></script>'
            '<script type="module" src="%s/src/main.tsx"></script>'
        ) % (VITE_DEV_URL, VITE_DEV_URL, VITE_DEV_URL)
    if not (web_dir / "react" / "page.js").is_file():
        return SCRIPTS_MISSING
    return '<script type="module" src="/static/react/page.js"></script>'


def render_index(web_dir: Path) -> str:
    html = (web_dir / "index.html").read_text(encoding="utf-8")
    return html.replace(SCRIPTS_MARKER, script_tags(web_dir, os.environ.get("LUMI_DEV") == "1"))


class FreshStaticFiles(StaticFiles):
    """Static files the browser must re-check each time, so a new version never meets an old page."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response
