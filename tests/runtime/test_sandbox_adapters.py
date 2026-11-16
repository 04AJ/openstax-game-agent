"""A generated engine computes with generated adapters in its sandbox: the worker is told where they
are, and may run unapproved ones only when it was started inside allow_unapproved() (gates and
instructor previews), never for a student's game."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

import core.sandbox.process as process
from core.calculators import allow_unapproved

ROOT = Path(__file__).resolve().parents[2]
WORKER = ROOT / "core/sandbox/worker.py"


@pytest.fixture
def spawned(monkeypatch):
    seen = []

    class Stop(Exception):
        pass

    def fake_popen(args, **kwargs):
        seen.append(args)
        raise Stop

    monkeypatch.setattr(process.subprocess, "Popen", fake_popen)
    return seen, Stop


def test_a_students_game_may_not_run_unapproved_adapters(spawned, _own_adapters_dir, tmp_path):
    seen, stop = spawned
    with pytest.raises(stop):
        process.SandboxProcess(tmp_path)
    assert seen[0][-2:] == [str(_own_adapters_dir.resolve()), "approved"]


def test_gates_and_previews_may(spawned, _own_adapters_dir, tmp_path):
    seen, stop = spawned
    with allow_unapproved(), pytest.raises(stop):
        process.SandboxProcess(tmp_path)
    assert seen[0][-1] == "unapproved"


@pytest.mark.parametrize("mode, allowed", [("approved", False), ("unapproved", True)])
def test_the_worker_applies_what_it_is_told(adapters, tmp_path, mode, allowed):
    """Run the worker's start-up lines, then ask the calculator for an unapproved adapter's answer."""
    script = (
        "import runpy, sys, json\n"
        f"sys.argv = ['worker.py', {str(ROOT)!r}, {str(tmp_path)!r}, {str(adapters.folder)!r}, {mode!r}]\n"
        f"source = open({str(WORKER)!r}, encoding='utf-8').read()\n"
        "head = source.split('from core.engine_base import')[0]\n"
        "exec(compile(head, 'worker-head', 'exec'))\n"
        "sys.stdout = sys.__stdout__\n"
        "from core import calculators\n"
        "inputs = {'parent1': 'AaBb', 'parent2': 'AaBb', 'phenotypes': {'A_B_': 't', 'A_bb': 't', 'aaB_': 't', 'aabb': 'o'}}\n"
        "try:\n"
        "    print(json.dumps(calculators.run('two_gene_cross', inputs)['phenotype_ratio']))\n"
        "except calculators.CalculatorError as e:\n"
        "    print(json.dumps(str(e)))\n"
    )
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, cwd=tmp_path, timeout=60)
    out = json.loads(done.stdout.strip().splitlines()[-1])
    assert (out == [["t", 15], ["o", 1]]) is allowed, (out, done.stderr[-500:])
