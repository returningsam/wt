# Model routing, quota selection, mixed reviews, and outcome metrics

Single reference used by `/wt:coordinate`, `/wt:pr`, and `/wt:herd-review`. Resolve models and options from `orchestrator_capabilities` at runtime rather than hardcoding model slugs.

## 1. Roles and dynamic option resolution

Call `orchestrator_capabilities` once per thread before delegating or dispatching. Only pick providers where `canRunChildTask` is `true` and `constraints` is empty.

| Role | Used for | Target tier |
|---|---|---|
| `implementer` | `/wt:coordinate` PR threads and `/wt:pr` implementers | Provider's top coding model, effort = `medium`, `high`, or `xhigh` |
| `reviewer-core` | `herd-review` Lenses 1 and 2, per-subsystem lenses | Provider's mid model at `high` (2-reviewer runs), or top model at `high` (mixed 3+ runs) |
| `reviewer-risk` | `herd-review` risk-flag lenses (auth, migrations, concurrency, public API, money) | Provider's top model, effort = `xhigh` |
| `reviewer-conventions` | `herd-review` Lens 3 standalone, or lone docs/copy/config review | `pi-local` (`ollama/qwen3.5:9b`) for diffs under ~300 lines; else higher-headroom provider's mid model at `medium` |

Before passing `modelSelection.options` or `target.options`, inspect the model's `options` array in `orchestrator_capabilities`:

- Pass `[{id: "effort", value: "<level>"}]` only when the model advertises an `effort` option containing `<level>`.
- If the model advertises `effort` without that exact value (for example `opus-5.5` on `antigravityCli` advertises `low`, `medium`, `high`, `max` without `xhigh`), pick the closest supported value: step up to `max` for risk-flag `xhigh`, otherwise step down.
- If the model advertises no `effort` option (such as `auto`, `default`, or `gemini-flash-next`), omit `options`.

## 2. Provider tiers and model families

Match advertised models by family and tier from `orchestrator_capabilities` (preferring the newest advertised version if slugs advance):

| Provider (`providerInstanceId`) | Family | Top coding model | Mid model | Quota pools |
|---|---|---|---|---|
| `claudeAgent` | `anthropic` | Latest Opus (e.g. `claude-opus-5-5`) or Fable (`claude-fable-5-2`) | Latest Sonnet (e.g. `claude-sonnet-5-5`) | 5h session, 7d weekly, per-model 7d weekly |
| `antigravityCli` | `gemini` | `gemini-4-neon` (pool: `Gemini Teamfood Models`), fallback `auto` (`Gemini Pro Next`) | `hydrogen-l-tf` (`Gemini Flash`) or `gemini-flash-next` (`Gemini Flash Next`) | Separate 20h pools per group |
| `antigravityCli` | `anthropic` | `fable-5.2` or `opus-5.5` (pool: `Third-Party Models`) | (use `claudeAgent` or Gemini mid) | Independent 20h `Third-Party Models` pool |
| `codex` (when enabled) | `openai` | Top Codex coding model | Smaller Codex model | Read from `orchestrator_capabilities` |
| `pi-local` | `local` | Not used for implementation or risk reviews | `ollama/qwen3.5:9b` | Local memory (`memory_pressure -Q` >= 25% free, no active `wt heavy`) |

For `/wt:coordinate` dispatching `/wt:pr` threads, only route to providers that have the `wt` skills installed (currently `claudeAgent` and `antigravityCli`). For `herd-review` reviewers spawned via `delegate_task`, any enabled cloud provider with `canRunChildTask: true` is eligible because the full prompt is passed inline.

## 3. Quota-aware routing

Read `provider.usage.windows[]` from `orchestrator_capabilities` when present. Never scrape Anthropic's `/api/oauth/usage` endpoint directly from a skill.

For any candidate `(provider, model)`:

1. Keep only active applicable windows: `resetsAt` is absent or in the future, `modelIds` (when present) includes `model`, and for `claudeAgent` ignore model-scoped weekly windows (`Weekly · <other model>`) that do not match `model`.
2. Compute `headroom = min(window.leftPercent)` across applicable windows. Note the bottleneck window's `kind` (`session`, `weekly`, `monthly`, `other`) and `windowDurationMins`.
3. Apply these rules:
   - **Hard floor (`headroom <= 15%`).** Do not start a new PR thread or heavy task on this `(provider, model)`. Route to the eligible provider/pool with the highest headroom. If every eligible pool is `<= 15%`, pause and ask the user.
   - **Sticky default with 25-point headroom gap.** Prefer the coordinator's (or session's) own provider while its `headroom >= 30%` and no other eligible provider has at least 25 percentage points more headroom. Otherwise pick the eligible provider/pool with the highest headroom.
   - **Short-window tie-breaker.** When two eligible candidates are within 15 percentage points of each other and both have `>= 30%` left, prefer the one whose bottleneck window is shorter (for example a 20h Antigravity pool or 5h Claude session over a 7d Claude weekly cap).
   - **Intra-provider pool fallback on `antigravityCli`.** Check `Gemini Teamfood Models` (`gemini-4-neon`), `Gemini Pro Next` (`auto`), and `Third-Party Models` (`fable-5.2` / `opus-5.5`) as independent pools before leaving `antigravityCli`.
   - **Pin active PR threads.** Once a PR thread starts, keep all its turns and fix rounds on that same provider to preserve in-thread prompt caching, switching only if it fails on a usage limit.
   - **No usage data.** When `usage` is absent from `orchestrator_capabilities`, silently stay on the coordinator's or session's own provider (`routing_reason: "no_usage_data"`).

