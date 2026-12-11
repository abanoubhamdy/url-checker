"""The command line entry point."""

import argparse
import json
import sys

from . import report
from .core import check_many, load_urls

EXIT_OK = 0
EXIT_FAILURES = 1
EXIT_USAGE = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="url-checker",
        description="Check a list of URLs and report which ones answer.",
    )
    parser.add_argument(
        "source",
        help="a text file with one URL per line, or - to read the list from stdin",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=10.0,
        help="seconds to wait for each URL (default: 10)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=8,
        help="how many URLs to check at the same time (default: 8)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print the results as JSON instead of a table",
    )
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    try:
        urls = load_urls(args.source)
    except OSError as error:
        print(f"url-checker: cannot read {args.source}: {error.strerror}", file=sys.stderr)
        return EXIT_USAGE
    except ValueError as error:
        print(f"url-checker: {error}", file=sys.stderr)
        return EXIT_USAGE

    results = check_many(urls, timeout=args.timeout, workers=args.workers)
    summary = report.summarise(results)

    if args.json:
        print(json.dumps(report.as_dict(results, summary), indent=2))
    else:
        print(report.format_table(results))
        print()
        print(report.summary_line(summary))
        for result in results:
            if result.error:
                print(f"  {result.url}: {result.error}")

    return EXIT_OK if summary["failed"] == 0 else EXIT_FAILURES
