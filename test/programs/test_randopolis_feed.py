import hashlib
import io
import json
import threading
from email.message import Message
from urllib.error import HTTPError
from urllib.request import Request

import pytest

import RandopolisFeed
from RandopolisRelease import INSTALLER, RateLimitError, Release, UpdateError

_API = "https://api.github.com/repos/maxraynor/Randopolis/releases"


class FakeResponse:
    def __init__(self, body: bytes, content_length: str | None = None):
        self.body = body
        self.offset = 0
        self.headers = {}
        if content_length is not None:
            self.headers["Content-Length"] = content_length

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, size=-1):
        if size < 0:
            size = len(self.body) - self.offset
        end = min(len(self.body), self.offset + size)
        chunk = self.body[self.offset:end]
        self.offset = end
        return chunk


class LimitedErrorBody(io.BytesIO):
    def __init__(self, body: bytes):
        super().__init__(body)
        self.read_sizes = []

    def read(self, size=-1):
        self.read_sizes.append(size)
        return super().read(size)


def reject_http(monkeypatch, status: int, headers: dict[str, str] | None = None, body: bytes = b""):
    response_body = LimitedErrorBody(body)
    message = Message()
    for name, value in (headers or {}).items():
        message[name] = value
    error = HTTPError("https://api.github.com/private-looking-path", status, "stub", message, response_body)

    def reject(*_args, **_kwargs):
        raise error

    monkeypatch.setattr(RandopolisFeed._OPENER, "open", reject)
    return response_body


def asset_url(tag: str, name: str) -> str:
    return f"https://github.com/maxraynor/Randopolis/releases/download/{tag}/{name}"


def record(tag: str, prerelease: bool, proof: bytes | None = b"proof", payload: bytes = b"installer"):
    assets = []
    if proof is not None:
        assets = [
            {
                "name": f"{INSTALLER}.sig",
                "size": len(proof),
                "state": "uploaded",
                "browser_download_url": asset_url(tag, f"{INSTALLER}.sig"),
            },
            {
                "name": INSTALLER,
                "size": len(payload),
                "state": "uploaded",
                "browser_download_url": asset_url(tag, INSTALLER),
            },
        ]
    return {
        "tag_name": tag,
        "draft": False,
        "prerelease": prerelease,
        "assets": assets,
    }


def verifier_for(proofs: dict[str, bytes], payloads: dict[str, bytes]):
    def verify(proof: bytes, tag: str, channel: str) -> Release:
        if proofs.get(tag) != proof:
            raise UpdateError("preuve invalide")
        payload = payloads[tag]
        return Release(tag, channel, len(payload), hashlib.sha256(payload).hexdigest())

    return verify


def set_transport(monkeypatch, routes: dict[str, bytes]):
    calls = []

    def request(url: str, accept: str):
        calls.append((url, accept))
        if url not in routes:
            raise AssertionError(f"unexpected request: {url}")
        return FakeResponse(routes[url])

    monkeypatch.setattr(RandopolisFeed, "_request", request)
    return calls


def json_bytes(value) -> bytes:
    return json.dumps(value).encode("utf-8")


