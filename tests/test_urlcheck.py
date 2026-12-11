"""Tests for url-checker.

Run them with:  python3 -m unittest discover -s tests

Most of these run against a tiny HTTP server started inside the test file, so
the tests do not depend on the internet being up.
"""

import io
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from urlcheck import cli, report  # noqa: E402
from urlcheck.core import (  # noqa: E402
    CheckResult,
    check_many,
    check_url,
    load_urls,
    parse_lines,
)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            self.route()
        except (BrokenPipeError, ConnectionResetError):
            # The client gave up before we finished answering. The timeout
            # test does this on purpose.
            pass

    def route(self):
        if self.path == "/ok":
            self.respond(200, b"hello")
        elif self.path == "/slow":
            time.sleep(0.5)
            self.respond(200, b"eventually")
        elif self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/ok")
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif self.path == "/missing":
            self.respond(404, b"not here")
        elif self.path == "/server-error":
            self.respond(500, b"boom")
        else:
            self.respond(404, b"unknown path")

    def respond(self, code, body):
        self.send_response(code)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass  # keep the test output clean


def free_port():
    """A port nothing is listening on, for the connection refused case."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def start_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


class CheckUrlTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server, cls.base = start_server()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_a_working_page_is_ok(self):
        result = check_url(f"{self.base}/ok")
        self.assertTrue(result.ok)
        self.assertEqual(result.status, 200)
        self.assertIsNone(result.error)
        self.assertGreaterEqual(result.elapsed_ms, 0)

    def test_a_missing_page_is_a_failure_with_its_status(self):
        result = check_url(f"{self.base}/missing")
        self.assertFalse(result.ok)
        self.assertEqual(result.status, 404)

    def test_a_server_error_is_a_failure(self):
        result = check_url(f"{self.base}/server-error")
        self.assertFalse(result.ok)
        self.assertEqual(result.status, 500)

    def test_a_redirect_is_followed(self):
        result = check_url(f"{self.base}/redirect")
        self.assertTrue(result.ok)
        self.assertEqual(result.status, 200)

    def test_a_slow_page_times_out(self):
        result = check_url(f"{self.base}/slow", timeout=0.1)
        self.assertFalse(result.ok)
        self.assertIsNone(result.status)
        self.assertIn("timed out", result.error.lower())

    def test_a_closed_port_is_a_failure(self):
        result = check_url(f"http://127.0.0.1:{free_port()}/", timeout=2)
        self.assertFalse(result.ok)
        self.assertIsNone(result.status)
        self.assertIsNotNone(result.error)

    def test_something_that_is_not_a_url_is_reported_not_raised(self):
        result = check_url("htp://example.com")
        self.assertFalse(result.ok)
        self.assertIsNone(result.status)


class LoadUrlsTest(unittest.TestCase):
    def write_temp(self, text):
        handle, path = tempfile.mkstemp(suffix=".txt")
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(text)
        self.addCleanup(os.unlink, path)
        return path

    def test_comments_blanks_and_repeats_are_dropped(self):
        urls = parse_lines(
            [
                "# a comment\n",
                "\n",
                "https://example.com/\n",
                "  https://example.org/  \n",
                "https://example.com/\n",
            ]
        )
        self.assertEqual(urls, ["https://example.com/", "https://example.org/"])

    def test_load_urls_reads_a_file(self):
        path = self.write_temp("# my sites\nhttps://a.example/\nhttps://b.example/\n")
        self.assertEqual(load_urls(path), ["https://a.example/", "https://b.example/"])

    def test_an_empty_file_is_an_error(self):
        path = self.write_temp("# nothing but a comment\n\n")
        with self.assertRaises(ValueError):
            load_urls(path)

    def test_a_missing_file_raises(self):
        with self.assertRaises(OSError):
            load_urls("/tmp/this-file-does-not-exist-12345.txt")


class CheckManyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server, cls.base = start_server()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_results_come_back_in_the_order_of_the_input(self):
        urls = [f"{self.base}/ok", f"{self.base}/missing", f"{self.base}/ok"]
        results = check_many(urls, workers=3)

        self.assertEqual([result.url for result in results], urls)
        self.assertEqual([result.ok for result in results], [True, False, True])

    def test_checking_several_urls_at_once_is_faster_than_one_by_one(self):
        urls = [f"{self.base}/slow" for _ in range(3)]

        started = time.perf_counter()
        check_many(urls, timeout=2, workers=3)
        together = time.perf_counter() - started

        started = time.perf_counter()
        for url in urls:
            check_url(url, timeout=2)
        one_by_one = time.perf_counter() - started

        self.assertLess(together, one_by_one)

    def test_an_empty_list_returns_nothing(self):
        self.assertEqual(check_many([]), [])


class ReportTest(unittest.TestCase):
    def test_the_table_has_a_row_for_every_url(self):
        results = [
            CheckResult("https://a.example/", True, 200, 12),
            CheckResult("https://b.example/", False, None, 3001, "timed out"),
        ]
        table = report.format_table(results)

        self.assertIn("RESULT", table)
        self.assertIn("https://a.example/", table)
        self.assertIn("https://b.example/", table)
        self.assertIn("FAIL", table)

    def test_the_summary_counts_the_failures(self):
        results = [
            CheckResult("a", True, 200, 10),
            CheckResult("b", False, 500, 20),
            CheckResult("c", True, 204, 30),
        ]
        summary = report.summarise(results)

        self.assertEqual(summary["total"], 3)
        self.assertEqual(summary["ok"], 2)
        self.assertEqual(summary["failed"], 1)
        self.assertEqual(summary["slowest_ms"], 30)


class CliTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server, cls.base = start_server()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def write_temp(self, text):
        handle, path = tempfile.mkstemp(suffix=".txt")
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(text)
        self.addCleanup(os.unlink, path)
        return path

    def run_cli(self, argv):
        output = io.StringIO()
        with redirect_stdout(output):
            code = cli.main(argv)
        return code, output.getvalue()

    def test_everything_ok_exits_with_zero(self):
        path = self.write_temp(f"{self.base}/ok\n{self.base}/redirect\n")
        code, output = self.run_cli([path])

        self.assertEqual(code, cli.EXIT_OK)
        self.assertIn("2 checked: 2 ok, 0 failed", output)

    def test_a_failure_exits_with_one(self):
        path = self.write_temp(f"{self.base}/ok\n{self.base}/missing\n")
        code, output = self.run_cli([path])

        self.assertEqual(code, cli.EXIT_FAILURES)
        self.assertIn("1 failed", output)

    def test_json_output_is_valid_json(self):
        path = self.write_temp(f"{self.base}/ok\n")
        code, output = self.run_cli([path, "--json"])
        parsed = json.loads(output)

        self.assertEqual(code, cli.EXIT_OK)
        self.assertEqual(parsed["summary"]["total"], 1)
        self.assertEqual(parsed["results"][0]["status"], 200)

    def test_a_missing_file_exits_with_two(self):
        code, _ = self.run_cli(["/tmp/nope-12345.txt"])
        self.assertEqual(code, cli.EXIT_USAGE)

    def test_an_empty_file_exits_with_two(self):
        path = self.write_temp("# only a comment\n")
        code, _ = self.run_cli([path])
        self.assertEqual(code, cli.EXIT_USAGE)


if __name__ == "__main__":
    unittest.main()
