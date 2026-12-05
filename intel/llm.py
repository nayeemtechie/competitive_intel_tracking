"""Configurable OpenAI-compatible and Anthropic HTTP adapters."""
import json
import os
import time
from urllib.error import HTTPError, URLError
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
    data = request_json(config["base_url"]+path,payload,headers,config["timeout_seconds"],config.get("usage_log"),"analysis")
    if provider == "anthropic":
        return "".join(x["text"] for x in data["content"] if x["type"]=="text")
    return data["choices"][0]["message"]["content"]

def request_json(url,payload,headers,timeout,usage=None,kind="analysis"):
    for attempt in range(3):
        req=Request(url,data=json.dumps(payload).encode(),headers={**headers,"Content-Type":"application/json"},method="POST")
        try:
            with urlopen(req,timeout=timeout) as response: data=json.load(response)
            if usage is not None:
                usage.append({"kind":kind,"model":payload.get("model"),"status":"ok","usage":data.get("usage",{}),
                              "web_tool_calls":sum(x.get("type")=="web_search_call" for x in data.get("output",[]))})
            return data
        except HTTPError as exc:
            code=None
            try: code=json.loads(exc.read(16384)).get("error",{}).get("code")
            except Exception: pass
            if usage is not None: usage.append({"kind":kind,"status":"error","http_status":exc.code,
                                                "error_code":code if code in ("insufficient_quota","rate_limit_exceeded") else None})
            if code=="insufficient_quota" or exc.code not in (429,500,502,503,504) or attempt==2: raise
            retry=exc.headers.get("Retry-After","")
            time.sleep(min(30,max(2**attempt,int(retry) if retry.isdigit() else 0)))
        except (URLError,TimeoutError):
            if usage is not None: usage.append({"kind":kind,"status":"network_error"})
            if attempt==2: raise
            time.sleep(2**attempt)
