"""The part of the tool that does the work: loading URLs and checking them."""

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