@pytest.mark.parametrize(("status", "headers", "seconds"), [
    (403, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1700000300"}, 300),
    (403, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1700000010", "retry-after": "120"}, 120),
    (429, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1700000300", "Retry-After": "30"}, 300),
    (429, {"Retry-After": "120"}, 120),
    (429, {"Retry-After": "0"}, 60),
    (429, {"Retry-After": "not-seconds"}, 60),
    (429, {"Retry-After": "9" * 5000}, 86400),
    (429, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "not-an-epoch"}, 60),
    (429, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1699999999"}, 60),
    (429, {"X-RateLimit-Remaining": "5", "X-RateLimit-Reset": "1700000300"}, 60),
])
def test_rate_limit_headers_stop_discovery(monkeypatch, status, headers, seconds):
    monkeypatch.setattr(RandopolisFeed.time, "time", lambda: 1_700_000_000)
    stream = reject_http(monkeypatch, status, headers, b"secret response details")

    with pytest.raises(RateLimitError) as caught:
        RandopolisFeed.check("stable")

    assert caught.value.retry_after == seconds
    assert "GitHub limite temporairement" in str(caught.value)
    assert "secret response" not in str(caught.value)
    assert stream.closed and stream.read_sizes == []


def test_secondary_rate_limit_body_detection_is_bounded(monkeypatch):
    body = json_bytes({"message": "You have exceeded a secondary rate limit. Please wait."})
    stream = reject_http(monkeypatch, 403, body=body)

    with pytest.raises(RateLimitError) as caught:
        RandopolisFeed.check("beta")

    assert caught.value.retry_after == 60
    assert stream.closed and stream.read_sizes == [4096]


@pytest.mark.parametrize(("status", "message"), [
    (403, "refusé"),
    (404, "ne trouve pas"),
    (503, "problème temporaire"),
])
def test_non_rate_http_failures_keep_a_safe_status_message(monkeypatch, status, message):
    stream = reject_http(monkeypatch, status, body=b"private response details")

    with pytest.raises(UpdateError) as caught:
        RandopolisFeed.check("stable")

    assert not isinstance(caught.value, RateLimitError)
    assert message in str(caught.value)
    assert "Impossible de joindre" not in str(caught.value)
    assert "private response" not in str(caught.value)
    assert stream.closed


def test_legacy_current_or_older_release_needs_no_proof(monkeypatch, tmp_path):
    calls = set_transport(monkeypatch, {f"{_API}/latest": json_bytes(record("V1.0.0", False, None))})

    assert RandopolisFeed.check("stable") is None
    assert [url for url, _ in calls] == [f"{_API}/latest"]
    assert list(tmp_path.iterdir()) == []


def test_beta_selects_newest_semver_and_skips_unrelated_tags(monkeypatch):
    newer_tag = "V1.3.0-beta.2"
    older_tag = "V1.2.0"
    proof = b"signed beta proof"
    payload = b"beta installer"
    records = [
        record(older_tag, False, None),
        {"tag_name": "UI14", "draft": False, "prerelease": False, "assets": []},
        record(newer_tag, True, proof, payload),
    ]
    routes = {
        f"{_API}?per_page=100&page=1": json_bytes(records),
        asset_url(newer_tag, f"{INSTALLER}.sig"): proof,
    }
    set_transport(monkeypatch, routes)
    monkeypatch.setattr(RandopolisFeed, "verify_proof", verifier_for({newer_tag: proof}, {newer_tag: payload}))

    candidate = RandopolisFeed.check("beta")

    assert candidate is not None
    assert candidate.release.tag == newer_tag
    assert candidate.release.channel == "beta"
    assert candidate.proof == proof


def test_final_release_supersedes_beta_in_beta_channel(monkeypatch):
    beta_tag = "V1.2.0-beta.3"
    final_tag = "V1.2.0"
    proof = b"final proof"
    payload = b"final installer"
    routes = {
        f"{_API}?per_page=100&page=1": json_bytes(
            [record(beta_tag, True, None), record(final_tag, False, proof, payload)]
        ),
        asset_url(final_tag, f"{INSTALLER}.sig"): proof,
    }
    set_transport(monkeypatch, routes)
    monkeypatch.setattr(RandopolisFeed, "verify_proof", verifier_for({final_tag: proof}, {final_tag: payload}))

    candidate = RandopolisFeed.check("beta")

    assert candidate is not None
    assert candidate.release.tag == final_tag
    assert candidate.release.channel == "stable"


def test_beta_pagination_orders_numbers_even_when_published_out_of_order(monkeypatch):
    tag = "V1.2.0-beta.10"
    proof, payload = b"beta proof", b"setup"
    first = [record("V1.0.0", False, None)] * 99 + [record("V1.2.0-beta.9", True, None)]
    last = [{"draft": True, "tag_name": "V3.0.0"}, record(tag, True, proof, payload)]
    calls = set_transport(monkeypatch, {
        f"{_API}?per_page=100&page=1": json_bytes(first),
        f"{_API}?per_page=100&page=2": json_bytes(last),
        asset_url(tag, f"{INSTALLER}.sig"): proof,
    })
    monkeypatch.setattr(RandopolisFeed, "verify_proof", verifier_for({tag: proof}, {tag: payload}))
    assert RandopolisFeed.check("beta").release.tag == tag
    assert len(calls) == 3


def test_stable_rejects_a_prerelease_even_if_returned_by_latest(monkeypatch):
    calls = set_transport(monkeypatch, {f"{_API}/latest": json_bytes(record("V1.2.0-beta.2", True))})
    with pytest.raises(UpdateError, match="stable"):
        RandopolisFeed.check("stable")
    assert len(calls) == 1


def test_signed_size_must_match_github_asset_size(monkeypatch):
    tag, proof = "V1.2.0", b"proof"
    set_transport(monkeypatch, {
        f"{_API}/latest": json_bytes(record(tag, False, proof)),
        asset_url(tag, f"{INSTALLER}.sig"): proof,
    })
    monkeypatch.setattr(RandopolisFeed, "verify_proof", verifier_for({tag: proof}, {tag: b"different length"}))
    with pytest.raises(UpdateError):
        RandopolisFeed.check("stable")


def test_newest_missing_proof_fails_instead_of_falling_back(monkeypatch):
    older_tag = "V1.2.0"
    newest_tag = "V1.3.0"
    older_proof = b"older proof"
    older_payload = b"older installer"
    routes = {
        f"{_API}?per_page=100&page=1": json_bytes(
            [
                record(older_tag, False, older_proof, older_payload),
                record(newest_tag, False, None),
            ]
        ),
    }
    calls = set_transport(monkeypatch, routes)
    monkeypatch.setattr(RandopolisFeed, "verify_proof",
                        verifier_for({older_tag: older_proof}, {older_tag: older_payload}))

    with pytest.raises(UpdateError):
        RandopolisFeed.check("beta")
    assert len(calls) == 1


def test_bad_proof_is_rejected(monkeypatch):
    tag = "V1.2.0"
    proof = b"tampered proof"
    payload = b"installer"
    routes = {
        f"{_API}?per_page=100&page=1": json_bytes([record(tag, False, proof, payload)]),
        asset_url(tag, f"{INSTALLER}.sig"): proof,
    }
    set_transport(monkeypatch, routes)

    def reject(_proof, _tag, _channel):
        raise UpdateError("Signature invalide.")

    monkeypatch.setattr(RandopolisFeed, "verify_proof", reject)
    with pytest.raises(UpdateError, match="Signature invalide"):
        RandopolisFeed.check("beta")


def test_mismatched_prerelease_metadata_fails_closed(monkeypatch):
    malformed = record("V1.2.0-beta.2", False, None)
    set_transport(monkeypatch, {f"{_API}?per_page=100&page=1": json_bytes([malformed])})

    with pytest.raises(UpdateError, match="canal"):
        RandopolisFeed.check("beta")


@pytest.mark.parametrize(
    "body",
    [
        b"not json",
        b"[" * 1200 + b"0" + b"]" * 1200,
        b"{" + b" " * (4 * 1024 * 1024) + b"}",
    ],
)
def test_malformed_deep_or_oversized_feed_is_rejected(monkeypatch, body):
    set_transport(monkeypatch, {f"{_API}?per_page=100&page=1": body})

    with pytest.raises(UpdateError):
        RandopolisFeed.check("beta")


def test_asset_url_must_match_exact_github_release_path(monkeypatch):
    tag = "V1.2.0"
    proof = b"proof"
    bad = record(tag, False, proof)
    bad["assets"][0]["browser_download_url"] = "https://github.com.evil.example/proof"
    calls = set_transport(
        monkeypatch,
        {f"{_API}?per_page=100&page=1": json_bytes([bad])},
    )

    with pytest.raises(UpdateError):
        RandopolisFeed.check("beta")
    assert len(calls) == 1


def test_redirect_policy_rejects_foreign_or_insecure_targets():
    handler = RandopolisFeed._SafeRedirectHandler()
    request = Request("https://github.com/maxraynor/Randopolis/releases/download/V1.2.0/file")

    safe = handler.redirect_request(
        request,
        None,
        302,
        "Found",
        {},
        "https://release-assets.githubusercontent.com/file?signature=temporary",
    )
    assert safe.full_url.startswith("https://release-assets.githubusercontent.com/")
    with pytest.raises(UpdateError):
        handler.redirect_request(request, None, 302, "Found", {}, "https://example.com/file")
    with pytest.raises(UpdateError):
        handler.redirect_request(request, None, 302, "Found", {}, "http://release-assets.githubusercontent.com/file")


def test_download_streams_verified_bytes_and_reports_progress(monkeypatch, tmp_path):
    tag = "V1.2.0"
    proof = b"valid proof"
    payload = b"installer bytes" * 100
    candidate = RandopolisFeed.Candidate(
        Release(tag, "stable", len(payload), hashlib.sha256(payload).hexdigest()),
        proof,
    )
    set_transport(monkeypatch, {asset_url(tag, INSTALLER): payload})
    monkeypatch.setattr(RandopolisFeed, "verify_proof", lambda _proof, _tag, _channel: candidate.release)
    progress = []

    output = RandopolisFeed.download(candidate, tmp_path, lambda n, t: progress.append((n, t)), threading.Event())

    assert output.name == INSTALLER
    assert output.read_bytes() == payload
    assert progress[0] == (0, len(payload))
    assert progress[-1] == (len(payload), len(payload))
    assert progress.count(progress[-1]) == 1


def test_download_rechecks_proof_before_creating_file(monkeypatch, tmp_path):
    tag = "V1.2.0"
    candidate = RandopolisFeed.Candidate(Release(tag, "stable", 3, hashlib.sha256(b"abc").hexdigest()), b"tampered")
    calls = set_transport(monkeypatch, {})

    def reject(_proof, _tag, _channel):
        raise UpdateError("preuve invalide")

    monkeypatch.setattr(RandopolisFeed, "verify_proof", reject)
    with pytest.raises(UpdateError):
        RandopolisFeed.download(candidate, tmp_path, lambda *_: None, threading.Event())
    assert calls == []
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("body", [b"ab", b"abcd", b"aBc"])
def test_failed_transfer_removes_only_partial_file(monkeypatch, tmp_path, body):
    tag = "V1.2.0"
    expected = b"abc"
    candidate = RandopolisFeed.Candidate(
        Release(tag, "stable", len(expected), hashlib.sha256(expected).hexdigest()),
        b"valid proof",
    )
    set_transport(monkeypatch, {asset_url(tag, INSTALLER): body})
    monkeypatch.setattr(RandopolisFeed, "verify_proof", lambda _proof, _tag, _channel: candidate.release)

    progress = []
    with pytest.raises(UpdateError):
        RandopolisFeed.download(candidate, tmp_path, lambda n, t: progress.append((n, t)), threading.Event())
    assert all(n < t for n, t in progress)
    assert list(tmp_path.iterdir()) == []


def test_cancelled_download_creates_no_file_or_request(monkeypatch, tmp_path):
    tag = "V1.2.0"
    payload = b"abc"
    candidate = RandopolisFeed.Candidate(Release(tag, "stable", 3, hashlib.sha256(payload).hexdigest()), b"valid proof")
    calls = set_transport(monkeypatch, {})
    cancel = threading.Event()
    cancel.set()

    with pytest.raises(UpdateError, match="annulé"):
        RandopolisFeed.download(candidate, tmp_path, lambda *_: None, cancel)
    assert calls == []
    assert list(tmp_path.iterdir()) == []


def test_download_requires_an_empty_directory(monkeypatch, tmp_path):
    tag = "V1.2.0"
    payload = b"abc"
    candidate = RandopolisFeed.Candidate(Release(tag, "stable", 3, hashlib.sha256(payload).hexdigest()), b"valid proof")
    existing = tmp_path / "keep.txt"
    existing.write_text("keep", encoding="utf-8")
    calls = set_transport(monkeypatch, {})
    monkeypatch.setattr(RandopolisFeed, "verify_proof", lambda _proof, _tag, _channel: candidate.release)

    with pytest.raises(UpdateError, match="vide"):
        RandopolisFeed.download(candidate, tmp_path, lambda *_: None, threading.Event())
    assert existing.read_text(encoding="utf-8") == "keep"
    assert calls == []
