from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = {"install-speech.sh": ("install.sh", "lumispeech"), "install-listen.sh": ("install-listen.sh", "lumilisten")}
SHARED = "# --- the same in every install-*.sh"


def text(name):
    return (ROOT / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("name", SCRIPTS)
def test_each_server_has_its_own_command(name):
    installer, folder = SCRIPTS[name]
    assert f"INSTALLER={installer}\n" in text(name)
    assert f"DEFAULT_DIR={folder}\n" in text(name)
    assert f"master/{name} | bash" in text(name)
    assert (ROOT / "deploy" / "linux" / installer).is_file()


def test_the_commands_differ_only_in_what_they_install():
    # each is fetched alone with curl, so the common part is written twice and must not drift
    bodies = [text(name).split(SHARED)[1] for name in SCRIPTS]
    assert bodies[0] == bodies[1]


def test_the_single_command_is_gone():
    assert not (ROOT / "install.sh").exists()
