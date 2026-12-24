import json
from pathlib import Path

import pytest

from lumi.profiles import ProfileError, ProfileManager, ProfileStore, profile_from_data


def _data(**over):
    base = {
        "name": "Game A",
        "regions": [{"name": "Subtitle", "x": 0.1, "y": 0.8, "w": 0.8, "h": 0.1}],
        "glossary": {"Lantern": "Đèn"},
        "never_translate": ["Lumi", "Zed"],
    }
    base.update(over)
    return base


def test_profile_from_data_fills_defaults_and_cleans_values():
    p = profile_from_data(_data(never_translate=[" Lumi ", "lumi", "", "Zed"]), "abcd1234")
    assert p.id == "abcd1234" and p.name == "Game A"
    assert p.never_translate == ["Lumi", "Zed"]  # trimmed, de-duplicated ignoring case
    assert p.glossary == {"Lantern": "Đèn"} and p.regions[0].name == "Subtitle"
    assert (p.translator_provider, p.translator_model, p.context_lines, p.poll_ms, p.stable_ms) == ("", "", 3, 200, 350)


@pytest.mark.parametrize(
    "over",
    [
        {"name": "  "},
        {"name": "x" * 41},
        {"never_translate": "Lumi"},
        {"never_translate": [1]},
        {"never_translate": ["x" * 61]},
        {"never_translate": [f"t{i}" for i in range(201)]},
        {"translator_provider": "nope"},
        {"translator_provider": "deepseek,nope"},
        {"translator_model": "m" * 101},
        {"context_lines": -1},
        {"context_lines": 11},
        {"poll_ms": 50},
        {"stable_ms": 5000},
        {"fast_poll_ms": 10},
        {"glossary": {"a": ""}},
        {"regions": "x"},
        {"input": "microphone"},
        {"skip_backlog": "yes"},
        {"captions_only": 1},
        {"recognizer": "siri"},
    ],
)
def test_invalid_profiles_are_rejected(over):
    with pytest.raises(ProfileError):
        profile_from_data(_data(**over), "abcd1234")


def test_old_profile_file_loads_as_screen():
    p = profile_from_data(_data(), "abcd1234")
    assert (p.input_kind, p.skip_backlog, p.captions_only) == ("screen", False, False)


def test_recognizer_is_parakeet_unless_the_profile_says_otherwise():
    assert profile_from_data(_data(), "abcd1234").recognizer == "parakeet"
    saved = profile_from_data(_data(recognizer="whisper-small"), "abcd1234").to_dict()
    assert saved["recognizer"] == "whisper-small"


def test_input_kind_is_saved_as_input():
    saved = profile_from_data(_data(input="audio", skip_backlog=True), "abcd1234").to_dict()
    assert (saved["input"], saved["skip_backlog"]) == ("audio", True)
    assert "input_kind" not in saved


def test_valid_provider_chain_is_accepted():
    p = profile_from_data(_data(translator_provider="deepseek, gemini", translator_model="m"), "abcd1234")
    assert p.translator_provider == "deepseek,gemini"


def test_store_creates_a_default_profile_and_round_trips(tmp_path):
    store = ProfileStore(tmp_path)
    profiles = store.list()
    assert len(profiles) == 1 and profiles[0].name == "Default"
    assert store.active_id() == profiles[0].id

    created = store.create("Game A")
    saved = store.save(profile_from_data(_data(), created.id))
    assert ProfileStore(tmp_path).get(created.id) == saved


def test_create_can_copy_another_profile(tmp_path):
    store = ProfileStore(tmp_path)
    a = store.save(profile_from_data(_data(), store.create("Game A").id))
    b = store.create("Copy", copy_from=a.id)
    assert b.id != a.id and b.name == "Copy"
    assert b.glossary == a.glossary and b.never_translate == a.never_translate and b.regions == a.regions


def test_names_must_be_unique_ignoring_case(tmp_path):
    store = ProfileStore(tmp_path)
    store.create("Game A")
    with pytest.raises(ProfileError):
        store.create("game a")
    other = store.create("Other")
    with pytest.raises(ProfileError):
        store.save(profile_from_data(_data(name="GAME A"), other.id))


def test_unknown_and_malformed_ids_are_rejected(tmp_path):
    store = ProfileStore(tmp_path)
    for bad in ("../x", "nope", "", "ABCDEF12"):
        with pytest.raises(ProfileError):
            store.get(bad)


