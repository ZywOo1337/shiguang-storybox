"""Audit regressions. Every external generation call is replaced by a local stub."""
import base64
from dataclasses import replace
from io import BytesIO
import json
import time

import httpx
from PIL import Image
import pytest

from xingya.config import Settings
from xingya.demo import demo_story
from xingya.models import BookSettings, RegenerateRequest
from xingya.providers import GenerationError, Provider, PROMPT_VERSIONS, validate_download_url
from xingya.service import Service, make_demo_book, refresh_provenance
from xingya.store import Store


@pytest.fixture
def config(tmp_path):
    return replace(Settings.from_env(), data_dir=tmp_path, mode="demo", text_key="", image_key="", tts_key="")


@pytest.fixture(autouse=True)
def no_device_audio(monkeypatch):
    monkeypatch.setattr("xingya.service.local_narration", lambda *args: None)


def finish(service, identity):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        result = service.store.get("jobs", identity)
        if result["status"] in {"completed", "failed"}:
            return result
        time.sleep(0.01)
    pytest.fail("Background task did not finish")


def mock_rest(monkeypatch, handler):
    original = httpx.Client
    monkeypatch.setattr("xingya.providers.httpx.Client", lambda **kwargs: original(**kwargs, transport=httpx.MockTransport(handler)))
    monkeypatch.setattr("xingya.providers.time.sleep", lambda *args: None)


def png_bytes():
    stream = BytesIO()
    Image.new("RGB", (16, 16), "#93b8ae").save(stream, format="PNG")
    return stream.getvalue()


@pytest.mark.parametrize("theme", ["森林冒险", "星际旅行", "海洋探索"])
def test_age_three_gets_authored_shorter_sentences_with_personalization(theme):
    base = dict(theme=theme, name="豆豆", interest="折纸", moral="懂得分享", page_count=6)
    young, older = (demo_story(BookSettings(age=age, **base)) for age in (3, 8))
    assert len(young["pages"]) == 6
    assert sum(len(p["text"]) for p in young["pages"]) < sum(len(p["text"]) for p in older["pages"])
    assert "折纸" in young["pages"][0]["text"]
    assert "懂得分享" in young["pages"][-1]["text"]


def test_four_page_forest_introduces_hedgehog_before_its_performance():
    book = demo_story(BookSettings(theme="森林冒险", age=6, page_count=4))
    assert "新朋友小刺猬" in book["pages"][2]["text"]


def test_demo_rewrite_refreshes_visual_prompt_and_invalidates_audio_source(config):
    service = Service(config)
    try:
        book = make_demo_book(BookSettings(page_count=4))
        book["pages"][0].update(audio_url="/media/old.mp3", audio_source="local-windows")
        service.store.put("books", book["id"], book)
        job = finish(service, service.regenerate(book, 1, RegenerateRequest(instruction="增加对话")))
        assert job["status"] == "completed"
        result = service.store.get("books", book["id"])
        target = result["pages"][0]
        assert target["text"] in target["visual_prompt"]
        assert target["audio_url"] is None
        assert target["audio_source"] == "browser"
        assert target["image_needs_review"] is True
        assert result["pages"][1:] == book["pages"][1:]
    finally:
        service.close()


def test_live_rewrite_of_old_demo_tracks_mixed_provenance(config, monkeypatch):
    monkeypatch.setattr(Provider, "rewrite", lambda *args: {"title": "新场景", "text": "真实接口测试替身返回的故事。", "visual_prompt": "A small rabbit beside a river"})
    service = Service(replace(config, mode="live", text_key="test"))
    try:
        book = make_demo_book(BookSettings(page_count=4))
        service.store.put("books", book["id"], book)
        job = finish(service, service.regenerate(book, 1, RegenerateRequest(kind="text")))
        result = service.store.get("books", job["book_id"])
        assert result["mode"] == "live"
        assert result["pages"][0]["text_source"] == "live"
        assert result["pages"][1]["text_source"] == "demo"
        assert result["source_summary"]["text"] == ["demo", "live"]
        assert result["prompt_versions"]["rewrite"] == PROMPT_VERSIONS["rewrite"]
        assert result["prompt_versions"]["demo"] == PROMPT_VERSIONS["demo"]
        assert any("混合" in warning for warning in result["warnings"])
        assert not any("未调用实时生成接口" in warning for warning in result["warnings"])
    finally:
        service.close()


def test_demo_rewrite_of_live_book_keeps_remaining_live_sources(config):
    service = Service(config)
    try:
        book = make_demo_book(BookSettings(page_count=4))
        for page in book["pages"]:
            page.update(text_source="live", image_source="live", audio_source="live", audio_url="/media/old.mp3")
        refresh_provenance(book)
        service.store.put("books", book["id"], book)
        job = finish(service, service.regenerate(book, 2, RegenerateRequest(kind="text", instruction="更简短")))
        result = service.store.get("books", job["book_id"])
        assert result["mode"] == "live"
        assert result["pages"][1]["text_source"] == "demo"
        assert result["pages"][1]["audio_source"] == "browser"
        assert result["pages"][1]["audio_url"] is None
        assert result["pages"][0]["audio_source"] == "live"
    finally:
        service.close()


