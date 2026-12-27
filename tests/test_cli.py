import re
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
from azure.identity import AzureCliCredential
from azure.storage.blob import BlobServiceClient

from freshrubric import cli
from freshrubric.generate.writer import Writer
from freshrubric.search.clients import SearchClients
from freshrubric.search.keys import OpenAIConnection
from freshrubric.seeds import Seed, load_seeds
from freshrubric.sources.http import build_client
from freshrubric.storage import BlobStore, FolderStore
from tests.generate.fakes import FakeModel, draft, line
from tests.search.fakes import FakeService, execution

FIXTURES = Path(__file__).parent / "fixtures"
BODIES = {
    "boards-api.greenhouse.io": FIXTURES / "greenhouse/jobs.json",
    "api.lever.co": FIXTURES / "lever/postings.json",
    "api.ashbyhq.com": FIXTURES / "ashby/job_board.json",
}
# Tests that name a company use this list, so leaving one out can't break them.
SEEDS = tuple(s.model_copy(update={"left_out": False}) for s in load_seeds())
EVERY_COMPANY = sorted(seed.board_token for seed in SEEDS)
ENV = "AZURE_STORAGE_CONNECTION_STRING"
URL_ENV = "AZURE_STORAGE_ACCOUNT_URL"
SEARCH_ENV = {
    "AZURE_SEARCH_URL": "https://srch-acme.search.windows.net",
    "AZURE_OPENAI_URL": "https://oai-acme.openai.azure.com",
    "AZURE_STORAGE_ACCOUNT_ID": "the-storage-id",
    "AZURE_OPENAI_ACCOUNT_ID": "the-openai-id",
}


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
    monkeypatch.setattr(cli, "load_seeds", lambda: SEEDS)
    monkeypatch.delenv(ENV, raising=False)
    monkeypatch.delenv(URL_ENV, raising=False)
    for name in SEARCH_ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    return broken


def folders(root: Path) -> list[str]:
    return sorted(p.stem for p in (root / "state").glob("*/*.json"))


def test_ingest_saves_every_company_to_the_data_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["ingest"]) == 0
    assert folders(tmp_path / "data") == EVERY_COMPANY
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == ["Stripe", "3", "new"]
    assert len(lines) == len(EVERY_COMPANY) + 1
    assert lines[-1] == "Saved to data"


def test_out_picks_another_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "elsewhere"
    assert cli.main(["ingest", "--out", str(out)]) == 0
    assert folders(out) == EVERY_COMPANY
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


