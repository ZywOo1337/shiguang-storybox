"""Bailian protocol and security regressions; all HTTP/DNS are local fixtures.

No test reads the project's .env or contacts a cloud model. Mock media validates
the adapter contract, not the quality, availability or cost of a live model.
"""
import base64
from dataclasses import replace
from io import BytesIO
import json
import socket

import httpx
from PIL import Image
import pytest

from xingya.config import ROOT, Settings
from xingya.demo import demo_story
from xingya.models import BookSettings
from xingya.providers import GenerationError, Provider, normalize_media_url
from xingya.store import Store


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch):
    # Patch the reader before invoking from_env, so neither existing secrets nor
    # a developer's selected provider influence these offline tests.
    monkeypatch.setattr("xingya.config._dotenv", lambda path: {})
    for name in tuple(__import__("os").environ):
        if name.startswith(("OPENAI_", "DASHSCOPE_", "BAILIAN_", "TEXT_", "IMAGE_", "TTS_", "XINGYA_", "API_", "CHARACTER_REFERENCE_")):
            monkeypatch.delenv(name)


@pytest.fixture
def transport(monkeypatch):
    state = {"calls": [], "handler": None, "sleeps": []}
    original = httpx.Client

    def handle(request):
        state["calls"].append(request)
        if state["handler"] is None:
            pytest.fail("Unexpected HTTP request: offline test has no handler")
        return state["handler"](request)

    monkeypatch.setattr("xingya.providers.httpx.Client", lambda **kwargs: original(**kwargs, transport=httpx.MockTransport(handle)))
    monkeypatch.setattr("xingya.providers.socket.getaddrinfo", lambda *args, **kwargs:
                        [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))])
    monkeypatch.setattr("xingya.providers.time.sleep", lambda delay: state["sleeps"].append(delay))
    return state


@pytest.fixture
def config(tmp_path):
    return replace(Settings.from_env(), data_dir=tmp_path, mode="live", text_provider="bailian", image_provider="bailian", tts_provider="bailian",
                   text_key="fake-text-key", image_key="fake-image-key", tts_key="fake-audio-key",
                   text_base="https://test-work.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
                   image_base="https://test-work.cn-beijing.maas.aliyuncs.com/api/v1", tts_base="https://test-work.cn-beijing.maas.aliyuncs.com/api/v1",
                   text_model="qwen3.7-plus", image_model="wan2.7-image-pro", tts_model="qwen-audio-3.1-tts-plus",
                   tts_voice="longanlingxin_v3.1", image_size="1K")


def png(mode="RGB", size=(256, 256)):
    output = BytesIO()
    Image.new(mode, size, (45, 122, 120, 100) if mode == "RGBA" else "#2c7a78").save(output, "PNG")
    return output.getvalue()


def image_response(url="https://test-result.oss-cn-beijing.aliyuncs.com/illustration.png?Expires=123"):
    return {"output": {"choices": [{"message": {"role": "assistant", "content": [{"type": "image", "image": url}]}}], "finished": True}}


def audio_response(url="https://test-result.oss-cn-beijing.aliyuncs.com/narration.mp3?Expires=123"):
    return {"output": {"finish_reason": "stop", "audio": {"data": "", "url": url}}}


def provider(config):
    return Provider(config, Store(config.data_dir))


def test_legacy_settings_and_openai_defaults_are_compatible(tmp_path):
    settings = Settings.from_env()
    assert settings.mode == "demo"
    assert (settings.text_provider, settings.image_provider, settings.tts_provider) == ("openai",) * 3
    assert (settings.text_model, settings.image_model, settings.tts_model, settings.tts_voice) == ("gpt-4o-mini", "gpt-image-1", "gpt-4o-mini-tts", "coral")
    assert settings.image_size == "1024x1024" and settings.tts_rate == 1 and not settings.character_reference_enabled
    old = Settings(ROOT, tmp_path, "demo", "", "", "", "https://example.com/v1", "https://example.com/v1", "https://example.com/v1", "text", "image", "tts", "voice")
    assert old.text_provider == "openai" and old.cache_ttl_seconds == 86400


