"""Temporary: read each new board once and report its size. Removed before review."""

from datetime import UTC, datetime

import pytest

from freshrubric.pipeline import MOST_PER_BOARD
from freshrubric.seeds import Seed, load_seeds
from freshrubric.sources.fetch import fetch_board
from freshrubric.sources.http import build_client


@pytest.mark.live
def test_probe(capsys: pytest.CaptureFixture[str]) -> None:
    lines = []
    asked = Seed(board="greenhouse", board_token="deepmind", company="DeepMind")  # noqa: S106
    with build_client() as client:
        for seed in (*load_seeds(), asked):
            try:
                result = fetch_board(seed, client, retrieved_at=datetime.now(UTC))
            except Exception as error:
                lines.append(f"{seed.board}/{seed.board_token}: {error}")
                continue
            dates = sorted(p.posted_at for p in result.postings if p.posted_at)
            recent = sum((datetime.now(UTC) - d).days <= 30 for d in dates)
            size = sum(len(p.description_text) for p in result.postings)
            lines.append(
                f"{seed.board}/{seed.board_token}: {len(result.postings)} open, "
                f"{min(len(result.postings), MOST_PER_BOARD)} kept, "
                f"{len(result.skipped)} skipped, "
                f"newest {dates[-1]:%Y-%m-%d}, oldest {dates[0]:%Y-%m-%d}, "
                f"{recent} in 30 days, {len({p.department for p in result.postings})} "
                f"departments, {size // max(len(result.postings), 1)} characters each"
                if dates
                else f"{seed.board}/{seed.board_token}: {len(result.postings)} undated"
            )
    with capsys.disabled():
        print("\n::notice title=Boards::" + "%0A".join(lines))
