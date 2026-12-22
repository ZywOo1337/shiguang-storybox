"""Behavioral checks: persistence, editing, queueing, REST contract and failure paths."""
import base64
from dataclasses import replace
import json
import socket
import threading
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from xingya.app import create_app
from xingya.config import Settings
from xingya.demo import demo_story
from xingya.models import BookSettings
from xingya.providers import GenerationError, Provider, validate_download_url
from xingya.service import make_demo_book
from xingya.store import Store


@pytest.fixture(autouse=True)
def isolate_device_speech(monkeypatch):
    monkeypatch.setattr("xingya.service.local_narration", lambda text, data_dir: None)


@pytest.fixture
def config(tmp_path):
    return replace(Settings.from_env(), data_dir=tmp_path, mode="demo", text_key="", image_key="", tts_key="")


@pytest.fixture
def client(config):
    with TestClient(create_app(config)) as browser:
        yield browser


def wait_job(client, job_id):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        response = client.get("/api/jobs/" + job_id)
        assert response.status_code == 200
        job = response.json()
        if job["status"] in {"completed", "failed"}:
            return job
        time.sleep(0.01)
    pytest.fail("Background job timed out")


def create_book(client, **fields):
    payload = {"name": "小麦", "age": 5, "interest": "折纸", "theme": "森林冒险", "moral": "学会耐心倾听", "style": "温柔水彩", "page_count": 4, **fields}
    response = client.post("/api/books", json=payload)
    assert response.status_code == 202
    job = wait_job(client, response.json()["job_id"])
    assert job["status"] == "completed", job
    assert job["progress"] == 100
    return client.get("/api/books/" + job["book_id"]).json()


@pytest.mark.parametrize("theme,asset", [("森林冒险", "forest"), ("星际旅行", "space"), ("海洋探索", "ocean")])
def test_create_each_theme_is_explicitly_demo(client, theme, asset):
    book = create_book(client, theme=theme)
    assert book["mode"] == "demo"
    assert len(book["pages"]) == 4
    assert book["revision"] == 1
    assert book["metrics"]["api_calls"] == 0
    assert "小麦" in book["title"]
    assert "折纸" in book["pages"][0]["text"]
    assert "学会耐心倾听" in book["pages"][-1]["text"]
    assert all(page["image_url"] == f"/static/assets/{asset}.png" for page in book["pages"])
    assert all(page["audio_url"] is None for page in book["pages"])
    assert "未调用实时生成" in book["warnings"][0]
    assert client.get("/api/books").json()["total"] == 1
    logs = client.get(f"/api/books/{book['id']}/logs").json()["logs"]
    assert len(logs) >= 4
    assert set(logs[0]) == {"timestamp", "step", "message"}


@pytest.mark.parametrize("fields", [{"name": " "}, {"age": 2}, {"age": 13}, {"page_count": 5}, {"theme": "未知主题"}, {"name": "a" * 21}, {"unknown": "field"}])
def test_invalid_inputs_cannot_start_tasks(client, fields):
    assert client.post("/api/books", json=fields).status_code == 422
    assert client.get("/api/books").json()["total"] == 0


def test_edit_invalidates_audio_and_persists(config):
    app = create_app(config)
    with TestClient(app) as browser:
        book = create_book(browser)
        book["pages"][0]["audio_url"] = "/media/outdated.mp3"
        app.state.service.store.put("books", book["id"], book)
        before = book["pages"][1:]
        response = browser.patch(f"/api/books/{book['id']}/pages/1", json={"title": "新的开场", "text": "小麦与朋友一起出发。"})
        assert response.status_code == 200
        edited = response.json()
        assert edited["revision"] == 2
        assert edited["pages"][0]["audio_url"] is None
        assert '小麦与朋友一起出发。' in edited['pages'][0]['visual_prompt']
        assert edited["pages"][1:] == before
    with TestClient(create_app(config)) as restarted:
        saved = restarted.get(f"/api/books/{book['id']}").json()
        assert saved["pages"][0]["text"] == "小麦与朋友一起出发。"
        assert saved["revision"] == 2


def test_regenerate_changes_only_target_page(client):
    book = create_book(client)
    response = client.post(f"/api/books/{book['id']}/pages/2/regenerate", json={"kind": "text", "instruction": "增加对话"})
    job = wait_job(client, response.json()["job_id"])
    assert job["status"] == "completed"
    changed = client.get(f"/api/books/{book['id']}").json()
    assert changed["revision"] == 2
    assert "我来帮你" in changed["pages"][1]["text"]
    assert changed["pages"][0] == book["pages"][0]
    assert changed["pages"][2:] == book["pages"][2:]


