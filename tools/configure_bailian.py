"""Offline configuration helper. Never imports the application or sends requests.

Importing this module does not read configuration. init uses exclusive creation;
check can inspect an explicitly selected project and synthetic environment in tests.
"""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import re
from typing import Mapping
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
STAGES = ("text", "image", "audio")
PREFIX = {"text": "TEXT", "image": "IMAGE", "audio": "TTS"}
MODELS = {
    "bailian": {"text": "qwen3.7-plus", "image": "wan2.7-image-pro", "audio": "qwen-audio-3.1-tts-plus"},
    "openai": {"text": "gpt-4o-mini", "image": "gpt-image-1", "audio": "gpt-4o-mini-tts"},
}
REGIONS = {"cn-beijing", "ap-southeast-1"}
SECRET_FIELDS = ("DASHSCOPE_API_KEY", "OPENAI_API_KEY", "TEXT_API_KEY", "IMAGE_API_KEY", "TTS_API_KEY")


def read_env(path: Path) -> dict[str, str]:
    """Read only the caller-selected file; do not search parents or other secrets."""
    result = {}
    if not path.exists():
        return result
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        result[name.strip()] = value
    return result


def initialize(project_dir: Path) -> bool:
    """Return True only if this call created .env; existing bytes are untouched."""
    target = Path(project_dir) / ".env"
    if target.exists() or target.is_symlink():
        return False
    template = Path(project_dir) / ".env.bailian.example"
    content = template.read_bytes()
    try:
        descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return False
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(content)
    return True


def valid_base(value: str) -> bool:
    try:
        url = urlsplit(value)
        _ = url.port
        return (url.scheme in {"http", "https"} and bool(url.hostname)
                and not any((url.username, url.password, url.query, url.fragment)))
    except (TypeError, ValueError):
        return False


def placeholder(value: str) -> bool:
    normalized = value.strip().lower()
    return (normalized in {"your-api-key", "your_api_key", "your-key", "sk-xxx", "sk-your-api-key", "..."}
            or normalized.startswith(("<", "替换为", "填写真实", "请填写", "your_", "your-")))


def _safe_label(value: str, secrets: list[str]) -> str:
    # Only public identifiers are displayed; a secret accidentally pasted into a
    # model field is still redacted. Invalid raw values are never echoed.
    if any(secret and secret in value for secret in secrets):
        return "[已隐藏敏感值]"
    return value if re.fullmatch(r"[A-Za-z0-9_.:/+\-]{1,120}", value) else "[标识格式需核对]"


