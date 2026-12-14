"""UCI EvalFile switching regression tests."""
import os
import pathlib
import shutil
import subprocess
import sys
import time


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
    commands = [
        "uci\n",
        "isready\n",
        f'setoption name EvalFile value "{selected}"\n',
        "uci\n",
        "isready\n",
        "quit\n",
    ]
    process = subprocess.Popen(
        [sys.executable, str(ENGINE)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, cwd=ROOT, env=env,
    )
    for command in commands:
        process.stdin.write(command)
        process.stdin.flush()
        time.sleep(0.05)
    process.stdin.close()
    stdout = process.stdout.read()
    stderr = process.stderr.read()
    process.wait(timeout=90)
    result = type("Result", (), {"returncode": process.returncode, "stdout": stdout, "stderr": stderr})()
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "option name EvalFile type string default" in output
    assert "info string EvalFile loaded" in output
    assert str(selected) in output
    assert "readyok" in output
