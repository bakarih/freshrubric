import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).parents[1]


def run(*command: str | Path, folder: Path = ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - the commands are written in this file.
        command, cwd=folder, check=False, capture_output=True, text=True
    )


def build(folder: Path) -> subprocess.CompletedProcess[str]:
    return run(ROOT / "infra/package.sh", folder)


def test_the_package_runs_on_its_own(tmp_path: Path) -> None:
    built = build(tmp_path)
    assert built.returncode == 0, built.stderr
    with zipfile.ZipFile(tmp_path / "app.zip") as package:
        names = set(package.namelist())
    assert {"host.json", "function_app.py", "requirements.txt"} <= names
    assert "freshrubric/seeds.toml" in names
    assert not [name for name in names if name.startswith(("tests/", "src/"))]

    app = tmp_path / "app"
    check = "import freshrubric, function_app; print(freshrubric.__file__)"
    loaded = run(sys.executable, "-c", check, folder=app)
    assert loaded.stdout.startswith(str(app)), loaded.stderr


def test_the_package_lists_its_libraries_but_not_itself(tmp_path: Path) -> None:
    build(tmp_path)
    lines = (tmp_path / "app/requirements.txt").read_text().splitlines()
    libraries = {line.split("==")[0] for line in lines if "==" in line}
    assert {"azure-functions", "azure-identity", "httpx"} <= libraries
    assert not libraries & {"freshrubric", "mypy", "ruff"}


def test_a_second_build_never_mixes_with_the_first(tmp_path: Path) -> None:
    build(tmp_path)
    again = build(tmp_path)
    assert again.returncode == 1
    assert "Remove" in again.stderr