def inspect_configuration(project_dir: Path, environment: Mapping[str, str] | None = None) -> dict:
    """Static field readiness, not authentication, availability or billing status.

    The CLI follows the application's environment-over-file precedence. Tests
    supply environment={} and a temporary project; no real .env is read there.
    """
    values = {**read_env(Path(project_dir) / ".env"), **(os.environ if environment is None else environment)}
    secrets = [value.strip() for field in SECRET_FIELDS if (value := values.get(field, "")) and value.strip()]
    requested_mode = values.get("XINGYA_MODE", "auto").strip().lower()
    errors = []
    if requested_mode not in {"auto", "demo", "live"}:
        errors.append("XINGYA_MODE")
        requested_mode = "auto"
    region = values.get("BAILIAN_REGION", "cn-beijing").strip() or "cn-beijing"
    workspace = values.get("BAILIAN_WORKSPACE_ID", "").strip()
    if region not in REGIONS:
        errors.append("BAILIAN_REGION")
    if workspace and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,127}", workspace):
        errors.append("BAILIAN_WORKSPACE_ID")
    for field, default, lower, upper in (
        ("API_TIMEOUT_SECONDS", "90", 1, 600),
        ("API_CACHE_TTL_SECONDS", "86400", 0, 604800),
        ("TTS_RATE", "1.0", 0.5, 2.0),
    ):
        try:
            number = float(values.get(field, default))
            valid = math.isfinite(number) and lower <= number <= upper
        except (TypeError, ValueError, OverflowError):
            valid = False
        if not valid:
            errors.append(field)
    reference = values.get("IMAGE_CHARACTER_REFERENCE", values.get("CHARACTER_REFERENCE_ENABLED", "false")).strip().lower()
    if reference not in {"true", "false", "1", "0", "yes", "no", "on", "off"}:
        errors.append("IMAGE_CHARACTER_REFERENCE")
    image_provider = values.get("IMAGE_PROVIDER", "openai").strip().lower() or "openai"
    size = values.get("IMAGE_SIZE", "1K" if image_provider == "bailian" else "1024x1024").strip()
    if not size or len(size) > 30 or (image_provider == "bailian" and size not in {"1K", "2K", "4K"}):
        errors.append("IMAGE_SIZE")
    hints = []
    if image_provider == "bailian" and size == "4K" and reference in {"true", "1", "yes", "on"}:
        errors.append("IMAGE_SIZE")
        hints.append("百炼角色参考模式最高支持2K；请核对IMAGE_SIZE与IMAGE_CHARACTER_REFERENCE。")
    capabilities = {}
    keys = {}
    for stage in STAGES:
        prefix = PREFIX[stage]
        provider = values.get(prefix + "_PROVIDER", "openai").strip().lower() or "openai"
        model = values.get(prefix + "_MODEL", "").strip() or MODELS.get(provider, MODELS["openai"])[stage]
        missing = []
        if provider not in MODELS:
            missing.append(prefix + "_PROVIDER")
            errors.append(prefix + "_PROVIDER")
        key_name = prefix + "_API_KEY"
        inherited_name = "DASHSCOPE_API_KEY" if provider == "bailian" else "OPENAI_API_KEY"
        explicitly_disabled = key_name in values and not values[key_name].strip()
        key = values.get(key_name, values.get(inherited_name, "")).strip()
        keys[stage] = key
        if not key or placeholder(key):
            missing.append(key_name if key_name in values else inherited_name)
        if key and placeholder(key):
            errors.append(key_name if key_name in values else inherited_name)
        if provider == "bailian":
            if region not in REGIONS:
                missing.append("BAILIAN_REGION")
            base_name = prefix + "_BASE_URL"
            base = values.get(base_name, "").strip().rstrip("/")
            if workspace and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,127}", workspace):
                missing.append("BAILIAN_WORKSPACE_ID")
            if base:
                if not valid_base(base):
                    missing.append(base_name)
                    errors.append(base_name)
            elif not workspace:
                missing.append("BAILIAN_WORKSPACE_ID")
                if key:
                    errors.append("BAILIAN_WORKSPACE_ID")
        else:
            explicit = values.get(prefix + "_BASE_URL", "").strip().rstrip("/")
            base_name = prefix + "_BASE_URL" if explicit else "OPENAI_BASE_URL"
            base = explicit or values.get("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
            if not valid_base(base):
                missing.append(base_name)
                errors.append(base_name)
        capabilities[stage] = {
            "provider": _safe_label(provider, secrets), "model": _safe_label(model, secrets),
            "configured": not missing, "active": False,
            "disabled_explicitly": explicitly_disabled, "missing": list(dict.fromkeys(missing)),
        }
    # Match Settings' nonempty text-key mode selection. Invalid placeholders are
    # fatal errors rather than a misleading promise that auto will stay in demo.
    mode = "live" if (requested_mode == "live" or requested_mode == "auto" and keys["text"]) else "demo"
    if requested_mode == "live" and not capabilities["text"]["configured"]:
        errors.append("TEXT_API_KEY")
    for capability in capabilities.values():
        capability["active"] = capability["configured"] and mode == "live" and not errors
    return {"mode": mode, **capabilities, "configuration_errors": list(dict.fromkeys(errors)),
            "configuration_hints": hints,
            "online_validation": "not_performed", "network_requests": 0}


def print_status(status: dict) -> None:
    print("运行模式：" + status["mode"] + "（仅静态配置检查）")
    labels = {"text": "文本", "image": "图像", "audio": "配音"}
    for stage in STAGES:
        item = status[stage]
        condition = "已显式停用" if item["disabled_explicitly"] else "配置已填" if item["configured"] else "缺少配置"
        print(f"{labels[stage]}：provider={item['provider']}；model={item['model']}；{condition}；active={'是' if item['active'] else '否'}")
        if item["missing"]:
            print("  缺少或需核对：" + "、".join(item["missing"]))
    if status["configuration_errors"]:
        print("启动前需修正：" + "、".join(status["configuration_errors"]))
    elif status["mode"] == "demo":
        print("本地演示可用；尚未在线验收。")
    else:
        print("配置字段已准备；模型权限、余额和实际效果尚未在线验收。")
    for hint in status["configuration_hints"]:
        print(hint)
    print("本检查没有网络请求，也没有付费模型调用；密钥不在输出中显示。")


def main(argv=None, *, environment: Mapping[str, str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="百炼配置初始化与离线预检，不调用模型。")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (("init", "仅在.env不存在时从百炼模板创建"), ("check", "离线查看供应商、模型、能力及缺少项")):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("--project-dir", type=Path, default=ROOT)
        if name == "check":
            command.add_argument("--json", action="store_true", help="输出不含密钥的JSON")
    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            created = initialize(args.project_dir)
            print("已创建.env；请在本机填写真实密钥和业务空间后重启。" if created else "已有.env已保留，未读取或覆盖其内容。")
            return 0
        status = inspect_configuration(args.project_dir, environment)
        if args.json:
            print(json.dumps(status, ensure_ascii=False, indent=2))
        else:
            print_status(status)
        return 2 if status["configuration_errors"] else 0
    except (OSError, UnicodeError):
        print("配置文件无法读取或创建，请检查模板是否存在、文件权限及UTF-8编码。")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
