# Model routing, quota selection, mixed reviews, and outcome metrics

Single reference used by `/wt:coordinate`, `/wt:pr`, and `/wt:herd-review`. Resolve models and options from `orchestrator_capabilities` at runtime rather than hardcoding model slugs.

## 1. Roles and dynamic option resolution

Call `orchestrator_capabilities` before planning a batch and re-read it before each new dispatch batch (or once per review/PR thread) so long-running coordinators do not act on stale quota readings. Only pick providers where `canRunChildTask` is `true` and `constraints` is empty. `orchestrator_capabilities` caps listed models per provider; if a target model is missing and `omittedModels` is non-zero, call `orchestrator_capabilities` again with `search` (for example `search: "opus"` or `search: "hydrogen"`).

| Role | Used for | Target tier |
|---|---|---|
| `implementer` (`high`, `xhigh`) | `/wt:coordinate` PR threads and `/wt:pr` `high`/`xhigh` implementers | Provider's top coding model, effort = `high` or `xhigh` |
| `implementer` (`medium`) | `/wt:pr` `medium` implementers (docs, copy, config, known small change) | Provider's mid model at `high` (`hydrogen-l-tf` on `antigravityCli`, `claude-sonnet-5-5` on `claudeAgent`); escalate to top coding model on retry if harder than judged |
| `shots` | `/wt:shots` screenshot generator helper threads | `hydrogen-l-tf` at `high` on `antigravityCli` (separate Flash pool), falling back to `claude-sonnet-5-5` at `high` when Claude weekly headroom is `>= 30%`. Carve-out: use a top-tier coding model when `~/.cache/wt-shots/<repo>/runner/` does not exist yet (first-time runner setup) |
| `question` | `/wt:coordinate` question threads | Each eligible provider's mid model at `medium` (`claude-sonnet-5-5` on `claudeAgent`, `hydrogen-l-tf` on `antigravityCli`), picked by the Section 3 quota-aware routing with the coordinator's provider as the sticky default (when the coordinator's provider is not eligible, there is no sticky default, so pick the highest-headroom eligible provider); omit `options` when the model has no `effort` option |
| `reviewer-core` | `herd-review` Lenses 1 and 2, per-subsystem lenses | Provider's mid model at `high` (2-reviewer runs), or top model at `high` (mixed 3+ runs) |
| `reviewer-risk` | `herd-review` risk-flag lenses (auth, migrations, concurrency, public API, money) | Provider's top model, effort = `xhigh` |
| `reviewer-conventions` | `herd-review` Lens 3 standalone, or lone docs/copy/config review | `hydrogen-l-tf` at `medium` on `antigravityCli` (separate Flash pool), falling back to `claude-sonnet-5-5` at `medium` when Flash headroom is `< 30%` or `antigravityCli` is unavailable |

`orchestrator_capabilities` returns each model's `options` as an array of descriptors, while tool inputs (`delegate_task`'s `target.options` and `t3_thread_launch`'s `modelSelection.options`) take an object:

- Pass `{"effort": "<level>"}` only when the model's `options` array advertises an `effort` option containing `<level>`.
- If the model advertises `effort` without that exact value (for example `opus-5.5` on `antigravityCli` advertises `low`, `medium`, `high`, `max` without `xhigh`), pick the closest supported value: step up to `max` for risk-flag `xhigh`, otherwise step down.
- If the model advertises no `effort` option (such as `auto` or `default`), omit `options`.

## 2. Provider tiers and model families

Match advertised models by family and tier from `orchestrator_capabilities` (preferring the newest advertised version if slugs advance):

| Provider (`providerInstanceId`) | Family | Top coding model | Mid model | Quota pools |
|---|---|---|---|---|
| `claudeAgent` | `anthropic` | Latest Opus (e.g. `claude-opus-5-5`) or Fable (`claude-fable-5-2`) | Latest Sonnet (e.g. `claude-sonnet-5-5`) | 5h session, 7d weekly, per-model 7d weekly |
| `antigravityCli` | `gemini` | `gemini-4-neon` (pool: `Gemini Teamfood Models`), fallback `auto` (`Gemini Pro Next`) | `hydrogen-l-tf` (`Gemini Flash`) | Separate 20h pools per group |
| `antigravityCli` | `anthropic` | `fable-5.2` or `opus-5.5` (pool: `Third-Party Models`) | (use `claudeAgent` or Gemini mid) | Independent 20h `Third-Party Models` pool |
| `codex` (when enabled) | `openai` | Top Codex coding model | Smaller Codex model | Read from `orchestrator_capabilities` |

For `/wt:coordinate` dispatching `/wt:pr` threads, only route to providers that have the `wt` skills installed (currently `claudeAgent` and `antigravityCli`). Question threads run no skill, since their brief is inline, so they need none installed. Any enabled provider with `canRunChildTask: true` and empty `constraints` is eligible for them. For `herd-review` reviewers spawned via `delegate_task`, any enabled cloud provider with `canRunChildTask: true` is eligible because the full prompt is passed inline.

Rows naming `antigravityCli` mean the driver (`driverKind: "antigravityCli"`), which can have more than one instance. The **coordinated instance** is an enabled instance (empty `constraints`) with that `driverKind` whose `providerInstanceId` or `displayName` contains "deny", case-insensitive, such as "Antigravity CLI (deny and continue)". If several match, take the first listed. The user sets it up in T3 settings with Auto mode escalations on "Deny and continue", and keeps the default `antigravityCli` instance on "Ask", so `/wt:pr` threads on it ask the coordinator to run declined commands. When dispatching a `/wt:pr` thread to this driver, `/wt:coordinate` sets `modelSelection.instanceId` to the coordinated instance's `providerInstanceId`, falling back to the default `antigravityCli` instance when none is enabled. Question threads and the screenshot generator keep the default instance, since the generator runs many commands that would stall under "Deny and continue". The ledger's provider/model column and `wt metrics` `chosen_provider` hold its `providerInstanceId`, and fix rounds and resends stay on it. The coordinated instance shares the account's quota pools, so read its own `usage` when reported, else the default instance's.

## 3. Quota-aware routing

Read `provider.usage.windows[]` from `orchestrator_capabilities` when present. Never scrape Anthropic's `/api/oauth/usage` endpoint directly from a skill.

For any candidate `(provider, model)`:

1. Keep only active applicable windows: `resetsAt` is absent or in the future, `modelIds` (when present) includes `model` (an empty `modelIds: []` matches no model), and for `claudeAgent` ignore model-scoped weekly windows (`id` starting with `seven_day_`, or `Weekly · <other model>`) that do not match `model`.
2. Compute `headroom = min(window.leftPercent)` across applicable windows. Note the bottleneck window's `kind` (`session`, `weekly`, `monthly`, `other`) and `windowDurationMins`.
3. Apply these rules in strict precedence order:
   1. **Hard floor (`headroom <= 15%`).** Exclude this `(provider, model)` for new PR threads, question threads, or heavy tasks. If every eligible pool is `<= 15%`, pause and ask the user. A question thread has no pause. The coordinator asks that question as plain text in its own reply instead.
   2. **Mixed or missing usage data.** If no provider reports `usage`, stay on the coordinator's or session's own provider (`routing_reason: "no_usage_data"`). If some eligible providers report `usage` and others omit it, keep a provider with known healthy headroom (`>= 30%`) over an unknown-usage provider, and only fall back to an unknown-usage provider if all known-usage pools hit the `<= 15%` floor.
   3. **Intra-provider pool fallback on `antigravityCli`.** If the coordinator is on `antigravityCli` and its current pool has `< 30%` headroom, check the other independent `antigravityCli` top-tier pools (`Gemini Teamfood Models` for `gemini-4-neon`, `Gemini Pro Next` for `auto`, `Third-Party Models` for `fable-5.2` or `opus-5.5`) and pick the highest-headroom pool `>= 30%` (`routing_reason: "pool_fallback"`) before leaving `antigravityCli`.
   4. **Sticky default vs. 25-point headroom gap.** Keep the coordinator's (or session's) own provider while its `headroom >= 30%` and no other eligible provider has at least 25 percentage points more headroom (`routing_reason: "default"`). Otherwise pick the eligible provider/pool with the highest headroom (`routing_reason: "headroom_gap"` or `"hard_floor"`).
   5. **Short-window tie-breaker.** Apply only when comparing equal-priority non-default candidates (or once Step 3 or 4 already leaves the sticky default) whose headrooms are within 15 percentage points and both `>= 30%`: prefer the candidate with the shorter bottleneck window (`windowDurationMins`, for example a 20h Antigravity pool or 5h Claude session over a 7d Claude weekly cap; `routing_reason: "short_window_tie"`). Never override a healthy sticky default on a gap under 25 points.
   6. **Pin active PR threads.** Once a PR thread starts, keep all its turns and fix rounds on that same provider to preserve in-thread prompt caching, switching only if it fails on a usage limit.

