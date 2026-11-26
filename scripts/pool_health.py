"""Probe every model in pool.yaml and record per-(provider,model) health.

    python scripts/pool_health.py            # probe, write state/pool_health.json
    python scripts/pool_health.py --quiet    # same, print nothing unless something changed

Why per model: measured 2026-11-26 — nvidia refused nemotron-3-ultra with 429 while
mistral-large on the same key answered 200 in 0.4s, and google refused gemini-3-flash-preview
while gemini-3.5-flash-lite answered in 0.5s. A provider-level check would have called all
three of those dead. The cooldown ladder (5/15/30/60 min) mirrors the board quota guard so
there is one backoff idiom on this machine, not two.

pool_sync.py reads this file and demotes cooling models behind healthy ones.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from pool_sync import read_pool  # noqa: E402

H = os.path.dirname(HERE)
OUT = os.path.join(H, "state", "pool_health.json")
COOLDOWN_MIN = (5, 15, 30, 60)

BASE = {
    "kilo-gateway": "https://ai-gateway.kilo.ai/api/v1",
    "google-ai": "https://generativelanguage.googleapis.com/v1beta/openai",
    "nvidia-nim": "https://integrate.api.nvidia.com/v1",
    "orca-router": "https://api.orcarouter.ai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "cloudflare-ai": None,  # resolved from the account id below
    "local-llama": "http://127.0.0.1:8080/v1",
}
KEYVAR = {
    "kilo-gateway": "KILO_API_KEY",
    "google-ai": "GOOGLE_AI_API_KEY",
    "nvidia-nim": "NVIDIA_API_KEY",
    "orca-router": "ORCA_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "cloudflare-ai": "CLOUDFLARE_API_TOKEN",
    "local-llama": "",
}


def load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    path = os.path.join(H, ".env")
    if not os.path.exists(path):
        return env
    for line in open(path, encoding="utf-8", errors="ignore"):
        line = line.strip()
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    for alt in ("CLOUDFLARE_AI_TOKEN", "CF_API_TOKEN"):
        if alt in env and not env.get("CLOUDFLARE_API_TOKEN"):
            env["CLOUDFLARE_API_TOKEN"] = env[alt]
    return env


def probe(base: str, key: str, model: str, timeout: int = 60):
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": "ok"}],
                       "max_tokens": 4}).encode()
    hdr = {"Content-Type": "application/json"}
    if key:
        hdr["Authorization"] = "Bearer " + key
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=body,
                                 headers=hdr, method="POST")
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            r.read()
            return True, round(time.time() - t0, 2), f"HTTP {r.status}"
    except urllib.error.HTTPError as e:
        return False, round(time.time() - t0, 2), f"HTTP {e.code}"
    except Exception as exc:  # noqa: BLE001
        return False, round(time.time() - t0, 2), f"{type(exc).__name__}"


def main() -> int:
    quiet = "--quiet" in sys.argv
    env = load_env()
    acct = env.get("CLOUDFLARE_ACCOUNT_ID") or "044e1c5428f928e05f1836c65699ce40"
    BASE["cloudflare-ai"] = f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/v1"

    prev: dict[str, dict] = {}
    if os.path.exists(OUT):
        try:
            prev = json.load(open(OUT, encoding="utf-8")).get("models") or {}
        except Exception:
            prev = {}

    models: dict[str, dict] = {}
    rows = []
    for it in read_pool():
        prov, model = it["provider"], it["model"]
        key = f"{prov}|{model}"
        base = it.get("base_url") or BASE.get(prov)
        if not base:
            continue
        ok, secs, why = probe(base, env.get(KEYVAR.get(prov, ""), ""), model)
        old = prev.get(key) or {}
        fails = 0 if ok else int(old.get("fails") or 0) + 1
        cooldown_until = 0.0
        if not ok and fails:
            minutes = COOLDOWN_MIN[min(fails - 1, len(COOLDOWN_MIN) - 1)]
            cooldown_until = time.time() + minutes * 60
        models[key] = {
            "provider": prov,
            "model": model,
            "ok": ok,
            "latency_s": secs,
            "detail": why,
            "fails": fails,
            "checked_at": time.time(),
            "cooldown_until": cooldown_until,
        }
        rows.append((prov, model, ok, secs, why, minutes if not ok else 0))

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    payload = {"generated_at": time.time(), "models": models}
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=1)
    os.replace(tmp, OUT)

    changed = any(
        (prev.get(f"{p}|{m}", {}).get("ok") != ok) for p, m, ok, _, _, _ in rows
    )
    if quiet and not changed:
        return 0
    for prov, model, ok, secs, why, cool in rows:
        tag = "OK  " if ok else f"DOWN({cool}m)"
        print(f"{tag} {prov:14} {model:46} {why:12} {secs}s")
    good = sum(1 for r in rows if r[2])
    print(f"\n{good}/{len(rows)} models answering — wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
