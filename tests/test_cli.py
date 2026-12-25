from pathlib import Path

import httpx
import pytest
from azure.storage.blob import BlobServiceClient

from freshrubric import cli
from freshrubric.sources.http import build_client
from freshrubric.storage import BlobStore

FIXTURES = Path(__file__).parent / "fixtures"
BODIES = {
    "boards-api.greenhouse.io": FIXTURES / "greenhouse/jobs.json",
    "api.lever.co": FIXTURES / "lever/postings.json",
    "api.ashbyhq.com": FIXTURES / "ashby/job_board.json",
}
ENV = "AZURE_STORAGE_CONNECTION_STRING"


@pytest.fixture(autouse=True)
def boards(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> set[str]:
    """Fake job boards. Add a board token to the set to make that board fail."""
    broken: set[str] = set()

    def respond(request: httpx.Request) -> httpx.Response:
        if any(f"/{token}" in request.url.path for token in broken):
            return httpx.Response(404)
        return httpx.Response(200, content=BODIES[request.url.host].read_bytes())

    transport = httpx.MockTransport(respond)
    monkeypatch.setattr(cli, "build_client", lambda: build_client(transport))
    monkeypatch.delenv(ENV, raising=False)
    monkeypatch.chdir(tmp_path)
    return broken


def folders(root: Path) -> list[str]:
    return sorted(p.stem for p in (root / "state").glob("*/*.json"))


def test_ingest_saves_every_company_to_the_data_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["ingest"]) == 0
    assert folders(tmp_path / "data") == [
        "airbnb",
        "ashby",
        "gitlab",
        "linear",
        "palantir",
        "stripe",
    ]
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == ["Stripe", "3", "new"]
    assert len(lines) == 7
    assert lines[-1] == "Saved to data"


def test_out_picks_another_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "elsewhere"
    assert cli.main(["ingest", "--out", str(out)]) == 0
    assert len(folders(out)) == 6
    assert not (tmp_path / "data").exists()
    assert f"Saved to {out}" in capsys.readouterr().out


def test_only_limits_the_companies(tmp_path: Path) -> None:
    assert cli.main(["ingest", "--only", "GitLab", "--only", "linear"]) == 0
    assert folders(tmp_path / "data") == ["gitlab", "linear"]


def test_only_refuses_a_company_that_is_not_in_the_seed_list(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as stopped:
        cli.main(["ingest", "--only", "gitlab", "--only", "acme"])
    assert stopped.value.code == 2
    error = capsys.readouterr().err
    assert "acme" in error
    assert "palantir" in error
    assert not (tmp_path / "data").exists()


def test_a_second_run_reports_what_happened(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli.main(["ingest", "--only", "linear"])
    capsys.readouterr()
    assert cli.main(["ingest", "--only", "linear"]) == 0
    assert capsys.readouterr().out.splitlines()[0].split() == [
        "Linear",
        "3",
        "unchanged",
    ]


def test_an_empty_board_says_so(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json={"jobs": []}))
    monkeypatch.setattr(cli, "build_client", lambda: build_client(transport))
    assert cli.main(["ingest", "--only", "linear"]) == 0
    assert "Linear  no postings" in capsys.readouterr().out


def test_a_failed_board_is_reported_and_the_rest_saved(
    boards: set[str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    boards.add("palantir")
    assert cli.main(["ingest"]) == 1
    assert len(folders(tmp_path / "data")) == 5
    captured = capsys.readouterr()
    assert "Palantir  FAILED:" in captured.out
    assert "1 of 6 boards failed" in captured.err


def test_blob_saves_to_the_account_in_the_environment(
    azurite: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv(ENV, azurite)
    monkeypatch.setattr(cli, "DEFAULT_CONTAINER", "test-cli")
    try:
        assert cli.main(["ingest", "--blob", "--only", "linear"]) == 0
        store = BlobStore.connect(azurite, container="test-cli")
        assert store.read("state/ashby/linear.json") is not None
    finally:
        with BlobServiceClient.from_connection_string(azurite) as service:
            service.delete_container("test-cli")
    assert not (tmp_path / "data").exists()
    assert "Saved to Blob container test-cli" in capsys.readouterr().out


def test_blob_needs_the_environment_variable(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as stopped:
        cli.main(["ingest", "--blob"])
    assert stopped.value.code == 2
    assert ENV in capsys.readouterr().err


def test_a_storage_error_is_one_line_not_a_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "data").write_text("a file, not a folder")
    assert cli.main(["ingest"]) == 1
    error = capsys.readouterr().err
    assert error.startswith("Stopped: couldn't write raw/")
    assert error.count("\n") == 1


@pytest.mark.parametrize("arguments", [[], ["ingest", "--blob", "--out", "x"]])
def test_unclear_commands_are_refused(arguments: list[str]) -> None:
    with pytest.raises(SystemExit) as stopped:
        cli.main(arguments)
    assert stopped.value.code == 2
