"""Library store: immutable versions, validation on write, pairing rules, approval, and seeding."""

import json
from pathlib import Path

import pytest

from core.library import Library, LibraryError
from games.builtins import DEFAULT_GAME_ID, DEFAULT_PACK_ID, FOUNDERS_ENGINE, open_library, seed_builtins
from games.founders import Game, game_rules, load_pack

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = ROOT / "packs/founders/bio2e-12-2.json"


def settings(settings_id="short", **fields):
    return {"schema_version": "0.1", "settings_id": settings_id, "name": settings_id.title(), **fields}


@pytest.fixture
def lib(tmp_path):
    return open_library(tmp_path / "library", tmp_path / "db.sqlite")


@pytest.fixture
def bare(tmp_path):
    return Library(tmp_path / "library", settings_checks={"founders": game_rules})


# --------------------------------------------------------------------------- versions


def test_versions_are_immutable_and_numbered(lib):
    first = lib.put_settings(settings(rules={"rounds": 8}))
    second = lib.put_settings(settings(rules={"rounds": 6}))
    assert (first.version, second.version, second.parent_version) == (1, 2, 1)
    assert lib.read(lib.get("settings", "short", 1))["rules"] == {"rounds": 8}
    assert lib.get("settings", "short").version == 2
    assert [e.version for e in lib.versions("settings", "short")] == [1, 2]


def test_list_gives_latest_and_latest_approved(lib):
    lib.put_settings(settings(), status="approved")
    lib.put_settings(settings(name="Short v2"))
    assert {e.id: e.version for e in lib.list("settings")} == {"default": 1, "short": 2}
    assert {e.id: e.version for e in lib.list("settings", status="approved")} == {"default": 1, "short": 1}


def test_index_rebuilds_from_files(tmp_path):
    lib = open_library(tmp_path / "library", tmp_path / "db.sqlite")
    lib.put_settings(settings())
    lib.approve("settings", "short", 1)
    fresh = Library(tmp_path / "library")  # new in-memory index, same files
    entry = fresh.get("settings", "short")
    assert entry.status == "approved" and entry.version == 1


@pytest.mark.parametrize("bad_id", ["Short", "a/b", "../escape", "", "trailing-"])
def test_ids_must_be_slugs(bare, bad_id):
    with pytest.raises(LibraryError):
        bare.put_settings(settings(bad_id))


def test_unknown_entries_and_kinds_raise(lib):
    with pytest.raises(LibraryError):
        lib.get("settings", "nope")
    with pytest.raises(LibraryError):
        lib.get("settings", "default", 9)
    with pytest.raises(LibraryError):
        lib.list("widgets")


# --------------------------------------------------------------------------- validation on write


def test_invalid_settings_are_refused(bare):
    with pytest.raises(LibraryError, match="invalid settings"):
        bare.put_settings(settings(cer={"mode": "sometimes"}))


def test_invalid_pack_is_refused_and_leaves_nothing(bare, tmp_path):
    pack = json.loads(GOLDEN.read_text(encoding="utf-8"))
    concepts = json.loads((ROOT / pack["concepts"]).read_text(encoding="utf-8"))
    extract = json.loads((ROOT / pack["source"]["extract"]).read_text(encoding="utf-8"))
    pack["habitats"][0]["passages"] = ["fs-not-a-passage"]
    with pytest.raises(LibraryError, match="failed validation"):
        bare.put_pack("broken", pack, concepts, extract)
    assert not bare.exists("packs", "broken")
    assert list((tmp_path / "library/packs/broken").iterdir()) == []


def test_stored_pack_is_self_contained_and_loads(lib):
    entry = lib.get("packs", DEFAULT_PACK_ID)
    pack = lib.read(entry)
    assert pack["concepts"] == "concepts.json" and pack["source"]["extract"] == "extract.json"
    loaded = load_pack(entry.file, root=entry.path)
    assert loaded.section["number"] == "12.2" and len(loaded.habitats) == 7


def test_pack_for_unknown_game_is_refused(bare):
    with pytest.raises(LibraryError, match="no validator"):
        bare.put_pack("x", {"game": "chess", "source": {}}, {"source": {}}, {})