## 4. Same-provider defaults for subagents

- **Claude Code:** Native `wt:implementer-medium` runs Sonnet at `high` (matching the `medium` implementer slot). Native `wt:implementer-high` and `wt:implementer-xhigh` run Opus (`high`, `xhigh`); use them when the PR thread runs Opus. If a `high` or `xhigh` PR thread runs another model (such as Fable), use `delegate_task` on `inheritedProviderInstanceId` with `inheritedModel` and `options: {"effort": "<tier>"}`. Native `wt:herd-reviewer-high` runs Sonnet (mid tier), so use it for 2-reviewer mid-tier runs; on 3+ mixed reviews where Lenses 1 and 2 need a top-tier model at `high`, use `delegate_task` with explicit `model` and `options: {"effort": "high"}`. Use `delegate_task` for cross-provider reviewers (including `hydrogen-l-tf` on `antigravityCli` for `reviewer-conventions`).
- **Antigravity CLI inside T3 Code:** Native `invoke_subagent` wrappers map to `pro` and have no `effort` field. Use `delegate_task` (`isolation: "shared"`, `mode: "async"`) on `inheritedProviderInstanceId` with explicit `model` and `options: {"effort": "<level>"}` whenever a specific model (`hydrogen-l-tf` at `high` for `implementer-medium`, `hydrogen-l-tf` at `medium` for `reviewer-conventions`, `auto`, or `fable-5.2`) or explicit effort (`medium`, `high`, `xhigh`) is required. Use native `invoke_subagent` only when `pro` at the parent thread's effort already matches the slot.
- **Outside T3 Code:** Use the harness's native subagent tool (or `self` / `general-purpose` with the canonical prompt from `references/prompts/`) and note any fallback in the report and metrics.

