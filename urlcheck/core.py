"""The part of the tool that does the work: loading URLs and checking them."""

import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

USER_AGENT = "url-checker/1.0"


@dataclass
class CheckResult:
    """What happened when we asked one URL for its page."""

    url: str
    ok: bool
    status: int | None
    elapsed_ms: int
    error: str | None = None


def check_url(url: str, timeout: float = 10.0) -> CheckResult:
    """Request one URL and time how long it takes.

    A 2xx or 3xx answer counts as ok. A 4xx or 5xx answer, a timeout or a
    connection error is reported as a failure with the reason attached.
    """
    started = time.perf_counter()
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            return CheckResult(
                url=url,
                ok=200 <= response.status < 400,
                status=response.status,
                elapsed_ms=elapsed_ms,
            )
    except urllib.error.HTTPError as error:
        # The server answered, it just answered with an error code.
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return CheckResult(url, False, error.code, elapsed_ms, str(error.reason))
    except urllib.error.URLError as error:
        # The request never got an answer: bad DNS, refused connection, timeout.
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return CheckResult(url, False, None, elapsed_ms, str(error.reason))
    except (TimeoutError, OSError) as error:
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return CheckResult(url, False, None, elapsed_ms, str(error))
    except ValueError as error:
        # Not a URL we can request at all, for example "htp://example.com".
        return CheckResult(url, False, None, 0, str(error))


def parse_lines(lines) -> list[str]:
    """Turn lines of text into a clean list of URLs.

    Blank lines and comments are dropped, and so are repeats, so the same
    URL is never checked twice in one run.
    """
    urls: list[str] = []
    for line in lines:
        url = line.strip()
        if not url or url.startswith("#") or url in urls:
            continue
        urls.append(url)
    return urls


def load_urls(source: str) -> list[str]:
    """Read the URLs from a file, or from stdin when source is '-'."""
    if source == "-":
        urls = parse_lines(sys.stdin)
    else:
        with open(source, encoding="utf-8") as handle:
            urls = parse_lines(handle)

    if not urls:
        raise ValueError(f"no URLs found in {source}")
    return urls


def check_many(urls: list[str], timeout: float = 10.0, workers: int = 8) -> list[CheckResult]:
    """Check several URLs at the same time.

    The results come back in the same order as the input, so the output is
    stable even though the requests finish in whatever order they finish.
    """
    if not urls:
        return []

    with ThreadPoolExecutor(max_workers=max(1, min(workers, len(urls)))) as pool:
        return list(pool.map(lambda url: check_url(url, timeout=timeout), urls))
