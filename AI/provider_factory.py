import os
import tomllib
from pathlib import Path

from AI.gemini_provider import GeminiProvider
from AI.openai_compatible_provider import OpenAICompatibleProvider
from AI.openai_compatible_vision_provider import OpenAICompatibleVisionProvider


# builds the AI providers listed in ai_providers.toml, so switching or adding an AI
# service means editing that file (or .env), not the code.
#
# The file has three lists, each tried from top to bottom:
#   [[meal_planner]]   text models that write the meal plan
#   [[message_reader]] text models that read a typed one-sentence request (optional;
#                      the meal_planner list is used when it is left out)
#   [[vision]]         image models that find ingredients in a photo
#   [[appliance_lookup]] text models (ideally with web search) that find what an
#                      appliance model can do (optional; message_reader is used
#                      when it is left out)
#
# An entry is skipped when its API key is not set in the environment, so a provider is
# switched on just by adding its key to .env. `backup_key_envs` lists more keys for the
# same service, tried next when one fails (e.g. it hit its rate limit).

SECTIONS = ("meal_planner", "message_reader", "vision", "appliance_lookup")


class ProviderConfigError(ValueError):
    """Raised when ai_providers.toml has a missing or invalid setting."""


def load_provider_config(path) -> dict:
    path = Path(path)
    try:
        with path.open("rb") as file:
            config = tomllib.load(file)
    except FileNotFoundError:
        raise ProviderConfigError(f"AI provider config not found: {path}") from None
    except tomllib.TOMLDecodeError as error:
        raise ProviderConfigError(f"{path.name} is not valid TOML: {error}") from None

    for section in SECTIONS:
        entries = config.get(section, [])
        if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
            raise ProviderConfigError(
                f"'{section}' must be a list of [[{section}]] tables in {path.name}.")
    return config


def build_text_providers(entries, env=None) -> list:
    return [_build(entry, env, _TEXT_BUILDERS, "text")
            for entry in _usable(_with_backup_keys(entries), env)]


def build_vision_providers(entries, env=None) -> list:
    return [_build(entry, env, _VISION_BUILDERS, "vision")
            for entry in _usable(_with_backup_keys(entries), env)]


# ---------- helpers ----------

def _env(env):
    return os.environ if env is None else env


# "Gemini" with backup_key_envs = ["GEMINI_API_KEY_2"] becomes "Gemini", then
# "Gemini (key 2)" with that key; both belong to the service "Gemini"
def _with_backup_keys(entries):
    expanded = []
    for entry in entries or []:
        name = entry.get("name") or entry.get("type") or "provider"
        expanded.append({**entry, "service": name})
        backups = entry.get("backup_key_envs") or []
        if isinstance(backups, str):
            backups = [backups]
        for number, key_name in enumerate(backups, start=2):
            expanded.append({**entry, "name": f"{name} (key {number})",
                             "api_key_env": key_name, "service": name})
    return expanded


# entries that are enabled and have their API key set (local servers need no key)
def _usable(entries, env):
    usable = []
    for entry in entries or []:
        if entry.get("enabled", True) is False:
            continue
        key_name = entry.get("api_key_env")
        if key_name and not _env(env).get(key_name, "").strip():
            continue
        usable.append(entry)
    return usable


def _build(entry, env, builders, kind):
    name = entry.get("name") or entry.get("type") or "provider"
    provider_type = entry.get("type")
    if provider_type not in builders:
        raise ProviderConfigError(
            f"{kind} provider '{name}': type must be one of {', '.join(builders)}, "
            f"not '{provider_type}'.")
    model = _env(env).get(entry.get("model_env", ""), "").strip() or entry.get("model", "")
    if not isinstance(model, str) or not model.strip():
        raise ProviderConfigError(f"{kind} provider '{name}' needs a model.")
    key_name = entry.get("api_key_env")
    # local servers such as Ollama accept any key, but the OpenAI client needs one
    api_key = _env(env).get(key_name, "").strip() if key_name else "not-needed"
    try:
        provider = builders[provider_type](entry, name, model.strip(), api_key)
    except (TypeError, ValueError) as error:
        raise ProviderConfigError(f"{kind} provider '{name}': {error}") from error
    provider.service = entry.get("service", name)
    return provider


def _base_url(entry, name):
    base_url = entry.get("base_url")
    if not isinstance(base_url, str) or not base_url.strip():
        raise ProviderConfigError(f"provider '{name}' needs a base_url.")
    return base_url.strip()


def _openai_text(entry, name, model, api_key):
    return OpenAICompatibleProvider(
        model, api_key,
        base_url=_base_url(entry, name),
        name=name,
        api=entry.get("api", "chat"),
        tools=entry.get("tools"),
        json_mode=bool(entry.get("json_mode", False)),
        timeout_seconds=entry.get("timeout_seconds", 60),
        extra_headers=entry.get("headers"),
    )


def _gemini_text(entry, name, model, api_key):
    return GeminiProvider(model, api_key, name=name)


def _openai_vision(entry, name, model, api_key):
    return OpenAICompatibleVisionProvider(
        model, api_key,
        base_url=_base_url(entry, name),
        name=name,
        box_format=entry.get("box_format", "xyxy_1000"),
        attempts=entry.get("attempts", 2),
        timeout_seconds=entry.get("timeout_seconds", 60),
        extra_headers=entry.get("headers"),
    )


def _gemini_vision(entry, name, model, api_key):
    # imported here so the google-genai settings it reads stay optional for other providers
    from AI.gemini_vision_provider import GeminiVisionProvider
    return GeminiVisionProvider(api_key=api_key, model_name=model,
                                attempts=entry.get("attempts"),
                                timeout_seconds=entry.get("timeout_seconds"))


_TEXT_BUILDERS = {"openai": _openai_text, "gemini": _gemini_text}
_VISION_BUILDERS = {"openai": _openai_vision, "gemini": _gemini_vision}
