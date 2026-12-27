"""The ``freshrubric`` command (ADR-0007f, ADR-0009d, ADR-0011)."""

import argparse
import logging
import os
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import httpx
from azure.identity import AzureCliCredential, get_bearer_token_provider

from freshrubric.evals.report import render_report
from freshrubric.evals.roles import load_roles
from freshrubric.evals.run import evaluate
from freshrubric.generate.errors import GenerateError
from freshrubric.generate.render import render
from freshrubric.generate.sources import find_sources
from freshrubric.generate.writer import Writer, connect, write
from freshrubric.pipeline import BoardReport, run
from freshrubric.search.clients import sign_in
from freshrubric.search.definitions import NAME as INDEX_NAME
from freshrubric.search.errors import SearchError
from freshrubric.search.index import count, set_up
from freshrubric.search.index import run as run_index
from freshrubric.search.keys import openai_connection, storage_connection_string
from freshrubric.search.query import Match, PostingsService, search
from freshrubric.seeds import Seed, load_seeds
from freshrubric.sources.http import build_client
from freshrubric.storage import BlobStore, FolderStore, StorageError, Store
from freshrubric.storage.blob import DEFAULT_CONTAINER

ACCOUNT_URL_VARIABLE: Final = "AZURE_STORAGE_ACCOUNT_URL"
CONNECTION_STRING_VARIABLE: Final = "AZURE_STORAGE_CONNECTION_STRING"
SEARCH_URL_VARIABLE: Final = "AZURE_SEARCH_URL"
STORAGE_ID_VARIABLE: Final = "AZURE_STORAGE_ACCOUNT_ID"
OPENAI_ID_VARIABLE: Final = "AZURE_OPENAI_ACCOUNT_ID"
OPENAI_URL_VARIABLE: Final = "AZURE_OPENAI_URL"
_OPENAI_SCOPE: Final = "https://cognitiveservices.azure.com/.default"
_MOST_MATCHES: Final = 50
_DEFAULT_FOLDER: Final = Path("data")
_COUNTS: Final = (
    "new",
    "changed",
    "unchanged",
    "closed",
    "reopened",
    "skipped",
    "deleted",
)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command.

    Args:
        argv: The arguments, or ``None`` to read the ones it was started with.

    Returns:
        The exit code: 0 if everything worked, 1 if something failed. Arguments
        or settings that don't make sense exit with 2.
    """
    # Azure's libraries log errors as well as raising them. Say each one once.
    logging.getLogger("azure").addHandler(logging.NullHandler())
    parser = _build_parser()
    options = parser.parse_args(argv)
    try:
        if options.command == "index":
            return _index(parser, options)
        if options.command == "search":
            return _search(parser, options)
        if options.command == "generate":
            return _generate(parser, options)
        if options.command == "eval":
            return _eval(parser)
        return _ingest(parser, options)
    except (StorageError, SearchError, GenerateError) as error:
        print(f"Stopped: {' '.join(str(error).split())}", file=sys.stderr)
        return 1


def _ingest(parser: argparse.ArgumentParser, options: argparse.Namespace) -> int:
    seeds = load_seeds()
    if options.only:
        wanted = {token.casefold() for token in options.only}
        known = {seed.board_token.casefold() for seed in seeds}
        if unknown := sorted(wanted - known):
            parser.error(
                f"not in the seed list: {', '.join(unknown)}. "
                f"Choose from: {', '.join(sorted(known))}"
            )
        seeds = tuple(s for s in seeds if s.board_token.casefold() in wanted)
    account_url = os.environ.get(ACCOUNT_URL_VARIABLE, "")
    connection_string = os.environ.get(CONNECTION_STRING_VARIABLE, "")
    if options.blob and bool(account_url) == bool(connection_string):
        parser.error(
            f"--blob needs either {ACCOUNT_URL_VARIABLE} (Azure) or "
            f"{CONNECTION_STRING_VARIABLE} (Azurite) to be set, and not both"
        )
    store: Store
    if options.blob:
        store = (
            BlobStore.sign_in(
                account_url, AzureCliCredential(), container=DEFAULT_CONTAINER
            )
            if account_url
            else BlobStore.connect(connection_string, container=DEFAULT_CONTAINER)
        )
        place = f"Blob container {DEFAULT_CONTAINER}"
    else:
        store = FolderStore(options.out)
        place = str(options.out)
    return _save(seeds, store, place)


def _index(parser: argparse.ArgumentParser, options: argparse.Namespace) -> int:
    credential = AzureCliCredential()
    if options.action == "run":
        (url,) = _settings(parser, SEARCH_URL_VARIABLE)
        clients = sign_in(url, credential)
        print("Indexing what's new. Azure may take a few minutes to start.")
        report = run_index(clients.indexers)
        print(f"{report.processed:,} processed, {report.failed:,} failed")
        for error in report.errors:
            print(error, file=sys.stderr)
        if report.stopped:
            print(f"Ended early: {report.stopped}", file=sys.stderr)
        print(f"{count(clients.indexes):,} postings can be searched")
        return 1 if report.failed or report.stopped else 0
    url, storage_id, openai_id = _settings(
        parser, SEARCH_URL_VARIABLE, STORAGE_ID_VARIABLE, OPENAI_ID_VARIABLE
    )
    clients = sign_in(url, credential)
    with httpx.Client() as client:
        connection_string = storage_connection_string(storage_id, credential, client)
        openai = openai_connection(openai_id, credential, client)
    set_up(
        clients.indexes,
        clients.indexers,
        connection_string,
        openai,
        container=DEFAULT_CONTAINER,
    )
    print("The index is set up, and Azure has started filling it.")
    print("`freshrubric index run` waits for that, then adds anything newer.")
    return 0


def _search(parser: argparse.ArgumentParser, options: argparse.Namespace) -> int:
    company = None
    if options.company:
        companies = {seed.company.casefold(): seed.company for seed in load_seeds()}
        company = companies.get(options.company.casefold())
        if not company:
            parser.error(
                f"not in the seed list: {options.company}. "
                f"Choose from: {', '.join(sorted(companies.values()))}"
            )
    (url,) = _settings(parser, SEARCH_URL_VARIABLE)
    postings = sign_in(url, AzureCliCredential()).indexes.get_search_client(INDEX_NAME)
    matches = search(postings, options.text, company=company, top=options.top)
    for number, match in enumerate(matches, start=1):
        print(f"{number}. {match.title} at {match.company}")
        if where := _where(match):
            print(f"   {where}")
        print(f"   {match.url}")
    if not matches:
        print("No matching jobs")
    return 0


def _generate(parser: argparse.ArgumentParser, options: argparse.Namespace) -> int:
    postings, writer = _model_and_postings(parser)
    sources = find_sources(postings, options.role)
    written = write(options.role, sources, writer, notes=options.notes)
    print(render(options.role, written))
    # Kept out of the output, so it can be saved to a file as it is.
    print(
        f"Used {written.input_tokens:,} tokens in and {written.output_tokens:,} out.",
        file=sys.stderr,
    )
    return 0


def _eval(parser: argparse.ArgumentParser) -> int:
    postings, writer = _model_and_postings(parser)
    results = []
    for result in evaluate(load_roles(), postings, writer):
        print(f"Done: {result.role}", file=sys.stderr)
        results.append(result)
    print(render_report(results))
    return 1 if any(result.error for result in results) else 0


def _model_and_postings(
    parser: argparse.ArgumentParser,
) -> tuple[PostingsService, Writer]:
    search_url, model_url = _settings(parser, SEARCH_URL_VARIABLE, OPENAI_URL_VARIABLE)
    credential = AzureCliCredential()
    postings = sign_in(search_url, credential).indexes.get_search_client(INDEX_NAME)
    writer = connect(model_url, get_bearer_token_provider(credential, _OPENAI_SCOPE))
    return postings, writer


def _where(match: Match) -> str:
    parts = ["; ".join(match.locations)] if match.locations else []
    if more := len(match.more_locations):
        parts.append(f"and {more} more {'location' if more == 1 else 'locations'}")
    return ", ".join(parts)


def _some_text(value: str) -> str:
    if not value.strip():
        msg = "say what to look for"
        raise argparse.ArgumentTypeError(msg)
    return value


def _match_count(value: str) -> int:
    if not value.isdecimal() or not 1 <= int(value) <= _MOST_MATCHES:
        msg = f"has to be a number from 1 to {_MOST_MATCHES}"
        raise argparse.ArgumentTypeError(msg)
    return int(value)


def _settings(parser: argparse.ArgumentParser, *names: str) -> tuple[str, ...]:
    values = tuple(os.environ.get(name, "") for name in names)
    if missing := [n for n, value in zip(names, values, strict=True) if not value]:
        parser.error(f"set these first: {', '.join(missing)} (see infra/README.md)")
    return values


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="freshrubric")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser(
        "ingest",
        help="fetch every company's job board and save what changed",
        description="Fetch every company's job board and save what changed.",
    )
    ingest.add_argument(
        "--only",
        action="append",
        metavar="NAME",
        help="a company's name on its job board, such as gitlab; can be repeated",
    )
    place = ingest.add_mutually_exclusive_group()
    place.add_argument(
        "--out",
        type=Path,
        default=_DEFAULT_FOLDER,
        metavar="DIR",
        help="the folder to save to (default: %(default)s)",
    )
    place.add_argument(
        "--blob",
        action="store_true",
        help=(
            f"save to Azure Blob Storage: the account at {ACCOUNT_URL_VARIABLE}, "
            f"signed in with `az login`, or Azurite at {CONNECTION_STRING_VARIABLE}"
        ),
    )
    index = commands.add_parser(
        "index",
        help="build the search index and keep it up to date",
        description="Build the search index and keep it up to date.",
    )
    actions = index.add_subparsers(dest="action", required=True)
    actions.add_parser(
        "setup",
        help="create or update the index; safe to repeat",
        description=(
            "Create or update the search index. Safe to repeat. Needs "
            f"{SEARCH_URL_VARIABLE}, {STORAGE_ID_VARIABLE} and {OPENAI_ID_VARIABLE}."
        ),
    )
    actions.add_parser(
        "run",
        help="index new and changed postings, and wait",
        description=(
            "Index new and changed postings, and wait until it's done. Needs "
            f"{SEARCH_URL_VARIABLE}."
        ),
    )
    find = commands.add_parser(
        "search",
        help="find open jobs, by words and by meaning",
        description=(
            f"Find open jobs, by words and by meaning. Needs {SEARCH_URL_VARIABLE}."
        ),
    )
    find.add_argument("text", type=_some_text, help='such as "backend engineer"')
    find.add_argument("--company", metavar="NAME", help="only show this company's jobs")
    find.add_argument(
        "--top",
        type=_match_count,
        default=10,
        metavar="N",
        help="how many jobs to show (default: %(default)s)",
    )

    generate = commands.add_parser(
        "generate", help="write hiring content that cites real open jobs"
    )
    kinds = generate.add_subparsers(dest="kind", required=True)
    job_description = kinds.add_parser(
        "job-description",
        help="write a job description",
        description=(
            "Write a job description from real open jobs, with a source for each "
            f"line. Needs {SEARCH_URL_VARIABLE} and {OPENAI_URL_VARIABLE}. Each one "
            "costs a little."
        ),
    )
    job_description.add_argument(
        "role", type=_some_text, help='such as "backend engineer"'
    )
    job_description.add_argument(
        "--notes",
        default="",
        metavar="TEXT",
        help='what to take into account, such as "remote, small team"',
    )

    commands.add_parser(
        "eval",
        help="measure generated job descriptions with the real model",
        description=(
            "Write a job description for each role in a fixed list and measure the "
            f"results. Needs {SEARCH_URL_VARIABLE} and {OPENAI_URL_VARIABLE}. Costs "
            "about 25 cents."
        ),
    )
    return parser


def _save(seeds: Sequence[Seed], store: Store, place: str) -> int:
    with build_client() as client:
        reports = run(seeds, client, store, now=lambda: datetime.now(UTC))
    width = max(len(report.seed.company) for report in reports)
    for report in reports:
        print(f"{report.seed.company:<{width}}  {_summary(report)}")
    print(f"Saved to {place}")
    failed = sum(report.failed for report in reports)
    if failed:
        print(f"{failed} of {len(reports)} boards failed", file=sys.stderr)
    return 1 if failed else 0


def _summary(report: BoardReport) -> str:
    if report.failed:
        return f"FAILED: {report.error}"
    counts = ((name, getattr(report, name)) for name in _COUNTS)
    parts = [f"{n} {name}" for name, n in counts if n]
    if report.seed.left_out:
        parts.insert(0, "left out")
    return ", ".join(parts) or "no postings"
