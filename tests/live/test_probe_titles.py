# ruff: noqa
# mypy: ignore-errors
"""TEMPORARY: how the title rule does on today's real titles. Removed before review."""

from collections import Counter
from datetime import UTC, datetime

import pytest

from freshrubric.retrieve.fit import _main_words, _words, fits
from freshrubric.seeds import Seed, load_seeds
from freshrubric.sources.fetch import fetch_board
from freshrubric.sources.http import FetchError, build_client

MORE = [
    ("ashby", "openai"),
    ("greenhouse", "anthropic"),
    ("ashby", "mistral.ai"),
    ("ashby", "cohere"),
    ("ashby", "perplexity"),
    ("greenhouse", "scaleai"),
    ("greenhouse", "databricks"),
    ("greenhouse", "doordashusa"),
    ("greenhouse", "coinbase"),
    ("greenhouse", "reddit"),
    ("ashby", "notion"),
    ("ashby", "ramp"),
]
ROLES = """AI engineer|machine learning engineer|software engineer|backend engineer|frontend engineer|data scientist|data engineer|data analyst|product manager|product designer|engineering manager|account executive|customer success manager|sales development representative|recruiter|security engineer|site reliability engineer|solutions architect|solutions engineer|financial analyst|accountant|technical program manager|executive assistant|marketing manager|product marketing manager|forward deployed engineer|research scientist|corporate counsel|HR business partner|office manager|technical support engineer|copywriter|registered nurse|high school math teacher|truck driver|dental hygienist|veterinarian|pharmacist|electrician|pastry chef|social worker|plumber|police officer|real estate agent""".split(
    "|"
)


@pytest.mark.live
def test_probe() -> None:
    titles: list[str] = []
    seeds = [*load_seeds(), *(Seed(board=b, board_token=t, company=t) for b, t in MORE)]
    with build_client() as client:
        for seed in seeds:
            try:
                got = fetch_board(seed, client, retrieved_at=datetime.now(UTC))
            except FetchError as error:
                print("FAILED", seed.board_token, error)
                continue
            titles += [p.title for p in got.postings]
    print("TOTAL", len(titles))
    for role in ROLES:
        hit = Counter(t for t in titles if fits(role, t))
        need = set(_main_words(role))
        near = Counter(
            t for t in titles if not fits(role, t) and need <= set(_words(t))
        )
        print(f"## {role} | fit {hit.total()} | same words, refused {near.total()}")
        print(
            "   fit:",
            " ; ".join(t for t, _ in hit.most_common()[:: max(1, len(hit) // 7)][:8]),
        )
        print("   refused:", " ; ".join(t for t, _ in near.most_common(8)))
    raise AssertionError("probe output above")
