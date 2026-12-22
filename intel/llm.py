"""Configurable OpenAI-compatible and Anthropic HTTP adapters."""
import json
import os
import time
from urllib.error import HTTPError, URLError
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
from .budget import Budget, load_policy

ROOT = Path(__file__).resolve().parents[1]

def settings(require_key=True):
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
    if not key and require_key:
        raise ValueError("Missing provider API key: " + secret)
    challenger=os.getenv("QUALIFICATION_CHALLENGER_MODEL") or config.get("qualification_challenger_models",{}).get(provider,{}).get(model) or model
    return {**config, "provider":provider,"model":model,"base_url":base.rstrip("/"),"key":key,"qualification_challenger_model":challenger,"budget":Budget(load_policy())}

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
    schema=config.get("response_schema")
    if schema:
        # OpenAI and Gemini's compatibility API accept response_format.
        # Anthropic native JSON outputs are model-dependent; use its forced tool schema.
        if provider in ("openai","gemini") or (provider=="compatible" and config.get("native_schema",False)):
            payload["response_format"]={"type":"json_schema","json_schema":{"name":"product_findings","strict":True,"schema":schema}}
        elif provider=="anthropic":
            payload["tools"]=[{"name":"product_findings","description":"Return validated product findings","input_schema":schema}]
            payload["tool_choice"]={"type":"tool","name":"product_findings"}
    data = request_json(config["base_url"]+path,payload,headers,config["timeout_seconds"],config.get("usage_log"),config.get("usage_kind","analysis"),budget=config.get("budget"),provider=provider,vendor=config.get("vendor","unassigned"))
    if provider == "anthropic":
        if schema:
            for x in data["content"]:
                if x.get("type")=="tool_use" and x.get("name")=="product_findings": return json.dumps(x["input"])
        return "".join(x["text"] for x in data["content"] if x["type"]=="text")
    return data["choices"][0]["message"]["content"]

def safe_api_error(body):
    # Allowlisted fields only: never log provider messages, headers, keys or echoed input.
    try: err=json.loads(body).get("error",{})
    except (ValueError,AttributeError): err={}
    if not isinstance(err,dict): err={}
    codes={"insufficient_quota","rate_limit_exceeded","invalid_request_error","invalid_value","unsupported_value",
           "unknown_parameter","unsupported_parameter","missing_required_parameter","model_not_found","invalid_api_key",
           "context_length_exceeded","invalid_type","invalid_parameter"}
    params={"model","tools","tools[0]","tools[0].type","tools[0].filters","tools[0].filters.allowed_domains",
            "tool_choice","max_tool_calls","max_output_tokens","include","input","temperature","response_format","response_format.json_schema","tools[0].input_schema"}
    return {"api_error_code":err.get("code") if isinstance(err.get("code"),str) and err["code"] in codes else "unclassified",
            "api_error_type":err.get("type") if isinstance(err.get("type"),str) and err["type"] in codes else "unclassified",
            "api_error_param":err.get("param") if isinstance(err.get("param"),str) and err["param"] in params else None}

def request_json(url,payload,headers,timeout,usage=None,kind="analysis",*,budget=None,provider="openai",vendor="unassigned"):
    if os.getenv("INTEL_OFFLINE") == "1":
        raise RuntimeError("Provider HTTP disabled in offline mode")
    # Count every attempted HTTP request, including retryable failures.
    for attempt in range(3):
        reservation = budget.reserve(provider,vendor,kind,payload) if budget else None
        row={"kind":kind,"provider":provider,"model":payload.get("model"),"vendor":vendor,"attempt":attempt+1,"status":"error"}
        req=Request(url,data=json.dumps(payload).encode(),headers={**headers,"Content-Type":"application/json"},method="POST")
        reported=None; web_calls=None
        try:
            with urlopen(req,timeout=timeout) as response: data=json.load(response)
            reported=data.get("usage",{})
            web_calls=sum(x.get("type")=="web_search_call" for x in data.get("output",[]))
            row.update(status="ok",usage=reported,web_tool_calls=web_calls)
            return data
        except HTTPError as exc:
            detail=safe_api_error(exc.read(16384))
            exc.safe_detail=detail
            code=detail["api_error_code"]
            row.update(status="error",http_status=exc.code,**detail)
            if code=="insufficient_quota" or exc.code not in (429,500,502,503,504) or attempt==2: raise
            retry=exc.headers.get("Retry-After","")
            delay=min(30,max(2**attempt,int(retry) if retry.isdigit() else 0))
        except (URLError,TimeoutError):
            row.update(status="network_error")
            if attempt==2: raise
            delay=2**attempt
        finally:
            if reservation:
                row.update(budget.settle(reservation,reported,web_calls))
            if usage is not None: usage.append(row)
        time.sleep(delay)
