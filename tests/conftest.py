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

# Keep in step with the service container in .github/workflows/ci.yml.
AZURITE_VERSION = "3.38.0"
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
    is none, a pinned version is started through ``npx`` and stopped afterwards
    (ADR-0007e). The first start downloads it.
    """
    connection_string = "UseDevelopmentStorage=true"
    if _azurite_is_up():
        yield connection_string
        return
    npx = shutil.which("npx")
    if npx is None:
        pytest.fail("the storage tests need Azurite: install Node, or start it first")
    log = tmp_path_factory.mktemp("azurite") / "azurite.log"
    package = f"azurite@{AZURITE_VERSION}"
    options = ["--inMemoryPersistence", "--silent"]
    with log.open("wb") as output:
        process = subprocess.Popen(  # noqa: S603 - fixed arguments, no shell
            [npx, "--yes", "--package", package, "azurite-blob", *options],
            stdout=output,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            _wait_until_up(process, log)
            yield connection_string
        finally:
            # npx runs Azurite as a child, so stop the whole group.
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait(timeout=10)


def _wait_until_up(process: subprocess.Popen[bytes], log: Path) -> None:
    deadline = time.monotonic() + AZURITE_START_SECONDS
    while not _azurite_is_up():
        if process.poll() is not None or time.monotonic() > deadline:
            pytest.fail(f"Azurite didn't start:\n{log.read_text()}")
        time.sleep(0.1)