def test_a_left_out_company_says_so(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    cli.main(["ingest", "--only", "linear"])
    seed = Seed(board="ashby", board_token="linear", company="Linear", left_out=True)  # noqa: S106
    monkeypatch.setattr(cli, "load_seeds", lambda: (seed,))
    capsys.readouterr()
    assert cli.main(["ingest"]) == 0
    assert "Linear  left out, 3 closed" in capsys.readouterr().out
    assert cli.main(["ingest"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == "Linear  left out"


def test_a_failed_board_is_reported_and_the_rest_saved(
    boards: set[str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    boards.add("palantir")
    assert cli.main(["ingest"]) == 1
    assert folders(tmp_path / "data") == [c for c in EVERY_COMPANY if c != "palantir"]
    captured = capsys.readouterr()
    assert re.search("Palantir +FAILED:", captured.out)
    assert f"1 of {len(EVERY_COMPANY)} boards failed" in captured.err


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


def test_blob_signs_in_with_the_azure_cli(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[tuple[str, object, str]] = []

    def sign_in(url: str, credential: object, *, container: str) -> FolderStore:
        calls.append((url, credential, container))
        return FolderStore(tmp_path / "azure")

    monkeypatch.setattr(BlobStore, "sign_in", sign_in)
    monkeypatch.setenv(URL_ENV, "https://acme.blob.core.windows.net/")
    assert cli.main(["ingest", "--blob", "--only", "linear"]) == 0
    [(url, credential, container)] = calls
    assert url == "https://acme.blob.core.windows.net/"
    assert isinstance(credential, AzureCliCredential)
    assert container == "freshrubric"
    assert folders(tmp_path / "azure") == ["linear"]
    assert "Saved to Blob container freshrubric" in capsys.readouterr().out


def test_a_missing_sign_in_is_one_line() -> None:
    # In a process of its own, because pytest captures what libraries log.
    command = "from freshrubric.cli import main; main(['ingest', '--blob'])"
    result = subprocess.run(  # noqa: S603 - fixed arguments, no shell
        [sys.executable, "-c", command],
        env={URL_ENV: "https://acme.blob.core.windows.net/", "PATH": "/nowhere"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.stderr.startswith("Stopped: couldn't sign in to Azure: ")
    assert result.stderr.count("\n") == 1


@pytest.mark.parametrize("both", [False, True])
def test_blob_needs_exactly_one_environment_variable(
    both: bool, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    if both:
        monkeypatch.setenv(ENV, "a-secret-key")
        monkeypatch.setenv(URL_ENV, "https://acme.blob.core.windows.net/")
    with pytest.raises(SystemExit) as stopped:
        cli.main(["ingest", "--blob"])
    assert stopped.value.code == 2
    error = capsys.readouterr().err
    assert ENV in error
    assert URL_ENV in error
    assert "a-secret-key" not in error


def test_a_storage_error_is_one_line_not_a_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "data").write_text("a file, not a folder")
    assert cli.main(["ingest"]) == 1
    error = capsys.readouterr().err
    assert error.startswith("Stopped: couldn't write raw/")
    assert error.count("\n") == 1


@pytest.mark.parametrize(
    "arguments", [[], ["ingest", "--blob", "--out", "x"], ["index"]]
)
def test_unclear_commands_are_refused(arguments: list[str]) -> None:
    with pytest.raises(SystemExit) as stopped:
        cli.main(arguments)
    assert stopped.value.code == 2


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> FakeService:
    """A fake search service that the command signs in to."""
    fake = FakeService()

    def sign_in(url: str, credential: object) -> SearchClients:
        assert url == SEARCH_ENV["AZURE_SEARCH_URL"]
        assert isinstance(credential, AzureCliCredential)
        return SearchClients(indexes=fake, indexers=fake)

    def connection(account_id: str, *_: object) -> str:
        assert account_id == "the-storage-id"
        return "a-secret-connection"

    def openai(account_id: str, *_: object) -> OpenAIConnection:
        assert account_id == "the-openai-id"
        return OpenAIConnection(url="https://oai-acme.openai.azure.com", key="k-one")

    monkeypatch.setattr(cli, "sign_in", sign_in)
    monkeypatch.setattr(cli, "storage_connection_string", connection)
    monkeypatch.setattr(cli, "openai_connection", openai)
    for name, value in SEARCH_ENV.items():
        monkeypatch.setenv(name, value)
    return fake


def test_index_setup_builds_everything_and_shows_no_key(
    service: FakeService, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["index", "setup"]) == 0
    assert len(service.built) == 4
    captured = capsys.readouterr()
    assert "freshrubric index run" in captured.out
    assert "secret" not in captured.out + captured.err
    assert "k-one" not in captured.out + captured.err


def test_index_run_reports_counts(
    service: FakeService, capsys: pytest.CaptureFixture[str]
) -> None:
    service.looks = [[], [execution(1, items=12)]]
    service.entries = 1567
    assert cli.main(["index", "run"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[-2:] == ["12 processed, 0 failed", "1,567 postings can be searched"]


def test_index_run_lists_failures_and_exits_with_1(
    service: FakeService, capsys: pytest.CaptureFixture[str]
) -> None:
    failed = execution(
        1, "transientFailure", items=3, message="too long", errors={"key-1": "bad"}
    )
    service.looks = [[], [failed]]
    assert cli.main(["index", "run"]) == 1
    captured = capsys.readouterr()
    assert "3 processed, 1 failed" in captured.out
    assert captured.err.splitlines() == ["key-1: bad", "Ended early: too long"]


def test_index_run_needs_only_the_search_address(
    service: FakeService, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("AZURE_STORAGE_ACCOUNT_ID")
    monkeypatch.delenv("AZURE_OPENAI_ACCOUNT_ID")
    service.looks = [[], [execution(1)]]
    assert cli.main(["index", "run"]) == 0


def test_index_setup_names_every_missing_variable(
    service: FakeService,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("AZURE_STORAGE_ACCOUNT_ID")
    monkeypatch.delenv("AZURE_OPENAI_ACCOUNT_ID")
    with pytest.raises(SystemExit) as stopped:
        cli.main(["index", "setup"])
    assert stopped.value.code == 2
    error = capsys.readouterr().err
    assert "AZURE_STORAGE_ACCOUNT_ID, AZURE_OPENAI_ACCOUNT_ID" in error
    assert service.built == []


def test_a_search_error_is_one_line_not_a_traceback(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("AZURE_SEARCH_URL", "http://srch-acme")
    assert cli.main(["index", "run"]) == 1
    error = capsys.readouterr().err
    assert error.startswith("Stopped: the search service address")
    assert error.count("\n") == 1


def test_search_prints_each_match(
    service: FakeService, capsys: pytest.CaptureFixture[str]
) -> None:
    job = {"id": "x", "title": "Backend Engineer", "company": "Acme"}
    service.found = [
        job | {"locations": ["Oslo", "Remote"], "url": "https://example.com/1"},
        job | {"locations": ["Bergen"], "url": "https://example.com/2"},
        job | {"locations": ["Tromsø"], "url": "https://example.com/3"},
        job | {"title": "Tester", "locations": [], "url": "https://example.com/4"},
        job
        | {"title": "Writer", "locations": ["Oslo"], "url": "https://example.com/5"},
        job
        | {"title": "Writer", "locations": ["Rome"], "url": "https://example.com/6"},
        job | {"title": "Cook", "locations": [], "url": "https://example.com/7"},
    ]
    assert cli.main(["search", "server", "--top", "3"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "1. Backend Engineer at Acme",
        "   Oslo; Remote, and 2 more locations",
        "   https://example.com/1",
        "2. Tester at Acme",
        "   https://example.com/4",
        "3. Writer at Acme",
        "   Oslo, and 1 more location",
        "   https://example.com/5",
    ]


def test_search_says_when_nothing_matches(
    service: FakeService, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["search", "server"]) == 0
    assert capsys.readouterr().out == "No matching jobs\n"


def test_search_finds_the_company_whatever_the_case(service: FakeService) -> None:
    assert cli.main(["search", "server", "--company", "gitlab"]) == 0
    assert service.searches[0]["filter"] == "company eq 'GitLab'"


@pytest.mark.parametrize(
    ("arguments", "said"),
    [
        (["server", "--company", "acme"], "Palantir"),
        (["  "], "say what to look for"),
        (["server", "--top", "0"], "from 1 to 50"),
        (["server", "--top", "51"], "from 1 to 50"),
        (["server", "--top", "x"], "from 1 to 50"),
    ],
)
def test_search_refuses_what_it_cannot_do(
    arguments: list[str],
    said: str,
    service: FakeService,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as stopped:
        cli.main(["search", *arguments])
    assert stopped.value.code == 2
    assert said in capsys.readouterr().err
    assert service.searches == []


JOB = {
    "id": "lever:acme:1",
    "title": "Backend Engineer",
    "company": "Acme",
    "locations": ["Oslo"],
    "url": "https://jobs.example.com/1",
    "description_text": "You will build APIs in Python.",
}


def _use_model(monkeypatch: pytest.MonkeyPatch, model: FakeModel) -> None:
    def fake_connect(url: str, token: object) -> Writer:
        assert url == SEARCH_ENV["AZURE_OPENAI_URL"]
        assert callable(token)
        return model.writer()

    monkeypatch.setattr(cli, "connect", fake_connect)


def test_generate_prints_a_job_description_with_its_sources(
    service: FakeService,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    service.found = [JOB]
    model = FakeModel(draft(requirements=[line("Know Python", "APIs in Python")]))
    _use_model(monkeypatch, model)
    arguments = ["generate", "job-description", "backend engineer"]
    assert cli.main([*arguments, "--notes", "Remote only"]) == 0
    captured = capsys.readouterr()
    assert captured.out.startswith("# backend engineer\n")
    assert "- Know Python [1]" in captured.out
    assert "https://jobs.example.com/1" in captured.out
    # Kept apart, so the description can be saved to a file on its own.
    assert captured.err == "Used 1,000 tokens in and 100 out.\n"
    assert "Remote only" in model.asked()["messages"][1]["content"]


def test_generate_says_when_no_jobs_match(
    service: FakeService,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _use_model(monkeypatch, FakeModel())
    assert cli.main(["generate", "job-description", "astronaut"]) == 1
    assert capsys.readouterr().err == "Stopped: no open jobs match 'astronaut'\n"
    assert len(service.searches) == 1


def test_generate_needs_the_azure_openai_address(
    service: FakeService,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("AZURE_OPENAI_URL")
    with pytest.raises(SystemExit) as stop:
        cli.main(["generate", "job-description", "engineer"])
    assert stop.value.code == 2
    assert "AZURE_OPENAI_URL" in capsys.readouterr().err
    assert service.searches == []


def test_eval_reports_every_role(
    service: FakeService,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    service.found = [JOB]
    good = draft(requirements=[line("Know Python", "APIs in Python")])
    _use_model(monkeypatch, FakeModel(good))
    assert cli.main(["eval"]) == 0
    captured = capsys.readouterr()
    assert (
        "Lines that passed the checks the first time: 16 of 16 (100%)" in captured.out
    )
    # Shows progress, because it takes minutes.
    assert captured.err.splitlines()[0] == "Done: AI engineer"
    assert len(captured.err.splitlines()) == 16


def test_eval_fails_when_a_role_does(
    service: FakeService, monkeypatch: pytest.MonkeyPatch
) -> None:
    _use_model(monkeypatch, FakeModel())
    assert cli.main(["eval"]) == 1
