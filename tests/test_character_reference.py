"""Reference lifecycle regression tests; all model work uses offline stubs."""
from dataclasses import replace
import json
import threading
import time

import pytest

from xingya.config import Settings
from xingya.demo import demo_story
from xingya.models import BookSettings, RegenerateRequest
from xingya.providers import GenerationError, Provider
from xingya.service import Service, make_demo_book


@pytest.fixture
def config(tmp_path):
    return replace(Settings.from_env(), data_dir=tmp_path, mode="live", text_key="fixture-text",
                   image_key="fixture-image", tts_key="", image_provider="bailian",
                   image_model="wan2.7-image-pro", character_reference_enabled=True)


def finish(service, job_id):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        job = service.store.get("jobs", job_id)
        if job["status"] in {"completed", "failed"}:
            return job
        time.sleep(.01)
    pytest.fail("Background reference task did not finish")


def stub_models(monkeypatch):
    calls = {"reference": [], "pages": []}

    def story(self, settings):
        self.api_calls += 1
        return demo_story(settings)

    def reference(self, characters, style):
        self.api_calls += 1
        calls["reference"].append((characters, style))
        return "/media/book-reference.png"

    def image(self, prompt, characters, style, instruction="", reference_image=None):
        self.api_calls += 1
        calls["pages"].append(reference_image)
        return f"/media/page-{len(calls['pages'])}.png"

    monkeypatch.setattr(Provider, "story", story)
    monkeypatch.setattr(Provider, "character_reference", reference)
    monkeypatch.setattr(Provider, "image", image)
    return calls


def test_one_reference_is_shared_by_all_pages_and_single_page_regeneration(config, monkeypatch):
    calls = stub_models(monkeypatch)
    service = Service(config)
    try:
        job = finish(service, service.create(BookSettings(page_count=4)))
        assert job["status"] == "completed"
        book = service.store.get("books", job["book_id"])
        assert len(calls["reference"]) == 1
        assert calls["pages"] == ["/media/book-reference.png"] * 4
        assert book["metrics"]["api_calls"] == 6
        assert all(page["character_reference_used"] for page in book["pages"])
        assert book["character_reference"]["status"] == "ready"
        assert "character_reference" in book["prompt_versions"]
        assert any("人工核对" in warning for warning in book["warnings"])
        regenerated = finish(service, service.regenerate(book, 2, RegenerateRequest(kind="image")))
        assert regenerated["status"] == "completed"
        result = service.store.get("books", book["id"])
        assert len(calls["reference"]) == 1
        assert calls["pages"][-1] == "/media/book-reference.png"
        assert result["pages"][0] == book["pages"][0]
        assert result["pages"][2:] == book["pages"][2:]
        assert result["revision"] == book["revision"] + 1
        assert result["metrics"]["api_calls"] == 7
    finally:
        service.close()


def test_reference_failure_preserves_story_and_retry_establishes_reference(config, monkeypatch):
    calls = stub_models(monkeypatch)

    def fail_reference(*args):
        raise RuntimeError("fixture-private-credential")

    monkeypatch.setattr(Provider, "character_reference", fail_reference)
    service = Service(config)
    try:
        job = finish(service, service.create(BookSettings(page_count=4)))
        assert job["status"] == "completed" and job["warning_count"] == 1
        book = service.store.get("books", job["book_id"])
        assert book["character_reference"]["status"] == "unavailable"
        assert calls["pages"] == [None] * 4
        assert all(page["image_source"] == "live" for page in book["pages"])
        assert "fixture-private-credential" not in json.dumps(book) + json.dumps(service.store.logs(book["id"]))
        assert "角色参考图生成失败" in book["generation_issues"][0]["message"]
        monkeypatch.setattr(Provider, "character_reference", lambda *args: "/media/recovered-reference.png")
        retry = finish(service, service.regenerate(book, 1, RegenerateRequest(kind="image")))
        assert retry["status"] == "completed" and retry["warning_count"] == 0
        result = service.store.get("books", book["id"])
        assert result["character_reference"]["image_url"] == "/media/recovered-reference.png"
        assert result["pages"][0]["character_reference_used"] is True
        assert result["pages"][1]["character_reference_used"] is False
        assert not result["generation_issues"]
    finally:
        service.close()


@pytest.mark.parametrize("overrides", [
    {"character_reference_enabled": False},
    {"image_provider": "openai"},
    {"image_key": ""},
    {"mode": "demo"},
])
def test_reference_is_not_requested_when_unavailable_or_disabled(config, monkeypatch, overrides):
    calls = stub_models(monkeypatch)
    monkeypatch.setattr("xingya.service.local_narration", lambda *args: None)
    service = Service(replace(config, **overrides))
    try:
        job = finish(service, service.create(BookSettings(page_count=4)))
        assert job["status"] == "completed"
        book = service.store.get("books", job["book_id"])
        assert calls["reference"] == []
        assert "character_reference" not in book
        assert not any(page.get("character_reference_used") for page in book["pages"])
    finally:
        service.close()


def test_stale_regeneration_cannot_commit_new_reference_or_page(config, monkeypatch):
    calls = stub_models(monkeypatch)
    started, release = threading.Event(), threading.Event()

    def reference(self, *args):
        started.set()
        assert release.wait(5)
        return "/media/stale-reference.png"

    monkeypatch.setattr(Provider, "character_reference", reference)
    service = Service(config)
    try:
        book = make_demo_book(BookSettings(page_count=4))
        service.store.put("books", book["id"], book)
        job_id = service.regenerate(book, 1, RegenerateRequest(kind="image"))
        assert started.wait(5)
        with service.store.lock:
            newer = service.store.get("books", book["id"])
            newer["revision"] += 1
            newer["pages"][0]["text"] = "用户在任务期间保存的新正文。"
            service.store.put("books", book["id"], newer)
        release.set()
        job = finish(service, job_id)
        assert job["status"] == "failed" and "期间被修改" in job["error"]
        result = service.store.get("books", book["id"])
        assert result == newer
        assert "character_reference" not in result
    finally:
        release.set()
        service.close()


def test_failed_page_regeneration_keeps_old_reference_and_content(config, monkeypatch):
    stub_models(monkeypatch)
    service = Service(config)
    try:
        book = make_demo_book(BookSettings(page_count=4))
        book["character_reference"] = {"status": "ready", "image_url": "/media/old-reference.png", "source": "live"}
        service.store.put("books", book["id"], book)
        monkeypatch.setattr(Provider, "image", lambda *args, **kwargs: (_ for _ in ()).throw(GenerationError("参考图文件不可用")))
        job = finish(service, service.regenerate(book, 1, RegenerateRequest(kind="image")))
        assert job["status"] == "failed"
        assert service.store.get("books", book["id"]) == book
    finally:
        service.close()