def test_bailian_defaults_use_workspace_and_vendor_key(monkeypatch):
    monkeypatch.setenv("DASHSCOPE_API_KEY", "fake-bailian-secret")
    monkeypatch.setenv("OPENAI_API_KEY", "fake-openai-secret")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://openai-proxy.example/v1")
    monkeypatch.setenv("BAILIAN_WORKSPACE_ID", "work-123")
    for name in ("TEXT", "IMAGE", "TTS"):
        monkeypatch.setenv(name + "_PROVIDER", "bailian")
    settings = Settings.from_env()
    assert settings.mode == "live" and settings.capabilities == {"text": True, "image": True, "audio": True}
    assert settings.text_key == settings.image_key == settings.tts_key == "fake-bailian-secret"
    assert settings.text_base == "https://work-123.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
    assert settings.image_base == settings.tts_base == "https://work-123.cn-beijing.maas.aliyuncs.com/api/v1"
    assert (settings.text_model, settings.image_model, settings.tts_model, settings.tts_voice, settings.image_size) == ("qwen3.7-plus", "wan2.7-image-pro", "qwen-audio-3.1-tts-plus", "longanlingxin_v3.1", "1K")
    summary = json.dumps(settings.integration_status)
    assert "fake-" not in summary and "work-123" not in summary and "https" not in summary
    assert "fake-" not in repr(settings)


def test_vendor_inheritance_and_explicit_empty_key_disable(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fake-openai")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "fake-bailian")
    monkeypatch.setenv("BAILIAN_WORKSPACE_ID", "work")
    monkeypatch.setenv("IMAGE_PROVIDER", "bailian")
    monkeypatch.setenv("TTS_API_KEY", "")
    settings = Settings.from_env()
    assert (settings.text_key, settings.image_key, settings.tts_key) == ("fake-openai", "fake-bailian", "")
    assert settings.capabilities == {"text": True, "image": True, "audio": False}
    monkeypatch.delenv("DASHSCOPE_API_KEY")
    assert Settings.from_env().image_key == ""
    monkeypatch.setenv("TEXT_API_KEY", "")
    assert Settings.from_env().mode == "demo"


def test_bailian_without_key_or_workspace_starts_in_demo(monkeypatch, transport):
    for name in ("TEXT", "IMAGE", "TTS"):
        monkeypatch.setenv(name + "_PROVIDER", "bailian")
    monkeypatch.setenv("OPENAI_API_KEY", "fake-openai-must-not-leak-to-bailian")
    settings = Settings.from_env()
    assert settings.mode == "demo" and not any(settings.capabilities.values())
    assert settings.integration_status["text"]["missing"] == ["DASHSCOPE_API_KEY", "BAILIAN_WORKSPACE_ID"]
    with pytest.raises(GenerationError, match="API Key"):
        provider(settings).story(BookSettings())
    assert not transport["calls"]


def test_key_without_workspace_has_readable_error_or_independent_base(monkeypatch):
    monkeypatch.setenv("TEXT_PROVIDER", "bailian")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "fake-secret-not-in-error")
    with pytest.raises(ValueError, match="BAILIAN_WORKSPACE_ID") as error:
        Settings.from_env()
    assert "fake-secret" not in str(error.value)
    monkeypatch.setenv("TEXT_BASE_URL", "https://trusted-proxy.example/compatible-mode/v1/")
    settings = Settings.from_env()
    assert settings.mode == "live" and settings.integration_status["text"]["configured"]
    assert settings.text_base == "https://trusted-proxy.example/compatible-mode/v1"