def test_demo_image_request_reports_missing_configuration(client):
    book = create_book(client)
    response = client.post(f"/api/books/{book['id']}/pages/1/regenerate", json={"kind": "image"})
    job = wait_job(client, response.json()["job_id"])
    assert job["status"] == "failed"
    assert "演示模式" in job["error"]
    assert client.get(f"/api/books/{book['id']}").json()["revision"] == 1


def test_cross_origin_write_rejected(client):
    assert client.post("/api/books", json={}, headers={"origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/books", json={}, headers={"origin": "http://localhost:9999"}).status_code == 403
    assert client.post("/api/books", json={}, headers={"sec-fetch-site": "cross-site"}).status_code == 403
    assert client.post("/api/books", json={}, headers={"origin": "http://["}).status_code == 403
    assert client.get("/api/health", headers={"host": "evil.example"}).status_code == 400
    assert client.post("/api/books", json={}, headers={"origin": "http://testserver"}).status_code == 202


def test_delete_and_missing_resources(client):
    book = create_book(client)
    assert client.get("/api/jobs/missing").status_code == 404
    assert client.patch(f"/api/books/{book['id']}/pages/99", json={"title": "不存在", "text": "不存在"}).status_code == 404
    assert client.delete(f"/api/books/{book['id']}").json() == {"ok": True}
    assert client.get(f"/api/books/{book['id']}").status_code == 404
    assert client.get(f"/api/books/{book['id']}/logs").status_code == 404
    assert client.get("/api/books").json()["total"] == 0


def test_restart_marks_interrupted_job_failed(config):
    store = Store(config.data_dir)
    store.put("jobs", "interrupted", {"id": "interrupted", "status": "running", "progress": 20, "message": "working", "book_id": None, "error": None})
    recovered = Store(config.data_dir).get("jobs", "interrupted")
    assert recovered["status"] == "failed"
    assert "重启" in recovered["error"]


def mock_transport(monkeypatch, handler):
    original = httpx.Client
    monkeypatch.setattr("xingya.providers.httpx.Client", lambda **kwargs: original(**kwargs, transport=httpx.MockTransport(handler)))


def test_rest_retries_and_caches_without_exposing_credentials(config, monkeypatch):
    attempts = []
    secret = "secret-test-key-never-show"
    live = replace(config, mode="live", text_key=secret)
    story = demo_story(BookSettings(page_count=4))
    calls = 0
    def handler(request):
        nonlocal calls
        calls += 1
        attempts.append(json.loads(request.content))
        assert request.url.path == "/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer " + secret
        if calls == 1:
            return httpx.Response(429, json={"error": secret})
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(story, ensure_ascii=False)}}]})
    mock_transport(monkeypatch, handler)
    monkeypatch.setattr("xingya.providers.time.sleep", lambda seconds: None)
    provider = Provider(live, Store(config.data_dir))
    result = provider.story(BookSettings(page_count=4))
    assert len(result["pages"]) == 4
    assert attempts[0]["response_format"] == {"type": "json_object"}
    assert provider.api_calls == 2
    provider.story(BookSettings(page_count=4))
    assert provider.cache_hits == 1
    assert calls == 2


def test_provider_error_body_is_not_exposed(config, monkeypatch):
    secret = "sk-secret-value"
    mock_transport(monkeypatch, lambda request: httpx.Response(401, json={"error": "invalid key: " + secret}))
    provider = Provider(replace(config, text_key=secret), Store(config.data_dir))
    with pytest.raises(GenerationError) as error:
        provider.story(BookSettings())
    assert secret not in str(error.value)
    assert "认证失败" in str(error.value)


def test_valid_json_with_wrong_page_count_is_rejected(config, monkeypatch):
    story = demo_story(BookSettings(page_count=4))
    mock_transport(monkeypatch, lambda request: httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(story)}}]}))
    provider = Provider(replace(config, text_key="test"), Store(config.data_dir))
    with pytest.raises(GenerationError, match="页数"):
        provider.story(BookSettings(page_count=6))


def test_invalid_response_is_not_cached(config, monkeypatch):
    calls = []
    story = demo_story(BookSettings(page_count=4))
    def handler(request):
        calls.append(request)
        content = "invalid JSON" if len(calls) == 1 else json.dumps(story)
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})
    mock_transport(monkeypatch, handler)
    provider = Provider(replace(config, text_key="test"), Store(config.data_dir))
    with pytest.raises(GenerationError):
        provider.story(BookSettings(page_count=4))
    assert len(provider.story(BookSettings(page_count=4))["pages"]) == 4
    assert len(calls) == 2


@pytest.mark.parametrize("url", ["http://example.com/a.png", "https://127.0.0.1/a.png", "https://localhost/a.png", "https://169.254.169.254/a.png", "https://user:password@example.com/a.png", "https://example.com:444/a.png"])
def test_external_image_urls_block_private_addresses(url):
    with pytest.raises(GenerationError):
        validate_download_url(url)


