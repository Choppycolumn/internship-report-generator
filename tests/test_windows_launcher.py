from pathlib import Path


def test_daily_review_launcher_is_ascii_with_windows_line_endings() -> None:
    launcher = Path(__file__).resolve().parents[1] / "start_daily_review.cmd"
    data = launcher.read_bytes()

    data.decode("ascii")
    assert b"\r\n" in data
    assert data.count(b"\n") == data.count(b"\r\n")
    assert b".venv\\Scripts\\python.exe" in data
    assert b"launch_daily_review.py" in data


def test_posix_launcher_is_ascii_with_unix_line_endings() -> None:
    launcher = Path(__file__).resolve().parents[1] / "start_daily_review.sh"
    data = launcher.read_bytes()

    data.decode("ascii")
    assert b"\r" not in data
    assert b".venv/bin/python" in data
    assert b"launch_daily_review.py" in data