def test_region_empty_base_reference_alias_and_demo_status(monkeypatch):
    monkeypatch.setenv("TEXT_PROVIDER", "bailian")
    monkeypatch.setenv("BAILIAN_WORKSPACE_ID", "work")
    monkeypatch.setenv("BAILIAN_REGION", "ap-southeast-1")
    monkeypatch.setenv("TEXT_BASE_URL", "")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "fake-key")
    monkeypatch.setenv("XINGYA_MODE", "demo")
    monkeypatch.setenv("CHARACTER_REFERENCE_ENABLED", "true")
    monkeypatch.setenv("IMAGE_CHARACTER_REFERENCE", "0")
    settings = Settings.from_env()
    assert "ap-southeast-1.maas.aliyuncs.com" in settings.text_base
    assert settings.integration_status["text"]["configured"] and not settings.integration_status["text"]["active"]
    assert not settings.character_reference_enabled
    monkeypatch.delenv("IMAGE_CHARACTER_REFERENCE")
    assert Settings.from_env().character_reference_enabled


@pytest.mark.parametrize("name,value", [("TEXT_PROVIDER", "unknown"), ("BAILIAN_REGION", "local"), ("BAILIAN_WORKSPACE_ID", "bad/path"),
                                          ("TTS_RATE", "nan"), ("TTS_RATE", "0.4"), ("TTS_RATE", "2.1"),
                                          ("IMAGE_CHARACTER_REFERENCE", "maybe"), ("TEXT_BASE_URL", "https://user:secret@example.com/v1")])
def test_invalid_public_configuration_rejected(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError):
        Settings.from_env()


def test_bailian_text_official_json_protocol_and_cache(config, transport):
    story = demo_story(BookSettings())
    transport["handler"] = lambda request: httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(story)}}]})
    adapter = provider(config)
    assert adapter.story(BookSettings())["title"] == story["title"]
    adapter.story(BookSettings())
    assert len(transport["calls"]) == 1 and adapter.cache_hits == 1
    request = transport["calls"][0]
    payload = json.loads(request.content)
    assert request.url.path == "/compatible-mode/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer fake-text-key"
    assert payload["model"] == "qwen3.7-plus" and payload["response_format"] == {"type": "json_object"}
    assert "enable_thinking" not in payload


@pytest.mark.parametrize("age,range_text", [(3, "40—80"), (5, "40—80"), (6, "80—130"), (8, "80—130"), (9, "100—160"), (12, "100—160")])
def test_story_prompt_uses_requested_age_band(config, transport, age, range_text):
    story = demo_story(BookSettings(age=age))
    transport["handler"] = lambda request: httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(story)}}]})
    provider(config).story(BookSettings(age=age))
    payload = json.loads(transport["calls"][0].content)
    content = json.loads(payload["messages"][1]["content"])
    assert f"每页{range_text}个中文字" in content["requirements"] and f"适合{age}岁" in content["requirements"]


def test_wan_native_response_bytes_are_cached_not_signed_url(config, transport):
    raw = png()
    transport["handler"] = lambda request: httpx.Response(200, json=image_response()) if request.method == "POST" else httpx.Response(200, content=raw)
    adapter = provider(config)
    first = adapter.image("forest", [{"name": "芽芽", "appearance": "白兔"}], "水彩")
    second = adapter.image("forest", [{"name": "芽芽", "appearance": "白兔"}], "水彩")
    assert first != second and (config.data_dir / first.lstrip("/")).read_bytes() == raw
    assert (config.data_dir / second.lstrip("/")).read_bytes() == raw
    assert [request.method for request in transport["calls"]] == ["POST", "GET"]
    post, get = transport["calls"]
    payload = json.loads(post.content)
    assert post.url.path == "/api/v1/services/aigc/multimodal-generation/generation"
    assert payload["parameters"] == {"size": "1K", "n": 1, "enable_sequential": False, "watermark": False}
    assert payload["input"]["messages"][0]["role"] == "user" and "forest" in payload["input"]["messages"][0]["content"][0]["text"]
    assert post.headers["authorization"] == "Bearer fake-image-key" and "authorization" not in get.headers
    with adapter.store.connection() as db:
        cached = db.execute("SELECT content FROM cache").fetchone()[0]
    assert "Expires" not in cached and "fake-image-key" not in cached and "bytes" in cached


