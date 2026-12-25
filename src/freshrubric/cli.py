"""The ``freshrubric`` command (ADR-0007f)."""

import argparse
import logging
import os
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from azure.identity import AzureCliCredential

from freshrubric.pipeline import BoardReport, run
from freshrubric.seeds import Seed, load_seeds
from freshrubric.sources.http import build_client
from freshrubric.storage import BlobStore, FolderStore, StorageError, Store
from freshrubric.storage.blob import DEFAULT_CONTAINER

ACCOUNT_URL_VARIABLE: Final = "AZURE_STORAGE_ACCOUNT_URL"
CONNECTION_STRING_VARIABLE: Final = "AZURE_STORAGE_CONNECTION_STRING"
_DEFAULT_FOLDER: Final = Path("data")
_COUNTS: Final = ("new", "changed", "unchanged", "closed", "reopened", "skipped")


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command.

    Args:
        argv: The arguments, or ``None`` to read the ones it was started with.

    Returns:
        The exit code: 0 if every board was saved, 1 if a board or the storage
        failed. Arguments that don't make sense exit with 2.
    """
    # Azure's libraries log errors as well as raising them. Say each one once.
    logging.getLogger("azure").addHandler(logging.NullHandler())
    parser = _build_parser()
    options = parser.parse_args(argv)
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
    try:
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
        return _ingest(seeds, store, place)
    except StorageError as error:
        print(f"Stopped: {' '.join(str(error).split())}", file=sys.stderr)
        return 1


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
    return parser


def _ingest(seeds: Sequence[Seed], store: Store, place: str) -> int:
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
    return ", ".join(f"{n} {name}" for name, n in counts if n) or "no postings"
