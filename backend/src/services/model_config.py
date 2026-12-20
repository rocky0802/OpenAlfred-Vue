"""Encrypted, database-backed model configuration for the web settings page."""

import json
import sqlite3
from typing import Any

from core.config import config
from db.settings import get_setting, set_setting
from utils.crypto import decrypt_password, encrypt_password
from utils.logger import get_logger

logger = get_logger("model-config")
SETTING_KEY = "model_provider_config"
PROVIDERS = {
    "openai": {"label": "OpenAI", "model_attr": "CLOUD_CHAT_MODEL", "key_attr": "OPENAI_API_KEY", "base_url_attr": "OPENAI_BASE_URL"},
    "deepseek": {"label": "DeepSeek", "model_attr": "DEEPSEEK_FLASH_MODEL", "key_attr": "DEEPSEEK_API_KEY", "base_url_attr": "DEEPSEEK_BASE_URL"},
    "gemini": {"label": "Google Gemini", "model_attr": "GEMINI_CHAT_MODEL", "key_attr": "GOOGLE_API_KEY"},
    "cerebras": {"label": "Cerebras", "model_attr": "CEREBRAS_CHAT_MODEL", "key_attr": "CEREBRAS_API_KEY", "base_url_attr": "CEREBRAS_BASE_URL"},
    "mimo": {"label": "小米 MiMo", "model_attr": "MIMO_CHAT_MODEL", "key_attr": "MIMO_API_KEY", "base_url_attr": "MIMO_BASE_URL"},
    "ollama": {"label": "Ollama 本地模型", "model_attr": "LOCAL_MODEL_NAME", "base_url_attr": "OLLAMA_BASE_URL"},
}
MODEL_IDS = {"openai": "gpt-cloud", "deepseek": "deepseek", "gemini": "gemini", "cerebras": "cerebras", "mimo": "mimo", "ollama": "gemma-local"}

def _read_raw() -> dict[str, dict[str, str]]:
    try:
        with sqlite3.connect(str(config.DB_PATH), timeout=2) as db:
            row = db.execute("SELECT value FROM settings WHERE key = ?", (SETTING_KEY,)).fetchone()
        if not row:
            return {}
        value = json.loads(decrypt_password(row[0]))
        return value if isinstance(value, dict) else {}
    except Exception:
        return {}

async def read_config() -> dict[str, dict[str, str]]:
    stored = await get_setting(SETTING_KEY, "")
    if not stored:
        return {}
    try:
        value = json.loads(decrypt_password(stored))
        return value if isinstance(value, dict) else {}
    except Exception as exc:
        logger.warning("Stored model configuration could not be decrypted: %s", exc)
        return {}

async def write_config(value: dict[str, dict[str, str]]) -> None:
    await set_setting(SETTING_KEY, encrypt_password(json.dumps(value, ensure_ascii=False)))

def _env(provider: str, field: str) -> str:
    definition = PROVIDERS[provider]
    if field == "model":
        return str(getattr(config, definition["model_attr"], ""))
    if field == "api_key":
        attr = definition.get("key_attr")
        return str(getattr(config, attr, "")) if attr else ""
    attr = definition.get("base_url_attr")
    return str(getattr(config, attr, "")) if attr else str(definition.get("base_url", ""))

def apply_config(value: dict[str, dict[str, str]] | None = None) -> str:
    saved = value if value is not None else _read_raw()
    parts: list[str] = []
    active_models: list[str] = []
    for provider, definition in PROVIDERS.items():
        row = saved.get(provider, {}) if isinstance(saved.get(provider, {}), dict) else {}
        model = str(row.get("model") or _env(provider, "model"))
        api_key = str(row.get("api_key") or _env(provider, "api_key"))
        base_url = str(row.get("base_url") or _env(provider, "base_url"))
        setattr(config, definition["model_attr"], model)
        if definition.get("key_attr"):
            setattr(config, definition["key_attr"], api_key)
        if definition.get("base_url_attr"):
            setattr(config, definition["base_url_attr"], base_url)
        if api_key or provider == "ollama" and model:
            active_models.append(MODEL_IDS[provider])
        parts.extend([provider, model, api_key, base_url])
    if saved and active_models:
        selected = getattr(config, "MEMORY_MODEL_SELECTION", "")
        if selected not in active_models:
            config.MEMORY_MODEL_SELECTION = active_models[0]
        summary = getattr(config, "CONTEXT_SUMMARY_MODEL", "")
        if summary not in active_models:
            config.CONTEXT_SUMMARY_MODEL = active_models[0]
    return "\x1f".join(parts)

def public_config(value: dict[str, dict[str, str]]) -> dict[str, Any]:
    providers = []
    for provider, definition in PROVIDERS.items():
        row = value.get(provider, {}) if isinstance(value.get(provider, {}), dict) else {}
        key = row.get("api_key") or _env(provider, "api_key")
        providers.append({
            "id": provider, "label": definition["label"],
            "configured": bool(key) or provider == "ollama" and bool(row.get("model")),
            "model": row.get("model") or _env(provider, "model"),
            "base_url": row.get("base_url") or _env(provider, "base_url"),
            "has_api_key": bool(key), "requires_api_key": bool(definition.get("key_attr")),
        })
    return {"providers": providers}