def test_reference_is_controlled_rgb_png_and_changes_request_cache_key(config, transport):
    transport["handler"] = lambda request: httpx.Response(200, json=image_response()) if request.method == "POST" else httpx.Response(200, content=png())
    adapter = provider(config)
    reference = adapter.media_dir / "reference.png"
    reference.write_bytes(png("RGBA"))
    adapter.image("forest", [], "水彩", reference_image="/media/reference.png")
    payload = json.loads(transport["calls"][0].content)
    content = payload["input"]["messages"][0]["content"]
    uri = content[0]["image"]
    assert uri.startswith("data:image/png;base64,")
    with Image.open(BytesIO(base64.b64decode(uri.split(",", 1)[1]))) as picture:
        assert picture.mode == "RGB" and picture.size == (256, 256)
    assert "preserve" in content[1]["text"]
    adapter.image("forest", [], "水彩", reference_image=reference)
    assert len(transport["calls"]) == 2
    reference.write_bytes(png("RGB", (300, 300)))
    adapter.image("forest", [], "水彩", reference_image=reference)
    assert len(transport["calls"]) == 4


@pytest.mark.parametrize("reference", ["https://example.com/reference.png", "data:image/png;base64,abc", "/media/../../outside.png", "relative.png"])
def test_uncontrolled_reference_rejected_before_http(config, transport, reference):
    with pytest.raises(GenerationError, match="参考图"):
        provider(config).image("forest", [], "水彩", reference_image=reference)
    assert not transport["calls"]


def test_small_corrupt_and_outside_media_reference_rejected(config, transport, tmp_path):
    adapter = provider(config)
    outside = tmp_path / "outside.png"
    outside.write_bytes(png())
    for name, raw in (("small.png", png(size=(16, 16))), ("bad.png", b"\x89PNG\r\n\x1a\ninvalid")):
        (adapter.media_dir / name).write_bytes(raw)
        with pytest.raises(GenerationError):
            adapter.image("forest", [], "水彩", reference_image="/media/" + name)
    with pytest.raises(GenerationError, match="参考图"):
        adapter.image("forest", [], "水彩", reference_image=outside)
    assert not transport["calls"]


def test_reference_capabilities_and_4k_limit(config, transport):
    adapter = provider(config)
    assert adapter.supports_image_references and adapter.supports_tts_instructions
    reference = adapter.media_dir / "reference.png"
    reference.write_bytes(png())
    with pytest.raises(GenerationError, match="最高支持 2K"):
        provider(replace(config, image_size="4K")).image("forest", [], "水彩", reference_image=reference)
    unsupported = provider(replace(config, image_provider="openai"))
    assert not unsupported.supports_image_references
    with pytest.raises(GenerationError, match="参考图协议"):
        unsupported.image("forest", [], "水彩", reference_image=reference)
    assert not transport["calls"]


def test_reference_and_4k_configuration_is_rejected_before_generation(monkeypatch):
    monkeypatch.setenv("IMAGE_PROVIDER", "bailian")
    monkeypatch.setenv("IMAGE_SIZE", "4K")
    monkeypatch.setenv("IMAGE_CHARACTER_REFERENCE", "1")
    with pytest.raises(ValueError, match="最高支持2K"):
        Settings.from_env()


def test_character_reference_is_one_additional_image_request(config, transport):
    transport["handler"] = lambda request: httpx.Response(200, json=image_response()) if request.method == "POST" else httpx.Response(200, content=png())
    adapter = provider(config)
    reference = adapter.character_reference([{"name": "芽芽", "appearance": "奶油白长耳兔，青绿围巾"}], "水彩")
    assert reference.startswith("/media/") and adapter.api_calls == 1
    prompt = json.loads(transport["calls"][0].content)["input"]["messages"][0]["content"][0]["text"]
    assert "Character reference" in prompt and "青绿围巾" in prompt


