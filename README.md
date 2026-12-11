# url-checker

A small command line tool that takes a list of URLs, requests each one, and tells you which
ones answer and how long they took.

I wrote it because I kept opening a handful of sites by hand to see if they were still up. It is
pure Python with no dependencies, and it checks several URLs at the same time so a long list
does not take forever.

## What it does

- Reads a list of URLs from a text file (or from stdin)
- Checks them a few at a time and reports the status code and the time each one took
- Skips blank lines and comments, and never checks the same URL twice
- Prints a table by default, or JSON with `--json`
- Exits with `0` when everything answered, `1` when something failed and `2` when the tool
  itself could not run. That makes it usable in a cron job or a CI step: `url-checker sites.txt
  || echo "something is down"`

## Requirements

Python 3.10 or newer. Nothing to install.

## Run it

```bash
python3 -m urlcheck urls.example.txt
```

```
RESULT  CODE    MS  URL
------  ----  ----  --------------------------------
ok       200    74  https://www.python.org/
ok       200    31  https://github.com/
FAIL     404    58  https://httpbin.org/status/404

3 checked: 2 ok, 1 failed. Slowest: 74 ms.
  https://httpbin.org/status/404: Not Found
```

Options:

```bash
python3 -m urlcheck sites.txt --timeout 5 --workers 16
python3 -m urlcheck sites.txt --json
cat sites.txt | python3 -m urlcheck -
```

## Run the tests

```bash
python3 -m unittest discover -s tests
```

21 tests. They start their own small HTTP server on a random port, so they do not need the
internet: one path answers `200`, one `404`, one `500`, one redirects, one is deliberately slow
and one port is closed on purpose.

## How it is put together

```
urlcheck/core.py    reading the list, checking one URL, checking many
urlcheck/report.py  the table, the summary and the JSON shape
urlcheck/cli.py     arguments, output and exit codes
urlcheck/__main__.py lets `python3 -m urlcheck` work
tests/              the tests
```

## What I learned

- **A failed request is data, not an exception.** `check_url` turns every failure (bad status,
  timeout, refused connection, a string that is not a URL) into a `CheckResult` with the reason
  on it, so the rest of the list still gets checked instead of the whole run dying on the first
  broken site.
- **Threads are enough here.** The work is waiting on the network, not doing sums, so a
  `ThreadPoolExecutor` with a handful of workers finishes a long list far sooner than a loop.
  `pool.map` keeps the results in the input order even though they finish out of order.
- **Exit codes are part of the interface.** `0` / `1` / `2` is what lets another program decide
  what to do, so the tool has to be honest about the difference between "a site is down" and
  "I could not read your file".
- **Test against a real server, not mocks.** The tests run a tiny `http.server` on port `0`
  (the OS picks a free port), which covers redirects, timeouts and connection errors for real.

## Licence

MIT. See [LICENSE](LICENSE).
