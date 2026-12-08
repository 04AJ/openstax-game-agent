"""The server's SQLite stores under concurrent requests.

FastAPI runs sync endpoints in a thread pool, and the library, the run store, and the event log
each share one connection between those threads. A page that loads several lists at once
(the Generate page asks for every kind) must never get an error, and must never leave a
connection unusable for later requests.
"""

from concurrent.futures import ThreadPoolExecutor

from core.library import Library
from core.runs import RunStore
from server.db import EventLog

THREADS = 16
ROUNDS = 400


def presets(n: int) -> list[dict]:
    return [{"schema_version": "0.1", "settings_id": f"preset-{i}", "name": f"Preset {i}"} for i in range(n)]


def hammer(*calls) -> list[str]:
    """Run every call ROUNDS times across THREADS threads; return the errors, as text."""
    errors: list[str] = []

    def one(i: int) -> None:
        try:
            calls[i % len(calls)]()
        except Exception as err:  # noqa: BLE001 - every failure is the finding
            errors.append(f"{type(err).__name__}: {err}")

    with ThreadPoolExecutor(THREADS) as pool:
        list(pool.map(one, range(ROUNDS * len(calls))))
    return errors


def test_library_reads_and_writes_from_many_threads(tmp_path):
    lib = Library(tmp_path / "library", tmp_path / "db.sqlite")
    for preset in presets(5):
        lib.put_settings(preset, "approved")
    written = iter(presets(ROUNDS + 5)[5:])

    errors = hammer(
        lambda: lib.list("settings"),
        lambda: lib.versions("settings", "preset-1"),
        lambda: lib.get("settings", "preset-2"),
        lambda: lib.exists("settings", "preset-3"),
        lambda: lib.put_settings(next(written)),
    )

    assert errors == []
    assert lib.list("settings")  # the connection still works afterwards


def test_adopting_from_many_threads_gives_each_version_one_run(tmp_path):
    lib = Library(tmp_path / "library", tmp_path / "db.sqlite")
    for preset in presets(10):
        lib.put_settings(preset, "approved")
    runs = RunStore(tmp_path / "db.sqlite")

    errors = hammer(lambda: runs.adopt(lib, lambda entry: False))

    assert errors == []
    made = runs.list("import")
    assert len(made) == 10  # one run per version: no run left without outputs
    assert all(run["report"]["outputs"] for run in made)


def test_event_log_from_many_threads(tmp_path):
    log = EventLog(tmp_path / "db.sqlite")
    games = iter(range(10_000))

    def play() -> None:
        game_id = f"g{next(games)}"
        log.add_game(game_id, 1, "pack")
        log.add_events(game_id, [{"seq": s, "round": 1, "actor": "student", "kind": "answer", "data": {"correct": True}} for s in range(3)])

    errors = hammer(play)

    assert errors == []
    assert log.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 3 * ROUNDS


def test_reads_do_not_wait_for_a_slow_write(tmp_path):
    """A write holds its own lock through its checks (a pack's run in the sandbox for seconds);
    reads only wait for single statements."""
    import threading
    import time

    lib = Library(tmp_path / "library", tmp_path / "db.sqlite")
    lib.put_settings(presets(1)[0], "approved")
    checking = threading.Event()

    def slow_check(folder):
        checking.set()
        time.sleep(1.5)
        return []

    writer = threading.Thread(target=lambda: lib._write("packs", "slow-pack", "Slow", "draft", {"pack.json": {}}, check=slow_check))
    writer.start()
    assert checking.wait(5)
    started = time.monotonic()
    assert [e.id for e in lib.list("settings")] == ["preset-0"]
    assert time.monotonic() - started < 0.5
    writer.join()
    assert lib.exists("packs", "slow-pack")
