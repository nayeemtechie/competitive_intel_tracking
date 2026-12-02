"""Configurable OpenAI-compatible and Anthropic HTTP adapters."""
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]

def settings():
    config = json.loads((ROOT / "config/llm.json").read_text())
    provider = os.getenv("LLM_PROVIDER") or config["provider"]
    defaults = {
        "openai": ("https://api.openai.com/v1", "OPENAI_API_KEY"),
        "anthropic": ("https://api.anthropic.com/v1", "ANTHROPIC_API_KEY"),
        "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY"),
        "compatible": ("", "LLM_API_KEY"),
    }
    if provider not in defaults:
        raise ValueError("Unsupported LLM provider")
    endpoint, secret = defaults[provider]
    model = os.getenv("LLM_MODEL") or (config["model"] if provider == config["provider"] else "")
    base = os.getenv("LLM_BASE_URL") or (config.get("base_url") if provider == config["provider"] else endpoint)
    if not model or not base:
        raise ValueError("Configure LLM_MODEL and, for compatible providers, LLM_BASE_URL")
    parsed = urlsplit(base)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("LLM endpoint must be an HTTPS base URL without credentials")
    key = os.getenv(secret) or os.getenv("LLM_API_KEY")
    if not key:
        raise ValueError("Missing provider API key: " + secret)
    return {**config, "provider":provider,"model":model,"base_url":base.rstrip("/"),"key":key}

def complete(system, prompt, config):
    provider = config["provider"]
    if provider == "anthropic":
        path = "/messages"
        headers = {"x-api-key":config["key"],"anthropic-version":"2023-06-01"}
        payload = {"model":config["model"],"max_tokens":config["max_output_tokens"],"system":system,
                   "messages":[{"role":"user","content":prompt}]}
    else:
        path = "/chat/completions"
        headers = {"Authorization":"Bearer "+config["key"]}
        payload = {"model":config["model"],"max_completion_tokens":config["max_output_tokens"],
                   "messages":[{"role":"system","content":system},{"role":"user","content":prompt}]}
        if provider in ("gemini","compatible"):
            payload["max_tokens"] = payload.pop("max_completion_tokens")
    request = Request(config["base_url"]+path, data=json.dumps(payload).encode(),
                      headers={**headers,"Content-Type":"application/json"},method="POST")
    with urlopen(request,timeout=config["timeout_seconds"]) as response:
        data = json.load(response)
    if provider == "anthropic":
        return "".join(x["text"] for x in data["content"] if x["type"]=="text")
    return data["choices"][0]["message"]["content"]
