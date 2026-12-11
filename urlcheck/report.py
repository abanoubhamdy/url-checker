"""Turning results into something a person can read."""

from dataclasses import asdict

HEADERS = ("RESULT", "CODE", "MS", "URL")
NUMERIC_COLUMNS = (1, 2)


def format_table(results) -> str:
    """A plain text table, one row per URL."""
    rows = [
        (
            "ok" if result.ok else "FAIL",
            "-" if result.status is None else str(result.status),
            str(result.elapsed_ms),
            result.url,
        )
        for result in results
    ]

    widths = [len(header) for header in HEADERS]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))

    def line(cells) -> str:
        parts = [
            cell.rjust(widths[index]) if index in NUMERIC_COLUMNS else cell.ljust(widths[index])
            for index, cell in enumerate(cells)
        ]
        return "  ".join(parts).rstrip()

    output = [line(HEADERS), "  ".join("-" * width for width in widths)]
    output.extend(line(row) for row in rows)
    return "\n".join(output)


def summarise(results) -> dict:
    total = len(results)
    ok = sum(1 for result in results if result.ok)
    slowest = max((result.elapsed_ms for result in results), default=0)
    return {"total": total, "ok": ok, "failed": total - ok, "slowest_ms": slowest}


def summary_line(summary: dict) -> str:
    return (
        f"{summary['total']} checked: {summary['ok']} ok, "
        f"{summary['failed']} failed. Slowest: {summary['slowest_ms']} ms."
    )


def as_dict(results, summary: dict) -> dict:
    return {"summary": summary, "results": [asdict(result) for result in results]}
