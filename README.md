# hermes-free-pool

A free-model failover pool for a fleet of [Hermes](https://hermes-agent.nousresearch.com) worker
profiles: **one pool definition, one chain per profile, ordered by measured health.**

Built because a fleet of six workers all starting on the same model manufactures the 429s it then
blames on the providers. Cost: $0 — every leg here is a free tier or a local GGUF.

## The measurement that started it

Rate limits are **per model**, not per provider. Same key, same provider, seconds apart:

```
nvidia-nim
  nvidia/nemotron-3-ultra-550b-a55b   429  0.1s   <-- the one leg our old pool used
  mistralai/mistral-large-4-1t-a52b   200  0.4s
  moonshotai/kimi-k3.1-pro            200 35.3s
  z-ai/glm-5.3-flash                  200 32.8s

google-ai
  gemini-3-flash-preview              429  0.2s   <-- the only leg we used
  gemini-3.5-flash-lite               200  0.5s
  gemini-3.1-flash-lite               200  0.5s

kilo-gateway
  kilo-auto/free                      200  0.7s
  nvidia/nemotron-3.5-lightning:free  200  0.4s
  inclusionai/ling-3.2-flash:free     429  0.4s   <-- our second leg
```

Three of five "dead providers" were never dead — the chain was dying at the single model we had
picked for it.

**Exceptions, per ACCOUNT (cannot be spread):** orca-router's free tier, cloudflare-ai
(10k neurons/day). Keep those last; they are bonus capacity, never a backbone.

## What this gets you

| file | job |
|---|---|
| `pool.yaml` | the pool: one entry per (provider, model), with `tier`, `family`, optional `lanes:` |
| `scripts/pool_health.py` | probes **every model**, writes `state/pool_health.json` + cooldown stamps |
| `scripts/pool_sync.py` | composes a chain **per profile** and writes each `fallback_model:` block |
| `scripts/pool_refresh.sh` | probe + re-sync, for cron; silent unless the pool's shape changed |
| `examples/` | a board-cron wrapper with the pause guard, and a job config |

## Install

1. Copy `pool.yaml` to your Hermes home, and the three scripts to `scripts/`.
2. Edit `pool.yaml` — model ids are whatever *your* providers currently serve. Verify with:

   ```bash
   python scripts/pool_health.py            # probe all, print a table
   ```

3. Dry-run the sync, read the per-profile chains:

   ```bash
   python scripts/pool_sync.py --dry-run
   ```

4. Apply, then check for drift at any time:

   ```bash
   python scripts/pool_sync.py
   python scripts/pool_sync.py --check      # 0 drift == what is on disk is what pool.yaml says
   ```

5. Cron every 30 min so "dynamic order" is actually dynamic:

   ```bash
   hermes cron create "30m" --name "Pool health refresh (30m)" \
     --script pool_refresh.sh --no-agent --deliver local
   ```

Without that timer the chains are whatever pool.yaml said the day you ran the sync, and a model
that 429s at 09:00 is still first in line at 15:00.

## How a chain is composed

Per profile, in this order:

1. **Lane → tier order.** `programmer*` = code → strong → fast → last.
   `verifier*` = strong → code → fast → last. `writer*`/`crew*` and `researcher*` = fast → strong →
   code → last. Anything else gets the default order.
2. **Health wins over tier.** Healthy models always precede unknown ones, which precede cooling
   ones. Tier order only breaks ties inside the healthy set.
3. **Rotation, confined to the anchor tier.** The profile starts on a different *healthy* model
   than its peers; the anchor tier is the first tier in its lane order that has a healthy model.
   A programmer therefore still starts on a code model — just not the same one as programmer2.

`lanes:` on a pool entry is an allowlist. Code-capable models are programmer-only on purpose: a
verifier must never grade work produced by the family it would have written itself.

## Two traps, both found by shipping it

**Blind rotation is worse than none.** Rotating the whole chain put a 429'd leg first — the first
hop is the one that always costs a round trip, so the "fix" made every turn pay for a dead model.
Rotate inside the anchor tier only.

**One shared chain stamps.** If every profile's first leg is the same model, six concurrent workers
open six requests at it and one wins. Compose per profile, or you are generating the throttling.

## Providers — how keys are read

`pool_health.py` reads `<HERMES_HOME>/.env` and uses:

```
kilo-gateway  KILO_API_KEY            google-ai     GOOGLE_AI_API_KEY
nvidia-nim    NVIDIA_API_KEY          orca-router   ORCA_API_KEY
openrouter    OPENROUTER_API_KEY      cloudflare-ai CLOUDFLARE_API_TOKEN (+ _ACCOUNT_ID)
local-llama   (none)                  base_url per entry overrides the default
```

Worker profiles do **not** inherit the main `.env` — each `profiles/<name>/.env` needs its own keys,
or the profile dies looking like it has no credentials.

## Licence

MIT. No warranty: these scripts rewrite `fallback_model:` blocks in your config files, so read
`--dry-run` before you run the real thing.

## Guard rails — the checks that catch silent failures

Four failures this setup actually had, each turned into a check rather than a rule to remember:

| check | the failure it catches |
|---|---|
| `hermes_patch.py check` | `hermes update` restores package files and silently removes the dispatcher's hold + verifier guards |
| `crew_brief_guard.py` | a role brief edited in one place only: the worker keeps running the older text |
| `report_contract_tests.py` | a board report that prints the same nothing for *paused*, *empty* and *database broken* |
| `model_ledger.py --worst` | the fleet quietly running on the local fallback while the config claims a free pool |

`guardrails.sh` runs all four and prints only on failure — wire it to a quiet local cron:

```bash
hermes cron create "60m" --name "Guard rails (local checks)" \
  --script guardrails.sh --no-agent --deliver local
```

### The dispatcher patch

`scripts/patches/kanban_hold_guard.patch` adds two guards to the Hermes dispatcher itself:

- **owner hold** — a `.paused` / `.hold.json` marker beside `kanban.db`, or the board named in
  the global hold list, makes every dispatch path a no-op, so a manual `hermes kanban dispatch`
  cannot walk past a pause the gateway tick honours. It prints
  `HELD: board is paused/held by the owner`, because a held board that looks identical to an
  idle board is the same silent-degradation bug wearing a different hat.
- **verifier independence** — a card carrying `producer: <profile>` is never spawned on that
  same profile, so no lane grades work it would have written itself.

Apply with `python scripts/hermes_patch.py apply`, verify with `check`. `guardrails.sh` reports
when either guard is missing, so a package update cannot remove them quietly.

### Role briefs

`examples/briefs/` holds four contract-shaped briefs — coordinator, worker, content, verifier.
They are deliberately short: each line is a rule a real failure produced. The verifier one
carries a `BLOCKER / SHOULD-FIX / NIT` taxonomy where the tag decides the verdict, and the rule
that a green suite is not proof: name the behaviour you observed, and if "nothing configured"
and "it failed" print the same line, that is a blocker.
