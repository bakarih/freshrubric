"""Fixtures shared by the whole suite."""

import os
import shutil
import signal
import socket
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

# Azurite and everything it installs, pinned by the lockfile in this folder.
AZURITE_FOLDER = Path(__file__).parent / "azurite"
AZURITE_OPTIONS = ("--inMemoryPersistence", "--silent", "--disableTelemetry")
AZURITE_PORT = 10000
AZURITE_START_SECONDS = 60


def _azurite_is_up() -> bool:
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex(("127.0.0.1", AZURITE_PORT)) == 0


@pytest.fixture(scope="session")
def azurite(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """Give a connection string for Azurite, the local Blob Storage emulator.

    An Azurite that's already running is used and left running, as in CI. If there
    is none, the locked version is started and stopped afterwards (ADR-0007e). The
    first start installs it.
    """
    connection_string = "UseDevelopmentStorage=true"
    if _azurite_is_up():
        yield connection_string
        return
    log = tmp_path_factory.mktemp("azurite") / "azurite.log"
    with log.open("wb") as output:
        process = subprocess.Popen(  # noqa: S603 - fixed arguments, no shell
            [_installed_azurite(), *AZURITE_OPTIONS],
            stdout=output,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            _wait_until_up(process, log)
            yield connection_string
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait(timeout=10)


def _installed_azurite() -> Path:
    """Install Azurite exactly as locked, unless that's already done."""
    program = AZURITE_FOLDER / "node_modules/.bin/azurite-blob"
    installed = AZURITE_FOLDER / "node_modules/.package-lock.json"
    locked = AZURITE_FOLDER / "package-lock.json"
    if installed.exists() and installed.stat().st_mtime >= locked.stat().st_mtime:
        return program
    npm = shutil.which("npm")
    if npm is None:
        pytest.fail("the storage tests need Azurite: install Node, or start it first")
    subprocess.run(  # noqa: S603 - fixed arguments, no shell
        [npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund"],
        cwd=AZURITE_FOLDER,
        check=True,
        capture_output=True,
    )
    return program


def _wait_until_up(process: subprocess.Popen[bytes], log: Path) -> None:
    deadline = time.monotonic() + AZURITE_START_SECONDS
    while not _azurite_is_up():
        if process.poll() is not None or time.monotonic() > deadline:
            pytest.fail(f"Azurite didn't start:\n{log.read_text()}")
        time.sleep(0.1)
