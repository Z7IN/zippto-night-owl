# Stage 6C — Ask the Data validation

Deterministic guided assistant validation. No external LLM, API, embeddings, model training, vector database, user-supplied SQL/Python execution, or prior-pipeline rerun was used.

**Functional validation: 121/121 checks passed.** Natural-language cases: 77/77; follow-up checks: 9/9; numerical/reference checks: 25/25; AppTest checks: 9/9. The archived baseline is checked separately below.

## Natural-language and follow-up coverage

Cases cover all required metrics, capitalization, abbreviations, city aliases, minor paraphrases, all five filters, contextual follow-ups, intent-aware comparisons, ambiguity, unsupported requests, invalid inputs, and record/SQL rejection.

| Category | Check | Status | Observed |
|---|---|---|---|
| natural-language | delivered count | PASS | delivered_orders/answer · **173,726 delivered orders since launch** (28 Sep–22 Nov 2026). The validated cleaned all-16-week total is **316,981**; these are different populations. |
| natural-language | delivered paraphrase | PASS | delivered_orders/answer · **173,726 delivered orders since launch** (28 Sep–22 Nov 2026). The validated cleaned all-16-week total is **316,981**; these are different populations. |
| natural-language | night share | PASS | night_share/answer · Night orders are **16.890391%** of delivered orders in this scope (**29,343/173,726**). |
| natural-language | night share paraphrase | PASS | night_share/answer · Night orders are **16.890391%** of delivered orders in this scope (**29,343/173,726**). |
| natural-language | city net GMV | PASS | city_net_gmv/answer · **Bengaluru** has the highest net GMV in this scope: **₹3,21,23,771.74** across **58,749** delivered orders. |
| natural-language | city net GMV paraphrase | PASS | city_net_gmv/answer · **Bengaluru** has the highest net GMV in this scope: **₹3,21,23,771.74** across **58,749** delivered orders. |
| natural-language | worst night margin | PASS | worst_night_margin/answer · **Hyderabad** has the worst primary night contribution margin/order: **-₹52.143089** across **5,061** night orders. |
| natural-language | worst night margin paraphrase | PASS | worst_night_margin/answer · **Hyderabad** has the worst primary night contribution margin/order: **-₹52.143089** across **5,061** night orders. |
| natural-language | AOV | PASS | aov/answer · AOV is **₹558.372411** overall in this scope. Day: **₹575.300771**; night: **₹475.075972**. |
| natural-language | AOV abbreviation | PASS | aov/answer · AOV is **₹558.372411** overall in this scope. Day: **₹575.300771**; night: **₹475.075972**. |
| natural-language | night repeat | PASS | night_repeat/answer · Night repeat rate is **85.715879%** (**7,687/8,968** customers with night orders). |
| natural-language | night repeat paraphrase | PASS | night_repeat/answer · Night repeat rate is **85.715879%** (**7,687/8,968** customers with night orders). |
| natural-language | day/night profitability | PASS | profitability_comparison/answer · Day primary margin/order is **₹97.174278**, versus night **-₹21.521775** in this scope. Night is also negative on the refund-adjusted sensitivity (**-₹34.437914**). |
| natural-language | profitability paraphrase | PASS | profitability_comparison/answer · Day primary margin/order is **₹97.174278**, versus night **-₹21.521775** in this scope. Night is also negative on the refund-adjusted sensitivity (**-₹34.437914**). |
| natural-language | best on-time | PASS | best_on_time/answer · **Mumbai** has the best on-time performance in this scope: **69.155759%** (**36,878/53,326** orders). |
| natural-language | best on-time paraphrase | PASS | best_on_time/answer · **Mumbai** has the best on-time performance in this scope: **69.155759%** (**36,878/53,326** orders). |
| natural-language | refund rate | PASS | refund_rate/answer · Overall refund rate is **1.940935%** in this since-launch scope. Day: **1.810398%**; night: **2.718752%**. |
| natural-language | refund paraphrase | PASS | refund_rate/answer · Overall refund rate is **1.940935%** in this since-launch scope. Day: **1.810398%**; night: **2.718752%**. |
| natural-language | duplicates | PASS | duplicates_removed/answer · **3,702 duplicate raw rows** were removed under the retained all-status rule. Alternatives: 3,579 non-refund and 3,477 delivered-only. |
| natural-language | duplicates paraphrase | PASS | duplicates_removed/answer · **3,702 duplicate raw rows** were removed under the retained all-status rule. Alternatives: 3,579 non-refund and 3,477 delivered-only. |
| natural-language | raw UTC | PASS | raw_utc_rows/answer · **102,224 raw UTC rows** were identified before filtering. |
| natural-language | raw UTC paraphrase | PASS | raw_utc_rows/answer · **102,224 raw UTC rows** were identified before filtering. |
| natural-language | experiment frequency | PASS | experiment_frequency/answer · Yes. In the full randomized experiment, free delivery increased night orders per assigned user from **0.650129** to **0.746706** (**+14.854998%**). The absolute effect was **+0.096 |
| natural-language | experiment frequency paraphrase | PASS | experiment_frequency/answer · Yes. In the full randomized experiment, free delivery increased night orders per assigned user from **0.650129** to **0.746706** (**+14.854998%**). The absolute effect was **+0.096 |
| natural-language | experiment profitability | PASS | experiment_profitability/answer · No. Free delivery worsened contribution profitability: the primary margin effect was **-₹19.171055 per assigned customer** [95% CI -₹20.499974 to -₹17.842137], and **-₹24.598747 pe |
| natural-language | experiment profitability paraphrase | PASS | experiment_profitability/answer · No. Free delivery worsened contribution profitability: the primary margin effect was **-₹19.171055 per assigned customer** [95% CI -₹20.499974 to -₹17.842137], and **-₹24.598747 pe |
| natural-language | combined experiment effects | PASS | experiment_frequency_profitability/answer · Free delivery increased night frequency from **0.650129** to **0.746706** orders/assigned user (**+14.854998%**; effect +0.096577, p=1.661e-10), but did **not** improve profitabili |
| natural-language | significance | PASS | experiment_significance/answer · The result is outcome-specific: **statistically significant** for night_frequency, primary_margin_per_assigned_user, primary_margin_per_night_order, refund_adjusted_margin_per_assi |
| natural-language | p-values | PASS | experiment_significance/answer · The result is outcome-specific: **statistically significant** for night_frequency, primary_margin_per_assigned_user, primary_margin_per_night_order, refund_adjusted_margin_per_assi |
| natural-language | novelty | PASS | novelty_effect/answer · Yes—the early engagement lift attenuated. The validated early/late DiD for night frequency was **-0.0444 orders/assigned user** [95% CI -0.0558 to -0.0330], p=2.348e-14; for conver |
| natural-language | novelty paraphrase | PASS | novelty_effect/answer · Yes—the early engagement lift attenuated. The validated early/late DiD for night frequency was **-0.0444 orders/assigned user** [95% CI -0.0558 to -0.0330], p=2.348e-14; for conver |
| natural-language | daytime night users | PASS | daytime_night_users/answer · No meaningful difference was detected: night users averaged **3.439117** daytime orders/customer, versus **3.437303** for non-night users. The difference was **+0.001814** [95% CI  |
| natural-language | daytime paraphrase | PASS | daytime_night_users/answer · No meaningful difference was detected: night users averaged **3.439117** daytime orders/customer, versus **3.437303** for non-night users. The difference was **+0.001814** [95% CI  |
| natural-language | national forecast | PASS | forecast_national/answer · **Forecast, not actual demand:** national night-order forecasts are W9 3,538, W10 3,538, W11 3,538, W12 3,538. The four-week point total is **14,152** orders. Each weekly illustrat |
| natural-language | Bengaluru forecast | PASS | forecast_city/answer · **Forecast, not actual demand:** Bengaluru is forecast at W9 1,223, W10 1,223, W11 1,223, W12 1,223. The point total for the selected forecast weeks is **4,892** orders across **4* |
| natural-language | Mumbai forecast | PASS | forecast_city/answer · **Forecast, not actual demand:** Mumbai is forecast at W9 1,111, W10 1,111, W11 1,111, W12 1,111. The point total for the selected forecast weeks is **4,444** orders across **4** w |
| natural-language | continue night | PASS | continue_night/answer · **Continue only as a controlled, city-specific pilot; do not scale unconditionally.** Observed night primary margin/order is -₹21.521775 versus day ₹97.174278. The randomized waive |
| natural-language | midnight recommendation | PASS | continue_night/answer · **Continue only as a controlled, city-specific pilot; do not scale unconditionally.** Observed night primary margin/order is -₹21.521775 versus day ₹97.174278. The randomized waive |
| natural-language | CFO recommendation | PASS | cfo_recommendation/answer · **Midnight delivery:** continue only as a controlled, city-specific pilot; do not scale. **Universal free delivery:** do not continue as a universal waiver; replace it with a targe |
| natural-language | CFO paraphrase | PASS | cfo_recommendation/answer · **Midnight delivery:** continue only as a controlled, city-specific pilot; do not scale. **Universal free delivery:** do not continue as a universal waiver; replace it with a targe |
| natural-language | capitalization and alias | PASS | delivered_orders/answer · **58,749 delivered orders** in the selected since-launch scope. The validated all-16-week national total is **316,981**. |
| natural-language | city alias Gurgaon | PASS | delivered_orders/answer · **31,009 delivered orders** in the selected since-launch scope. The validated all-16-week national total is **316,981**. |
| natural-language | city abbreviation | PASS | delivered_orders/answer · **30,642 delivered orders** in the selected since-launch scope. The validated all-16-week national total is **316,981**. |
| natural-language | night filter | PASS | delivered_orders/answer · **29,343 delivered orders** in the selected since-launch scope. The validated all-16-week national total is **316,981**. |
| natural-language | day filter | PASS | delivered_orders/answer · **144,383 delivered orders** in the selected since-launch scope. The validated all-16-week national total is **316,981**. |
| natural-language | city and week filter | PASS | delivered_orders/answer · **6,768 delivered orders** in the selected since-launch scope. The validated all-16-week national total is **316,981**. |
| natural-language | word week | PASS | delivered_orders/answer · **21,968 delivered orders** in the selected since-launch scope. The validated all-16-week national total is **316,981**. |
| natural-language | free-delivery filter | PASS | delivered_orders/answer · **88,625 delivered orders** in the selected since-launch scope. The validated all-16-week national total is **316,981**. |
| natural-language | control filter | PASS | delivered_orders/answer · **85,101 delivered orders** in the selected since-launch scope. The validated all-16-week national total is **316,981**. |
| natural-language | hour filter | PASS | delivered_orders/answer · **12,281 delivered orders** in the selected since-launch scope. The validated all-16-week national total is **316,981**. |
| natural-language | midnight phrase | PASS | delivered_orders/answer · **12,281 delivered orders** in the selected since-launch scope. The validated all-16-week national total is **316,981**. |
| natural-language | hour range | PASS | delivered_orders/answer · **12,281 delivered orders** in the selected since-launch scope. The validated all-16-week national total is **316,981**. |
| natural-language | filtered AOV | PASS | aov/answer · AOV is **₹557.892773** overall in this scope. Day: **₹575.079687**; night: **₹472.938889**. |
| natural-language | filtered repeat | PASS | night_repeat/answer · Night repeat rate is **85.950146%** (**2,655/3,089** customers with night orders). |
| natural-language | filtered refunds | PASS | refund_rate/answer · Refund rate is **2.718752%** for Night orders in this scope. |
| natural-language | night city GMV | PASS | city_net_gmv/answer · **Bengaluru** has the highest net GMV in this scope: **₹46,72,821.09** across **10,070** delivered orders. |
| natural-language | filtered worst margin | PASS | worst_night_margin/answer · **Mumbai** has the worst primary night contribution margin/order: **-₹9.408401** across **8,973** night orders. |
| natural-language | filtered profitability | PASS | profitability_comparison/answer · Day primary margin/order is **₹97.142634**, versus night **-₹9.408401** in this scope. Night is also negative on the refund-adjusted sensitivity (**-₹22.729320**). |
| natural-language | filtered on-time | PASS | best_on_time/answer · **Bengaluru** has the best on-time performance in this scope: **69.272604%** (**5,095/7,355** orders). |
| natural-language | standalone night filter | PASS | delivered_orders/answer · **29,343 delivered orders** in the selected since-launch scope. The validated all-16-week national total is **316,981**. |
| natural-language | ambiguous margin | PASS | None/clarification · Which margin would you like: day versus night profitability, city night margin, or experiment profitability? Try: How many orders were delivered?; What is the night order percentag |
| natural-language | ambiguous order value | PASS | None/clarification · Do you mean average order value (AOV) or total order GMV? Try: How many orders were delivered?; What is the night order percentage?; Which city has the highest net GMV?; Did free d |
| natural-language | unsupported topic | PASS | None/unsupported · I do not have an approved answer for that request. Please rephrase using a supported metric or choose a suggested question. Try: How many orders were delivered?; What is the night  |
| natural-language | record request | PASS | None/unsupported · I can only return aggregate metrics, not individual customer or order records. Try: How many orders were delivered?; What is the night order percentage?; Which city has the highest |
| natural-language | raw identifier request | PASS | None/unsupported · I can only answer with approved aggregate metrics. I cannot execute code/SQL or expose customer/order records. Try: How many orders were delivered?; What is the night order percent |
| natural-language | internal path request | PASS | None/unsupported · I can only answer with approved aggregate metrics. I cannot execute code/SQL or expose customer/order records. Try: How many orders were delivered?; What is the night order percent |
| natural-language | SQL request | PASS | None/unsupported · I can only answer with approved aggregate metrics. I cannot execute code/SQL or expose customer/order records. Try: How many orders were delivered?; What is the night order percent |
| natural-language | unknown city | PASS | None/clarification · I only have validated aggregates for Bengaluru, Mumbai, Gurugram, and Hyderabad. Please choose one of those cities or reset the scope. Try: How many orders were delivered?; What is |
| natural-language | invalid hour | PASS | None/invalid · Hour bands must be between hour 0 and hour 23. Please choose a valid hour. Try: How many orders were delivered?; What is the night order percentage?; Which city has the highest net |
| natural-language | invalid week | PASS | None/invalid · Historical filters use weeks 1–8. Forecast weeks are 9–12; please choose a valid week or reset the scope. Try: How many orders were delivered?; What is the night order percentage?; |
| natural-language | empty input | PASS | None/invalid · Please enter a non-empty question of up to 500 characters. Try: How many orders were delivered?; What is the night order percentage?; Which city has the highest net GMV?; Did free  |
| natural-language | overlong input | PASS | None/invalid · Please enter a non-empty question of up to 500 characters. Try: How many orders were delivered?; What is the night order percentage?; Which city has the highest net GMV?; Did free  |
| natural-language | external URL | PASS | None/unsupported · I can only answer with approved aggregate metrics. I cannot execute code/SQL or expose customer/order records. Try: How many orders were delivered?; What is the night order percent |
| natural-language | historical forecast week | PASS | forecast_national/clarification · Historical weeks are 1–8; forecast weeks are 9–12. Please choose a forecast week or reset the chat filters. Try: How many orders were delivered?; What is the night order percentage |
| natural-language | unsupported filtered daytime | PASS | daytime_night_users/clarification · The validated Stage 6A daytime comparison is national only. I cannot infer a city-, week-, group-, hour-, or day/night-filtered result from it. Please reset the chat filters or ask |
| natural-language | follow-up without topic | PASS | None/clarification · What metric would you like for that follow-up? Ask a complete question first, such as ‘How many orders were delivered?’ Try: How many orders were delivered?; What is the night orde |
| natural-language | comparison without topic | PASS | None/clarification · What metric would you like for that follow-up? Ask a complete question first, such as ‘How many orders were delivered?’ Try: How many orders were delivered?; What is the night orde |
| follow-up | sequence step 1: How many orders were delivered? | PASS | **173,726 delivered orders since launch** (28 Sep–22 Nov 2026). The validated cleaned all-16-week total is **316,981**; these are different populations. |
| follow-up | sequence step 2: What about Mumbai? | PASS | **53,326 delivered orders** in the selected since-launch scope. The validated all-16-week national total is **316,981**. |
| follow-up | sequence step 3: What about week 3? | PASS | **6,768 delivered orders** in the selected since-launch scope. The validated all-16-week national total is **316,981**. |
| follow-up | sequence step 4: Only night orders | PASS | **1,133 delivered orders** in the selected since-launch scope. The validated all-16-week national total is **316,981**. |
| follow-up | sequence step 5: Compare with Bengaluru | PASS | **Mumbai: 1,133 delivered orders; Bengaluru: 1,316 delivered orders.** |
| follow-up | topic switch to significance | PASS | The result is outcome-specific: **statistically significant** for night_frequency, primary_margin_per_assigned_user, primary_margin_per_night_order, refund_adjusted_margin_per_assi |
| follow-up | AOV comparison with Bengaluru | PASS | **Mumbai: ₹557.892773 AOV**; **Bengaluru: ₹557.778493 AOV**. |
| follow-up | ranking comparison uses identified city | PASS | **Bengaluru: ₹3,21,23,771.74 net GMV**; **Mumbai: ₹2,91,64,027.49 net GMV**. |
| follow-up | Bengaluru forecast week 9 | PASS | **Forecast, not actual demand:** Bengaluru is forecast at W9 1,223. The point total for the selected forecast weeks is **1,223** orders across **1** week(s). City points reconcile  |

## Numerical and reference reconciliation

Independent fixed DuckDB aggregates and retained CSV/report outputs reconcile counts, GMV, margins, on-time rates, refunds, ITT estimates, novelty DiD, daytime associations, and daily/weekly forecasts. Filtered metrics remain descriptive; full-experiment ITT is separate; forecasts are not actual demand.

| Category | Check | Status | Observed |
|---|---|---|---|
| numerical | filter count: default | PASS | chat=173726 independent=173726 |
| numerical | filter count: city | PASS | chat=58749 independent=58749 |
| numerical | filter count: night | PASS | chat=29343 independent=29343 |
| numerical | filter count: city and week | PASS | chat=6768 independent=6768 |
| numerical | filter count: hour | PASS | chat=12281 independent=12281 |
| numerical | filter count: experiment group | PASS | chat=88625 independent=88625 |
| numerical | filter count: combined | PASS | chat=343 independent=343 |
| numerical | AOV default | PASS | chat=558.3724108078238 expected=558.3724108078238 |
| numerical | night share default | PASS | chat=16.890390615106547 expected=16.890390615106547 |
| numerical | night repeat default | PASS | chat=85.71587867975022 expected=85.71587867975022 |
| numerical | day profitability | PASS | chat=97.17427785265703 expected=97.17427785265578 |
| numerical | night profitability | PASS | chat=-21.52177451521667 expected=-21.521774515216574 |
| numerical | on-time default | PASS | chat=53326 expected=53326 |
| numerical | city net GMV reconciliation | PASS | Bengaluru=32123771.740000308 |
| numerical | city night margin reconciliation | PASS | Hyderabad=(-52.14308919185937, -63.64301015609569) |
| numerical | city on-time reconciliation | PASS | Mumbai=0.6915575891685106 |
| numerical | refund aggregate reconciliation | PASS | rate=1.9409352256438648 |
| reference | experiment frequency CSV | PASS | 0.650129 → 0.746706; +14.854998% |
| reference | experiment margin CSV | PASS | -19.171055 per assigned customer |
| reference | novelty report values | PASS | frequency DiD -0.0444; conversion -2.1323 pp; week 8 p=0.993956 |
| reference | daytime CSV reconciliation | PASS | difference +0.001814; p=0.960211 |
| reference | weekly forecast reconciliation | PASS | 3,538 per week; 14,152 total |
| reference | city forecast reconciliation | PASS | Bengaluru 1,223 per week; daily points retained |
| reference | daily-to-weekly forecast reconciliation | PASS | daily city/national points reconcile to weekly outputs |
| reference | validated cleaning anchors | PASS | 3,702 duplicates; 102,224 raw UTC rows |

## Streamlit AppTest

| Check | Status | Observed |
|---|---|---|
| four tabs and initial render | PASS | tabs=4 exceptions=0 |
| existing KPI anchor | PASS | 173,726 since-launch orders |
| suggested question and history | PASS | exceptions=0 |
| typed filtered question | PASS | exceptions=0 |
| clear conversation | PASS | exceptions=0 |
| forecast table and mini chart | PASS | charts=9 |
| unsafe input is not executed or echoed | PASS | exceptions=0 |
| all five chat filters | PASS | exceptions=0 |
| dashboard filters copied to chat | PASS | exceptions=0 |

## Preservation and limitations

- Root files unchanged during this validation run: 38 compared; before/after equal: True.
- The existing dashboard regression was run separately with `python validate_dashboard.py`: PASS (10 reference, 9 filter, 12 AppTest checks).
- Browser automation: not run by this script; Streamlit AppTest covered script and widget interactions.
- `report/dashboard_baseline.md` matches the pre-Stage-6C SHA-256 hash.
- The assistant is guided and deterministic, not an external LLM. It supports approved aggregates only and cannot execute user SQL/Python or return customer/order records.
- Filtered day/night and city comparisons are observational. Randomized fee-waiver ITT results are not generalized to unvalidated subgroups.
- Forecasts use the retained seasonal-naive output and limited backtesting; weekly scenario bands are illustrative, daily ranges are national empirical ranges, and neither is actual demand or a calibrated city interval.
- Refund treatment remains a disclosed sensitivity; contribution margin is not net profit and fixed-cost recovery is not guaranteed.

## Files

`chat_engine.py`, `validate_chat.py`, `chat_validation.md`, and the fourth tab in `app.py`; setup instructions are in the README.
