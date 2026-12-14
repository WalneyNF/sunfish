"""UCI EvalFile switching regression tests."""
import os
import pathlib
import shutil
import subprocess
import sys


ROOT = pathlib.Path(__file__).resolve().parents[2]
ENGINE = ROOT / "nnue_4k" / "sunfish_nnue.py"
NET_A = ROOT / "nnue_4k" / "packed" / "net128.sfnn"
NET_B = ROOT / "nnue_4k" / "net128kb8.sfnn"


def test_arena_evalfile_option_switches_network_with_spaces(tmp_path):
    assert NET_A.is_file()
    assert NET_B.is_file()
    selected = tmp_path / "alternate network model.sfnn"
    shutil.copyfile(NET_B, selected)

    env = os.environ.copy()
    env["SF_NET"] = str(NET_A)
    env["TM_MANAGER"] = "legacy"
    commands = (
        "uci\n"
        f'setoption name EvalFile value "{selected}"\n'
        "uci\n"
        "isready\n"
        "quit\n"
    )
    result = subprocess.run(
        [sys.executable, str(ENGINE)],
        input=commands,
        text=True,
        capture_output=True,
        cwd=ROOT,
        env=env,
        timeout=90,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "option name EvalFile type string default" in output
    assert "info string EvalFile loaded" in output
    assert str(selected) in output
    assert "readyok" in output
