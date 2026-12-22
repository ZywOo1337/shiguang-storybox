"""Safe error categories using offline HTTP fixtures only; never read .env."""
import json

import httpx
import pytest

from xingya.config import Settings
from xingya.providers import GenerationError, Provider
from xingya.store import Store


FAKE_SECRET = "synthetic-upstream-secret-must-never-appear"


@pytest.fixture(autouse=True)
def offline_transport(monkeypatch):
    def forbidden_env(*args):
        pytest.fail("This error test must never read .env")

    monkeypatch.setattr("xingya.config._dotenv", forbidden_env)
    monkeypatch.setattr("xingya.providers.socket.getaddrinfo", lambda *a, **k: pytest.fail("No DNS requests are allowed"))
    original = httpx.Client
    state = {"handler": None, "calls": [], "sleeps": []}

    def handle(request):
        state["calls"].append(request)
        if state["handler"] is None:
            pytest.fail("No mock HTTP response configured")
        return state["handler"](request)

    monkeypatch.setattr("xingya.providers.httpx.Client", lambda **kwargs: original(**kwargs, transport=httpx.MockTransport(handle)))
    monkeypatch.setattr("xingya.providers.time.sleep", lambda seconds: state["sleeps"].append(seconds))
    return state


@pytest.fixture
def adapter(tmp_path):
    # Construct directly; do not consult either process settings or a .env file.
    config = Settings(root=tmp_path, data_dir=tmp_path, mode="live",
                      text_key=FAKE_SECRET, image_key=FAKE_SECRET, tts_key=FAKE_SECRET,
                      text_base="https://offline.example/v1", image_base="https://offline.example/api/v1",
                      tts_base="https://offline.example/api/v1", text_model="qwen3.7-plus",
                      image_model="wan2.7-image-pro", tts_model="qwen-audio-3.1-tts-plus",
                      tts_voice="longanlingxin_v3.1", text_provider="bailian", image_provider="bailian", tts_provider="bailian")
    return Provider(config, Store(tmp_path))


def request(adapter):
    return adapter._request(adapter.config.text_base, "/chat/completions", adapter.config.text_key,
                            {"model": "qwen3.7-plus", "messages": []})


def assert_not_cached(adapter):
    with adapter.store.connection() as connection:
        assert connection.execute("SELECT count(*) FROM cache").fetchone()[0] == 0


@pytest.mark.parametrize("field", ["code", "type"])
@pytest.mark.parametrize("status", [403, 429])
def test_quota_is_not_misreported_as_permission_or_arrears(adapter, offline_transport, status, field, capsys):
    offline_transport["handler"] = lambda req: httpx.Response(status, json={"error": {field: "insufficient_quota", "message": FAKE_SECRET}},
                                                            headers={"x-upstream-private": FAKE_SECRET})
    with pytest.raises(GenerationError) as error:
        request(adapter)
    message = str(error.value)
    assert "额度不足" in message and "无权" not in message and "余额" not in message and "欠费" not in message
    assert FAKE_SECRET not in message and FAKE_SECRET not in str(capsys.readouterr())
    assert len(offline_transport["calls"]) == 1 and not offline_transport["sleeps"]
    assert_not_cached(adapter)


@pytest.mark.parametrize("code,expected", [
    ("Throttling.AllocationQuota", "额度不足"),
    ("AllocationQuota.FreeTierOnly", "免费额度已耗尽"),
    ("Throttling.AllocationQuota.FreeTierOnly", "免费额度已耗尽"),
    ("Arrearage", "账号已欠费"),
    ("Model.AccessDenied", "无权使用该模型"),
    ("Workspace.AccessDenied", "无权访问该业务空间"),
])
@pytest.mark.parametrize("status", [200, 403, 429])
def test_known_native_and_http_codes_have_fixed_safe_categories(adapter, offline_transport, code, expected, status):
    offline_transport["handler"] = lambda req: httpx.Response(status, json={"code": code, "message": FAKE_SECRET})
    with pytest.raises(GenerationError, match=expected) as error:
        request(adapter)
    assert FAKE_SECRET not in str(error.value)
    assert len(offline_transport["calls"]) == 1 and not offline_transport["sleeps"]
    if "FreeTierOnly" in code:
        assert "用完即停" in str(error.value)
    assert_not_cached(adapter)


@pytest.mark.parametrize("message", [
    "The free tier has been exhausted. Disable use free tier only to continue. ",
    "FREE TIER EXHAUSTED; FREE TIER ONLY is enabled. ",
])
def test_compatible_free_tier_markers_are_classified_without_echo(adapter, offline_transport, message):
    offline_transport["handler"] = lambda req: httpx.Response(403, json={"error": {"code": "insufficient_quota", "type": "insufficient_quota",
                                                                                              "message": message + FAKE_SECRET}})
    with pytest.raises(GenerationError) as error:
        request(adapter)
    assert "免费额度已耗尽" in str(error.value) and "用完即停" in str(error.value)
    assert FAKE_SECRET not in str(error.value) and message not in str(error.value)
    assert len(offline_transport["calls"]) == 1


