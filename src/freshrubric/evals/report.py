"""Show how an eval went."""

from collections.abc import Sequence
from typing import Final

from freshrubric.evals.run import Result

# Azure's prices for gpt-5.4-mini in US data centers on 2026-12-26, in dollars per
# million tokens.
_INPUT_PRICE: Final = 0.825
_OUTPUT_PRICE: Final = 4.95


def render_report(results: Sequence[Result]) -> str:
    """Lay out one line per role, then the totals.

    Args:
        results: How each role went.

    Returns:
        The report as plain text.
    """
    width = max(len(result.role) for result in results) + 2
    rows = [
        f"{'role':<{width}}{'sources that fit':<18}{'lines passed':<14}"
        f"{'dropped':<9}{'most from one':<15}longest copy"
    ]
    for r in results:
        if r.error:
            rows.append(f"{r.role}: {r.error}")
            continue
        fit, passed = f"{r.fitting}/{r.sources}", f"{r.passed_first}/{r.lines}"
        rows.append(
            f"{r.role:<{width}}{fit:<18}{passed:<14}{r.dropped:<9}"
            f"{f'{r.most_from_one}/{r.lines - r.dropped}':<15}{r.longest_copy} words"
        )
    tokens_in = sum(r.input_tokens for r in results)
    tokens_out = sum(r.output_tokens for r in results)
    cost = (tokens_in * _INPUT_PRICE + tokens_out * _OUTPUT_PRICE) / 1_000_000
    fitting = _share(sum(r.fitting for r in results), sum(r.sources for r in results))
    passed_first = _share(
        sum(r.passed_first for r in results), sum(r.lines for r in results)
    )
    shares = [r.most_from_one / (r.lines - r.dropped) for r in results if r.lines]
    average = f"{sum(shares) / len(shares):.0%}" if shares else "none"
    rows += [
        "",
        f"Sources that fit the role: {fitting}",
        f"Lines that passed the checks the first time: {passed_first}",
        f"Lines dropped: {sum(r.dropped for r in results)}",
        f"Most lines from one posting, on average: {average}",
        "Longest run of words copied from a posting: "
        f"{max(r.longest_copy for r in results)}",
        f"Tokens: {tokens_in:,} in, {tokens_out:,} out, about ${cost:.2f} at "
        "Azure's prices",
    ]
    return "\n".join(rows)


def _share(part: int, whole: int) -> str:
    return f"{part} of {whole}" + (f" ({part / whole:.0%})" if whole else "")
