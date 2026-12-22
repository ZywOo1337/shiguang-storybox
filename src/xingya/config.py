"""Configuration is read once when an application instance is created."""
from dataclasses import dataclass, field
import math
from pathlib import Path
import os
import re
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]


def _dotenv(path: Path) -> dict[str, str]:
    values = {}
    if path.exists():
        for raw in path.read_text(encoding="utf-8-sig").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            values[key.strip()] = value
    return values


@dataclass(frozen=True)
class Settings:
    root: Path
    data_dir: Path
    mode: str
    text_key: str = field(repr=False)
    image_key: str = field(repr=False)
    tts_key: str = field(repr=False)
    text_base: str
    image_base: str
    tts_base: str
    text_model: str
    image_model: str
    tts_model: str
    tts_voice: str
    timeout: float = 90.0
    cache_ttl_seconds: float = 86400.0
    # Appended defaults preserve the original positional Settings constructor.
    text_provider: str = "openai"
    image_provider: str = "openai"
    tts_provider: str = "openai"
    character_reference_enabled: bool = False
    image_size: str = "1024x1024"
    tts_rate: float = 1.0
    tts_instruction: str = ""
    bailian_workspace_id: str = field(default="", repr=False)
    bailian_region: str = "cn-beijing"

    @property
    def integration_status(self) -> dict:
        """Public configuration summary; never includes credentials or URLs."""
        result = {"mode": self.mode}
        for name, prefix, provider, model, key, base in (
            ("text", "TEXT", self.text_provider, self.text_model, self.text_key, self.text_base),
            ("image", "IMAGE", self.image_provider, self.image_model, self.image_key, self.image_base),
            ("audio", "TTS", self.tts_provider, self.tts_model, self.tts_key, self.tts_base),
        ):
            missing = []
            if not key:
                missing.append(prefix + "_API_KEY" if provider == "openai" else "DASHSCOPE_API_KEY")
            if provider == "bailian" and urlsplit(base).hostname == "unconfigured.invalid":
                missing.append("BAILIAN_WORKSPACE_ID")
            configured = not missing
            result[name] = {"provider": provider, "model": model, "configured": configured,
                            "active": configured and self.mode == "live", "missing": missing}
        return result

    @property
    def capabilities(self) -> dict[str, bool]:
        return {name: self.integration_status[name]["active"] for name in ("text", "image", "audio")}

    @classmethod
    def from_env(cls):
        env = {**_dotenv(ROOT / ".env"), **os.environ}
        providers = [env.get(n, "openai").strip().lower() or "openai"
                     for n in ("TEXT_PROVIDER", "IMAGE_PROVIDER", "TTS_PROVIDER")]
        if any(p not in {"openai", "bailian"} for p in providers):
            raise ValueError("TEXT/IMAGE/TTS_PROVIDER 仅支持 openai 或 bailian")
        # Explicit empty per-modality keys disable that modality. A key is never
        # inherited across vendors, even when OPENAI_BASE_URL is set.
        keys = [env.get(n, env.get("DASHSCOPE_API_KEY" if p == "bailian" else "OPENAI_API_KEY", "")).strip()
                for n, p in zip(("TEXT_API_KEY", "IMAGE_API_KEY", "TTS_API_KEY"), providers)]
        workspace = env.get("BAILIAN_WORKSPACE_ID", "").strip()
        region = env.get("BAILIAN_REGION", "cn-beijing").strip() or "cn-beijing"
        if workspace and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,127}", workspace):
            raise ValueError("BAILIAN_WORKSPACE_ID 格式无效")
        if region not in {"cn-beijing", "ap-southeast-1"}:
            raise ValueError("BAILIAN_REGION 仅支持 cn-beijing 或 ap-southeast-1")
        native = f"https://{workspace}.{region}.maas.aliyuncs.com" if workspace else "https://unconfigured.invalid"
        bases = []
        for name, provider, key in zip(("TEXT", "IMAGE", "TTS"), providers, keys):
            explicit = env.get(name + "_BASE_URL", "").strip().rstrip("/")
            if provider == "bailian":
                if key and not workspace and not explicit:
                    raise ValueError(f"百炼 {name} 已配置密钥，但缺少 BAILIAN_WORKSPACE_ID 或 {name}_BASE_URL")
                default = native + ("/compatible-mode/v1" if name == "TEXT" else "/api/v1")
            else:
                default = env.get("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
            bases.append(explicit or default)
        requested = env.get("XINGYA_MODE", "auto").strip().lower()
        if requested not in {"auto", "demo", "live"}:
            raise ValueError("XINGYA_MODE must be auto, demo or live")
        mode = "live" if (requested == "live" or requested == "auto" and keys[0]) else "demo"
        for endpoint in bases:
            parts = urlsplit(endpoint)
            if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
                raise ValueError("API base URLs must be valid http(s) URLs without credentials or query strings")
            try:
                _ = parts.port
            except ValueError:
                raise ValueError("API base URL contains an invalid port") from None
        timeout = float(env.get("API_TIMEOUT_SECONDS", "90"))
        ttl = float(env.get("API_CACHE_TTL_SECONDS", "86400"))
        if not math.isfinite(timeout) or not 1 <= timeout <= 600:
            raise ValueError("API_TIMEOUT_SECONDS must be between 1 and 600")
        if not math.isfinite(ttl) or not 0 <= ttl <= 604800:
            raise ValueError("API_CACHE_TTL_SECONDS must be between 0 and 604800 (0 disables cache)")
        rate = float(env.get("TTS_RATE", "1.0"))
        if not math.isfinite(rate) or not 0.5 <= rate <= 2.0:
            raise ValueError("TTS_RATE must be between 0.5 and 2.0")
        reference = env.get("IMAGE_CHARACTER_REFERENCE", env.get("CHARACTER_REFERENCE_ENABLED", "false")).strip().lower()
        if reference not in {"true", "false", "1", "0", "yes", "no", "on", "off"}:
            raise ValueError("IMAGE_CHARACTER_REFERENCE must be true/false or 1/0")
        size = env.get("IMAGE_SIZE", "1K" if providers[1] == "bailian" else "1024x1024").strip()
        if providers[1] == "bailian" and size not in {"1K", "2K", "4K"}:
            raise ValueError("百炼 IMAGE_SIZE 仅支持 1K、2K 或 4K")
        if providers[1] == "bailian" and size == "4K" and reference in {"true", "1", "yes", "on"}:
            raise ValueError("百炼角色参考图最高支持2K，请将 IMAGE_SIZE 调整为1K或2K")
        if not size or len(size) > 30:
            raise ValueError("IMAGE_SIZE 格式无效")
        defaults = ["qwen3.7-plus" if providers[0] == "bailian" else "gpt-4o-mini",
                    "wan2.7-image-pro" if providers[1] == "bailian" else "gpt-image-1",
                    "qwen-audio-3.1-tts-plus" if providers[2] == "bailian" else "gpt-4o-mini-tts"]
        models = [env.get(n, default).strip() or default for n, default in
                  zip(("TEXT_MODEL", "IMAGE_MODEL", "TTS_MODEL"), defaults)]
        voice = "longanlingxin_v3.1" if providers[2] == "bailian" else "coral"
        data = Path(env.get("XINGYA_DATA_DIR", str(ROOT / "data")))
        data = (data if data.is_absolute() else ROOT / data).resolve()
        return cls(ROOT, data, mode, *keys, *bases, *models,
                   env.get("TTS_VOICE", voice).strip() or voice, timeout, ttl,
                   *providers, reference in {"true", "1", "yes", "on"}, size, rate,
                   env.get("TTS_INSTRUCTION", "").strip(), workspace, region)