## 4. Same-provider defaults for subagents

- **Claude Code:** Use native subagents (`Agent`, `run_in_background: false`) for same-provider `wt:implementer-<tier>` and `wt:herd-reviewer-<tier>`, which already carry model and effort settings. Use `delegate_task` for cross-provider reviewers and `pi-local`.
- **Antigravity CLI inside T3 Code:** Native `invoke_subagent` accepts only `inherit`, `flash_lite`, `flash`, or `pro` and has no `effort` setting. Use native `invoke_subagent` when the desired effort matches the parent thread; use `delegate_task` (`isolation: "shared"`, `mode: "async"`) on `inheritedProviderInstanceId` when an explicit `effort` (`medium` or `xhigh`) or another model/provider is required.
- **Outside T3 Code:** Use the harness's native subagent tool (or `self` / `general-purpose` with the canonical prompt from `references/prompts/`) and note any fallback in the report and metrics.

## 5. Mixed-model top-tier reviews (`herd-review`)

Let **Family A** be the implementer's model family (or the current session's family for an external PR), and **Family B** be the highest-headroom different top-tier family available. When selecting an `anthropic` slot, choose between `claudeAgent` (`claude-opus-5-5`) and `antigravityCli`'s `Third-Party Models` pool (`fable-5.2` / `opus-5.5`) using the Section 3 headroom and short-window rules.

| Reviewer count | Lenses | Model family assignment |
|---|---|---|
| `1` (docs, copy, config) | Lens 1 + 3 | No mixing. `pi-local` if diff < ~300 lines, else current provider mid tier (`medium`). |
| `2` (small single-area logic) | Lens 1+3, Lens 2 | No mixing by default. Current provider mid tier (`high`). Pinning `/wt:herd-review 3` opts in on any diff. |
| `3` (default: multi-file or shared code) | Lens 1 (correctness), Lens 2 (regressions), Lens 3 (conventions) | **Lens 1 -> Family B** (top tier, `high`), **Lens 2 -> Family A** (top tier, `high`), **Lens 3 -> `pi-local`** (< ~300 lines) or higher-headroom mid tier (`medium`). |
| `4` to `5` (multi-subsystem or risk flags) | Risk-flag lenses (`xhigh`), Lens 2, subsystem lenses | Alternate top-tier families (`B`, `A`, `C` if enabled, then highest headroom) across risk-flag and core lenses. Give risk-flag lenses `xhigh` (or nearest supported level). |

## 6. Outcome logging (`wt metrics log`)

Log outcomes best-effort (never stall or fail a workflow if `wt metrics` is absent or exits non-zero):

- **`/wt:coordinate` on dispatch:**
  `wt metrics log dispatch --json '{"repo":"<name>","pr_key":"P1","pr_thread_id":"<id>","coordinator_provider":"<p>","chosen_provider":"<p>","chosen_model":"<m>","effort":"<e>","routing_reason":"<default|headroom_gap|short_window_tie|hard_floor|pool_fallback|no_usage_data|user_override>","headroom":{"<provider>:<model>":{"left":<n>,"window":"<kind>"}}}'`
- **`/wt:herd-review` at Step 7 Report:**
  `wt metrics log review --json '{"repo":"<name>","target":"<branch or PR>","diff_lines":<n>,"implementer_family":"<family>","reviewer_count":<n>,"mixed":<bool>,"reviewers":[{"lens":"<name>","provider":"<p>","model":"<m>","family":"<f>","effort":"<e>","proposed":<n>,"blocking":<n>,"worth_fixing":<n>,"rejected":<n>,"unique_confirmed":<n>,"fallback":null}]}'`
  Set `unique_confirmed` to confirmed (`blocking` + `worth_fixing`) findings that only this model family reported.
- **`/wt:pr` on report and `/wt:coordinate` on fix round, rate limit, merge, or drop:**
  `wt metrics log pr_outcome --json '{"repo":"<name>","pr_key":"<P1 or empty>","pr_url":"<url>","provider":"<p>","model":"<m>","implementer_model":"<m>","effort":"<e>","event":"<opened|fix_round|rate_limited|stopped|merged|dropped>","fix_rounds":<n>,"review_blocking_applied":<n>,"review_worth_fixing_applied":<n>,"harness_fallbacks":[]}'`
