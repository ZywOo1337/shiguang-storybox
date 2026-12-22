"""The helper uses temporary config only; never inspect the project's real .env."""
import importlib.util
import json
from pathlib import Path
import socket

import pytest

SPEC = importlib.util.spec_from_file_location("configure_bailian", Path(__file__).resolve().parents[1] / "tools/configure_bailian.py")
helper = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(helper)

BASE = """XINGYA_MODE=auto
TEXT_PROVIDER=bailian
IMAGE_PROVIDER=bailian
TTS_PROVIDER=bailian
BAILIAN_REGION=cn-beijing
BAILIAN_WORKSPACE_ID=
DASHSCOPE_API_KEY=
"""


@pytest.fixture
def project(tmp_path):
    (tmp_path / ".env.bailian.example").write_text(BASE, encoding="utf-8")
    return tmp_path


def config(project, suffix=""):
    (project / ".env").write_text(BASE + suffix, encoding="utf-8")
    return helper.inspect_configuration(project, environment={})


def test_init_creates_only_once_and_preserves_existing_bytes(project):
    assert helper.initialize(project)
    assert (project / ".env").read_text(encoding="utf-8") == BASE
    original = b"opaque existing configuration\xff\x00"
    (project / ".env").write_bytes(original)
    assert helper.initialize(project) is False
    assert (project / ".env").read_bytes() == original


def test_existing_config_is_preserved_even_when_template_missing(project):
    (project / ".env").write_bytes(b"private existing bytes")
    (project / ".env.bailian.example").unlink()
    assert helper.initialize(project) is False
    assert (project / ".env").read_bytes() == b"private existing bytes"


def test_keyless_bailian_template_is_demo_without_false_activation(project):
    result = config(project)
    assert result["mode"] == "demo"
    assert result["configuration_errors"] == []
    assert all(not result[stage]["configured"] and not result[stage]["active"] for stage in helper.STAGES)
    assert result["text"]["model"] == "qwen3.7-plus"
    assert result["image"]["model"] == "wan2.7-image-pro"
    assert result["audio"]["model"] == "qwen-audio-3.1-tts-plus"
    assert result["online_validation"] == "not_performed"


def test_dashscope_inheritance_readies_all_three_without_per_stage_keys(project):
    result = config(project, "DASHSCOPE_API_KEY=synthetic-test-secret\nBAILIAN_WORKSPACE_ID=test-workspace\n")
    assert result["mode"] == "live"
    assert all(result[stage]["configured"] and result[stage]["active"] for stage in helper.STAGES)


def test_explicit_blank_stage_key_disables_only_that_modality(project):
    result = config(project, "DASHSCOPE_API_KEY=synthetic-test-secret\nBAILIAN_WORKSPACE_ID=test-workspace\nIMAGE_API_KEY=\n")
    assert result["mode"] == "live" and result["text"]["active"]
    assert not result["image"]["configured"] and result["image"]["disabled_explicitly"]
    assert result["audio"]["active"]


def test_text_explicitly_disabled_keeps_auto_mode_in_demo(project):
    result = config(project, "DASHSCOPE_API_KEY=synthetic-test-secret\nBAILIAN_WORKSPACE_ID=test-workspace\nTEXT_API_KEY=\n")
    assert result["mode"] == "demo"
    assert not any(result[stage]["active"] for stage in helper.STAGES)


def test_key_without_workspace_reports_missing_config_not_online_success(project):
    result = config(project, "DASHSCOPE_API_KEY=synthetic-test-secret\n")
    assert result["mode"] == "live"
    assert "BAILIAN_WORKSPACE_ID" in result["configuration_errors"]
    assert not result["text"]["configured"]
    assert not any(result[stage]["active"] for stage in helper.STAGES)


def test_independent_nonempty_bases_can_replace_workspace(project):
    suffix = "DASHSCOPE_API_KEY=synthetic-test-secret\n" + "\n".join(
        f"{prefix}_BASE_URL=https://unit-test.invalid/v1" for prefix in ("TEXT", "IMAGE", "TTS"))
    result = config(project, suffix)
    assert result["mode"] == "live"
    assert all(result[stage]["configured"] for stage in helper.STAGES)


def test_blank_base_falls_back_to_workspace_instead_of_disabling_it(project):
    result = config(project, "DASHSCOPE_API_KEY=synthetic-test-secret\nTEXT_BASE_URL=\n")
    assert "BAILIAN_WORKSPACE_ID" in result["text"]["missing"]
    assert "TEXT_BASE_URL" not in result["text"]["missing"]


