"""url-checker: check a list of URLs and report which ones answer."""

from .core import CheckResult, check_many, check_url, load_urls

__all__ = ["CheckResult", "check_many", "check_url", "load_urls"]
__version__ = "1.0.0"