def test_native_tts_mp3_rate_instruction_and_cache(config, transport):
    raw = b"ID3offline-mock-mp3-contract-fixture"
    transport["handler"] = lambda request: httpx.Response(200, json=audio_response()) if request.method == "POST" else httpx.Response(200, content=raw)
    adapter = provider(replace(config, tts_rate=0.9, tts_instruction="温柔缓慢地讲述"))
    saved = adapter.audio("你好，芽芽。")
    adapter.audio("你好，芽芽。")
    assert (config.data_dir / saved.lstrip("/")).read_bytes() == raw
    assert adapter.cache_hits == 1 and len(transport["calls"]) == 2
    request = transport["calls"][0]
    assert request.url.path == "/api/v1/services/audio/tts/SpeechSynthesizer"
    assert json.loads(request.content) == {"model": "qwen-audio-3.1-tts-plus", "input": {
        "text": "你好，芽芽。", "voice": "longanlingxin_v3.1", "format": "mp3", "rate": 0.9, "instruction": "温柔缓慢地讲述"}}
    assert request.headers["authorization"] == "Bearer fake-audio-key" and "authorization" not in transport["calls"][1].headers


def test_unsupported_tts_instruction_is_not_blindly_sent(config, transport):
    transport["handler"] = lambda request: httpx.Response(200, json=audio_response()) if request.method == "POST" else httpx.Response(200, content=b"ID3fixture")
    adapter = provider(replace(config, tts_model="unknown-tts-model"))
    assert not adapter.supports_tts_instructions
    adapter.audio("你好", "很开心")
    assert "instruction" not in json.loads(transport["calls"][0].content)["input"]


@pytest.mark.parametrize("kind", ["image", "audio"])
def test_bad_native_media_response_never_enters_cache(config, transport, kind):
    attempts = [0]

    def handle(request):
        if request.method == "POST":
            attempts[0] += 1
            return httpx.Response(200, json=image_response() if kind == "image" else audio_response())
        return httpx.Response(200, content=(b"\x89PNG\r\n\x1a\nbroken" if kind == "image" else b"{\"error\":\"not mp3\"}") if attempts[0] == 1 else (png() if kind == "image" else b"ID3valid-fixture"))

    transport["handler"] = handle
    adapter = provider(config)
    call = (lambda: adapter.image("forest", [], "水彩")) if kind == "image" else (lambda: adapter.audio("你好"))
    with pytest.raises(GenerationError):
        call()
    assert call().startswith("/media/")
    call()
    assert attempts[0] == 2 and adapter.cache_hits == 1


@pytest.mark.parametrize("kind,response", [("image", {"output": {"choices": []}}), ("audio", {"output": {"audio": {"data": ""}}}),
                                           ("image", {"code": "InvalidParameter", "message": "fake-image-key"}), ("audio", {"code": {"bad": "fake-audio-key"}})])
def test_native_schema_or_error_cannot_poison_cache_or_echo_secrets(config, transport, kind, response):
    transport["handler"] = lambda request: httpx.Response(200, json=response)
    adapter = provider(config)
    for _ in range(2):
        with pytest.raises(GenerationError) as error:
            adapter.image("forest", [], "水彩") if kind == "image" else adapter.audio("你好")
        assert "fake-" not in str(error.value)
    assert len(transport["calls"]) == 2 and adapter.cache_hits == 0


