from lumi.api import ISLANDS_MARKER, VITE_DEV_URL, islands_tags, render_index


def make_web(tmp_path, built):
    (tmp_path / "index.html").write_text("<body>x" + ISLANDS_MARKER + "</body>", encoding="utf-8")
    if built:
        (tmp_path / "react").mkdir()
        (tmp_path / "react" / "islands.js").write_text("", encoding="utf-8")
    return tmp_path


def test_built_bundle_is_loaded(tmp_path, monkeypatch):
    monkeypatch.delenv("LUMI_DEV", raising=False)
    html = render_index(make_web(tmp_path, built=True))
    assert "/static/react/islands.js" in html
    assert ISLANDS_MARKER not in html


def test_missing_bundle_tells_how_to_build(tmp_path, monkeypatch):
    monkeypatch.delenv("LUMI_DEV", raising=False)
    assert "build-web" in render_index(make_web(tmp_path, built=False))


def test_dev_mode_loads_from_vite(tmp_path, monkeypatch):
    monkeypatch.setenv("LUMI_DEV", "1")
    html = render_index(make_web(tmp_path, built=False))
    assert VITE_DEV_URL + "/src/main.tsx" in html
    assert VITE_DEV_URL + "/@vite/client" in html


def test_dev_tags_ignore_build(tmp_path):
    assert "5173" in islands_tags(tmp_path, dev=True)


def test_static_files_are_always_rechecked(tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from lumi.api import FreshStaticFiles

    (tmp_path / "app.js").write_text("x", encoding="utf-8")
    app = FastAPI()
    app.mount("/static", FreshStaticFiles(directory=tmp_path), name="static")
    assert TestClient(app, base_url="http://127.0.0.1").get("/static/app.js").headers["cache-control"] == "no-cache"