@pytest.mark.parametrize("code,message", [
    ("insufficient_quota", "Your free tier is exhausted."),
    ("insufficient_quota", "Use free tier only has been enabled."),
    ("insufficient_quota", "Your account quota is exhausted."),
    ("unknown_code", "The free tier is exhausted; use free tier only is enabled."),
])
def test_free_tier_classification_requires_known_code_and_all_markers(adapter, offline_transport, code, message):
    offline_transport["handler"] = lambda req: httpx.Response(403, json={"error": {"code": code, "message": message + FAKE_SECRET}})
    with pytest.raises(GenerationError) as error:
        request(adapter)
    assert "免费额度" not in str(error.value) and FAKE_SECRET not in str(error.value)
    if code == "insufficient_quota":
        assert "额度不足" in str(error.value)
    else:
        assert "无权使用该模型" in str(error.value)


@pytest.mark.parametrize("payload", [{"error": {"message": FAKE_SECRET}}, {"code": "unrecognized", "message": FAKE_SECRET}])
def test_authentication_status_remains_authentication(adapter, offline_transport, payload):
    offline_transport["handler"] = lambda req: httpx.Response(401, json=payload)
    with pytest.raises(GenerationError, match="认证失败") as error:
        request(adapter)
    assert FAKE_SECRET not in str(error.value)
    assert len(offline_transport["calls"]) == 1


@pytest.mark.parametrize("payload", [{"error": {"code": "rate_limit_exceeded", "message": FAKE_SECRET}},
                                     {"code": "Throttling", "message": FAKE_SECRET}, {"message": FAKE_SECRET}])
def test_ordinary_429_retains_three_attempts(adapter, offline_transport, payload):
    offline_transport["handler"] = lambda req: httpx.Response(429, json=payload)
    with pytest.raises(GenerationError) as error:
        request(adapter)
    assert "限流" in str(error.value) and FAKE_SECRET not in str(error.value)
    assert len(offline_transport["calls"]) == 3 and offline_transport["sleeps"] == [0.5, 1.0]
    assert_not_cached(adapter)


@pytest.mark.parametrize("status,attempts", [(403, 1), (418, 1), (503, 3)])
@pytest.mark.parametrize("content", [json.dumps({"error": {"code": FAKE_SECRET, "message": FAKE_SECRET}}).encode(),
                                     ("<html>" + FAKE_SECRET + "</html>").encode(), b'"invalid scalar"'])
def test_unknown_error_keeps_status_fallback_without_echo(adapter, offline_transport, status, attempts, content, capsys):
    offline_transport["handler"] = lambda req: httpx.Response(status, content=content, headers={"x-private": FAKE_SECRET})
    with pytest.raises(GenerationError) as error:
        request(adapter)
    assert FAKE_SECRET not in str(error.value) and FAKE_SECRET not in str(capsys.readouterr())
    if status == 403:
        assert "无权使用该模型" in str(error.value)
    else:
        assert f"HTTP {status}" in str(error.value)
    assert len(offline_transport["calls"]) == attempts
    assert_not_cached(adapter)


def test_error_body_larger_than_limit_uses_status_fallback(adapter, offline_transport):
    body = json.dumps({"error": {"code": "insufficient_quota", "message": FAKE_SECRET + "x" * 70_000}}).encode()
    offline_transport["handler"] = lambda req: httpx.Response(403, content=body)
    with pytest.raises(GenerationError, match="无权使用该模型") as error:
        request(adapter)
    assert FAKE_SECRET not in str(error.value)
    assert len(offline_transport["calls"]) == 1


@pytest.mark.parametrize("result", [{"code": {"bad": FAKE_SECRET}}, {"error": {"code": [FAKE_SECRET], "message": FAKE_SECRET}}])
def test_malformed_native_error_is_safe_and_never_cached(adapter, offline_transport, result):
    offline_transport["handler"] = lambda req: httpx.Response(200, json=result)
    with pytest.raises(GenerationError) as error:
        request(adapter)
    assert FAKE_SECRET not in str(error.value)
    assert_not_cached(adapter)


def test_native_audio_error_does_not_download_or_repeat(adapter, offline_transport):
    offline_transport["handler"] = lambda req: httpx.Response(200, json={"code": "AllocationQuota.FreeTierOnly", "message": FAKE_SECRET})
    with pytest.raises(GenerationError, match="免费额度已耗尽"):
        adapter.audio("仅用于离线协议测试")
    assert len(offline_transport["calls"]) == 1 and offline_transport["calls"][0].method == "POST"
    assert_not_cached(adapter)


def test_transient_429_can_succeed_and_cache_normally(adapter, offline_transport):
    attempts = [0]

    def handle(req):
        attempts[0] += 1
        return httpx.Response(429, json={"error": {"code": "rate_limit_exceeded"}}) if attempts[0] < 3 else httpx.Response(200, json={"ok": True})

    offline_transport["handler"] = handle
    assert request(adapter) == {"ok": True}
    assert request(adapter) == {"ok": True}
    assert len(offline_transport["calls"]) == 3 and adapter.cache_hits == 1
