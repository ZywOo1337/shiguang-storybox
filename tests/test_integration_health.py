"""Readiness is a safe configuration summary, never a remote connectivity probe.

These tests construct their settings explicitly, replace dotenv before importing
the app, and reject external network I/O. No real credentials or .env are needed.
"""
from contextlib import ExitStack
from dataclasses import replace
import importlib
import json
import socket
import time

from fastapi.testclient import TestClient
import pytest

from xingya.config import Settings
from xingya.providers import Provider


@pytest.fixture
def client_factory(tmp_path, monkeypatch):
    root = tmp_path / "project"
    root.mkdir()
    base = Settings(
        root=root, data_dir=tmp_path / "data", mode="demo",
        text_key="", image_key="", tts_key="",
        text_base="https://text.example.invalid/v1",
        image_base="https://image.example.invalid/v1",
        tts_base="https://audio.example.invalid/v1",
        text_model="test-text", image_model="test-image", tts_model="test-audio",
        tts_voice="test-voice",
    )

    # app.py exposes a default ASGI app at import time. Keep that construction
    # isolated too, instead of allowing it to discover a developer's real .env.
    monkeypatch.setattr(Settings, "from_env", staticmethod(lambda: base))
    app_module = importlib.import_module("xingya.app")
    monkeypatch.setattr(app_module, "_dotenv", lambda _path: {})
    monkeypatch.setenv("XINGYA_LOCAL_TTS", "0")
    monkeypatch.setattr("xingya.service.local_narration", lambda *_args: None)

    def reject_network(*_args, **_kwargs):
        raise AssertionError("Readiness and demo must not contact a model service")

    original_connect = socket.socket.connect

    def local_event_loop_only(sock, address):
        # Python's Windows event loop creates a loopback socket pair internally.
        # Permit only that mechanism; TestClient still uses in-process HTTP.
        if isinstance(address, tuple) and address[0] in {"127.0.0.1", "::1"}:
            return original_connect(sock, address)
        return reject_network()

    monkeypatch.setattr(socket.socket, "connect", local_event_loop_only)
    monkeypatch.setattr(Provider, "_request", reject_network)

    with ExitStack() as stack:
        def make_client(**overrides):
            settings = replace(base, **overrides)
            client = stack.enter_context(TestClient(app_module.create_app(settings)))
            return client, settings

        yield make_client


def assert_safe_contract(response, settings):
    assert response.status_code == 200
    health = response.json()
    # The readiness addition must not break existing clients.
    assert {"status", "version", "mode", "capabilities", "local_audio_available",
            "local_audio_note", "themes", "message", "storage"} <= health.keys()
    assert health["status"] == "ok"
    assert health["storage"] == "local-sqlite"
    assert health["local_audio_available"] is False
    integration = health["integration"]
    assert set(integration) == {"mode", "text", "image", "audio"}
    assert integration["mode"] == health["mode"] == settings.mode
    for kind in ("text", "image", "audio"):
        record = integration[kind]
        assert set(record) == {"provider", "model", "configured", "active", "missing"}
        assert record["provider"] in {"openai", "bailian"}
        assert isinstance(record["model"], str)
        assert isinstance(record["configured"], bool)
        assert isinstance(record["active"], bool)
        assert record["active"] == (record["configured"] and settings.mode == "live")
        assert health["capabilities"][kind] == record["active"]
        assert isinstance(record["missing"], list)
        assert all(name.replace("_", "").isalnum() and name == name.upper()
                   for name in record["missing"])
    encoded = json.dumps(health)
    for secret in (settings.text_key, settings.image_key, settings.tts_key,
                   settings.bailian_workspace_id):
        if secret:
            assert secret not in encoded
    for endpoint in (settings.text_base, settings.image_base, settings.tts_base):
        assert endpoint not in encoded
    return health


def test_demo_without_credentials_preserves_safe_legacy_health(client_factory):
    client, settings = client_factory()
    health = assert_safe_contract(client.get("/api/health"), settings)
    for kind, field in (("text", "TEXT_API_KEY"), ("image", "IMAGE_API_KEY"),
                        ("audio", "TTS_API_KEY")):
        assert health["integration"][kind]["configured"] is False
        assert health["integration"][kind]["active"] is False
        assert health["integration"][kind]["missing"] == [field]