def test_live_audio_replaces_stale_local_label_and_logs_instruction_boundary(config, monkeypatch):
    received = []
    def audio(self, text, instruction=""):
        received.append(instruction)
        return "/media/new-cloud.mp3"
    monkeypatch.setattr(Provider, "audio", audio)
    service = Service(replace(config, mode="live", tts_key="test", tts_model="tts-1"))
    try:
        book = make_demo_book(BookSettings(page_count=4))
        book["pages"][0].update(audio_url="/media/old-local.mp3", audio_source="local-windows")
        service.store.put("books", book["id"], book)
        job = finish(service, service.regenerate(book, 1, RegenerateRequest(kind="audio", instruction="更慢一些")))
        result = service.store.get("books", job["book_id"])
        assert result["pages"][0]["audio_source"] == "live"
        assert result["pages"][0]["audio_url"] == "/media/new-cloud.mp3"
        assert received == ["更慢一些"]
        assert "不支持自由文本" in service.store.logs(book["id"])[-1]["message"]
    finally:
        service.close()


def test_media_failures_preserve_text_and_successful_media_with_specific_logs(config, monkeypatch):
    image_calls, audio_calls = [], []
    monkeypatch.setattr(Provider, "story", lambda self, settings: demo_story(settings))
    def image(self, prompt, characters, style):
        image_calls.append(prompt)
        if len(image_calls) == 2:
            raise GenerationError("认证失败，请检查 API Key")
        return f"/media/image-{len(image_calls)}.png"
    def audio(self, text):
        audio_calls.append(text)
        if len(audio_calls) == 3:
            raise RuntimeError("sk-private-secret must not escape")
        return f"/media/audio-{len(audio_calls)}.mp3"
    monkeypatch.setattr(Provider, "image", image)
    monkeypatch.setattr(Provider, "audio", audio)
    service = Service(replace(config, mode="live", text_key="test", image_key="test", tts_key="test"))
    try:
        job = finish(service, service.create(BookSettings(page_count=4)))
        assert job["status"] == "completed"
        assert job['warning_count']==2 and '媒体生成问题' in job['message']
        result = service.store.get("books", job["book_id"])
        assert len(result["pages"]) == 4
        assert all(page["text_source"] == "live" for page in result["pages"])
        assert result["pages"][0]["image_url"] == "/media/image-1.png"
        assert result["pages"][1]["image_source"] == "reference"
        assert result["pages"][2]["audio_source"] == "browser"
        assert result["pages"][3]["audio_source"] == "live"
        assert any("第 2 页配图失败" in warning and "认证失败" in warning for warning in result["warnings"])
        assert any("第 3 页配音失败" in warning for warning in result["warnings"])
        logs = service.store.logs(result["id"])
        assert any(log["step"] == "image-failed" for log in logs)
        assert any(log["step"] == "audio-failed" for log in logs)
        assert "sk-private-secret" not in json.dumps(result) + json.dumps(logs)
    finally:
        service.close()


def test_failed_regeneration_leaves_book_and_records_sanitized_failure(config, monkeypatch):
    def fail(*args):
        raise RuntimeError("sk-hidden-key")
    monkeypatch.setattr(Provider, "rewrite", fail)
    service = Service(replace(config, mode="live", text_key="test"))
    try:
        book = make_demo_book(BookSettings(page_count=4))
        service.store.put("books", book["id"], book)
        job = finish(service, service.regenerate(book, 1, RegenerateRequest(kind="text")))
        assert job["status"] == "failed"
        assert job["book_id"] == book["id"]
        assert service.store.get("books", book["id"]) == book
        log = service.store.logs(book["id"])[-1]
        assert log["step"] == "failed"
        assert "sk-hidden-key" not in log["message"] + job["error"]
    finally:
        service.close()


def test_queue_submit_failure_releases_capacity(config, monkeypatch):
    service = Service(config)
    def fail(*args):
        raise RuntimeError("executor closed")
    monkeypatch.setattr(service.pool, "submit", fail)
    try:
        with pytest.raises(GenerationError, match="未能加入队列"):
            service.create(BookSettings(page_count=4))
        assert service.active_jobs == 0
        with service.store.connection() as db:
            jobs = [json.loads(row[0]) for row in db.execute("SELECT content FROM jobs")]
        assert jobs[0]["status"] == "failed"
    finally:
        service.close()


def test_closed_queue_rejects_without_allocating_job(config):
    service = Service(config)
    service.close()
    with pytest.raises(GenerationError, match="关闭"):
        service.create(BookSettings())
    assert service.active_jobs == 0