@pytest.mark.parametrize("path", ["../evil.py", "manifest.json", "/abs.py", "C:/abs.py", r"a\..\..\x.py"])
def test_engine_files_cannot_escape_or_overwrite(bare, path):
    with pytest.raises(LibraryError):
        bare.put_engine({"engine_id": "x", "name": "X"}, files={path: b""})


# --------------------------------------------------------------------------- pairing


def test_pairing_pins_versions_and_plays(lib):
    lib.put_settings(settings(rules={"rounds": 5}, cer={"mode": "mandatory"}))
    entry = lib.pair("short-game", "Short game", ("founders", None), (DEFAULT_PACK_ID, None), ("short", None))
    parts = lib.resolve_game("short-game")
    assert lib.read(entry)["settings"] == {"id": "short", "version": 1}
    game = Game(load_pack(parts["pack"].file, root=parts["pack"].path), seed=1, settings=lib.read(parts["settings"]))
    assert game.rules["rounds"] == 5 and game.view()["cer"]["mode"] == "mandatory"
    lib.put_settings(settings(rules={"rounds": 9}))  # a new settings version does not change the game
    assert lib.read(lib.resolve_game("short-game")["settings"])["rules"] == {"rounds": 5}


def test_pairing_checks_misconception_focus(lib):
    lib.put_settings(settings(misconception_focus=["not-in-this-pack"]))
    with pytest.raises(LibraryError, match="not-in-this-pack"):
        lib.pair("g", "G", ("founders", None), (DEFAULT_PACK_ID, None), ("short", None))


def test_pairing_checks_engine_rules(lib):
    lib.put_settings(settings(rules={"no_such_rule": 1}))
    with pytest.raises(LibraryError, match="unknown rule"):
        lib.pair("g", "G", ("founders", None), (DEFAULT_PACK_ID, None), ("short", None))


def test_pairing_checks_pack_engine(lib):
    lib.put_engine({"engine_id": "other", "name": "Other"})
    with pytest.raises(LibraryError, match="is for engine 'founders'"):
        lib.pair("g", "G", ("other", None), (DEFAULT_PACK_ID, None), ("default", None))


# --------------------------------------------------------------------------- approval


def test_game_approval_needs_approved_parts(lib):
    lib.put_settings(settings())
    lib.pair("g", "G", ("founders", None), (DEFAULT_PACK_ID, None), ("short", None))
    with pytest.raises(LibraryError, match="settings short v1"):
        lib.approve("games", "g", 1)
    lib.approve("settings", "short", 1)
    assert lib.approve("games", "g", 1).status == "approved"


# --------------------------------------------------------------------------- seeding


def test_seeding_creates_playable_approved_builtins(lib):
    parts = lib.resolve_game(DEFAULT_GAME_ID)
    assert {k: e.status for k, e in parts.items()} == {k: "approved" for k in parts}
    assert lib.read(parts["engine"]) == FOUNDERS_ENGINE
    assert lib.read(parts["settings"])["settings_id"] == "default"


def test_seeding_is_idempotent(lib):
    seed_builtins(lib)
    seed_builtins(lib)
    for kind, id in [("engines", "founders"), ("packs", DEFAULT_PACK_ID), ("settings", "default"), ("games", DEFAULT_GAME_ID)]:
        assert len(lib.versions(kind, id)) == 1


def test_seeding_adds_a_version_when_the_golden_pack_changes(lib, tmp_path):
    pack = json.loads(GOLDEN.read_text(encoding="utf-8"))
    pack["title"] = "Founders: Characteristics and Traits (revised)"
    changed = tmp_path / "pack.json"
    changed.write_text(json.dumps(pack), encoding="utf-8")
    used = seed_builtins(lib, pack_path=changed)
    assert used["pack"].version == 2
    assert lib.read(used["game"])["pack"] == {"id": DEFAULT_PACK_ID, "version": 2}
    assert lib.read(lib.get("games", DEFAULT_GAME_ID, 1))["pack"]["version"] == 1