def test_ttl_expiry_credentials_and_audio_parameters_partition_cache(config, transport, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr("xingya.providers.time.time", lambda: clock[0])
    transport["handler"] = lambda request: httpx.Response(200, json=audio_response()) if request.method == "POST" else httpx.Response(200, content=b"ID3fixture")
    store = Store(config.data_dir)
    adapter = Provider(replace(config, cache_ttl_seconds=5), store)
    adapter.audio("你好")
    clock[0] = 1001
    adapter.audio("你好")
    assert adapter.cache_hits == 1
    clock[0] = 1006
    adapter.audio("你好")
    Provider(replace(config, tts_key="another-fake-key"), store).audio("你好")
    Provider(replace(config, tts_rate=0.8), store).audio("你好")
    assert len([r for r in transport["calls"] if r.method == "POST"]) == 4


def test_oss_http_link_is_upgraded_but_never_authenticated(config, transport):
    url = "http://test-result.oss-cn-beijing.aliyuncs.com/audio.mp3?Expires=123"
    transport["handler"] = lambda request: httpx.Response(200, json=audio_response(url)) if request.method == "POST" else httpx.Response(200, content=b"ID3fixture")
    provider(config).audio("你好")
    get = transport["calls"][1]
    assert get.url.scheme == "https" and get.url.query == b"Expires=123" and "authorization" not in get.headers


@pytest.mark.parametrize("url", ["http://example.com/file.mp3", "http://fakealiyuncs.com/file.mp3", "http://result.oss-cn-beijing.aliyuncs.com.evil.example/file.mp3",
                                "https://user:secret@example.com/file.mp3", "https://127.0.0.1/file.mp3"])
def test_unsafe_result_links_rejected_without_get(config, transport, url):
    transport["handler"] = lambda request: httpx.Response(200, json=audio_response(url))
    with pytest.raises(GenerationError):
        provider(config).audio("你好")
    assert len(transport["calls"]) == 1


def test_public_hostname_resolving_to_private_ip_is_rejected(config, transport, monkeypatch):
    monkeypatch.setattr("xingya.providers.socket.getaddrinfo", lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.1.2.3", 443))])
    with pytest.raises(GenerationError, match="私有网络"):
        normalize_media_url("https://test-result.oss-cn-beijing.aliyuncs.com/file.mp3")
    assert not transport["calls"]


def test_media_redirect_is_not_followed(config, transport):
    transport["handler"] = lambda request: httpx.Response(200, json=audio_response()) if request.method == "POST" else httpx.Response(302, headers={"location": "http://127.0.0.1/private"})
    with pytest.raises(GenerationError, match="下载失败"):
        provider(config).audio("你好")
    assert [r.method for r in transport["calls"]] == ["POST", "GET"]


def test_retry_is_bounded_and_authentication_error_is_sanitized(config, transport):
    count = [0]

    def handle(request):
        count[0] += 1
        return httpx.Response(429, json={"message": "fake-audio-key"}) if count[0] < 3 else httpx.Response(401, json={"message": "fake-audio-key"})

    transport["handler"] = handle
    adapter = provider(config)
    with pytest.raises(GenerationError, match="认证失败") as error:
        adapter.audio("你好")
    assert "fake-" not in str(error.value) and adapter.api_calls == 3 and transport["sleeps"] == [0.5, 1.0]


def test_openai_media_paths_and_voice_instructions_remain_compatible(config, transport):
    def handle(request):
        if request.url.path.endswith("images/generations"):
            return httpx.Response(200, json={"data": [{"b64_json": base64.b64encode(png()).decode()}]})
        return httpx.Response(200, content=b"ID3fixture")

    transport["handler"] = handle
    adapter = provider(replace(config, image_provider="openai", tts_provider="openai", image_model="gpt-image-1", tts_model="gpt-4o-mini-tts", image_size="1024x1024", tts_voice="coral"))
    adapter.image("forest", [], "watercolor")
    adapter.audio("你好", "缓慢一点")
    image, audio = [json.loads(r.content) for r in transport["calls"]]
    assert image["size"] == "1024x1024" and image["n"] == 1
    assert audio["response_format"] == "mp3" and audio["voice"] == "coral" and "缓慢一点" in audio["instructions"]
