# DRAFT: README / SUBMISSION / LIMITS updates after Steps 13 (item 5) and 17 are merged

> Working note, not for judges. Delete this file once the changes are applied.
>
> **Status 30/11 10:00 UTC (PR #18):**
> - **Done:** §0 merges; A1–A4; B1–B3; B5 (README); B6; C test count (296).
> - **Left:** B4 (flip "off in the demo" after Ramsey's Render check), the api_contract `/health` example, and the video and slides links.
> Written 2026-11-30 against `docs/readme`. Branches: `step13/global-score` (local commit `689c117`, not pushed) and `step17/llm-layer` (`0449e74`).

## 0. Merge order and expected conflicts

Recommended order: **PR #12 (`docs/readme`) → `step13/global-score` → `step17/llm-layer`**.

| Merge | Conflicts (checked with `git merge-tree`) | How to resolve |
|---|---|---|
| `step13/global-score` into main | none expected | — |
| `step17/llm-layer` into main | `Makefile`, `TASKS.md`, `README.md`, `src/greenlend/service.py` | See below |

**Resolving the conflicts:**
- **`Makefile`:** keep every target, then add `llm-cache` to the one `.PHONY` line.
- **`README.md`:** keep the `docs/readme` version, then paste block **B1** below into §6. Step 17's own README text is an older version of B1.
- **`TASKS.md`:** keep main's table. Set the Step 17 row to ✅.
- **`service.py`:** keep both sides.
  - In `__init__`, keep the A-Global loading (step 13) **and** `llm.load_prebuilt(...)` (step 17).
  - In `explain()`, build `detail` with the step 13 `if model == "global" … else …` block. Then apply the step 17 rewrite to both models:
    ```python
    source = "template"
    rewritten = llm.rewrite(detail["text"], detail["suggested_product"])
    if rewritten:
        detail["text"], source = rewritten, "llm"
    return to_builtin({**result, **detail, "source": source})
    ```
  - Keep `"llm": llm.status()` in `health()`.
- **After resolving:** run `pytest -q` and `make verify`.

## 1. Rerun after merging (to refresh the numbers)

```bash
make check-data && pytest -q | tail -1      # new test count → README §7 / SUBMISSION §7
make verify                                  # Africa artifacts must be identical (numbers unchanged)
make train-global                            # only if metrics_global.json has no bankable_bar_by_economy
make llm-cache ARGS="--dry-run" && make llm-cache   # needs Anthropic credit; then review + --approve
curl -s https://greenlend-api.onrender.com/health | python -m json.tool   # after the Render redeploy
curl -s https://greenlend-api.onrender.com/economies | head -c 300
```

What should **not** change:
- Every Model A Africa number: PR-AUC 0.547, X% 7.0%, bars, fairness.
- Y% 23.2%, Country Lens k = 4, A-Global ROC-AUC 0.877 / PR-AUC 0.945.

If any of them moves, stop and check `make check-data` and the library versions.

What **will** change:
- the test count;
- `model_versions` in `/health`, which gains `global`;
- `/health` gains an `llm` block;
- the `artifacts` list in `/health` gains `model_a_global.joblib` and `metrics_global.json`;
- `artifact_hash`.

---

## A. After Step 13 item 5 (`model: "global"` in the API)

### A1. README §7 API: add two rows to the endpoint table
```markdown
| `POST /score`, `POST /explain` with `"model": "global"` | A-Global (Findex 2025, 140 economies): 7 Findex fields, bar per economy. See [api_contract §3.1](docs/api_contract.md) |
| `GET /economies` | The 140 economies A-Global accepts (ISO3, name, bankable bar) |
```
Add after the `curl` example:
```markdown
A-Global example: `{"model": "global", "economy": "KEN", "location_type": "Rural", "phone": "Yes", "education": "Secondary", "work": "In workforce", "income": "Q2", "age": 34}` → score 90/100, bankable bar for Kenya 88, "Micro-loan (via mobile money)".
```

### A2. README §3 "Model A-Global (scale path)": add a bullet
```markdown
- **Served by the same API:** `/score` and `/explain` take `"model": "global"`, with a bar per economy (weighted median out-of-fold score of account holders: Kenya 88 · Uganda 66 · Tanzania 46). The app's screens stay on Model A Africa.
```

### A3. SUBMISSION §6 "Scale check": add a bullet
```markdown
- It is served by the same API (`"model": "global"`, plus `GET /economies` for 140 economies), with a bar per economy computed the same way as for Africa.
```

### A4. SUBMISSION §7: replace the endpoint list
```markdown
  - A FastAPI on Render serves `/score`, `/explain` (Africa or `"model": "global"`), `/economies`, `/cohorts`, `/presets`, `/decisions` and `/health`.
```

### A5. LIMITS A6
The "Serving" bullet is already written for this. Re-read it once Render shows `model_versions.global`.

---

## B. After Step 17 (LLM layer)

### B1. README §6: replace the "Optional LLM rewrite" paragraph with this block
````markdown
**Optional AI rewrite of the explanation (Step 17):** off by default.

```bash
cp .env.example .env     # gitignored: paste the key into ANTHROPIC_API_KEY= and set LLM_ENABLED=true
make api                 # the Makefile loads .env; /explain returns source "llm" when a rewrite passes the guardrail
```

Pre-built rewrites for the demo, so the presets and top groups never wait on (or pay for) a live call:

```bash
make llm-cache ARGS="--dry-run"   # show the templates that would be sent (no call)
make llm-cache                    # presets + top 10 groups → artifacts/llm/rewrites.json
# read every entry, set "reviewed": true on the good ones (or ARGS="--approve"), then commit the file
```

- Only reviewed entries whose template is unchanged are served.
- A timeout (3 s), an error or a rejected rewrite falls back to the template.
- `/health → llm` shows whether the layer is on, how many pre-built rewrites are loaded, and the counters.
- On Render, set `ANTHROPIC_API_KEY` as a secret, then `LLM_ENABLED=true`.
````

### B2. README §5 "What is and isn't in git": add a row
```markdown
| `artifacts/llm/rewrites.json` | ✅ | AI rewrites of the preset and top-group explanations, reviewed by a person (no profiles, only template text) |
| `.env` | ❌ | API key (template: `.env.example`) |
```

### B3. README §9 repo layout
Add `build_llm_cache` to the `scripts/` line, and add `.env.example` to the list.

### B4. "Off in the demo" → pick one, based on Render's `/health → llm.enabled`

| File | Current text | If the LLM is **on** in the demo |
|---|---|---|
| README §2 | "How it works, in one paragraph (the LLM layer is off in the demo):" | "How it works, in one paragraph:" |
| README §8 | "The optional LLM rewrite is marked `source: "llm"`…" | add: "It is on in the demo; rewrites of the sample customers and top groups were reviewed by a person." |
| SUBMISSION §2 | "It is **off in the demo**: every explanation shown is the template." | "It is **on in the demo**. Rewrites for the sample customers and top groups were generated ahead of time and reviewed by a person; anything else falls back to the template." |

If it stays off, keep the current text.

### B5. Privacy line: README §8 and SUBMISSION §2
```markdown
When the AI rewrite is on, only the template paragraph is sent to the model provider: no gender, no IDs, no raw profile.
```

### B6. LIMITS E2
- Keep the current text: it matches `llm.check()`.
- **"AI-written" label:** the API returns `source: "llm"`. Only write "labelled AI-written" in the README and SUBMISSION once Ramsey's UI shows that label.
- Add the privacy bullet B5 and this Q&A line from the step 17 branch:
  > **If asked "Can the AI make things up?":** "It can only rephrase. A code check rejects any rewrite that changes the score or product or uses probability language, and then we show the template."

---

## C. Numbers to refresh after the rerun

| Where | Now | Refresh from |
|---|---|---|
| SUBMISSION §7 "235 automated tests" | 235 (main on 2026-11-29) | `pytest -q \| tail -1` after both merges |
| README API example response | `0.8877`, bar `0.8237` | `curl … /explain` (should be unchanged) |
| `docs/api_contract.md` §4.5 `/health` example | `model_versions` without `global`, no `llm` | real `/health` output |
| README links: video and slides | placeholders | final links |

## D. Not caused by these merges, but needed before submission
- [ ] Make the Streamlit app public.
- [ ] Add Country Lens to `PAGES`, and `render_green_matrix()` to the Portfolio page (Ramsey). The README describes both screens.
- [ ] Refilwe re-reads LIMITS §D.
