import io
import urllib.error

import pytest

from pipeline import fetch_nse_archives as fetcher

URL = "https://example.invalid/x.csv"


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def http_error(code, headers=None):
    return urllib.error.HTTPError(URL, code, "x", headers or {}, None)


@pytest.fixture
def no_sleep(monkeypatch):
    slept = []
    monkeypatch.setattr(fetcher.time, "sleep", slept.append)
    monkeypatch.setattr(fetcher.random, "uniform", lambda low, high: high)
    return slept


def serve(monkeypatch, *outcomes):
    calls = iter(outcomes)

    def urlopen(req, timeout):
        outcome = next(calls)
        if isinstance(outcome, Exception):
            raise outcome
        return Resp(outcome)

    monkeypatch.setattr(fetcher.urllib.request, "urlopen", urlopen)


def test_ok_writes_file_without_leaving_part(tmp_path, monkeypatch, no_sleep):
    serve(monkeypatch, b"SYMBOL,SERIES\nAAA,EQ\n")
    dest = tmp_path / "bhav.csv"
    assert fetcher.fetch(URL, dest) == "ok"
    assert dest.read_bytes() == b"SYMBOL,SERIES\nAAA,EQ\n"
    assert list(tmp_path.iterdir()) == [dest]


def test_404_is_missing_without_retry(tmp_path, monkeypatch, no_sleep):
    serve(monkeypatch, http_error(404))
    assert fetcher.fetch(URL, tmp_path / "x.csv") == "missing"
    assert no_sleep == []


def test_transient_errors_retry_then_succeed(tmp_path, monkeypatch, no_sleep):
    serve(monkeypatch, http_error(503), urllib.error.URLError("reset"), b"SYMBOL\n")
    assert fetcher.fetch(URL, tmp_path / "x.csv") == "ok"
    assert no_sleep == [2, 4]


def test_gives_up_after_retries(tmp_path, monkeypatch, no_sleep):
    serve(monkeypatch, *[TimeoutError()] * 3)
    dest = tmp_path / "x.csv"
    assert fetcher.fetch(URL, dest) == "error"
    assert not dest.exists()


def test_html_page_with_200_is_not_saved(tmp_path, monkeypatch, no_sleep):
    serve(monkeypatch, *[b"<html>Access Denied</html>"] * 3)
    dest = tmp_path / "x.csv"
    assert fetcher.fetch(URL, dest) == "error"
    assert not dest.exists()


def test_retry_after_header_is_honoured_and_capped(tmp_path, monkeypatch, no_sleep):
    serve(
        monkeypatch,
        http_error(429, {"Retry-After": "7"}),
        http_error(503, {"Retry-After": "600"}),
        b"SYMBOL\n",
    )
    assert fetcher.fetch(URL, tmp_path / "x.csv") == "ok"
    assert no_sleep == [7.0, 60.0]


def test_backoff_is_jittered_and_capped():
    for attempt in range(8):
        assert 0 <= fetcher.backoff(attempt) <= min(30, 2 * 2**attempt)


def test_bad_cached_bhav_is_fetched_again(tmp_path, monkeypatch):
    import datetime as dt

    good = tmp_path / "sec_bhavdata_full_01122026.csv"
    good.write_text("SYMBOL, SERIES, PREV_CLOSE, CLOSE_PRICE\nAAA, EQ, 1, 2\n")
    bad = tmp_path / "sec_bhavdata_full_02122026.csv"
    bad.write_text("SYMBOL, SERIES, PREV_CLOSE, CLOSE_PRICE\n")
    fetched = []
    monkeypatch.setattr(fetcher, "fetch", lambda url, dest: fetched.append(dest.name) or "ok")
    fetcher.cmd_bhav(dt.date(2026, 12, 1), dt.date(2026, 12, 2), tmp_path, pause=0)
    assert fetched == [bad.name]