def test_prepared_credentials_are_not_active_in_demo(client_factory):
    client, settings = client_factory(
        text_key="sentinel-text-secret", image_key="sentinel-image-secret",
        tts_key="sentinel-audio-secret",
    )
    health = assert_safe_contract(client.get("/api/health"), settings)
    for kind in ("text", "image", "audio"):
        assert health["integration"][kind]["configured"] is True
        assert health["integration"][kind]["active"] is False
        assert health["integration"][kind]["missing"] == []


def test_live_readiness_distinguishes_partially_configured_modalities(client_factory):
    client, settings = client_factory(
        mode="live", text_key="sentinel-text-secret", tts_key="sentinel-audio-secret",
    )
    health = assert_safe_contract(client.get("/api/health"), settings)
    assert health["capabilities"] == {"text": True, "image": False, "audio": True}
    assert health["integration"]["image"]["missing"] == ["IMAGE_API_KEY"]


def test_bailian_missing_workspace_is_not_reported_as_active(client_factory):
    client, settings = client_factory(
        mode="live", text_key="sentinel-dashscope-secret", text_provider="bailian",
        text_model="qwen-test", text_base="https://unconfigured.invalid/compatible-mode/v1",
    )
    health = assert_safe_contract(client.get("/api/health"), settings)
    assert health["integration"]["text"] == {
        "provider": "bailian", "model": "qwen-test", "configured": False,
        "active": False, "missing": ["BAILIAN_WORKSPACE_ID"],
    }


def test_bailian_prepared_settings_expose_only_model_and_provider(client_factory):
    client, settings = client_factory(
        mode="live", text_provider="bailian", image_provider="bailian", tts_provider="bailian",
        text_key="sentinel-dashscope-secret", image_key="sentinel-dashscope-secret",
        tts_key="sentinel-dashscope-secret", bailian_workspace_id="sentinel-workspace",
        text_base="https://sentinel-workspace.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
        image_base="https://sentinel-workspace.cn-beijing.maas.aliyuncs.com/api/v1",
        tts_base="https://sentinel-workspace.cn-beijing.maas.aliyuncs.com/api/v1",
        text_model="qwen-test", image_model="wan-test", tts_model="qwen-tts-test",
    )
    health = assert_safe_contract(client.get("/api/health"), settings)
    assert health["capabilities"] == {"text": True, "image": True, "audio": True}
    assert all(health["integration"][kind]["provider"] == "bailian"
               for kind in ("text", "image", "audio"))


def test_unconfigured_demo_can_finish_a_complete_book_without_network(client_factory):
    client, settings = client_factory()
    assert_safe_contract(client.get("/api/health"), settings)
    response = client.post("/api/books", json={
        "name": "小芽", "age": 5, "interest": "会说话的树", "theme": "森林冒险",
        "moral": "勇气与自信", "style": "预置主题插画", "page_count": 4,
    })
    assert response.status_code == 202
    job_id = response.json()["job_id"]
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        job_response = client.get("/api/jobs/" + job_id)
        assert job_response.status_code == 200
        job = job_response.json()
        if job["status"] in {"completed", "failed"}:
            break
        time.sleep(0.01)
    else:
        pytest.fail("Local demo did not finish within five seconds")
    assert job["status"] == "completed", job
    book_response = client.get("/api/books/" + job["book_id"])
    assert book_response.status_code == 200
    book = book_response.json()
    assert book["mode"] == "demo"
    assert len(book["pages"]) == 4
    assert book["metrics"]["api_calls"] == 0
    assert all(page["text_source"] == "demo" for page in book["pages"])
    assert all(page["image_source"] == "reference" for page in book["pages"])
    assert all(page["audio_source"] == "browser" and page["audio_url"] is None
               for page in book["pages"])
    assert client.get("/api/books").json()["total"] == 1