def test_environment_overrides_dotenv_including_explicit_empty_secret(project):
    config(project, "DASHSCOPE_API_KEY=synthetic-test-secret\nBAILIAN_WORKSPACE_ID=test-workspace\n")
    result = helper.inspect_configuration(project, environment={"DASHSCOPE_API_KEY": ""})
    assert result["mode"] == "demo"


def test_old_openai_configuration_still_has_separate_inheritance(project):
    (project / ".env").write_text("OPENAI_API_KEY=synthetic-openai-secret\nTEXT_MODEL=local-chat-model\n", encoding="utf-8")
    result = helper.inspect_configuration(project, environment={})
    assert result["mode"] == "live"
    assert result["text"]["provider"] == "openai"
    assert result["text"]["model"] == "local-chat-model"
    assert all(result[stage]["configured"] for stage in helper.STAGES)


def test_bailian_never_silently_inherits_openai_credentials(project):
    result = config(project, "OPENAI_API_KEY=synthetic-openai-secret\nBAILIAN_WORKSPACE_ID=test-workspace\n")
    assert not any(result[stage]["configured"] for stage in helper.STAGES)
    assert result["mode"] == "demo"


@pytest.mark.parametrize("bad_field", ["BAILIAN_REGION=unknown-region", "BAILIAN_WORKSPACE_ID=invalid/workspace", "TEXT_BASE_URL=https://host.invalid/v1?secret=synthetic-test-secret"])
def test_invalid_endpoint_fields_are_reported_without_echoing_values(project, bad_field, capsys):
    result = config(project, "DASHSCOPE_API_KEY=synthetic-test-secret\nBAILIAN_WORKSPACE_ID=test-workspace\n" + bad_field + "\n")
    assert result["configuration_errors"]
    helper.print_status(result)
    output = capsys.readouterr().out
    assert "synthetic-test-secret" not in output
    assert "invalid/workspace" not in output
    assert "unknown-region" not in output
    assert "host.invalid" not in output


def test_check_cli_never_sends_network_and_never_displays_keys(project, monkeypatch, capsys):
    config(project, "DASHSCOPE_API_KEY=synthetic-test-secret\nBAILIAN_WORKSPACE_ID=test-workspace\n")
    def prohibited(*args, **kwargs):
        raise AssertionError("No networking is permitted during configuration check")
    monkeypatch.setattr(socket, "socket", prohibited)
    monkeypatch.setattr(socket, "create_connection", prohibited)
    monkeypatch.setattr(socket, "getaddrinfo", prohibited)
    assert helper.main(["check", "--project-dir", str(project), "--json"], environment={}) == 0
    output = capsys.readouterr().out
    assert "synthetic-test-secret" not in output
    assert "test-workspace" not in output
    data = json.loads(output)
    assert data["network_requests"] == 0 and data["online_validation"] == "not_performed"


def test_accidentally_copied_secret_in_model_label_is_redacted(project, capsys):
    result = config(project, "DASHSCOPE_API_KEY=synthetic-test-secret\nBAILIAN_WORKSPACE_ID=test-workspace\nTEXT_MODEL=synthetic-test-secret\n")
    helper.print_status(result)
    assert "synthetic-test-secret" not in capsys.readouterr().out
    assert "已隐藏敏感值" in result["text"]["model"]


def test_placeholder_key_is_not_reported_ready_or_silently_treated_as_demo(project, capsys):
    result = config(project, "DASHSCOPE_API_KEY=your-api-key\nBAILIAN_WORKSPACE_ID=test-workspace\n")
    assert result["mode"] == "live"
    assert not result["text"]["configured"]
    assert result["configuration_errors"] == ["DASHSCOPE_API_KEY"]
    assert helper.main(["check", "--project-dir", str(project)], environment={}) == 2
    output = capsys.readouterr().out
    assert "your-api-key" not in output and "本地演示可用" not in output


def test_forced_live_without_text_returns_actionable_nonzero_status(project, capsys):
    config(project, "XINGYA_MODE=live\n")
    assert helper.main(["check", "--project-dir", str(project)], environment={}) == 2
    output = capsys.readouterr().out
    assert "启动前需修正" in output and "TEXT_API_KEY" in output


