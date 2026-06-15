"""Unit: the hardened SEC client - retry/backoff/rate-limit, no network."""
import pytest

from provrag.secclient import Response, SECClient, SECError


class Scripted:
    """Returns queued responses in order; records calls."""
    def __init__(self, *responses):
        self.queue = list(responses)
        self.calls = []

    def __call__(self, url):
        self.calls.append(url)
        return self.queue.pop(0)


def make_client(transport, **kw):
    return SECClient(transport=transport, sleeper=lambda s: None,
                     rng=lambda: 0.0, max_per_sec=0, **kw)


def test_success_returns_json():
    t = Scripted(Response(200, b'{"ok": 1}', {}))
    assert make_client(t).get_json("u") == {"ok": 1}


def test_404_returns_none():
    t = Scripted(Response(404, b"", {}))
    assert make_client(t).get("u") is None
    assert len(t.calls) == 1


def test_retries_on_429_then_succeeds():
    t = Scripted(Response(429, b"", {}), Response(200, b'{"ok": 1}', {}))
    assert make_client(t).get_json("u") == {"ok": 1}
    assert len(t.calls) == 2


def test_retries_on_500_then_succeeds():
    t = Scripted(Response(500, b"", {}), Response(503, b"", {}), Response(200, b"{}", {}))
    assert make_client(t).get_json("u") == {}
    assert len(t.calls) == 3


def test_network_error_is_retryable():
    t = Scripted(Response(0, b"", {}), Response(200, b"{}", {}))
    assert make_client(t).get_json("u") == {}
    assert len(t.calls) == 2


def test_retries_exhausted_raises():
    t = Scripted(*[Response(503, b"", {}) for _ in range(5)])
    c = make_client(t, max_retries=4)
    with pytest.raises(SECError):
        c.get("u")
    assert len(t.calls) == 5   # initial + 4 retries


def test_non_retryable_status_raises_immediately():
    t = Scripted(Response(400, b"", {}))
    with pytest.raises(SECError):
        make_client(t).get("u")
    assert len(t.calls) == 1


def test_invalid_json_raises():
    t = Scripted(Response(200, b"not json", {}))
    with pytest.raises(SECError):
        make_client(t).get_json("u")


def test_retry_after_header_is_honored():
    waited = []
    t = Scripted(Response(429, b"", {"Retry-After": "7"}), Response(200, b"{}", {}))
    c = SECClient(transport=t, sleeper=lambda s: waited.append(s),
                  rng=lambda: 0.0, max_per_sec=0)
    c.get_json("u")
    assert waited == [7.0]


def test_get_many_concurrent():
    mapping = {"a": Response(200, b'{"v": 1}', {}), "b": Response(404, b"", {})}
    c = SECClient(transport=lambda u: mapping[u], sleeper=lambda s: None,
                  rng=lambda: 0.0, max_per_sec=0)
    out = c.get_many(["a", "b"])
    assert out["a"] == b'{"v": 1}'
    assert out["b"] is None
