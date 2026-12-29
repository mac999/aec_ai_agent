#!/usr/bin/env python3
"""
Model names, API keys and the calls to hosted models.

Every command that takes a model name accepts three forms:

    qwen3:8b                      the Ollama server at eval.ollama_base_url
    anthropic:claude-opus-5-5     the Claude API
    openai:gpt-5                  the OpenAI API, or any server that speaks it
                                  (providers.openai.base_url)

The prefix is required for a hosted model, so an Ollama tag never leaves the
machine by accident. The same names work in judges.candidates and, for OpenAI,
in eval.embed_model.

Settings live under "providers" in the config, one block per provider. Keys do
not: they are read from the secrets file (default ~/.kcbench/secrets.json),
then from ANTHROPIC_API_KEY / OPENAI_API_KEY.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import threading
from pathlib import Path
from typing import Any, Dict, List, Tuple

from kcbench.common import log

LOG = log("llm")

SECRETS_FILE = "~/.kcbench/secrets.json"
ENV_KEYS = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}

# Used when the config has no "providers" block, or leaves a key out. The
# budget covers the model's reasoning as well as its answer.
SETTINGS_DEFAULTS: Dict[str, Dict[str, Any]] = {
    "anthropic": {"effort": "low", "max_tokens": 8000},
    "openai": {"reasoning_effort": "low", "max_tokens": 8000, "base_url": ""},
}


class DeclinedError(RuntimeError):
    """The model answered, but not with a usable reply: a refusal or a cut-off."""


def split_model(model: str) -> Tuple[str, str]:
    """("anthropic", "claude-opus-5-5"), or ("ollama", tag) for a name without a prefix."""
    head, sep, rest = model.partition(":")
    if sep and rest and head in ENV_KEYS:
        return head, rest
    return "ollama", model


def is_hosted(model: str) -> bool:
    return split_model(model)[0] != "ollama"


# ── keys ──────────────────────────────────────────────────────────────────

def secrets_path(cfg: Dict[str, Any]) -> str:
    return ((cfg.get("providers") or {}).get("secrets_file")
            or (cfg.get("auto_review") or {}).get("secrets_file") or SECRETS_FILE)


def api_key(provider: str, env_key: str, secrets_file: str) -> str | None:
    """The secrets file first, then the environment; None lets the SDK decide."""
    path = Path(os.path.expanduser(secrets_file or ""))
    if secrets_file and path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise SystemExit(f"{path} is not valid JSON: {exc}") from exc
        key = (data or {}).get(f"{provider}_api_key")
        if key:
            return key
    return os.environ.get(env_key) or None


def key_help(provider: str, env_key: str, secrets_file: str) -> str:
    """Where the key is looked for, for the message a key problem stops the run with."""
    path = Path(os.path.expanduser(secrets_file or SECRETS_FILE))
    state = "exists" if path.is_file() else "does not exist yet"
    return (f"The key is read from \"{provider}_api_key\" in {path} ({state}; "
            f"benchmark/secrets.example.json shows the format), "
            f"or from the {env_key} environment variable.")


# ── calls ─────────────────────────────────────────────────────────────────

def provider_settings(cfg: Dict[str, Any], provider: str) -> Dict[str, Any]:
    opts = dict(SETTINGS_DEFAULTS[provider])
    opts.update((cfg.get("providers") or {}).get(provider) or {})
    return {k: v for k, v in opts.items() if not k.startswith("_")}


_CLIENTS: Dict[tuple, Any] = {}
_LOCK = threading.Lock()


def _client(cfg: Dict[str, Any], provider: str) -> Tuple[Any, Any]:
    """The SDK module and one shared client per provider and endpoint."""
    try:
        sdk = __import__(provider)
    except ImportError as exc:
        raise SystemExit(
            f"the '{provider}' package is not installed in the Python that runs the "
            f"benchmark. Install it and run again:\n"
            f"    \"{sys.executable}\" -m pip install {provider}") from exc
    # the HTTP clients log every request at INFO
    for name in ("httpx", "httpx2"):
        logging.getLogger(name).setLevel(logging.WARNING)
    opts = provider_settings(cfg, provider)
    key = api_key(provider, ENV_KEYS[provider], secrets_path(cfg))
    base = opts.get("base_url") or ""
    ident = (provider, key, base)
    with _LOCK:
        if ident not in _CLIENTS:
            kw: Dict[str, Any] = {"timeout": (cfg.get("eval") or {}).get("request_timeout", 600)}
            if key:
                kw["api_key"] = key
            if base:
                kw["base_url"] = base
            try:
                _CLIENTS[ident] = (sdk.Anthropic if provider == "anthropic" else sdk.OpenAI)(**kw)
            except Exception as exc:                          # noqa: BLE001
                raise SystemExit(f"{provider}: {exc}\n" + key_help(
                    provider, ENV_KEYS[provider], secrets_path(cfg))) from exc
        return sdk, _CLIENTS[ident]


def _media_type(b64: str) -> str:
    return "image/png" if b64.startswith("iVBOR") else (
        "image/webp" if b64.startswith("UklGR") else "image/jpeg")


def _stop_on_setup_error(sdk: Any, provider: str, cfg: Dict[str, Any], exc: Exception) -> None:
    """A wrong key, model name or setting fails every item alike, so stop at the first."""
    names = ("AuthenticationError", "PermissionDeniedError", "NotFoundError", "BadRequestError")
    fatal = tuple(getattr(sdk, n) for n in names if hasattr(sdk, n)) + (TypeError,)
    if isinstance(exc, fatal):
        msg = f"{provider}: {exc}"
        if not isinstance(exc, (sdk.NotFoundError, sdk.BadRequestError)):
            msg += "\n" + key_help(provider, ENV_KEYS[provider], secrets_path(cfg))
        raise SystemExit(msg) from exc


def generate(cfg: Dict[str, Any], model: str, prompt: str,
             images: List[str] | None = None) -> str:
    """
    One reply from a hosted model.

    No sampling temperature is sent: current Claude and OpenAI reasoning models
    reject it. Repeated calls still vary, so sampling-based commands work, but a
    repeated run is not identical the way a greedy local one is. No fallback
    model either -- the model named is the one being scored.
    """
    provider, name = split_model(model)
    o = provider_settings(cfg, provider)
    sdk, client = _client(cfg, provider)
    try:
        if provider == "anthropic":
            content: List[Dict[str, Any]] = [
                {"type": "image", "source": {"type": "base64", "media_type": _media_type(i),
                                             "data": i}} for i in images or []]
            content.append({"type": "text", "text": prompt})
            kw: Dict[str, Any] = {"model": name, "max_tokens": int(o["max_tokens"]),
                                  "messages": [{"role": "user", "content": content}]}
            if o.get("effort"):
                kw["output_config"] = {"effort": o["effort"]}
            resp = client.messages.create(**kw)
            if resp.stop_reason in ("refusal", "max_tokens"):
                raise DeclinedError(f"{model} stopped with {resp.stop_reason}")
            return "".join(b.text for b in resp.content if b.type == "text").strip()

        parts: Any = prompt
        if images:
            parts = [{"type": "image_url", "image_url": {
                "url": f"data:{_media_type(i)};base64,{i}"}} for i in images]
            parts.append({"type": "text", "text": prompt})
        kw = {"model": name, "max_completion_tokens": int(o["max_tokens"]),
              "messages": [{"role": "user", "content": parts}]}
        if o.get("reasoning_effort"):
            kw["reasoning_effort"] = o["reasoning_effort"]
        resp = client.chat.completions.create(**kw)
        choice = resp.choices[0]
        if getattr(choice.message, "refusal", None) or choice.finish_reason == "length":
            raise DeclinedError(f"{model} stopped with "
                                f"{choice.message.refusal or choice.finish_reason}")
        return (choice.message.content or "").strip()
    except Exception as exc:
        _stop_on_setup_error(sdk, provider, cfg, exc)
        raise


def embed(cfg: Dict[str, Any], model: str, texts: List[str]) -> List[List[float]]:
    provider, name = split_model(model)
    if provider != "openai":
        raise SystemExit(f"{provider} has no embedding model; use an Ollama tag or openai:<model>")
    sdk, client = _client(cfg, provider)
    try:
        resp = client.embeddings.create(model=name, input=texts)
    except Exception as exc:
        _stop_on_setup_error(sdk, provider, cfg, exc)
        raise
    return [d.embedding for d in sorted(resp.data, key=lambda d: d.index)]


def available_models(cfg: Dict[str, Any], candidates: List[str]) -> List[str]:
    """
    What a panel may be drawn from: the tags the Ollama server has, plus the
    hosted candidates whose key is present. A server that is down contributes
    nothing, so a panel of hosted judges works without one.
    """
    import requests
    out: List[str] = []
    try:
        r = requests.get(f"{cfg['eval']['ollama_base_url']}/api/tags", timeout=30)
        r.raise_for_status()
        out = [m["name"] for m in r.json().get("models", [])]
    except Exception as exc:                                  # noqa: BLE001
        LOG.warning("no Ollama models listed: %s", exc)
    for m in candidates:
        provider, _ = split_model(m)
        if provider != "ollama" and api_key(provider, ENV_KEYS[provider], secrets_path(cfg)):
            out.append(m)
    return out
