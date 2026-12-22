"""Whole-book integration through native adapters using local HTTP fixtures only."""
from dataclasses import replace
from io import BytesIO
import json
import socket
import time

import httpx
from PIL import Image
import pytest

from xingya.config import Settings
from xingya.demo import demo_story
from xingya.models import BookSettings, RegenerateRequest
from xingya.service import Service


def finish(service, identity):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        job = service.store.get("jobs", identity)
        if job["status"] in {"completed", "failed"}:
            return job
        time.sleep(.01)
    pytest.fail("Offline native-pipeline task did not finish")


def test_native_pipeline_caches_verified_assets_and_reuses_book_reference(tmp_path, monkeypatch):
    config = replace(Settings.from_env(), data_dir=tmp_path, mode="live",
                     text_provider="bailian", image_provider="bailian", tts_provider="bailian",
                     text_key="fixture-token", image_key="fixture-token", tts_key="fixture-token",
                     text_base="https://fixture.example/compatible-mode/v1",
                     image_base="https://fixture.example/api/v1", tts_base="https://fixture.example/api/v1",
                     text_model="qwen3.7-plus", image_model="wan2.7-image-pro",
                     tts_model="qwen-audio-3.1-tts-plus", tts_voice="longanlingxin_v3.1",
                     image_size="1K", character_reference_enabled=True)
    settings = BookSettings(page_count=4)
    stream = BytesIO()
    Image.new("RGB", (256, 256), "#849f90").save(stream, format="PNG")
    image_bytes = stream.getvalue()
    requests, image_payloads = [], []

    def handler(request):
        requests.append(request)
        if request.method == "GET":
            assert "authorization" not in request.headers
            return httpx.Response(200, content=b"ID3offline-mp3-fixture" if request.url.path.endswith(".mp3") else image_bytes)
        assert request.headers["authorization"] == "Bearer fixture-token"
        payload = json.loads(request.content)
        if request.url.path.endswith("/chat/completions"):
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(demo_story(settings), ensure_ascii=False)}}]})
        if request.url.path.endswith("/multimodal-generation/generation"):
            image_payloads.append(payload)
            return httpx.Response(200, json={"output": {"choices": [{"message": {"content": [
                {"image": f"https://assets.example/image-{len(image_payloads)}.png"}]
            }}]}})
        if request.url.path.endswith("/tts/SpeechSynthesizer"):
            return httpx.Response(200, json={"output": {"audio": {"url": "https://assets.example/audio.mp3"}}})
        raise AssertionError(f"Unexpected offline endpoint: {request.url.path}")

    original = httpx.Client
    monkeypatch.setattr("xingya.providers.httpx.Client", lambda **kwargs: original(**kwargs, transport=httpx.MockTransport(handler)))
    monkeypatch.setattr("xingya.providers.socket.getaddrinfo", lambda *args, **kwargs: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))])
    service = Service(config)
    try:
        job = finish(service, service.create(settings))
        assert job["status"] == "completed", job
        assert job["warning_count"] == 0
        book = service.store.get("books", job["book_id"])
        assert book["metrics"]["api_calls"] == 10  # text + reference + four image/audio pairs
        assert len([r for r in requests if r.method == "POST"]) == 10
        assert len(image_payloads) == 5
        assert all(page["image_source"] == page["audio_source"] == "live" for page in book["pages"])
        for page in book["pages"]:
            assert (tmp_path / page["image_url"].lstrip("/")).read_bytes() == image_bytes
            assert (tmp_path / page["audio_url"].lstrip("/")).read_bytes().startswith(b"ID3")
        references = [item["image"] for payload in image_payloads[1:]
                      for message in payload["input"]["messages"] for item in message["content"] if "image" in item]
        assert len(references) == 4 and len(set(references)) == 1
        assert references[0].startswith("data:image/")
        first_request_count = len(requests)
        next_job = finish(service, service.create(settings))
        second = service.store.get("books", next_job["book_id"])
        assert next_job["status"] == "completed" and next_job["warning_count"] == 0
        assert second["metrics"]["api_calls"] == 0 and second["metrics"]["cache_hits"] == 10
        assert len(requests) == first_request_count  # signed URLs never redownloaded from cache
        regen_job = finish(service, service.regenerate(book, 1, RegenerateRequest(kind="image", instruction="")))
        assert regen_job["status"] == "completed"
        result = service.store.get("books", book["id"])
        assert result["character_reference"] == book["character_reference"]
        assert result["pages"][1:] == book["pages"][1:]
        assert len(requests) == first_request_count
    finally:
        service.close()
