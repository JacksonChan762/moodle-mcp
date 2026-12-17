from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from moodle_mcp import chatgpt
from moodle_mcp import client as mc


def test_default_and_midnight():
    assert mc.load_config()["url"] == "https://moodle.eduhk.hk"
    assert mc.fmt_time(1704038400) == "Mon Jan 1 2024 12:00 AM HKT"


def test_site_change_does_not_forward_old_token(monkeypatch):
    mc.save_config({"url": "https://old.example.org", "token": "old"})
    monkeypatch.setenv("MOODLE_URL", mc.DEFAULT_URL)
    with pytest.raises(mc.MoodleError, match="No Moodle token"):
        mc.Moodle()


def test_course_code(monkeypatch):
    rows = [{"id": 1, "shortname": "2026-INT4089-A"}, {"id": 2, "fullname": "INT 4089 (B)"},
            {"id": 3, "shortname": "INT4096"}]
    fake = SimpleNamespace(me={"userid": 9}, call=lambda *a, **kw: rows)
    monkeypatch.setattr(chatgpt, "m", lambda: fake)
    assert len(chatgpt.moodle_courses_compact()) == 3
    assert [c["id"] for c in chatgpt.moodle_courses_compact("int 4089")] == [1, 2]


@pytest.mark.parametrize("proxy", ["", "ftp://secret@host:1", "socks5://host", "http://host:0"])
def test_invalid_proxy(monkeypatch, proxy):
    monkeypatch.setenv("MOODLE_PROXY", proxy)
    with pytest.raises(mc.MoodleError) as err:
        mc.Moodle(token="dummy")
    assert err.value.code == "badproxy"
    assert "secret" not in str(err.value)


def test_proxy_failure_never_retries_direct(monkeypatch):
    proxy = "socks5://test:secret@127.0.0.1:1080"
    monkeypatch.setenv("MOODLE_PROXY", proxy)
    monkeypatch.setenv("MOODLE_PROXY_TIMEOUT", "4")
    monkeypatch.setenv("NO_PROXY", "*")
    with patch.object(httpx, "Client", wraps=httpx.Client) as build:
        c = mc.Moodle(token="dummy")
        assert build.call_args.kwargs["proxy"] == proxy
        assert build.call_args.kwargs["trust_env"] is False
        assert c.http.timeout.connect == 4
        with c.http, patch.object(c.http, "request", side_effect=httpx.ConnectError(proxy)) as req:
            with pytest.raises(mc.MoodleError) as err:
                c.call("core_webservice_get_site_info")
            assert req.call_count == build.call_count == 1
            assert err.value.code == "proxy"
            assert "secret" not in str(err.value)


def test_file_scope_and_redirect(fake_moodle):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(307, headers={"location": "https://other.example.org"})

    c = fake_moodle(handler)
    with pytest.raises(mc.MoodleError):
        c.fetch_file("https://other.example.org/pluginfile.php/1/test.pdf")
    assert not requests
    url = c.url + "/pluginfile.php/1/test.pdf?token=untrusted&forcedownload=1"
    assert parse_qs(urlsplit(c._file_url(url)).query) == {"token": [c.token], "forcedownload": ["1"]}
    with pytest.raises(mc.MoodleError) as err:
        c.fetch_file(url)
    assert c.token not in str(err.value)
    assert len(requests) == 1