def test_delete_keeps_at_least_one_profile(tmp_path):
    store = ProfileStore(tmp_path)
    only = store.list()[0]
    with pytest.raises(ProfileError):
        store.delete(only.id)
    other = store.create("Other")
    store.delete(other.id)
    assert [p.id for p in store.list()] == [only.id]


def test_a_corrupt_file_is_reported_not_crashing_the_list(tmp_path):
    store = ProfileStore(tmp_path)
    good = store.create("Good")
    (tmp_path / "profiles" / "deadbeef.json").write_text("{nope", encoding="utf-8")
    assert [p.id for p in store.list() if p.id == good.id] == [good.id]
    with pytest.raises(ProfileError):
        store.get("deadbeef")


def test_active_profile_falls_back_when_missing(tmp_path):
    store = ProfileStore(tmp_path)
    first = store.list()[0]
    (tmp_path / "active_profile.txt").write_text("deadbeef", encoding="utf-8")
    assert store.active_id() == first.id


def test_manager_applies_the_active_profile_on_start_activate_and_update(tmp_path):
    applied = []
    manager = ProfileManager(ProfileStore(tmp_path), applied.append)
    assert [p.name for p in applied] == ["Default"]
    other = manager.create("Other")
    assert len(applied) == 1  # creating does not switch
    manager.activate(other.id)
    assert applied[-1].id == other.id
    manager.update(other.id, _data(name="Other"))
    assert applied[-1].glossary == {"Lantern": "Đèn"}
    default_id = [p.id for p in manager.list() if p.name == "Default"][0]
    manager.update(default_id, _data(name="Default", glossary={}))
    assert applied[-1].id == other.id  # editing an inactive profile changes nothing live


def test_manager_deleting_the_active_profile_activates_another(tmp_path):
    applied = []
    manager = ProfileManager(ProfileStore(tmp_path), applied.append)
    other = manager.create("Other")
    manager.activate(other.id)
    manager.delete(other.id)
    assert applied[-1].name == "Default" and manager.active().name == "Default"


def test_manager_rejects_an_update_that_cannot_be_applied(tmp_path):
    def apply(profile):
        if profile.translator_provider:
            raise ProfileError("no key")

    manager = ProfileManager(ProfileStore(tmp_path), apply)
    pid = manager.active().id
    with pytest.raises(ProfileError):
        manager.update(pid, _data(name="Default", translator_provider="deepseek"))
    assert manager.active().translator_provider == ""  # not saved


def test_saved_file_is_plain_json(tmp_path):
    store = ProfileStore(tmp_path)
    p = store.save(profile_from_data(_data(), store.create("Game A").id))
    data = json.loads((tmp_path / "profiles" / f"{p.id}.json").read_text(encoding="utf-8"))
    assert data["never_translate"] == ["Lumi", "Zed"] and "id" not in data


def test_a_stored_profile_that_cannot_be_applied_at_startup_falls_back_to_the_default_translator(tmp_path):
    store = ProfileStore(tmp_path)
    pid = store.list()[0].id
    store.save(profile_from_data(_data(name="Default", translator_provider="deepseek"), pid))
    applied = []

    def apply(profile):
        if profile.translator_provider:
            raise ProfileError("needs a key")
        applied.append(profile)

    manager = ProfileManager(store, apply)
    assert manager.startup_error == "needs a key"
    assert applied[0].translator_provider == "" and applied[0].glossary == {"Lantern": "Đèn"}
    assert manager.active().translator_provider == "deepseek"  # the saved profile is untouched


def test_source_is_kept_and_validated():
    from lumi.profiles import ProfileError, profile_from_data

    assert profile_from_data({"name": "A", "source": " window:My Game "}, "0" * 8).source == "window:My Game"
    assert profile_from_data({"name": "A"}, "0" * 8).source == ""
    for bad in ("file:x", 5, "monitor:" + "x" * 400):
        with pytest.raises(ProfileError):
            profile_from_data({"name": "A", "source": bad}, "0" * 8)


def test_finding_the_active_profile_reads_only_that_profile(tmp_path, monkeypatch):
    store = ProfileStore(tmp_path)
    wanted = store.create("Game A")
    store.set_active(wanted.id)
    read = []
    original = Path.read_text

    def spy(path, *args, **kwargs):
        read.append(path.name)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", spy)
    assert store.active_id() == wanted.id
    assert [n for n in read if n.endswith(".json")] == [f"{wanted.id}.json"]