def test_dns_private_address_is_blocked(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.0.10", 443))])
    with pytest.raises(GenerationError, match="私有网络"):
        validate_download_url("https://public-looking.example/a.png")


def test_real_mode_rest_pipeline_and_cache(config, monkeypatch):
    story = demo_story(BookSettings(page_count=4))
    requests = []
    # A real 16x16 PNG: the provider now verifies decoded image integrity.
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAIAAACQkWg2AAAAI0lEQVR4nGOcvGMdAymAiSTVDKMaiANMRKqDg1ENxACSQwkAOu0CGbTgW2kAAAAASUVORK5CYII=")
    def handler(request):
        payload = json.loads(request.content)
        requests.append((request.url.path, payload))
        if request.url.path.endswith("chat/completions"):
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(story)}}]})
        if request.url.path.endswith("images/generations"):
            assert payload["n"] == 1
            return httpx.Response(200, json={"data": [{"b64_json": base64.b64encode(png).decode()}]})
        if request.url.path.endswith("audio/speech"):
            assert payload["response_format"] == "mp3"
            return httpx.Response(200, content=b"ID3test-mp3-payload", headers={"content-type": "audio/mpeg"})
        pytest.fail("Unexpected REST endpoint")
    mock_transport(monkeypatch, handler)
    live = replace(config, mode="live", text_key="test", image_key="test", tts_key="test")
    with TestClient(create_app(live)) as browser:
        first = create_book(browser)
        assert first["mode"] == "live"
        assert first["metrics"]["api_calls"] == 9
        assert all(page["image_url"].startswith("/media/") for page in first["pages"])
        assert all(page["audio_url"].startswith("/media/") for page in first["pages"])
        assert browser.get(first["pages"][0]["image_url"]).content == png
        second = create_book(browser)
        assert second["metrics"]["api_calls"] == 0
        assert second["metrics"]["cache_hits"] == 9
        assert len(requests) == 9


def test_background_failure_never_leaks_internal_exception(config, monkeypatch):
    def fail(*args):
        raise RuntimeError("configuration contains sk-private-secret")
    monkeypatch.setattr(Provider, "story", fail)
    with TestClient(create_app(replace(config, mode="live", text_key="test"))) as browser:
        response = browser.post("/api/books", json={})
        job = wait_job(browser, response.json()["job_id"])
        assert job["status"] == "failed"
        assert "sk-private-secret" not in json.dumps(job)
        assert browser.get("/api/books").json()["total"] == 0


def test_local_audio_regeneration_is_marked_and_invalidated(client, monkeypatch):
    book = create_book(client)
    monkeypatch.setattr("xingya.service.local_narration", lambda text, data_dir: "/media/local-test.mp3")
    response = client.post(f"/api/books/{book['id']}/pages/1/regenerate", json={"kind": "audio"})
    assert wait_job(client, response.json()["job_id"])["status"] == "completed"
    updated = client.get(f"/api/books/{book['id']}").json()
    assert updated["pages"][0]["audio_url"] == "/media/local-test.mp3"
    assert updated["pages"][0]["audio_source"] == "local-windows"
    assert updated["metrics"]["api_calls"] == 0
    logs = client.get(f"/api/books/{book['id']}/logs").json()["logs"]
    assert "未调用云端接口" in logs[-1]["message"]
    edited = client.patch(f"/api/books/{book['id']}/pages/1", json={"title": "新的一页", "text": "新的文字。"}).json()
    assert edited["pages"][0]["audio_url"] is None


def test_concurrent_edit_is_not_overwritten_by_slow_regeneration(config, monkeypatch):
    entered, resume = threading.Event(), threading.Event()
    def slow_rewrite(self, book, page, instruction):
        entered.set()
        assert resume.wait(timeout=5)
        return {"title": "旧任务结果", "text": "旧任务不应覆盖人工编辑。", "visual_prompt": "A gentle scene"}
    monkeypatch.setattr(Provider, "rewrite", slow_rewrite)
    app = create_app(replace(config, mode="live", text_key="test"))
    with TestClient(app) as browser:
        book = make_demo_book(BookSettings(page_count=4))
        app.state.service.store.put("books", book["id"], book)
        response = browser.post(f"/api/books/{book['id']}/pages/1/regenerate", json={"kind": "text"})
        assert entered.wait(timeout=5)
        edited = browser.patch(f"/api/books/{book['id']}/pages/1", json={"title": "人工编辑", "text": "这次编辑应该保留。"})
        assert edited.status_code == 200
        resume.set()
        job = wait_job(browser, response.json()["job_id"])
        assert job["status"] == "failed"
        assert "被修改" in job["error"]
        final = browser.get(f"/api/books/{book['id']}").json()
        assert final["pages"][0]["text"] == "这次编辑应该保留。"
        assert final["revision"] == 2