def test_broken_file_reports_safe_error_without_dumping_contents(project, capsys):
    (project / ".env").write_bytes(b"synthetic-test-secret\xff")
    assert helper.main(["check", "--project-dir", str(project)], environment={}) == 2
    assert "synthetic-test-secret" not in capsys.readouterr().out


def test_blank_provider_and_region_match_application_defaults(project):
    result = config(project, "TEXT_PROVIDER=\nIMAGE_PROVIDER=\nTTS_PROVIDER=\nBAILIAN_REGION=\nOPENAI_API_KEY=synthetic-openai-secret\n")
    assert result["configuration_errors"] == []
    assert all(result[stage]["provider"] == "openai" and result[stage]["active"] for stage in helper.STAGES)


@pytest.mark.parametrize("field,value", [
    ("API_TIMEOUT_SECONDS", "0.999"), ("API_TIMEOUT_SECONDS", "600.1"),
    ("API_TIMEOUT_SECONDS", "nan"), ("API_TIMEOUT_SECONDS", ""),
    ("API_CACHE_TTL_SECONDS", "-1"), ("API_CACHE_TTL_SECONDS", "604801"),
    ("API_CACHE_TTL_SECONDS", "inf"), ("API_CACHE_TTL_SECONDS", "not-a-number"),
    ("TTS_RATE", "0.49"), ("TTS_RATE", "2.01"), ("TTS_RATE", "-inf"),
    ("IMAGE_CHARACTER_REFERENCE", "maybe"), ("IMAGE_CHARACTER_REFERENCE", ""),
    ("IMAGE_SIZE", "1024x1024"), ("IMAGE_SIZE", ""), ("IMAGE_SIZE", "1k"),
])
def test_invalid_parameter_values_are_fatal_and_not_echoed(project, field, value, capsys):
    result = config(project, "DASHSCOPE_API_KEY=synthetic-test-secret\nBAILIAN_WORKSPACE_ID=test-workspace\n" + f"{field}={value}\n")
    assert result["configuration_errors"] == [field]
    assert not any(result[stage]["active"] for stage in helper.STAGES)
    helper.print_status(result)
    output = capsys.readouterr().out
    assert f"启动前需修正：{field}" in output
    assert "配置字段已准备" not in output


@pytest.mark.parametrize("suffix", [
    "API_TIMEOUT_SECONDS=1\nAPI_CACHE_TTL_SECONDS=0\nTTS_RATE=0.5\nIMAGE_CHARACTER_REFERENCE=off\nIMAGE_SIZE=4K\n",
    "API_TIMEOUT_SECONDS=600\nAPI_CACHE_TTL_SECONDS=604800\nTTS_RATE=2\nIMAGE_CHARACTER_REFERENCE=yes\nIMAGE_SIZE=2K\n",
])
def test_inclusive_numeric_boundaries_and_valid_image_sizes(project, suffix):
    result = config(project, suffix)
    assert result["configuration_errors"] == []


def test_reference_and_4k_conflict_has_static_explanation(project, capsys):
    result = config(project, "IMAGE_CHARACTER_REFERENCE=1\nIMAGE_SIZE=4K\n")
    assert result["configuration_errors"] == ["IMAGE_SIZE"]
    helper.print_status(result)
    assert "角色参考模式最高支持2K" in capsys.readouterr().out


def test_primary_reference_switch_wins_over_legacy_alias(project):
    result = config(project, "CHARACTER_REFERENCE_ENABLED=1\nIMAGE_CHARACTER_REFERENCE=0\nIMAGE_SIZE=4K\n")
    assert result["configuration_errors"] == []
    result = config(project, "CHARACTER_REFERENCE_ENABLED=1\nIMAGE_SIZE=4K\n")
    assert result["configuration_errors"] == ["IMAGE_SIZE"]


def test_empty_openai_base_is_invalid_just_as_in_settings(project):
    (project / ".env").write_text("OPENAI_BASE_URL=\n", encoding="utf-8")
    result = helper.inspect_configuration(project, environment={})
    assert result["configuration_errors"] == ["OPENAI_BASE_URL"]


def test_region_and_workspace_are_validated_even_without_bailian(project):
    (project / ".env").write_text("BAILIAN_REGION=unknown\nBAILIAN_WORKSPACE_ID=bad/workspace\n", encoding="utf-8")
    result = helper.inspect_configuration(project, environment={})
    assert result["configuration_errors"] == ["BAILIAN_REGION", "BAILIAN_WORKSPACE_ID"]