def test_secondary_repository_does_not_interrupt_running_jobs(config):
    service = Service(config)
    try:
        service.store.put("jobs", "active", {"id": "active", "status": "running", "progress": 45, "message": "working", "book_id": None, "error": None})
        secondary = Store(config.data_dir, recover_interrupted=False)
        assert secondary.get("jobs", "active")["status"] == "running"
        # The owning app's next startup still recovers stale work.
        restart = Store(config.data_dir)
        assert restart.get("jobs", "active")["status"] == "failed"
    finally:
        service.close()


def test_corrupt_png_is_rejected_before_cache_and_next_attempt_can_succeed(config, monkeypatch):
    calls = []
    valid = png_bytes()
    def handler(request):
        calls.append(request)
        raw = b"\x89PNG\r\n\x1a\ncorrupt" if len(calls) == 1 else valid
        return httpx.Response(200, json={"data": [{"b64_json": base64.b64encode(raw).decode()}]})
    mock_rest(monkeypatch, handler)
    provider = Provider(replace(config, image_key="test"), Store(config.data_dir))
    with pytest.raises(GenerationError, match="损坏"):
        provider.image("scene", [], "watercolor")
    assert not list(provider.media_dir.iterdir())
    path = provider.image("scene", [], "watercolor")
    assert (config.data_dir / path.lstrip("/")).read_bytes() == valid
    assert len(calls) == 2


def test_signed_image_url_is_cached_as_verified_bytes(config, monkeypatch):
    calls, downloads = [], []
    def handler(request):
        calls.append(request)
        return httpx.Response(200, json={"data": [{"url": "https://images.example/signed?expires=1"}]})
    def download(self, url):
        downloads.append(url)
        return png_bytes()
    mock_rest(monkeypatch, handler)
    monkeypatch.setattr("xingya.providers.validate_download_url", lambda url: None)
    monkeypatch.setattr(Provider, "_download", download)
    provider = Provider(replace(config, image_key="test"), Store(config.data_dir))
    first = provider.image("same scene", [], "watercolor")
    second = provider.image("same scene", [], "watercolor")
    assert first != second
    assert len(calls) == len(downloads) == 1
    assert provider.cache_hits == 1
    assert (config.data_dir / first.lstrip("/")).read_bytes() == (config.data_dir / second.lstrip("/")).read_bytes()


def test_invalid_audio_is_not_cached(config, monkeypatch):
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(200, content=b'{"error":"wrong format"}' if len(calls) == 1 else b"ID3valid-mp3-fixture")
    mock_rest(monkeypatch, handler)
    provider = Provider(replace(config, tts_key="test"), Store(config.data_dir))
    with pytest.raises(GenerationError, match="有效 MP3"):
        provider.audio("hello")
    assert provider.audio("hello").endswith(".mp3")
    assert len(calls) == 2


@pytest.mark.parametrize("model,sends_instructions", [("gpt-4o-mini-tts", True), ("tts-1", False), ("custom-voice-model", False)])
def test_tts_instructions_only_sent_to_known_supported_model(config, monkeypatch, model, sends_instructions):
    payloads = []
    def handler(request):
        payloads.append(json.loads(request.content))
        return httpx.Response(200, content=b"ID3valid-mp3-fixture")
    mock_rest(monkeypatch, handler)
    provider = Provider(replace(config, tts_key="test", tts_model=model), Store(config.data_dir))
    provider.audio("hello", "Speak slowly")
    assert ("instructions" in payloads[0]) is sends_instructions


def test_cache_ttl_expiry_and_credentials_scope(config, monkeypatch):
    calls = []
    clock = [1000.0]
    def handler(request):
        calls.append(request)
        return httpx.Response(200, json={"value": len(calls)})
    mock_rest(monkeypatch, handler)
    monkeypatch.setattr("xingya.providers.time.time", lambda: clock[0])
    store = Store(config.data_dir)
    first = Provider(replace(config, text_key="key-a", cache_ttl_seconds=5), store)
    second = Provider(replace(config, text_key="key-b", cache_ttl_seconds=5), store)
    args = ("https://api.example/v1", "/test", "key-a", {"request": "same"})
    assert first._request(*args)["value"] == 1
    assert first._request(*args)["value"] == 1
    second._request(args[0], args[1], "key-b", args[3])
    assert len(calls) == 2
    clock[0] += 6
    assert first._request(*args)["value"] == 3
    assert "key-a" not in repr(first.config)


def test_protocol_transport_errors_receive_bounded_retry(config, monkeypatch):
    calls = []
    def handler(request):
        calls.append(request)
        raise httpx.RemoteProtocolError("upstream disconnected with private headers")
    mock_rest(monkeypatch, handler)
    provider = Provider(replace(config, text_key="test"), Store(config.data_dir))
    with pytest.raises(GenerationError, match="连接生成服务") as error:
        provider.story(BookSettings())
    assert len(calls) == 3
    assert "private headers" not in str(error.value)


@pytest.mark.parametrize("url", ["https://[invalid", "https://example.com:bad/file.png"])
def test_malformed_download_address_has_sanitized_error(url):
    with pytest.raises(GenerationError, match="HTTPS 安全"):
        validate_download_url(url)
