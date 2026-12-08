"""Library store: immutable versions, validation on write, pairing rules, approval, and seeding."""

import json
from pathlib import Path

import pytest

from conftest import example_files, seed_example_game
from core.engine_pack import load_engine_pack
from core.library import Library, LibraryError
from games.builtins import DEFAULT_SETTINGS, is_built_in, open_library, seed_builtins
from games.registry import engine_for

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_PACK = ROOT / "games/examples/punnett_duel/example-pack.json"
PACK_ID = "punnett-duel-bio2e-12-2"


def settings(settings_id="short", **fields):
    return {"schema_version": "0.1", "settings_id": settings_id, "name": settings_id.title(), **fields}


@pytest.fixture
def lib(tmp_path):
    return open_library(tmp_path / "library", tmp_path / "db.sqlite")


@pytest.fixture
def bare(tmp_path):
    return Library(tmp_path / "library")


@pytest.fixture
def duel(lib):
    """Punnett Duel's engine, example pack, and game data, approved: the library's playable game."""
    return seed_example_game(lib, "punnett_duel")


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


def test_invalid_pack_is_refused_and_leaves_nothing(lib, tmp_path):
    manifest, files = example_files("punnett_duel")
    lib.put_engine(manifest, files=files)
    pack = json.loads(EXAMPLE_PACK.read_text(encoding="utf-8"))
    concepts = json.loads((ROOT / "packs/concepts/bio2e-12-2.concepts.json").read_text(encoding="utf-8"))
    extract = json.loads((ROOT / "content/extracted/bio2e-12-2.json").read_text(encoding="utf-8"))
    pack["challenges"][0]["passages"] = ["fs-not-a-passage"]
    with pytest.raises(LibraryError, match="failed validation"):
        lib.put_pack("broken", pack, concepts, extract)
    assert not lib.exists("packs", "broken")
    assert list((tmp_path / "library/packs/broken").iterdir()) == []


def test_stored_pack_is_self_contained_and_loads(lib, duel):
    entry = lib.get("packs", PACK_ID)
    pack = lib.read(entry)
    assert pack["concepts"] == "concepts.json" and pack["source"]["extract"] == "extract.json"
    loaded = load_engine_pack(entry.path)
    example = json.loads(EXAMPLE_PACK.read_text(encoding="utf-8"))
    assert loaded.section["number"] == "12.2" and len(loaded.data["challenges"]) == len(example["challenges"])


def test_pack_for_unknown_game_is_refused(bare, lib):
    for library in (bare, lib):  # a library without hooks checks no packs; with them, only packs of an engine it has
        with pytest.raises(LibraryError, match="no validator"):
            library.put_pack("x", {"game": "chess", "source": {}}, {"source": {}}, {})


@pytest.mark.parametrize("path", ["../evil.py", "manifest.json", "/abs.py", "C:/abs.py", r"a\..\..\x.py"])
def test_engine_files_cannot_escape_or_overwrite(bare, path):
    with pytest.raises(LibraryError):
        bare.put_engine({"engine_id": "x", "name": "X"}, files={path: b""})


# --------------------------------------------------------------------------- pairing


def test_pairing_pins_versions_and_plays(lib, duel):
    lib.put_settings(settings(rules={"rounds": 5}, cer={"mode": "mandatory"}))
    entry = lib.pair("short-game", "Short game", ("punnett-duel", None), (PACK_ID, None), ("short", None))
    parts = lib.resolve_game("short-game")
    assert lib.read(entry)["settings"] == {"id": "short", "version": 1}
    spec = engine_for(parts["engine"], lib)
    game = spec.create_game(spec.load_pack(parts["pack"].file, root=parts["pack"].path), seed=1, settings=lib.read(parts["settings"]))
    try:
        assert game.rules["rounds"] == 5 and game.view()["cer"]["mode"] == "mandatory"
    finally:
        game.close()
    lib.put_settings(settings(rules={"rounds": 9}))  # a new settings version does not change the game
    assert lib.read(lib.resolve_game("short-game")["settings"])["rules"] == {"rounds": 5}


def test_pairing_checks_concept_focus(lib, duel):
    lib.put_settings(settings(concept_focus=["not-in-this-pack"]))
    with pytest.raises(LibraryError, match="not-in-this-pack"):
        lib.pair("g", "G", ("punnett-duel", None), (PACK_ID, None), ("short", None))


def test_pairing_checks_engine_rules(lib, duel):
    lib.put_settings(settings(rules={"no_such_rule": 1}))
    with pytest.raises(LibraryError, match="unknown rule"):
        lib.pair("g", "G", ("punnett-duel", None), (PACK_ID, None), ("short", None))


def test_pairing_checks_pack_engine(lib, duel):
    lib.put_engine({"engine_id": "other", "name": "Other"})
    with pytest.raises(LibraryError, match="is for engine 'punnett-duel'"):
        lib.pair("g", "G", ("other", None), (PACK_ID, None), ("default", None))


# --------------------------------------------------------------------------- approval


def test_game_approval_needs_approved_parts(lib, duel):
    lib.put_settings(settings())
    lib.pair("g", "G", ("punnett-duel", None), (PACK_ID, None), ("short", None))
    with pytest.raises(LibraryError, match="settings short v1"):
        lib.approve("games", "g", 1)
    lib.approve("settings", "short", 1)
    assert lib.approve("games", "g", 1).status == "approved"


def test_engine_approval_needs_instructions(lib):
    lib.put_engine({"engine_id": "x", "name": "X"})
    with pytest.raises(LibraryError, match="no instructions on how to play"):
        lib.approve("engines", "x", 1)
    with pytest.raises(LibraryError, match="no instructions on how to play"):
        lib.put_engine({"engine_id": "x", "name": "X"}, "approved")


# --------------------------------------------------------------------------- seeding


def test_seeding_creates_the_approved_default_settings(lib):
    entry = lib.get("settings", "default")
    assert entry.status == "approved" and is_built_in(entry)
    assert lib.read(entry) == DEFAULT_SETTINGS
    assert lib.list("games") == []  # tests seed the shipped games from an empty folder


def test_seeding_is_idempotent(lib):
    assert seed_builtins(lib)["settings"].version == 1
    seed_builtins(lib)
    assert len(lib.versions("settings", "default")) == 1


def test_seeding_adds_a_version_when_the_default_settings_change(lib):
    lib.put_settings({**DEFAULT_SETTINGS, "name": "Edited"})
    used = seed_builtins(lib)["settings"]
    assert used.version == 3 and used.status == "approved" and lib.read(used) == DEFAULT_SETTINGS
    assert not is_built_in(lib.get("settings", "default", 2))  # the edited draft
