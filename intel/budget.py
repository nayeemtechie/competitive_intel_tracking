"""Per-run, fail-closed estimated budget ledger at the HTTP attempt boundary."""
import json
import math
import os
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class BudgetExhausted(RuntimeError):
    def __init__(self, reason):
        super().__init__(reason)
        self.safe_detail = {"budget_reason": reason}

def number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError("Budget values must be finite nonnegative numbers")
    return value

def load_policy(path=None):
    policy = json.loads(Path(path or os.getenv("API_BUDGET_CONFIG") or ROOT / "config/cost_governance.json").read_text())
    for key, cast in (("max_total_tokens", int), ("max_estimated_cost_usd", float), ("max_api_calls_per_vendor", int)):
        env = os.getenv("API_" + key.upper())
        if env not in (None, ""):
            policy[key] = cast(env)
    if os.getenv("API_RATES_USD_JSON"):
        policy["rates_usd"].update(json.loads(os.environ["API_RATES_USD_JSON"]))
    return policy

def tokens(usage):
    if not isinstance(usage, dict):
        return None
    inp = usage.get("input_tokens", usage.get("prompt_tokens"))
    out = usage.get("output_tokens", usage.get("completion_tokens"))
    if type(inp) is int and type(out) is int and min(inp, out) >= 0:
        # Anthropic reports cache reads/writes separately. Charge full input rate.
        inp += sum(max(0, usage.get(k, 0) or 0) for k in ("cache_read_input_tokens", "cache_creation_input_tokens"))
        return inp, out
    return None

class Budget:
    def __init__(self, policy):
        self.policy = policy
        for k in ("max_total_tokens", "max_estimated_cost_usd", "max_api_calls_per_vendor",
                  "max_web_tool_calls_per_request", "search_context_tokens_per_call"):
            number(policy[k])
            if k != "max_estimated_cost_usd" and type(policy[k]) is not int:
                raise ValueError("Token/call limits must be integers")
        if not policy["max_web_tool_calls_per_request"]:
            raise ValueError("Web tool cap must be positive")
        for rate in policy["rates_usd"].values():
            for k in ("input_per_million", "output_per_million", "web_tool_call"):
                number(rate[k])
        for limit in policy.get("vendor_overrides", {}).values():
            if type(limit) is not int:
                raise ValueError("Vendor overrides must be integer call limits")
            number(limit)
        self.total_tokens = 0
        self.cost = 0.0
        self.calls = defaultdict(int)
        self.events = []
        self.providers = defaultdict(lambda: {"attempts": 0, "input_tokens": 0, "output_tokens": 0,
                                               "web_tool_calls": 0, "estimated_cost_usd": 0.0, "estimated_usage_attempts": 0})

    def reserve(self, provider, vendor, kind, payload):
        model = payload["model"]
        key = provider + "/" + model
        rate = self.policy["rates_usd"].get(key)
        web = self.policy["max_web_tool_calls_per_request"] if kind.startswith("search") else 0
        # UTF-8 bytes + framing is deliberately conservative; includes schema.
        inp = len(json.dumps(payload, ensure_ascii=False).encode()) + 128 + web * self.policy["search_context_tokens_per_call"]
        out = payload.get("max_output_tokens", payload.get("max_completion_tokens", payload.get("max_tokens")))
        limit = self.policy.get("vendor_overrides", {}).get(vendor, self.policy["max_api_calls_per_vendor"])
        reason = None
        if not rate: reason = "missing_model_rate"
        elif self.calls[vendor] >= limit: reason = "vendor_call_limit"
        elif self.total_tokens >= self.policy["max_total_tokens"] or self.total_tokens + inp + out > self.policy["max_total_tokens"]: reason = "token_budget"
        elif self.cost >= self.policy["max_estimated_cost_usd"] or self.cost + self.price(rate, inp, out, web) > self.policy["max_estimated_cost_usd"]: reason = "estimated_cost_limit"
        if reason:
            self.events.append({"provider":provider,"model":model,"vendor":vendor,"kind":kind,"status":"blocked","budget_reason":reason})
            raise BudgetExhausted(reason)
        self.calls[vendor] += 1
        return key, rate, inp, out, web

    @staticmethod
    def price(rate, inp, out, web):
        return (inp * rate["input_per_million"] + out * rate["output_per_million"]) / 1_000_000 + web * rate["web_tool_call"]

    def settle(self, reservation, usage=None, web_calls=None):
        key, rate, inp, out, web = reservation
        reported = tokens(usage)
        estimated = reported is None
        if reported is not None:
            inp, out = reported
            web = web_calls if web_calls is not None else web
        cost = self.price(rate, inp, out, web)
        self.total_tokens += inp + out
        self.cost += cost
        row = self.providers[key]
        for k, v in {"attempts":1,"input_tokens":inp,"output_tokens":out,"web_tool_calls":web,
                     "estimated_cost_usd":cost,"estimated_usage_attempts":int(estimated)}.items():
            row[k] += v
        return {"input_tokens":inp,"output_tokens":out,"billable_web_tool_calls_estimate":web,"estimated_cost_usd":cost,"usage_estimated":estimated}

    def report(self):
        return {"limits":{k:v for k,v in self.policy.items() if k != "rates_usd"},
                "rates_usd":self.policy["rates_usd"],"total_tokens":self.total_tokens,
                "estimated_cost_usd":self.cost,"calls_by_vendor":dict(self.calls),
                "providers":dict(self.providers),"blocked_calls":self.events,
                "status":"partial" if self.events or self.total_tokens>self.policy["max_total_tokens"] or self.cost>self.policy["max_estimated_cost_usd"] else "within_budget"}