## 5. Mixed-model top-tier reviews (`herd-review`)

Let **Family A** be the implementer's model family (or the current session's family for an external PR), and **Family B** be the highest-headroom different top-tier family available. When selecting an `anthropic` slot, choose between `claudeAgent` (`claude-opus-5-5`) and `antigravityCli`'s `Third-Party Models` pool (`fable-5.2` / `opus-5.5`) using the Section 3 headroom and short-window rules. If only one top-tier family is enabled or available, run all cloud lenses on that family, note single-family fallback in the report, and log `mixed: false`.

| Reviewer count | Lenses | Model family assignment |
|---|---|---|
| `1` (docs, copy, config) | Lens 1 + 3 | No mixing. `reviewer-conventions` (`hydrogen-l-tf` at `medium`, falling back to `claude-sonnet-5-5` at `medium`). |
| `2` (small single-area logic) | Lens 1+3, Lens 2 | No mixing by default. Current provider mid tier (`high`). Pinning `/wt:herd-review 3` opts in on any diff. |
| `3` (default: multi-file or shared code) | Lens 1 (`correctness`), Lens 2 (`regressions`), Lens 3 (`conventions`) | **Lens 1 -> Family B** (top tier, `high`), **Lens 2 -> Family A** (top tier, `high`), **Lens 3 -> `reviewer-conventions`** (`hydrogen-l-tf` at `medium`, falling back to `claude-sonnet-5-5` at `medium`). |
| `4` to `5` (multi-subsystem or risk flags) | `risk` (`xhigh`), `regressions`, `subsystem` lenses | Alternate top-tier families (`B`, `A`, `C` if enabled, then highest headroom) across risk-flag and core lenses. Give risk-flag lenses `xhigh` (or nearest supported level). |

## 6. Outcome logging (`wt metrics log`)

Question threads log nothing. Log other outcomes best-effort (never stall or fail a workflow if `wt metrics` is absent or exits non-zero). Set `repo` to `wt.name` from `<container>/.wt` when present, else the repo directory basename. Use canonical lens slugs (`correctness`, `regressions`, `conventions`, `risk`, `subsystem`) so buckets stay consistent.

- **`/wt:coordinate` on dispatch:**
  `wt metrics log dispatch --json '{"repo":"<name>","pr_key":"P1","pr_thread_id":"<id>","coordinator_provider":"<p>","chosen_provider":"<p>","chosen_model":"<m>","effort":"<e>","routing_reason":"<default|headroom_gap|short_window_tie|hard_floor|pool_fallback|no_usage_data|user_override>","headroom":{"<provider>:<model>":{"left":<n>,"window":"<kind>"}}}'`
- **`/wt:herd-review` at Step 7 Report:**
  `wt metrics log review --json '{"repo":"<name>","target":"<branch or PR>","diff_lines":<n>,"implementer_family":"<family>","reviewer_count":<n>,"mixed":<bool>,"total_confirmed":<deduped_blocking_plus_worth_fixing>,"reviewers":[{"lens":"<correctness|regressions|conventions|risk|subsystem>","provider":"<p>","model":"<m>","family":"<f>","effort":"<e>","proposed":<n>,"blocking":<n>,"worth_fixing":<n>,"rejected":<n>,"nits":<optional_n>,"unique_confirmed":<n>,"fallback":null}]}'`
  Set `total_confirmed` (optional) to the deduplicated count of confirmed (`blocking` + `worth_fixing`) findings across all reviewers in the run. Set `unique_confirmed` to confirmed findings that only this model family reported.
- **`/wt:pr` and `/wt:coordinate` on PR outcomes:**
  - `/wt:pr` logs `opened`, `stopped`, and `fix_round` (once per completed fix round).
  - `/wt:coordinate` logs `rate_limited`, `merged`, and `dropped` (never duplicating `fix_round`).
  `wt metrics log pr_outcome --json '{"repo":"<name>","pr_key":"<P1 or empty>","pr_thread_id":"<optional id>","pr_url":"<https://... or empty>","provider":"<p>","model":"<m>","implementer_model":"<m>","effort":"<e>","event":"<opened|fix_round|rate_limited|stopped|merged|dropped>","fix_rounds":<n>,"review_blocking_applied":<n>,"review_worth_fixing_applied":<n>,"harness_fallbacks":[]}'`
