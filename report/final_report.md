# Zippto Night Owl | CFO decision memo

[Open the live Streamlit dashboard](https://zippto-night-owl-z7in.streamlit.app/)

27 December 2026 · Four cities · 28 September to 22 November 2026

## Decision

Keep overnight delivery as a limited city pilot. Pause expansion and end the blanket fee waiver. Test targeted offers against paid delivery before rolling out another subsidy.

## Three findings behind the decision

1. Night orders lost INR 21.52 each after allocated costs. Day orders earned INR 97.17 each. The day-night comparison describes operating results and cannot establish how much closing nights would save.

2. The waiver raised night orders per assigned customer by 14.85%, but reduced allocated contribution by INR 19.17 per assigned customer over eight weeks (95% CI for the change, -20.50 to -17.84). More orders did not cover the lost fees under this allocation.

3. The frequency advantage shrank by 0.0444 orders per assigned customer between weeks 1–2 and 7–8 (95% CI for the change, -0.0558 to -0.0330). The early lift gives little reason to assume lasting habit formation.

## Risks and uncertainties

Contribution excludes other corporate expenses. Closing a shift may leave some store costs in place. Charging refunds in full makes night margins worse without changing the decision.

The groups differed slightly in pre-launch purchasing. Weekly comparisons were exploratory. Customers who ordered may differ across groups, so judge the waiver primarily by outcomes per assigned customer.

## Next decision

Review each city's avoidable shift costs and paid-delivery demand. Maintain a randomized paid-fee comparison group for targeted offers. Expand only where incremental contribution remains positive after the initial trial period.

# Zippto Night Owl — Consolidated Competition Report

**Reporting basis:** existing validated Stage 1–4 outputs · **Prepared:** 27 December 2026  
**Analysis window:** since launch, 28 September 2026 through 22 November 2026 IST  
[Project code and dashboard instructions](https://github.com/Z7IN/zippto-night-owl)

## 2. Business context and analytical definitions

Zippto is a 10-minute grocery app that launched midnight-to-4 AM delivery in four cities and tested a delivery-fee waiver for a randomly assigned half of users. The analysis covers eight post-launch weeks and uses cleaned, delivered orders.

- **Night:** orders placed in `[00:00, 04:00)` IST; exactly 04:00 is day.
- **Since launch:** orders on or after `2026-09-28 00:00:00` IST.
- **Primary contribution margin:** `net_revenue - rider_cost - packaging_cost - allocated_store_night_cost`, where `net_revenue = 0.22*(gmv-discount)+delivery_fee`. It is a contribution measure, not net profit.
- **Refund-adjusted sensitivity:** applies aggregated refund GMV once as a separate sensitivity; the refund convention is underspecified.
- **Experiment:** intention-to-treat (ITT) includes all 42,000 assigned customers, including zero-order customers. Randomized waiver effects are distinct from observational night-versus-day profitability.
- **Fixed costs:** the validated allocation includes store-night costs and preserves idle costs separately; no termination saving is assumed.


## 3. Data quality audit (M1)

### Data quality report — Stage 1 (M1)

Scope: profiling, cleaning, reconciliation, and Q1/Q10/Q11 only. No margin, experiment, or dashboard analysis was performed.

#### Cleaning decisions and assumptions

1. `app` timestamps are naive IST; `legacy_pos` timestamps ending in `Z` are UTC and receive a fixed +5:30 conversion to IST. Cross-source duplicate pairs agree after this conversion; parse failures are zero.
2. Night is `[00:00, 04:00)` IST; exactly 04:00 is day. Since launch is `>= 2026-09-28 00:00:00` IST.
3. Cities are trimmed/case-normalized and mapped to Bengaluru, Mumbai, Gurugram, or Hyderabad. Unknown cities would be flagged; none remain.
4. Deduplication is by `(order_id, status)` after timestamp/city normalization, preferring `app` for lineage. All duplicate groups have identical normalized payloads; no cross-status order IDs exist.
5. `is_test=True` rows are removed. Cancelled orders are excluded from the delivered-order dataset. Refund rows are not treated as duplicates of their original orders.
6. Refund `order_id` values ending in `-R` link to the base order ID. Refund rows are later, often partial, negative adjustments; their event timestamps are retained separately. Refunds are aggregated only after deduplication.

#### Issue counts, fixes, and reconciliation

| Issue | Raw / detected count | Fix | After / validation |
|---|---:|---|---|
| Duplicate rows | 3,702 excess rows in 3,702 repeated `(order_id,status)` groups; 1,133 exact raw-row excess | Normalize, then deduplicate by order/status | 3,702 removed; 0 conflicting normalized duplicate groups |
| City spelling variants | 13 raw spellings; 102,359 rows changed | Trim/case-fold and map aliases | 4 canonical cities in cleaned orders; 0 unknown |
| Mixed UTC/IST timestamps | 102,224 raw UTC rows; 238,025 naive app rows | Convert legacy UTC to IST; retain app IST | 0 parse failures; normalized range recorded in schema summary |
| Test orders | 917 raw rows / 900 distinct IDs | Remove flagged test orders | 900 deduplicated test orders removed; 0 in cleaned orders |
| Negative refund rows | 10,128 raw rows / 10,005 after dedup; 123 duplicate refund rows | Link by base order ID; retain separately and aggregate | 10,005 refund rows; 0 unmatched; 0 non-negative violations |
| Cancelled orders | 8,793 raw rows | Exclude from delivered orders | 8,661 non-test cancelled orders removed after dedup/test; 0 in cleaned orders |
| Orphan customer references | 917 raw rows, all test rows | Remove test orders; validate dimensions | Non-test orphan customer/store/rider counts: 0/0/0; cleaned: 0/0/0 |
| Delivered-minute nulls | 0 delivered rows missing; 18,921 cancelled/refund rows have null as expected | No imputation | 0 cleaned delivered rows missing minutes |
| Test-row numeric anomalies | 171 non-refund test rows have discount > GMV | Removed with test orders; no repair attempted | 0 cleaned rows have discount > GMV |

##### City mapping (raw rows)

| Raw city | Canonical city | Raw rows |
|---|---|---:|
| `BLR` | Bengaluru | 11,501 |
| `Bangalore` | Bengaluru | 11,578 |
| `Bengaluru` | Bengaluru | 80,300 |
| `Bombay` | Mumbai | 15,687 |
| `Gurgaon` | Gurugram | 9,228 |
| `Gurugram` | Gurugram | 42,640 |
| `Hyd` | Hyderabad | 9,035 |
| `Hyderabad` | Hyderabad | 42,111 |
| `Mumbai` | Mumbai | 72,839 |
| `bengaluru ` | Bengaluru | 11,624 |
| `gurugram` | Gurugram | 9,088 |
| `hyderabad ` | Hyderabad | 9,041 |
| `mumbai` | Mumbai | 15,577 |

##### Before/after row reconciliation

| Step | Rows |
|---|---:|
| Raw orders rows | 340,249 |
| Duplicate rows removed | -3,702 |
| Deduplicated rows | 336,547 |
| Deduplicated test orders removed | -900 |
| Non-test cancelled orders removed | -8,661 |
| Refund adjustments retained separately, not in delivered grain | -10,005 |
| **Cleaned delivered orders** | **316,981** |

Status detail:

| Status | Raw rows | After dedup | Stage 1 treatment |
|---|---:|---:|---|
| DELIVERED | 321,328 | 317,851 | 316,981 non-test delivered orders retained |
| CANCELLED | 8,793 | 8,691 | Excluded; 30 test and 8,661 non-test |
| REFUNDED | 10,128 | 10,005 | 10,005 rows retained in `cleaned_refunds.parquet` |

#### Requested question verification

- **Q1:** 316,981 cleaned delivered orders. Query: `SELECT count(*) FROM cleaned_orders;`
- **Q10:** 3,702 duplicate raw rows removed under the declared all-status rule. Query: raw row count minus `deduped_orders` row count. Breakdown: CANCELLED 102, DELIVERED 3,477, REFUNDED 123.
  Alternatives if the answer key excludes refund adjustments: non-refund 3,579; delivered-only 3,477. This convention is explicitly pending confirmation, not silently resolved.
- **Q11:** 102,224 raw UTC rows before any filtering. Query: `SELECT count(*) FROM raw_orders WHERE created_at LIKE '%Z';`. Independent streaming CSV count: 102,224.

These are computed Stage 1 results under the stated rules; no external answer key was used.


## 4. Unit economics and profitability (M2)

### Unit economics — corrected Stage 2 (M2)

#### Calculation contract and audit decision

- Primary margin is exactly `net_revenue - rider_cost - packaging_cost - allocated_store_night_cost`, with `net_revenue = 0.22*(gmv-discount)+delivery_fee`. Full refund GMV is **not** deducted in primary margin.
- The prior full-refund calculation is retained as `refund_adjusted_contribution_margin` sensitivity. Idle store costs are included separately in aggregate totals. Q2 and Q9 refund treatment is unchanged.
- The refund convention is **underspecified** by the brief; both conventions are reported rather than silently choosing one.
- Night is `[00:00,04:00)` IST. Hour bands are one-hour IST bands; the bridge includes all 4 cities × 24 hours plus separate idle rows. `NULLIF(order_count,0)` prevents zero-denominator division.

**Are night orders margin-positive? No.** Primary night margin is INR -631,513.429600 total / INR -21.521775 per order; refund-adjusted sensitivity is INR -1,010,511.709600 / INR -34.437914 per order.

#### National financial bridge

**Table panel 1/3**

| Night/day | Orders | GMV | Discounts | Goods margin | Delivery fees |
| --- | --- | --- | --- | --- | --- |
| day | 144,383 | 83,063,651.18 | 1,693,106.82 | 17,901,519.76 | 2,165,745.00 |
| night | 29,343 | 13,940,154.26 | 318,078.94 | 2,996,856.57 | 339,725.00 |

**Table panel 2/3**

| Night/day | Net revenue | Rider | Packaging | Allocated store | Idle store |
| --- | --- | --- | --- | --- | --- |
| day | 20,067,264.76 | 5,026,270.00 | 1,010,681.00 | 0.00 | 0.00 |
| night | 3,336,581.57 | 1,701,894.00 | 205,401.00 | 2,060,800.00 | 0.00 |

**Table panel 3/3**

| Night/day | Primary total | Primary/order | Refund-adjusted total | Refund-adjusted/order |
| --- | --- | --- | --- | --- |
| day | 14,030,313.76 | 97.174278 | 12,526,531.01 | 86.759044 |
| night | -631,513.43 | -21.521775 | -1,010,511.71 | -34.437914 |


#### City financial bridge and Q7 rankings

**Table panel 1/3**

| City | Night/day | Orders | Net revenue | Rider |
| --- | --- | --- | --- | --- |
| Bengaluru | night | 10,070 | 1,151,934.28 | 584,060.00 |
| Bengaluru | day | 48,679 | 6,756,590.36 | 1,694,742.00 |
| Gurugram | night | 5,239 | 590,355.05 | 303,862.00 |
| Gurugram | day | 25,770 | 3,593,260.12 | 897,068.00 |
| Hyderabad | night | 5,061 | 580,268.83 | 293,538.00 |
| Hyderabad | day | 25,581 | 3,554,118.01 | 890,202.00 |
| Mumbai | night | 8,973 | 1,014,023.42 | 520,434.00 |
| Mumbai | day | 44,353 | 6,163,296.26 | 1,544,258.00 |

**Table panel 2/3**

| City | Night/day | Packaging | Store costs | Primary total |
| --- | --- | --- | --- | --- |
| Bengaluru | night | 70,490.00 | 515,200.00 | -17,815.72 |
| Bengaluru | day | 340,753.00 | 0.00 | 4,721,095.36 |
| Gurugram | night | 36,673.00 | 515,200.00 | -265,379.95 |
| Gurugram | day | 180,390.00 | 0.00 | 2,515,802.12 |
| Hyderabad | night | 35,427.00 | 515,200.00 | -263,896.17 |
| Hyderabad | day | 179,067.00 | 0.00 | 2,484,849.01 |
| Mumbai | night | 62,811.00 | 515,200.00 | -84,421.58 |
| Mumbai | day | 310,471.00 | 0.00 | 4,308,567.26 |

**Table panel 3/3**

| City | Night/day | Primary/order | Refund-adjusted total | Refund-adjusted/order |
| --- | --- | --- | --- | --- |
| Bengaluru | night | -1.769188 | -151,620.88 | -15.056691 |
| Bengaluru | day | 96.984231 | 4,209,743.56 | 86.479664 |
| Gurugram | night | -50.654696 | -332,843.36 | -63.531850 |
| Gurugram | day | 97.625228 | 2,248,971.27 | 87.270907 |
| Hyderabad | night | -52.143089 | -322,097.27 | -63.643010 |
| Hyderabad | day | 97.136508 | 2,225,882.81 | 87.013127 |
| Mumbai | night | -9.408401 | -203,950.19 | -22.729320 |
| Mumbai | day | 97.142634 | 3,841,933.36 | 86.621725 |


| City | Primary rank | Refund-adjusted rank | Primary/order | Refund-adjusted/order | Difference/order |
|---|---:|---:|---:|---:|---:|
| Hyderabad | 1 | 1 | -52.143089 | -63.643010 | 11.499921 |
| Gurugram | 2 | 2 | -50.654696 | -63.531850 | 12.877154 |
| Mumbai | 3 | 3 | -9.408401 | -22.729320 | 13.320919 |
| Bengaluru | 4 | 4 | -1.769188 | -15.056691 | 13.287503 |

City rankings change between conventions: **No**.



## 5. Twelve business questions and answers (M3)

All answers below are retained from the validated answer table. Appendix A contains the complete answer tables and the corresponding producing SQL for every question.

| Question | Verified answer |
|---|---|
| Q1 — Cleaned delivered orders, all 16 weeks | **316,981** |
| Q2 — Net GMV by city since launch | Bengaluru **INR 32,123,771.74**; Mumbai **INR 29,164,027.49**; Gurugram **INR 17,017,372.66**; Hyderabad **INR 16,815,852.52**, ranked descending |
| Q3 — Night share since launch | **16.890391%** (29,343 / 173,726) |
| Q4 — AOV, GMV | Day **INR 575.300771**; night **INR 475.075972** |
| Q5 — On-time | Day **66.584016%**; night **80.312170%** |
| Q6 — Primary contribution margin/order | Day **INR +97.174278**; night **INR -21.521775**. Refund-adjusted sensitivity: day **INR 86.759044**; night **INR -34.437914** |
| Q7 — Most negative city night margin | **Hyderabad**, primary **INR -52.143089/night order**; sensitivity **INR -63.643010**. City rankings do not change |
| Q8 — Night repeat rate | **85.715879%** (7,687 / 8,968 customers) |
| Q9 — Refund rate | Day **1.810398%**; night **2.718752%** |
| Q10 — Duplicate raw rows removed | **3,702** under the retained all-status rule; alternatives are disclosed in the source report |
| Q11 — Raw UTC rows before filtering | **102,224** |
| Q12 — Night orders per assigned user | Control **0.650129**; free delivery **0.746706**; lift **14.854998%** |


## 6. Experiment analysis (M4)

### Stage 3 — Experiment Analysis (M4)

#### Scope and definitions

- Reused the corrected Stage 2 `margin_orders.parquet`, `store_nights.parquet`, Stage 1 `cleaned_orders.parquet`, and the existing assignment/customer files. Stage 1 and Stage 2 processing were not rerun.
- Launch is **2026-09-28 00:00 IST**; night is **[00:00, 04:00) IST**. The eight-week analysis window ends at 2026-11-23 00:00 IST (exclusive).
- ITT includes **all 42,000 assigned customers**, including customers with zero night orders. Customers are the independent units; orders are aggregated to customers before inference.
- Conversion means at least one night order since launch (ever-converted); weekly conversion means at least one night order in that week. Frequency is night orders per assigned user. AOV and per-order margins are ratios of customer-aggregated totals, with customer-level delta-method inference.
- Primary margin uses the corrected literal cost-sheet calculation. Refund-adjusted margin is a separate sensitivity: negative aggregated refund GMV is applied exactly once. The refund convention remains underspecified; Q2/Q9 are unchanged.

#### Randomization, assignment, and compliance

| Check | Result |
|---|---|
| Unique assignment | PASS — 42,000 rows / 42,000 distinct customers; all customer references resolved |
| 50:50 sample ratio | PASS — control 20,902, free_delivery 21,098; exact two-sided binomial p = 0.341349 (chi-square p = 0.338879) |
| Assignment timing | PASS — all assignments dated 2026-09-28; before launch 0, after launch 0 |
| Night-order treatment compliance | PASS — 29,343/29,343 night orders match the assigned fee rule |

Compliance is observable only on orders. Treated night orders have delivery fee INR 0; control night orders have INR 25. Day orders retain INR 15 in both groups. Zero-order customers remain in ITT but cannot be observed for fee compliance.

##### City balance

Overall city × assignment chi-square p = **0.492489**. Standardized differences (SMD) use the pooled customer-level standard deviation; all are below 0.1 in absolute value.

| City | Control share | Treatment share | SMD | p |
|---|---:|---:|---:|---:|
| Bengaluru | 34.058942% | 34.387146% | +0.006917 | 0.478444 |
| Gurugram | 18.170510% | 17.674661% | -0.012928 | 0.185281 |
| Hyderabad | 17.849967% | 17.665182% | -0.004835 | 0.620282 |
| Mumbai | 29.920582% | 30.273012% | +0.007683 | 0.431100 |

##### Pre-launch behavior balance

| Measure | Control | Treatment | Difference | SMD | p |
|---|---:|---:|---:|---:|---:|
| Pre-launch delivered orders | 3.414123 | 3.407574 | -0.006549 | -0.002149 | 0.825681 |
| Pre-launch GMV | INR 1,972.91 | INR 1,961.78 | INR -11.13 | -0.006074 | 0.533723 |
| Pre-launch any-order conversion | 85.766912% | 86.818656% | +1.051744 pp | +0.030584 | 0.001728 |
| Pre-launch night orders | 0.000000 | 0.000000 | +0.000000 | NA (zero variance) | 1.000000 |

**Balance caveat:** prior orders and GMV are balanced, and all estimable SMDs are below 0.1, but pre-launch any-order conversion differs by 1.051744 percentage points (SMD 0.030584; p = 0.001728). This is a small statistically detectable imbalance, so the analysis does not claim perfect randomization. Pre-launch night orders are structurally zero.

##### Sample sizes and ITT totals

**Table panel 1/2**

| Group | Assigned | Ever converted | Zero night-order users | Night orders |
| --- | --- | --- | --- | --- |
| Control | 20,902 | 4,426 | 16,476 | 13,589 |
| Free delivery | 21,098 | 4,542 | 16,556 | 15,754 |

**Table panel 2/2**

| Group | GMV (INR) | Primary margin (INR) | Refund-adjusted margin (INR) |
| --- | --- | --- | --- |
| Control | 6,448,561.05 | -112,991.48 | -289,353.75 |
| Free delivery | 7,491,593.21 | -518,521.94 | -721,157.95 |


#### Overall ITT results

Estimates retain full precision in `experiment_metrics.csv`. Conversion effects are shown in percentage points; other absolute effects use the units in the metric name. Relative lift is shown only where the control baseline is positive and meaningful.

**Table panel 1/2**

| Metric | Control | Treatment | Absolute effect [95% CI] |
| --- | --- | --- | --- |
| night_conversion | 21.175007% | 21.528107% | +0.353100 pp [-0.430746 to +1.136946 pp] |
| night_frequency | 0.650129 | 0.746706 | +0.096577 [+0.066960 to +0.126193] |
| night_aov | INR 474.542722 | INR 475.535941 | INR +0.993219 [INR -4.206611 to +6.193049] |
| primary_margin_per_assigned_user | INR -5.405774 | INR -24.576829 | INR -19.171055 [INR -20.499974 to -17.842137] |
| primary_margin_per_night_order | INR -8.314923 | INR -32.913669 | INR -24.598747 [INR -26.169417 to -23.028076] |
| refund_adjusted_margin_per_assigned_user | INR -13.843353 | INR -34.181342 | INR -20.337990 [INR -22.228804 to -18.447175] |
| refund_adjusted_margin_per_night_order | INR -21.293234 | INR -45.776181 | INR -24.482947 [INR -26.686197 to -22.279697] |

**Table panel 2/2**

| Metric | Relative lift | Two-sided p | Interpretation |
| --- | --- | --- | --- |
| night_conversion | +1.667531% | 0.377278 | No overall ever-conversion increase detected. |
| night_frequency | +14.854998% | 1.661e-10 | Significant frequency increase; Q12 reconciles. |
| night_aov | +0.209300% | 0.708121 | No AOV increase detected. |
| primary_margin_per_assigned_user | — (negative/undefined baseline) | 4.881e-174 | Significantly more negative margin under treatment. |
| primary_margin_per_night_order | — (negative/undefined baseline) | 1.175e-204 | Significantly more negative margin under treatment. |
| refund_adjusted_margin_per_assigned_user | — (negative/undefined baseline) | 4.099e-98 | Significantly more negative margin under treatment. |
| refund_adjusted_margin_per_night_order | — (negative/undefined baseline) | 1.369e-104 | Significantly more negative margin under treatment. |


**Q12 reconciliation:** control = 13,589 / 20,902 = 0.650129 orders/user; free delivery = 15,754 / 21,098 = 0.746706. Lift = 100 × ((15,754/21,098)/(13,589/20,902) − 1) = **14.854998%**. Zero-order users are included in both denominators (16,476 control; 16,556 free delivery).

#### Novelty: all eight post-launch weeks

Weekly analyses use the complete assigned-customer panel each week. Weekly conversion is week-specific and is not additive to ever-conversion. Weekly and early/late p-values are unadjusted; the requested early/late comparison is the focused novelty check. Full estimates and intervals for every metric are in `weekly_experiment.csv`.

##### Conversion and frequency gaps

**Table panel 1/2**

| Week (dates) | Conversion control → treatment | Gap [95% CI], pp | p |
| --- | --- | --- | --- |
| 1 (2026-09-28 to 2026-10-05) | 6.6118% → 8.5743% | +1.9625 [+1.4563, +2.4687] | 3.054e-14 |
| 2 (2026-10-05 to 2026-10-12) | 6.7458% → 8.1430% | +1.3972 [+0.8954, +1.8990] | 4.868e-08 |
| 3 (2026-10-12 to 2026-10-19) | 7.0854% → 7.6690% | +0.5835 [+0.0836, +1.0835] | 0.022160 |
| 4 (2026-10-19 to 2026-10-26) | 6.7458% → 7.4841% | +0.7384 [+0.2467, +1.2300] | 0.003246 |
| 5 (2026-10-26 to 2026-11-02) | 6.7840% → 7.3135% | +0.5294 [+0.0399, +1.0190] | 0.034035 |
| 6 (2026-11-02 to 2026-11-09) | 6.8893% → 7.5410% | +0.6517 [+0.1569, +1.1465] | 0.009845 |
| 7 (2026-11-09 to 2026-11-16) | 6.7697% → 7.1903% | +0.4206 [-0.0668, +0.9079] | 0.090770 |
| 8 (2026-11-16 to 2026-11-23) | 7.1668% → 6.9248% | -0.2420 [-0.7315, +0.2476] | 0.332692 |

**Table panel 2/2**

| Week (dates) | Frequency control → treatment | Gap [95% CI] | p |
| --- | --- | --- | --- |
| 1 (2026-09-28 to 2026-10-05) | 0.079370 → 0.108399 | +0.029029 [+0.022236, +0.035821] | 5.608e-17 |
| 2 (2026-10-05 to 2026-10-12) | 0.078892 → 0.100341 | +0.021449 [+0.014909, +0.027990] | 1.307e-10 |
| 3 (2026-10-12 to 2026-10-19) | 0.085111 → 0.095364 | +0.010253 [+0.003652, +0.016854] | 0.002333 |
| 4 (2026-10-19 to 2026-10-26) | 0.079035 → 0.090435 | +0.011400 [+0.005114, +0.017685] | 3.788e-04 |
| 5 (2026-10-26 to 2026-11-02) | 0.080136 → 0.088302 | +0.008166 [+0.001853, +0.014479] | 0.011233 |
| 6 (2026-11-02 to 2026-11-09) | 0.081475 → 0.091667 | +0.010192 [+0.003811, +0.016573] | 0.001745 |
| 7 (2026-11-09 to 2026-11-16) | 0.081858 → 0.087970 | +0.006112 [-0.000306, +0.012530] | 0.061954 |
| 8 (2026-11-16 to 2026-11-23) | 0.084250 → 0.084226 | -0.000024 [-0.006317, +0.006268] | 0.993956 |


##### AOV and margin gaps

Each cell is treatment − control [95% CI]; p is two-sided. Margin values are INR per assigned user or per night order, as labelled.

| Week | AOV gap | Primary margin/user gap | Primary margin/order gap | Refund margin/user gap | Refund margin/order gap |
|---|---|---|---|---|---|
| 1 | INR +9.412457 [INR -4.717722 to +23.542635]; p=0.191690 | INR -2.767105 [INR -3.142312 to -2.391899]; p=3.125e-47 | INR -24.207437 [INR -27.856901 to -20.557974]; p=1.433e-38 | INR -3.086733 [INR -3.621772 to -2.551693]; p=1.339e-29 | INR -24.119343 [INR -29.317080 to -18.921606]; p=9.847e-20 |
| 2 | INR -2.009609 [INR -16.755004 to +12.735787]; p=0.789374 | INR -2.630117 [INR -2.989820 to -2.270414]; p=1.822e-46 | INR -25.152599 [INR -28.812413 to -21.492785]; p=2.850e-41 | INR -3.021462 [INR -3.616694 to -2.426230]; p=2.702e-23 | INR -25.883387 [INR -32.009600 to -19.757174]; p=1.256e-16 |
| 3 | INR -2.243181 [INR -16.294779 to +11.808418]; p=0.754362 | INR -2.476800 [INR -2.833587 to -2.120013]; p=4.554e-42 | INR -25.329390 [INR -28.891841 to -21.766940]; p=4.806e-44 | INR -2.594390 [INR -3.136645 to -2.052135]; p=7.082e-21 | INR -25.272044 [INR -30.735632 to -19.808457]; p=1.285e-19 |
| 4 | INR +3.181588 [INR -11.547040 to +17.910216]; p=0.672012 | INR -2.203202 [INR -2.566282 to -1.840122]; p=1.453e-32 | INR -22.906919 [INR -26.706199 to -19.107639]; p=3.565e-32 | INR -2.598335 [INR -3.160460 to -2.036209]; p=1.365e-19 | INR -25.749226 [INR -31.646429 to -19.852023]; p=1.185e-17 |
| 5 | INR +1.999275 [INR -13.214766 to +17.213315]; p=0.796743 | INR -2.320847 [INR -2.692502 to -1.949193]; p=2.206e-34 | INR -25.322275 [INR -29.203977 to -21.440574]; p=2.300e-37 | INR -2.578233 [INR -3.139873 to -2.016593]; p=2.407e-19 | INR -27.083067 [INR -33.006307 to -21.159826]; p=3.320e-19 |
| 6 | INR +1.777238 [INR -13.176637 to +16.731113]; p=0.815806 | INR -2.299616 [INR -2.662758 to -1.936473]; p=2.608e-35 | INR -24.133658 [INR -27.923324 to -20.343993]; p=1.086e-35 | INR -2.321067 [INR -2.864779 to -1.777354]; p=6.082e-17 | INR -22.821919 [INR -28.536501 to -17.107338]; p=5.091e-15 |
| 7 | INR -1.390728 [INR -16.288791 to +13.507335]; p=0.854825 | INR -2.282241 [INR -2.642687 to -1.921795]; p=2.669e-35 | INR -25.215161 [INR -28.943371 to -21.486950]; p=4.996e-40 | INR -2.041564 [INR -2.624784 to -1.458344]; p=6.930e-12 | INR -21.428132 [INR -27.713581 to -15.142683]; p=2.388e-11 |
| 8 | INR -2.373140 [INR -17.342519 to +12.596239]; p=0.756009 | INR -2.191127 [INR -2.563084 to -1.819170]; p=8.633e-31 | INR -26.017644 [INR -29.990534 to -22.044754]; p=1.217e-37 | INR -2.096207 [INR -2.634465 to -1.557949]; p=2.339e-14 | INR -24.894161 [INR -30.674626 to -19.113696]; p=3.245e-17 |

The conversion gap is largest in week 1 and is near zero or negative by week 8. Frequency shows the same attenuation. AOV gaps have intervals spanning zero in every week. Primary and refund-adjusted margin gaps remain negative in every week; this is not evidence of a sustained profitability benefit.

##### First two weeks versus final two weeks

Early = weeks 1–2 (2026-09-28 through 2026-10-11); late = weeks 7–8 (2026-11-09 through 2026-11-22). For mean outcomes, each customer’s late-minus-early change is calculated before the treatment–control difference-in-differences (DiD). Ratio outcomes use the corresponding customer-level linearized changes, retaining within-customer covariance. Intervals are 95% CIs for DiD.

| Metric | Control early → late (change) | Treatment early → late (change) | DiD [95% CI] | p |
|---|---|---|---|---|
| night_conversion | 11.2956% → 11.7357% (+0.4401 pp) | 13.6127% → 11.9206% (-1.6921 pp) | -2.1323 pp [-2.7638, -1.5007] | 3.693e-11 |
| night_frequency | 0.1583 → 0.1661 (+0.0078) | 0.2087 → 0.1722 (-0.0365) | -0.0444 [-0.0558, -0.0330] | 2.348e-14 |
| night_aov | INR 472.6598 → INR 476.0848 (INR +3.4250) | INR 476.2543 → INR 474.1248 (INR -2.1296) | INR -5.5546 [INR -20.3251, INR +9.2159] | 0.461072 |
| primary_margin_per_assigned_user | INR -0.7820 → INR -1.6719 (INR -0.8899) | INR -6.1792 → INR -6.1453 (INR +0.0339) | INR +0.9239 [INR +0.2200, INR +1.6277] | 0.010100 |
| primary_margin_per_night_order | INR -4.9412 → INR -10.0652 (INR -5.1240) | INR -29.6025 → INR -35.6876 (INR -6.0852) | INR -0.9611 [INR -4.6229, INR +2.7006] | 0.606924 |
| refund_adjusted_margin_per_assigned_user | INR -2.8517 → INR -3.9282 (INR -1.0764) | INR -8.9599 → INR -8.0659 (INR +0.8940) | INR +1.9704 [INR +0.8786, INR +3.0622] | 4.046e-04 |
| refund_adjusted_margin_per_night_order | INR -18.0190 → INR -23.6481 (INR -5.6291) | INR -42.9238 → INR -46.8414 (INR -3.9176) | INR +1.7115 [INR -4.0411, INR +7.4642] | 0.559801 |

The early/late DiD is negative for conversion and frequency, consistent with attenuation of the early engagement lift. Positive DiD for some per-assigned-user margin rows means the negative treatment–control gap narrowed relative to control; it does **not** mean the waiver produced positive absolute margin. AOV and per-order margin novelty effects are uncertain.

#### Business interpretation

- **Conversion:** the waiver does not significantly increase ever-conversion over the full eight weeks (absolute effect 0.353100 pp; 95% CI includes zero). The early weekly lift fades, so a sustained conversion claim is unsupported.
- **Frequency:** the waiver increases night orders per assigned user by 0.650129 → 0.746706, an absolute +0.096577 and **14.854998% relative lift**. This is statistically significant overall, but the early/late DiD shows that the effect is not sustained at the initial magnitude.
- **AOV:** no statistically significant AOV increase is detected; the waiver should not be described as increasing basket value.
- **Profitability:** treatment is significantly worse for primary and refund-adjusted margin per assigned user and per night order. The waiver increases order volume but does not improve contribution profitability under the corrected cost allocation.
- **Randomized versus observational:** these ITT estimates identify the effect of assigning the delivery-fee waiver. They do not identify a causal night-versus-day delivery effect. The Stage 2 night margin result (primary INR -21.521775/order; refund-adjusted INR -34.437914/order) is observational and may reflect customer, order, city, and cost-mix differences.
- **Shared fixed costs:** the existing allocation applies INR 2,300 per enabled store-night, including zero-order nights, equally across occupied orders and preserves idle costs separately. Reused totals are INR 2,060,800.00 allocated and INR 0.00 idle across 896 store-nights (0 with zero orders); Stage 2 was not recomputed.
- **Limitations and selection bias:** the refund convention is underspecified; compliance is observable only for customers with orders; ratio/per-order outcomes condition on ordering, and because the waiver changes ordering, this conditioning can induce selection bias. Weekly and early/late p-values are unadjusted; the small pre-launch conversion imbalance plus attenuation warrant caution. No causal sustained-effect or night-delivery profitability claim is made.



## 7. Interactive dashboard overview (M5)

The validated Streamlit dashboard provides six KPI cards, City/Hour band/Week/Experiment group/Day-Night filters, Reset filters, city → store and day/night → hourly drill-downs, executive trends, unit economics, and separately labelled full-experiment insights. It defaults to since-launch and uses cached compact loading.

| Validation area | Retained result |
|---|---|
| Reference and filter reconciliation | 10 reference checks; 9 DuckDB filter checks |
| Interaction tests | 12 AppTest tests passed |
| Presentation/browser inspection | Light theme and 1200×750 layout inspected; no page-level horizontal overflow |
| Preservation | 9 hashes unchanged; four parquet filenames unchanged |
| Server smoke test | Health and root endpoints returned HTTP 200 |


## 8. AI judgment and verification (M7)

### AI judgment log — Stage 2 audit correction

#### Original assumption

Arena generated the cleaning, financial and experiment queries. An AI-assisted review compared the margin expression against the cost sheet and flagged a validation check that always passed. Arena initially treated the aggregated negative `refund_gmv` as an additional full deduction in contribution margin, using `net_revenue_after_refund` in the order margin. That was an AI assumption, not an official cost-sheet requirement.

#### Verification against the cost sheet

The official `dataset/cost_sheet.json` specifies `net_revenue = 0.22 * (gmv - discount) + delivery_fee`; it does not specify a full refund deduction in the primary margin formula. Q2 and Q9 separately require refund-aware calculations, and those treatments were left unchanged. The refund convention for contribution margin is therefore underspecified.

#### Ineffective validation

- The prior `refund_identity_errors` check verified only `net_revenue_after_refund = net_revenue + refund_gmv`; it could pass while the primary margin contained the wrong refund assumption.
- The prior `assert len([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]) == 12` was tautological and did not validate producing queries or displayed answers.

#### Corrections and measured impact

Primary margin now follows the literal cost-sheet formula. The prior calculation is retained separately as a refund-adjusted sensitivity. Q6/Q7 were recalculated under both conventions, and the city/hour bridge now includes all financial components and `NULLIF` zero-denominator handling.

| Measure | Previous full-refund | Corrected primary | Primary minus previous |
|---|---:|---:|---:|
| Q6 day margin/order | 86.759044 | 97.174278 | 10.415234 |
| Q6 night margin/order | -34.437914 | -21.521775 | 12.916139 |
| Q7 Hyderabad margin/night order | -63.643010 | -52.143089 | 11.499921 |

City rankings change: **No**. Primary ranking (most negative first): Hyderabad, Gurugram, Mumbai, Bengaluru. Sensitivity ranking: Hyderabad, Gurugram, Mumbai, Bengaluru.

#### Validation evidence

Independent component reconciliation maximum absolute difference: 0.00000006. Unaffected Q2–Q5, Q8, Q9, and Q12 base-query results were unchanged. Displayed answers were checked against direct base queries or independent component calculations. No external evidence was invented or used.

## 9. Limitations and recommendations

- **Q10 convention:** the retained primary answer is 3,702 duplicate raw rows across all statuses. If the answer key excludes refund adjustments, the disclosed alternatives are 3,579 non-refund and 3,477 delivered-only rows; confirmation remains pending.
- **Refund convention:** primary and refund-adjusted margins are both reported. Q2 and Q9 refund treatments are unchanged.
- **Causal boundary:** the waiver ITT estimates identify assignment effects. Night/day margin comparisons are observational and may reflect customer, order, city and cost mix; they do not identify the effect of terminating midnight delivery.
- **Fixed costs:** no claim is made that terminating midnight delivery will necessarily recover allocated fixed costs. Contribution margin is not net profit.
- **Experiment caveats:** a small pre-launch conversion imbalance is disclosed. Per-order ratios and compliance among ordering customers can be selection-biased. Weekly and early/late p-values are unadjusted.
- **Novelty:** early engagement gains attenuate; no sustained habit or profitability benefit is claimed.
- **Dashboard scope:** filtered margins retain the existing order-level allocation and do not reallocate fixed costs.

**Recommended actions:** pause scaling of midnight delivery and the universal waiver; retain controlled city-level night and targeted fee tests; monitor contribution and fixed-cost behavior; resolve refund and Q10 conventions before public submission.


## 10. Technical appendices

### Appendix A — Q1–Q12 answers and producing SQL

The following is the validated answer table, including every question answer and its corresponding SQL. Q10/Q11 are retained Stage 1 answers; their queries were not rerun for this report.

### Answer table — M2/M3 (corrected Stage 2)

Primary margin follows `net_revenue = 0.22*(gmv-discount)+delivery_fee` literally. The full-refund calculation is retained only as a labelled sensitivity. Q2 and Q9 refund treatment is unchanged. Currency/rates are displayed to six decimals; calculations retain full precision.

Q2–Q9 and Q12 queries below were executed against the corrected artifacts. Q10/Q11 are retained Stage 1 answers; their actual producing SQL is included for reproduction but was not rerun in this correction. Shared base parquet files are referenced directly.

#### Q1 — Cleaned delivered orders (all 16 weeks)

**Answer: 316,981**

```sql
SELECT count(*) FROM read_parquet('cleaned_orders.parquet');
```

#### Q2 — Net GMV by city since launch, ranked

| Rank | City | Net GMV (INR) |
|---:|---|---:|
| 1 | Bengaluru | 32,123,771.740000 |
| 2 | Mumbai | 29,164,027.490000 |
| 3 | Gurugram | 17,017,372.660000 |
| 4 | Hyderabad | 16,815,852.520000 |

```sql
WITH x AS (
    SELECT city,sum(gmv+refund_gmv) AS net_gmv
    FROM read_parquet('cleaned_orders.parquet')
    WHERE since_launch GROUP BY city
)
SELECT row_number() OVER (ORDER BY net_gmv DESC) AS rank,city,net_gmv
FROM x ORDER BY net_gmv DESC;
```

#### Q3 — Night share of orders since launch

**Answer: 16.890391%** (29,343 night orders / 173,726 total orders).

```sql
SELECT 100.0*count(*) FILTER(WHERE is_night)/count(*) AS night_order_share_pct,
    count(*) AS total_orders,count(*) FILTER(WHERE is_night) AS night_orders
    FROM read_parquet('cleaned_orders.parquet') WHERE since_launch;
```

#### Q4 — AOV by night/day since launch

| Night/day | Orders | AOV (GMV, INR) |
|---|---:|---:|
| day | 144,383 | 575.300771 |
| night | 29,343 | 475.075972 |

```sql
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS night_day,
    count(*) AS order_count,avg(gmv) AS aov_gmv
    FROM read_parquet('cleaned_orders.parquet') WHERE since_launch
    GROUP BY 1 ORDER BY 1;
```

#### Q5 — On-time percentage by night/day since launch

| Night/day | Orders | On-time % |
|---|---:|---:|
| day | 144,383 | 66.584016% |
| night | 29,343 | 80.312170% |

```sql
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS night_day,
    100.0*sum(CASE WHEN delivered_minutes<=promised_minutes THEN 1.0 ELSE 0.0 END)/count(*) AS on_time_pct,
    count(*) AS order_count
    FROM read_parquet('cleaned_orders.parquet') WHERE since_launch
    GROUP BY 1 ORDER BY 1;
```

#### Q6 — Contribution margin per order under both conventions

**Table panel 1/2**

| Night/day | Orders | Primary total | Primary/order |
| --- | --- | --- | --- |
| day | 144,383 | 14,030,313.759200 | 97.174278 |
| night | 29,343 | -631,513.429600 | -21.521775 |

**Table panel 2/2**

| Night/day | Refund-adjusted total | Refund-adjusted/order | Primary minus previous/order |
| --- | --- | --- | --- |
| day | 12,526,531.009200 | 86.759044 | 10.415234 |
| night | -1,010,511.709600 | -34.437914 | 12.916139 |


**Night orders are not margin-positive under either convention.** The refund convention is underspecified; primary follows the literal cost sheet and the sensitivity retains the prior full-refund treatment.

```sql
WITH order_rows AS (
    SELECT night_day,count(*) AS order_count,sum(net_revenue) AS net_revenue,
           sum(rider_cost) AS rider_cost,sum(packaging_cost) AS packaging_cost,
           sum(allocated_store_night_cost) AS allocated_cost,sum(refund_gmv) AS refunds
    FROM read_parquet('margin_orders.parquet') GROUP BY night_day
), idle AS (SELECT sum(idle_store_night_cost) AS idle_cost FROM read_parquet('store_nights.parquet')),
calculated AS (
    SELECT o.*,
      o.net_revenue-o.rider_cost-o.packaging_cost-o.allocated_cost
        -CASE WHEN o.night_day='night' THEN i.idle_cost ELSE 0.0 END AS primary_total,
      o.net_revenue+o.refunds-o.rider_cost-o.packaging_cost-o.allocated_cost
        -CASE WHEN o.night_day='night' THEN i.idle_cost ELSE 0.0 END AS sensitivity_total
    FROM order_rows o CROSS JOIN idle i
)
SELECT night_day,order_count,primary_total,
       primary_total/NULLIF(order_count,0) AS primary_per_order,
       sensitivity_total,sensitivity_total/NULLIF(order_count,0) AS sensitivity_per_order,
       (primary_total-sensitivity_total)/NULLIF(order_count,0) AS difference_per_order
FROM calculated ORDER BY night_day;
```

#### Q7 — Most negative city night margin under both conventions

**Table panel 1/2**

| City | Orders | Primary total | Primary/order | Previous full-refund/order |
| --- | --- | --- | --- | --- |
| Hyderabad | 5,061 | -263,896.174400 | -52.143089 | -63.643010 |
| Gurugram | 5,239 | -265,379.951800 | -50.654696 | -63.531850 |
| Mumbai | 8,973 | -84,421.580600 | -9.408401 | -22.729320 |
| Bengaluru | 10,070 | -17,815.722800 | -1.769188 | -15.056691 |

**Table panel 2/2**

| City | Difference/order | Primary rank | Refund-adjusted rank |
| --- | --- | --- | --- |
| Hyderabad | 11.499921 | 1 | 1 |
| Gurugram | 12.877154 | 2 | 2 |
| Mumbai | 13.320919 | 3 | 3 |
| Bengaluru | 13.287503 | 4 | 4 |


**Q7 primary:** Hyderabad at INR -52.143089/night order. **Refund-adjusted sensitivity:** Hyderabad at INR -63.643010/night order.
**City rankings change: No.**

```sql
WITH order_rows AS (
    SELECT city,count(*) AS order_count,sum(net_revenue) AS net_revenue,
           sum(rider_cost) AS rider_cost,sum(packaging_cost) AS packaging_cost,
           sum(allocated_store_night_cost) AS allocated_cost,sum(refund_gmv) AS refunds
    FROM read_parquet('margin_orders.parquet') WHERE is_night GROUP BY city
), idle AS (SELECT city,sum(idle_store_night_cost) AS idle_cost
    FROM read_parquet('store_nights.parquet') GROUP BY city),
calculated AS (
    SELECT o.city,o.order_count,
      o.net_revenue-o.rider_cost-o.packaging_cost-o.allocated_cost-coalesce(i.idle_cost,0.0) AS primary_total,
      o.net_revenue+o.refunds-o.rider_cost-o.packaging_cost-o.allocated_cost-coalesce(i.idle_cost,0.0) AS sensitivity_total
    FROM order_rows o LEFT JOIN idle i ON i.city=o.city
), ranked AS (
    SELECT *,primary_total/NULLIF(order_count,0) AS primary_per_order,
           sensitivity_total/NULLIF(order_count,0) AS sensitivity_per_order
    FROM calculated
)
SELECT city,order_count,primary_total,primary_per_order,sensitivity_total,sensitivity_per_order,
       row_number() OVER (ORDER BY primary_per_order) AS primary_rank,
       row_number() OVER (ORDER BY sensitivity_per_order) AS sensitivity_rank
FROM ranked ORDER BY primary_per_order;
```

#### Q8 — Night repeat rate

**Answer: 85.715879%** — 7,687 repeat customers / 8,968 customers with a night order. Repeat means two or more night orders since launch.

```sql
WITH n AS (
    SELECT customer_id,count(*) AS night_order_count
    FROM read_parquet('cleaned_orders.parquet')
    WHERE since_launch AND is_night GROUP BY customer_id
)
SELECT 100.0*count(*) FILTER(WHERE night_order_count>=2)/count(*) AS night_repeat_rate_pct,
       count(*) AS customers_with_night_order,
       count(*) FILTER(WHERE night_order_count>=2) AS repeat_customers
FROM n;
```

#### Q9 — Refund rate by original order night/day (unchanged)

| Night/day | Gross GMV (INR) | Refunded GMV (INR) | Refund rate |
|---|---:|---:|---:|
| day | 83,063,651.180000 | 1,503,782.750000 | 1.810398% |
| night | 13,940,154.260000 | 378,998.280000 | 2.718752% |
Refunded GMV is the positive magnitude of negative aggregated refunds; denominator is gross GMV.

```sql
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS night_day,
    sum(gmv) AS gross_gmv,-sum(refund_gmv) AS refunded_gmv,
    100.0*(-sum(refund_gmv))/sum(gmv) AS refund_rate_pct,count(*) AS order_count
    FROM read_parquet('cleaned_orders.parquet') WHERE since_launch
    GROUP BY 1 ORDER BY 1;
```

#### Q10 — Duplicate rows removed (retained primary)

**Answer (primary, retained): 3,702 duplicate raw rows removed.**

Status breakdown: CANCELLED 102, DELIVERED 3,477, REFUNDED 123.

Existing alternatives: non-refund 3,579; delivered-only 3,477.

The refund convention for margin does not alter this Stage 1 answer.

```sql
WITH raw AS (
    SELECT * FROM read_csv_auto('dataset/orders.csv',header=true,all_varchar=true)
), normalized AS (
    SELECT order_id,status,source_system,created_at,city,
      CASE WHEN source_system='legacy_pos' THEN
        try_cast(replace(replace(created_at,'T',' '),'Z','') AS TIMESTAMP)+interval '5 hours 30 minutes'
        ELSE try_cast(replace(replace(created_at,'T',' '),'Z','') AS TIMESTAMP) END AS created_at_ist,
      CASE WHEN lower(trim(city)) IN ('blr','bangalore','bengaluru') THEN 'Bengaluru'
        WHEN lower(trim(city)) IN ('bombay','mumbai') THEN 'Mumbai'
        WHEN lower(trim(city)) IN ('gurgaon','gurugram') THEN 'Gurugram'
        WHEN lower(trim(city)) IN ('hyd','hyderabad') THEN 'Hyderabad' ELSE trim(city) END AS city_normalized
    FROM raw
), deduped AS (
    SELECT * FROM normalized QUALIFY row_number() OVER (
      PARTITION BY order_id,status
      ORDER BY CASE source_system WHEN 'app' THEN 0 ELSE 1 END,created_at,city
    )=1
)
SELECT (SELECT count(*) FROM raw)-(SELECT count(*) FROM deduped) AS duplicate_rows_removed_all_statuses;

-- Retained Stage 1 status breakdown:
SELECT status,count(*)-count(DISTINCT order_id) AS duplicate_rows
FROM normalized_orders GROUP BY status ORDER BY status;
```

#### Q11 — Raw UTC rows before filtering (retained)

**Answer: 102,224**

```sql
SELECT count(*) FROM read_csv_auto('dataset/orders.csv',header=true,all_varchar=true) WHERE created_at LIKE '%Z';
```

#### Q12 — Night orders per assigned user and lift (unchanged)

| Group | Assigned users | Night orders | Night orders/user | Zero-order users | Lift |
|---|---:|---:|---:|---:|---:|
| control | 20,902 | 13,589 | 0.650129 | 16,476 | 14.854998% |
| free_delivery | 21,098 | 15,754 | 0.746706 | 16,556 | 14.854998% |

All 42,000 assigned users are included, including zero-order customers.

```sql
WITH night_orders AS (
    SELECT customer_id,count(*) AS night_orders
    FROM read_parquet('cleaned_orders.parquet')
    WHERE since_launch AND is_night GROUP BY customer_id
), per_user AS (
    SELECT a.customer_id,a.experiment_group,coalesce(n.night_orders,0) AS night_orders
    FROM read_csv_auto('dataset/experiment_assignment.csv',header=true) a
    LEFT JOIN night_orders n ON n.customer_id=a.customer_id
), group_metrics AS (
    SELECT experiment_group,count(*) AS assigned_users,sum(night_orders) AS night_orders,
           avg(night_orders) AS rate,count(*) FILTER(WHERE night_orders=0) AS zero_order_users
    FROM per_user GROUP BY experiment_group
)
SELECT experiment_group,assigned_users,night_orders,rate,zero_order_users,
       100.0*(max(CASE WHEN experiment_group='free_delivery' THEN rate END) OVER ()
              /max(CASE WHEN experiment_group='control' THEN rate END) OVER ()-1.0) AS pct_lift
FROM group_metrics ORDER BY experiment_group;
```


### Appendix B — Complete city × hour-band financial bridge

The validated source contains **100 rows** (4 cities × 24 hour bands plus 4 idle-store-night rows) and **19 fields**. The original wide table is presented losslessly in two linked panels below; join on City, Hour band, Night/day and Row type. Values are copied without recalculation. `NULL` denotes a zero-denominator ratio.

#### B1 — Demand and revenue components

| City | Hour band | Night/day | Row type | Orders | GMV | Discounts | Goods margin | Delivery fees | Net revenue |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Bengaluru | 00:00-01:00 | night | orders | 4,223 | 2,019,107.39 | 45,122.65 | 434,276.64 | 49,950.00 | 484,226.64 |
| Bengaluru | 01:00-02:00 | night | orders | 3,025 | 1,435,365.63 | 31,976.85 | 308,745.53 | 34,775.00 | 343,520.53 |
| Bengaluru | 02:00-03:00 | night | orders | 1,807 | 867,862.97 | 20,529.44 | 186,413.38 | 21,450.00 | 207,863.38 |
| Bengaluru | 03:00-04:00 | night | orders | 1,015 | 484,290.26 | 10,546.05 | 104,223.73 | 12,100.00 | 116,323.73 |
| Bengaluru | 04:00-05:00 | day | orders | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Bengaluru | 05:00-06:00 | day | orders | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Bengaluru | 06:00-07:00 | day | orders | 491 | 287,216.83 | 6,323.33 | 61,796.57 | 7,365.00 | 69,161.57 |
| Bengaluru | 07:00-08:00 | day | orders | 941 | 554,931.50 | 9,979.38 | 119,889.47 | 14,115.00 | 134,004.47 |
| Bengaluru | 08:00-09:00 | day | orders | 1,439 | 821,179.78 | 16,549.54 | 177,018.65 | 21,585.00 | 198,603.65 |
| Bengaluru | 09:00-10:00 | day | orders | 1,995 | 1,133,744.46 | 21,385.39 | 244,719.00 | 29,925.00 | 274,644.00 |
| Bengaluru | 10:00-11:00 | day | orders | 2,430 | 1,400,659.34 | 28,171.85 | 301,947.25 | 36,450.00 | 338,397.25 |
| Bengaluru | 11:00-12:00 | day | orders | 2,971 | 1,690,899.48 | 33,305.66 | 364,670.64 | 44,565.00 | 409,235.64 |
| Bengaluru | 12:00-13:00 | day | orders | 2,884 | 1,666,383.92 | 35,610.47 | 358,770.16 | 43,260.00 | 402,030.16 |
| Bengaluru | 13:00-14:00 | day | orders | 2,432 | 1,432,743.91 | 29,633.32 | 308,684.33 | 36,480.00 | 345,164.33 |
| Bengaluru | 14:00-15:00 | day | orders | 2,485 | 1,448,914.74 | 30,139.81 | 312,130.48 | 37,275.00 | 349,405.48 |
| Bengaluru | 15:00-16:00 | day | orders | 2,402 | 1,404,716.04 | 31,685.98 | 302,066.61 | 36,030.00 | 338,096.61 |
| Bengaluru | 16:00-17:00 | day | orders | 2,979 | 1,726,862.58 | 32,748.89 | 372,705.01 | 44,685.00 | 417,390.01 |
| Bengaluru | 17:00-18:00 | day | orders | 3,426 | 1,948,426.06 | 37,197.26 | 420,470.34 | 51,390.00 | 471,860.34 |
| Bengaluru | 18:00-19:00 | day | orders | 3,881 | 2,209,595.59 | 48,048.17 | 475,540.43 | 58,215.00 | 533,755.43 |
| Bengaluru | 19:00-20:00 | day | orders | 4,562 | 2,581,220.15 | 48,857.79 | 557,119.72 | 68,430.00 | 625,549.72 |
| Bengaluru | 20:00-21:00 | day | orders | 4,459 | 2,550,122.89 | 53,237.41 | 549,314.81 | 66,885.00 | 616,199.81 |
| Bengaluru | 21:00-22:00 | day | orders | 3,945 | 2,277,009.82 | 47,084.21 | 490,583.63 | 59,175.00 | 549,758.63 |
| Bengaluru | 22:00-23:00 | day | orders | 3,023 | 1,697,963.21 | 35,433.77 | 365,756.48 | 45,345.00 | 411,101.48 |
| Bengaluru | 23:00-24:00 | day | orders | 1,934 | 1,129,712.15 | 24,158.57 | 243,221.79 | 29,010.00 | 272,231.79 |
| Bengaluru | IDLE_STORE_NIGHT | night | idle_store_nights | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Gurugram | 00:00-01:00 | night | orders | 2,118 | 996,690.85 | 23,504.36 | 214,101.03 | 23,975.00 | 238,076.03 |
| Gurugram | 01:00-02:00 | night | orders | 1,589 | 745,816.12 | 17,109.07 | 160,315.55 | 17,675.00 | 177,990.55 |
| Gurugram | 02:00-03:00 | night | orders | 967 | 456,965.28 | 10,120.56 | 98,305.84 | 11,475.00 | 109,780.84 |
| Gurugram | 03:00-04:00 | night | orders | 565 | 270,146.31 | 6,475.26 | 58,007.63 | 6,500.00 | 64,507.63 |
| Gurugram | 04:00-05:00 | day | orders | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Gurugram | 05:00-06:00 | day | orders | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Gurugram | 06:00-07:00 | day | orders | 262 | 150,750.65 | 3,449.62 | 32,406.23 | 3,930.00 | 36,336.23 |
| Gurugram | 07:00-08:00 | day | orders | 527 | 295,860.21 | 6,256.43 | 63,712.83 | 7,905.00 | 71,617.83 |
| Gurugram | 08:00-09:00 | day | orders | 730 | 420,513.53 | 9,927.20 | 90,328.99 | 10,950.00 | 101,278.99 |
| Gurugram | 09:00-10:00 | day | orders | 1,052 | 610,294.33 | 11,591.38 | 131,714.65 | 15,780.00 | 147,494.65 |
| Gurugram | 10:00-11:00 | day | orders | 1,283 | 732,499.71 | 13,321.31 | 158,219.25 | 19,245.00 | 177,464.25 |
| Gurugram | 11:00-12:00 | day | orders | 1,559 | 907,918.23 | 19,257.80 | 195,505.29 | 23,385.00 | 218,890.29 |
| Gurugram | 12:00-13:00 | day | orders | 1,597 | 951,172.57 | 17,809.52 | 205,339.87 | 23,955.00 | 229,294.87 |
| Gurugram | 13:00-14:00 | day | orders | 1,279 | 739,156.80 | 15,457.28 | 159,213.89 | 19,185.00 | 178,398.89 |
| Gurugram | 14:00-15:00 | day | orders | 1,295 | 743,025.74 | 14,979.09 | 160,170.26 | 19,425.00 | 179,595.26 |
| Gurugram | 15:00-16:00 | day | orders | 1,308 | 743,188.82 | 16,325.04 | 159,910.03 | 19,620.00 | 179,530.03 |
| Gurugram | 16:00-17:00 | day | orders | 1,642 | 965,416.78 | 20,569.12 | 207,866.49 | 24,630.00 | 232,496.49 |
| Gurugram | 17:00-18:00 | day | orders | 1,837 | 1,050,205.97 | 22,987.56 | 225,988.05 | 27,555.00 | 253,543.05 |
| Gurugram | 18:00-19:00 | day | orders | 2,135 | 1,223,378.31 | 25,198.06 | 263,599.66 | 32,025.00 | 295,624.66 |
| Gurugram | 19:00-20:00 | day | orders | 2,301 | 1,329,175.99 | 27,805.69 | 286,301.47 | 34,515.00 | 320,816.47 |
| Gurugram | 20:00-21:00 | day | orders | 2,281 | 1,315,747.15 | 27,299.54 | 283,458.47 | 34,215.00 | 317,673.47 |
| Gurugram | 21:00-22:00 | day | orders | 2,071 | 1,200,057.75 | 24,946.58 | 258,524.46 | 31,065.00 | 289,589.46 |
| Gurugram | 22:00-23:00 | day | orders | 1,593 | 915,298.15 | 16,349.92 | 197,768.61 | 23,895.00 | 221,663.61 |
| Gurugram | 23:00-24:00 | day | orders | 1,018 | 588,387.67 | 12,562.11 | 126,681.62 | 15,270.00 | 141,951.62 |
| Gurugram | IDLE_STORE_NIGHT | night | idle_store_nights | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Hyderabad | 00:00-01:00 | night | orders | 2,133 | 1,021,388.06 | 24,016.46 | 219,421.75 | 25,250.00 | 244,671.75 |
| Hyderabad | 01:00-02:00 | night | orders | 1,476 | 703,982.79 | 17,055.77 | 151,123.94 | 17,350.00 | 168,473.94 |
| Hyderabad | 02:00-03:00 | night | orders | 932 | 446,606.51 | 9,692.64 | 96,121.05 | 11,850.00 | 107,971.05 |
| Hyderabad | 03:00-04:00 | night | orders | 520 | 248,251.44 | 5,287.45 | 53,452.08 | 5,700.00 | 59,152.08 |
| Hyderabad | 04:00-05:00 | day | orders | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Hyderabad | 05:00-06:00 | day | orders | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Hyderabad | 06:00-07:00 | day | orders | 249 | 142,127.52 | 3,634.94 | 30,468.37 | 3,735.00 | 34,203.37 |
| Hyderabad | 07:00-08:00 | day | orders | 519 | 306,264.17 | 5,258.67 | 66,221.21 | 7,785.00 | 74,006.21 |
| Hyderabad | 08:00-09:00 | day | orders | 821 | 462,941.01 | 10,343.65 | 99,571.42 | 12,315.00 | 111,886.42 |
| Hyderabad | 09:00-10:00 | day | orders | 1,046 | 598,357.03 | 12,752.28 | 128,833.05 | 15,690.00 | 144,523.05 |
| Hyderabad | 10:00-11:00 | day | orders | 1,310 | 743,255.35 | 15,612.18 | 160,081.50 | 19,650.00 | 179,731.50 |
| Hyderabad | 11:00-12:00 | day | orders | 1,578 | 898,900.48 | 17,825.74 | 193,836.44 | 23,670.00 | 217,506.44 |
| Hyderabad | 12:00-13:00 | day | orders | 1,548 | 904,870.25 | 18,539.33 | 194,992.80 | 23,220.00 | 218,212.80 |
| Hyderabad | 13:00-14:00 | day | orders | 1,328 | 753,591.49 | 15,200.86 | 162,445.94 | 19,920.00 | 182,365.94 |
| Hyderabad | 14:00-15:00 | day | orders | 1,313 | 752,159.33 | 13,388.22 | 162,529.64 | 19,695.00 | 182,224.64 |
| Hyderabad | 15:00-16:00 | day | orders | 1,246 | 715,880.32 | 14,892.86 | 154,217.24 | 18,690.00 | 172,907.24 |
| Hyderabad | 16:00-17:00 | day | orders | 1,600 | 921,510.55 | 17,383.58 | 198,907.93 | 24,000.00 | 222,907.93 |
| Hyderabad | 17:00-18:00 | day | orders | 1,783 | 1,017,318.29 | 22,019.36 | 218,965.76 | 26,745.00 | 245,710.76 |
| Hyderabad | 18:00-19:00 | day | orders | 2,012 | 1,151,892.66 | 25,122.27 | 247,889.49 | 30,180.00 | 278,069.49 |
| Hyderabad | 19:00-20:00 | day | orders | 2,354 | 1,366,195.45 | 28,605.66 | 294,269.75 | 35,310.00 | 329,579.75 |
| Hyderabad | 20:00-21:00 | day | orders | 2,239 | 1,287,946.91 | 27,308.36 | 277,340.48 | 33,585.00 | 310,925.48 |
| Hyderabad | 21:00-22:00 | day | orders | 2,079 | 1,203,043.41 | 24,005.39 | 259,388.36 | 31,185.00 | 290,573.36 |
| Hyderabad | 22:00-23:00 | day | orders | 1,518 | 893,407.60 | 18,421.57 | 192,496.93 | 22,770.00 | 215,266.93 |
| Hyderabad | 23:00-24:00 | day | orders | 1,038 | 593,129.20 | 11,553.34 | 127,946.69 | 15,570.00 | 143,516.69 |
| Hyderabad | IDLE_STORE_NIGHT | night | idle_store_nights | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Mumbai | 00:00-01:00 | night | orders | 3,807 | 1,804,181.95 | 38,622.01 | 388,423.19 | 42,825.00 | 431,248.19 |
| Mumbai | 01:00-02:00 | night | orders | 2,706 | 1,279,414.75 | 30,037.93 | 274,862.90 | 30,825.00 | 305,687.90 |
| Mumbai | 02:00-03:00 | night | orders | 1,597 | 748,098.01 | 18,120.09 | 160,595.14 | 17,975.00 | 178,570.14 |
| Mumbai | 03:00-04:00 | night | orders | 863 | 411,985.94 | 9,862.35 | 88,467.19 | 10,050.00 | 98,517.19 |
| Mumbai | 04:00-05:00 | day | orders | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Mumbai | 05:00-06:00 | day | orders | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Mumbai | 06:00-07:00 | day | orders | 405 | 235,415.44 | 5,061.27 | 50,677.92 | 6,075.00 | 56,752.92 |
| Mumbai | 07:00-08:00 | day | orders | 935 | 526,495.45 | 10,368.25 | 113,547.98 | 14,025.00 | 127,572.98 |
| Mumbai | 08:00-09:00 | day | orders | 1,307 | 750,151.22 | 14,995.60 | 161,734.24 | 19,605.00 | 181,339.24 |
| Mumbai | 09:00-10:00 | day | orders | 1,810 | 1,039,309.94 | 21,692.98 | 223,875.73 | 27,150.00 | 251,025.73 |
| Mumbai | 10:00-11:00 | day | orders | 2,230 | 1,286,274.59 | 27,675.59 | 276,891.78 | 33,450.00 | 310,341.78 |
| Mumbai | 11:00-12:00 | day | orders | 2,655 | 1,521,963.82 | 30,532.57 | 328,114.87 | 39,825.00 | 367,939.87 |
| Mumbai | 12:00-13:00 | day | orders | 2,713 | 1,560,989.87 | 31,499.71 | 336,487.84 | 40,695.00 | 377,182.84 |
| Mumbai | 13:00-14:00 | day | orders | 2,152 | 1,243,030.95 | 23,881.61 | 268,212.85 | 32,280.00 | 300,492.85 |
| Mumbai | 14:00-15:00 | day | orders | 2,252 | 1,310,075.80 | 26,214.61 | 282,449.46 | 33,780.00 | 316,229.46 |
| Mumbai | 15:00-16:00 | day | orders | 2,270 | 1,306,690.08 | 26,340.98 | 281,676.80 | 34,050.00 | 315,726.80 |
| Mumbai | 16:00-17:00 | day | orders | 2,710 | 1,557,138.54 | 30,243.53 | 335,916.90 | 40,650.00 | 376,566.90 |
| Mumbai | 17:00-18:00 | day | orders | 3,153 | 1,787,853.07 | 37,118.10 | 385,161.69 | 47,295.00 | 432,456.69 |
| Mumbai | 18:00-19:00 | day | orders | 3,544 | 2,012,679.57 | 40,627.77 | 433,851.40 | 53,160.00 | 487,011.40 |
| Mumbai | 19:00-20:00 | day | orders | 4,038 | 2,334,775.25 | 47,764.42 | 503,142.38 | 60,570.00 | 563,712.38 |
| Mumbai | 20:00-21:00 | day | orders | 4,029 | 2,334,753.29 | 46,509.52 | 503,413.63 | 60,435.00 | 563,848.63 |
| Mumbai | 21:00-22:00 | day | orders | 3,618 | 2,082,588.13 | 41,490.91 | 449,041.39 | 54,270.00 | 503,311.39 |
| Mumbai | 22:00-23:00 | day | orders | 2,699 | 1,558,402.08 | 31,107.57 | 336,004.79 | 40,485.00 | 376,489.79 |
| Mumbai | 23:00-24:00 | day | orders | 1,833 | 1,057,922.26 | 22,469.52 | 227,799.60 | 27,495.00 | 255,294.60 |
| Mumbai | IDLE_STORE_NIGHT | night | idle_store_nights | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |

#### B2 — Cost and contribution components

| City | Hour band | Night/day | Row type | Rider | Packaging | Allocated store | Idle store | Store costs | Total contribution | Contribution/order | Refund-adjusted total | Refund-adjusted/order |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Bengaluru | 00:00-01:00 | night | orders | 244,934.00 | 29,561.00 | 215,734.71 | 0.00 | 215,734.71 | -6,003.07 | -1.421517 | -64,270.09 | -15.219059 |
| Bengaluru | 01:00-02:00 | night | orders | 175,450.00 | 21,175.00 | 154,937.86 | 0.00 | 154,937.86 | -8,042.33 | -2.658622 | -50,407.41 | -16.663608 |
| Bengaluru | 02:00-03:00 | night | orders | 104,806.00 | 12,649.00 | 92,266.18 | 0.00 | 92,266.18 | -1,857.80 | -1.028114 | -21,467.85 | -11.880383 |
| Bengaluru | 03:00-04:00 | night | orders | 58,870.00 | 7,105.00 | 52,261.25 | 0.00 | 52,261.25 | -1,912.52 | -1.884256 | -15,475.53 | -15.246827 |
| Bengaluru | 04:00-05:00 | day | orders | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | NULL | 0.00 | NULL |
| Bengaluru | 05:00-06:00 | day | orders | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | NULL | 0.00 | NULL |
| Bengaluru | 06:00-07:00 | day | orders | 16,694.00 | 3,437.00 | 0.00 | 0.00 | 0.00 | 49,030.57 | 99.858595 | 44,818.74 | 91.280530 |
| Bengaluru | 07:00-08:00 | day | orders | 31,994.00 | 6,587.00 | 0.00 | 0.00 | 0.00 | 95,423.47 | 101.406447 | 86,967.04 | 92.419805 |
| Bengaluru | 08:00-09:00 | day | orders | 48,926.00 | 10,073.00 | 0.00 | 0.00 | 0.00 | 139,604.65 | 97.015047 | 123,410.37 | 85.761204 |
| Bengaluru | 09:00-10:00 | day | orders | 67,830.00 | 13,965.00 | 0.00 | 0.00 | 0.00 | 192,849.00 | 96.666163 | 167,955.84 | 84.188389 |
| Bengaluru | 10:00-11:00 | day | orders | 82,620.00 | 17,010.00 | 0.00 | 0.00 | 0.00 | 238,767.25 | 98.258127 | 211,363.92 | 86.981036 |
| Bengaluru | 11:00-12:00 | day | orders | 101,014.00 | 20,797.00 | 0.00 | 0.00 | 0.00 | 287,424.64 | 96.743400 | 258,986.02 | 87.171330 |
| Bengaluru | 12:00-13:00 | day | orders | 98,056.00 | 20,188.00 | 0.00 | 0.00 | 0.00 | 283,786.16 | 98.400194 | 251,431.83 | 87.181633 |
| Bengaluru | 13:00-14:00 | day | orders | 82,688.00 | 17,024.00 | 0.00 | 0.00 | 0.00 | 245,452.33 | 100.926122 | 215,513.73 | 88.615843 |
| Bengaluru | 14:00-15:00 | day | orders | 84,490.00 | 17,395.00 | 0.00 | 0.00 | 0.00 | 247,520.48 | 99.605829 | 225,671.63 | 90.813535 |
| Bengaluru | 15:00-16:00 | day | orders | 81,668.00 | 16,814.00 | 0.00 | 0.00 | 0.00 | 239,614.61 | 99.756292 | 216,174.16 | 89.997570 |
| Bengaluru | 16:00-17:00 | day | orders | 101,286.00 | 20,853.00 | 0.00 | 0.00 | 0.00 | 295,251.01 | 99.110779 | 267,005.02 | 89.629077 |
| Bengaluru | 17:00-18:00 | day | orders | 116,484.00 | 23,982.00 | 0.00 | 0.00 | 0.00 | 331,394.34 | 96.729228 | 300,816.85 | 87.804100 |
| Bengaluru | 18:00-19:00 | day | orders | 131,954.00 | 27,167.00 | 0.00 | 0.00 | 0.00 | 374,634.43 | 96.530387 | 326,949.90 | 84.243726 |
| Bengaluru | 19:00-20:00 | day | orders | 155,108.00 | 31,934.00 | 0.00 | 0.00 | 0.00 | 438,507.72 | 96.121815 | 384,700.04 | 84.327058 |
| Bengaluru | 20:00-21:00 | day | orders | 151,606.00 | 31,213.00 | 0.00 | 0.00 | 0.00 | 433,380.81 | 97.192376 | 393,064.65 | 88.150851 |
| Bengaluru | 21:00-22:00 | day | orders | 134,130.00 | 27,615.00 | 0.00 | 0.00 | 0.00 | 388,013.63 | 98.355801 | 347,908.29 | 88.189682 |
| Bengaluru | 22:00-23:00 | day | orders | 126,966.00 | 21,161.00 | 0.00 | 0.00 | 0.00 | 262,974.48 | 86.991226 | 228,807.55 | 75.688901 |
| Bengaluru | 23:00-24:00 | day | orders | 81,228.00 | 13,538.00 | 0.00 | 0.00 | 0.00 | 177,465.79 | 91.761007 | 158,197.99 | 81.798339 |
| Bengaluru | IDLE_STORE_NIGHT | night | idle_store_nights | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | NULL | 0.00 | NULL |
| Gurugram | 00:00-01:00 | night | orders | 122,844.00 | 14,826.00 | 208,866.53 | 0.00 | 208,866.53 | -108,460.50 | -51.208924 | -137,065.78 | -64.714722 |
| Gurugram | 01:00-02:00 | night | orders | 92,162.00 | 11,123.00 | 155,269.20 | 0.00 | 155,269.20 | -80,563.65 | -50.700847 | -96,877.87 | -60.967819 |
| Gurugram | 02:00-03:00 | night | orders | 56,086.00 | 6,769.00 | 95,441.98 | 0.00 | 95,441.98 | -48,516.14 | -50.171812 | -58,564.45 | -60.563033 |
| Gurugram | 03:00-04:00 | night | orders | 32,770.00 | 3,955.00 | 55,622.29 | 0.00 | 55,622.29 | -27,839.66 | -49.273738 | -40,335.26 | -71.389844 |
| Gurugram | 04:00-05:00 | day | orders | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | NULL | 0.00 | NULL |
| Gurugram | 05:00-06:00 | day | orders | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | NULL | 0.00 | NULL |
| Gurugram | 06:00-07:00 | day | orders | 8,908.00 | 1,834.00 | 0.00 | 0.00 | 0.00 | 25,594.23 | 97.687888 | 21,644.62 | 82.613040 |
| Gurugram | 07:00-08:00 | day | orders | 17,918.00 | 3,689.00 | 0.00 | 0.00 | 0.00 | 50,010.83 | 94.897214 | 45,153.80 | 85.680838 |
| Gurugram | 08:00-09:00 | day | orders | 24,820.00 | 5,110.00 | 0.00 | 0.00 | 0.00 | 71,348.99 | 97.738346 | 62,258.31 | 85.285360 |
| Gurugram | 09:00-10:00 | day | orders | 35,768.00 | 7,364.00 | 0.00 | 0.00 | 0.00 | 104,362.65 | 99.204039 | 90,143.17 | 85.687423 |
| Gurugram | 10:00-11:00 | day | orders | 43,622.00 | 8,981.00 | 0.00 | 0.00 | 0.00 | 124,861.25 | 97.319757 | 111,321.18 | 86.766312 |
| Gurugram | 11:00-12:00 | day | orders | 53,006.00 | 10,913.00 | 0.00 | 0.00 | 0.00 | 154,971.29 | 99.404294 | 139,463.97 | 89.457328 |
| Gurugram | 12:00-13:00 | day | orders | 54,298.00 | 11,179.00 | 0.00 | 0.00 | 0.00 | 163,817.87 | 102.578504 | 147,515.77 | 92.370552 |
| Gurugram | 13:00-14:00 | day | orders | 43,486.00 | 8,953.00 | 0.00 | 0.00 | 0.00 | 125,959.89 | 98.483107 | 110,961.02 | 86.756078 |
| Gurugram | 14:00-15:00 | day | orders | 44,030.00 | 9,065.00 | 0.00 | 0.00 | 0.00 | 126,500.26 | 97.683601 | 112,526.13 | 86.892767 |
| Gurugram | 15:00-16:00 | day | orders | 44,472.00 | 9,156.00 | 0.00 | 0.00 | 0.00 | 125,902.03 | 96.255376 | 109,995.56 | 84.094466 |
| Gurugram | 16:00-17:00 | day | orders | 55,828.00 | 11,494.00 | 0.00 | 0.00 | 0.00 | 165,174.49 | 100.593475 | 150,311.67 | 91.541818 |
| Gurugram | 17:00-18:00 | day | orders | 62,458.00 | 12,859.00 | 0.00 | 0.00 | 0.00 | 178,226.05 | 97.020169 | 157,976.02 | 85.996745 |
| Gurugram | 18:00-19:00 | day | orders | 72,590.00 | 14,945.00 | 0.00 | 0.00 | 0.00 | 208,089.66 | 97.465881 | 190,151.70 | 89.064030 |
| Gurugram | 19:00-20:00 | day | orders | 78,234.00 | 16,107.00 | 0.00 | 0.00 | 0.00 | 226,475.47 | 98.424801 | 202,551.57 | 88.027625 |
| Gurugram | 20:00-21:00 | day | orders | 77,554.00 | 15,967.00 | 0.00 | 0.00 | 0.00 | 224,152.47 | 98.269388 | 204,173.45 | 89.510502 |
| Gurugram | 21:00-22:00 | day | orders | 70,414.00 | 14,497.00 | 0.00 | 0.00 | 0.00 | 204,678.46 | 98.830738 | 181,152.98 | 87.471259 |
| Gurugram | 22:00-23:00 | day | orders | 66,906.00 | 11,151.00 | 0.00 | 0.00 | 0.00 | 143,606.61 | 90.148531 | 127,902.80 | 80.290521 |
| Gurugram | 23:00-24:00 | day | orders | 42,756.00 | 7,126.00 | 0.00 | 0.00 | 0.00 | 92,069.62 | 90.441673 | 83,767.54 | 82.286388 |
| Gurugram | IDLE_STORE_NIGHT | night | idle_store_nights | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | NULL | 0.00 | NULL |
| Hyderabad | 00:00-01:00 | night | orders | 123,714.00 | 14,931.00 | 217,288.42 | 0.00 | 217,288.42 | -111,261.67 | -52.162057 | -134,926.65 | -63.256750 |
| Hyderabad | 01:00-02:00 | night | orders | 85,608.00 | 10,332.00 | 150,610.81 | 0.00 | 150,610.81 | -78,076.87 | -52.897606 | -92,071.19 | -62.378853 |
| Hyderabad | 02:00-03:00 | night | orders | 54,056.00 | 6,524.00 | 94,662.91 | 0.00 | 94,662.91 | -47,271.86 | -50.720875 | -62,179.47 | -66.716165 |
| Hyderabad | 03:00-04:00 | night | orders | 30,160.00 | 3,640.00 | 52,637.86 | 0.00 | 52,637.86 | -27,285.78 | -52.472663 | -32,919.97 | -63.307644 |
| Hyderabad | 04:00-05:00 | day | orders | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | NULL | 0.00 | NULL |
| Hyderabad | 05:00-06:00 | day | orders | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | NULL | 0.00 | NULL |
| Hyderabad | 06:00-07:00 | day | orders | 8,466.00 | 1,743.00 | 0.00 | 0.00 | 0.00 | 23,994.37 | 96.362922 | 23,678.87 | 95.095854 |
| Hyderabad | 07:00-08:00 | day | orders | 17,646.00 | 3,633.00 | 0.00 | 0.00 | 0.00 | 52,727.21 | 101.593854 | 48,423.69 | 93.301908 |
| Hyderabad | 08:00-09:00 | day | orders | 27,914.00 | 5,747.00 | 0.00 | 0.00 | 0.00 | 78,225.42 | 95.280657 | 69,732.30 | 84.935809 |
| Hyderabad | 09:00-10:00 | day | orders | 35,564.00 | 7,322.00 | 0.00 | 0.00 | 0.00 | 101,637.05 | 97.167347 | 88,912.06 | 85.001974 |
| Hyderabad | 10:00-11:00 | day | orders | 44,540.00 | 9,170.00 | 0.00 | 0.00 | 0.00 | 126,021.50 | 96.199616 | 107,056.28 | 81.722349 |
| Hyderabad | 11:00-12:00 | day | orders | 53,652.00 | 11,046.00 | 0.00 | 0.00 | 0.00 | 152,808.44 | 96.836783 | 135,298.87 | 85.740731 |
| Hyderabad | 12:00-13:00 | day | orders | 52,632.00 | 10,836.00 | 0.00 | 0.00 | 0.00 | 154,744.80 | 99.964343 | 140,897.80 | 91.019252 |
| Hyderabad | 13:00-14:00 | day | orders | 45,152.00 | 9,296.00 | 0.00 | 0.00 | 0.00 | 127,917.94 | 96.323749 | 114,736.32 | 86.397830 |
| Hyderabad | 14:00-15:00 | day | orders | 44,642.00 | 9,191.00 | 0.00 | 0.00 | 0.00 | 128,391.64 | 97.784954 | 113,583.09 | 86.506545 |
| Hyderabad | 15:00-16:00 | day | orders | 42,364.00 | 8,722.00 | 0.00 | 0.00 | 0.00 | 121,821.24 | 97.769857 | 109,171.11 | 87.617264 |
| Hyderabad | 16:00-17:00 | day | orders | 54,400.00 | 11,200.00 | 0.00 | 0.00 | 0.00 | 157,307.93 | 98.317458 | 144,193.83 | 90.121146 |
| Hyderabad | 17:00-18:00 | day | orders | 60,622.00 | 12,481.00 | 0.00 | 0.00 | 0.00 | 172,607.76 | 96.807496 | 157,659.94 | 88.423973 |
| Hyderabad | 18:00-19:00 | day | orders | 68,408.00 | 14,084.00 | 0.00 | 0.00 | 0.00 | 195,577.49 | 97.205510 | 171,288.94 | 85.133666 |
| Hyderabad | 19:00-20:00 | day | orders | 80,036.00 | 16,478.00 | 0.00 | 0.00 | 0.00 | 233,065.75 | 99.008392 | 209,139.96 | 88.844505 |
| Hyderabad | 20:00-21:00 | day | orders | 76,126.00 | 15,673.00 | 0.00 | 0.00 | 0.00 | 219,126.48 | 97.868013 | 196,444.78 | 87.737732 |
| Hyderabad | 21:00-22:00 | day | orders | 70,686.00 | 14,553.00 | 0.00 | 0.00 | 0.00 | 205,334.36 | 98.765928 | 187,707.71 | 90.287501 |
| Hyderabad | 22:00-23:00 | day | orders | 63,756.00 | 10,626.00 | 0.00 | 0.00 | 0.00 | 140,884.93 | 92.809570 | 126,203.75 | 83.138173 |
| Hyderabad | 23:00-24:00 | day | orders | 43,596.00 | 7,266.00 | 0.00 | 0.00 | 0.00 | 92,654.69 | 89.262706 | 81,753.49 | 78.760587 |
| Hyderabad | IDLE_STORE_NIGHT | night | idle_store_nights | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | NULL | 0.00 | NULL |
| Mumbai | 00:00-01:00 | night | orders | 220,806.00 | 26,649.00 | 218,914.35 | 0.00 | 218,914.35 | -35,121.17 | -9.225418 | -88,106.48 | -23.143282 |
| Mumbai | 01:00-02:00 | night | orders | 156,948.00 | 18,942.00 | 155,243.50 | 0.00 | 155,243.50 | -25,445.60 | -9.403401 | -55,528.02 | -20.520334 |
| Mumbai | 02:00-03:00 | night | orders | 92,626.00 | 11,179.00 | 91,414.65 | 0.00 | 91,414.65 | -16,649.50 | -10.425487 | -38,739.02 | -24.257372 |
| Mumbai | 03:00-04:00 | night | orders | 50,054.00 | 6,041.00 | 49,627.50 | 0.00 | 49,627.50 | -7,205.31 | -8.349140 | -21,576.67 | -25.001932 |
| Mumbai | 04:00-05:00 | day | orders | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | NULL | 0.00 | NULL |
| Mumbai | 05:00-06:00 | day | orders | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | NULL | 0.00 | NULL |
| Mumbai | 06:00-07:00 | day | orders | 13,770.00 | 2,835.00 | 0.00 | 0.00 | 0.00 | 40,147.92 | 99.130660 | 36,585.17 | 90.333747 |
| Mumbai | 07:00-08:00 | day | orders | 31,790.00 | 6,545.00 | 0.00 | 0.00 | 0.00 | 89,237.98 | 95.441694 | 77,778.82 | 83.185908 |
| Mumbai | 08:00-09:00 | day | orders | 44,438.00 | 9,149.00 | 0.00 | 0.00 | 0.00 | 127,752.24 | 97.744634 | 110,943.33 | 84.883953 |
| Mumbai | 09:00-10:00 | day | orders | 61,540.00 | 12,670.00 | 0.00 | 0.00 | 0.00 | 176,815.73 | 97.688249 | 160,253.61 | 88.537907 |
| Mumbai | 10:00-11:00 | day | orders | 75,820.00 | 15,610.00 | 0.00 | 0.00 | 0.00 | 218,911.78 | 98.166717 | 199,704.30 | 89.553498 |
| Mumbai | 11:00-12:00 | day | orders | 90,270.00 | 18,585.00 | 0.00 | 0.00 | 0.00 | 259,084.87 | 97.583757 | 230,957.03 | 86.989467 |
| Mumbai | 12:00-13:00 | day | orders | 92,242.00 | 18,991.00 | 0.00 | 0.00 | 0.00 | 265,949.84 | 98.027953 | 236,415.79 | 87.141830 |
| Mumbai | 13:00-14:00 | day | orders | 73,168.00 | 15,064.00 | 0.00 | 0.00 | 0.00 | 212,260.85 | 98.634226 | 188,712.29 | 87.691587 |
| Mumbai | 14:00-15:00 | day | orders | 76,568.00 | 15,764.00 | 0.00 | 0.00 | 0.00 | 223,897.46 | 99.421608 | 197,876.44 | 87.866981 |
| Mumbai | 15:00-16:00 | day | orders | 77,180.00 | 15,890.00 | 0.00 | 0.00 | 0.00 | 222,656.80 | 98.086697 | 195,317.45 | 86.042930 |
| Mumbai | 16:00-17:00 | day | orders | 92,140.00 | 18,970.00 | 0.00 | 0.00 | 0.00 | 265,456.90 | 97.954576 | 239,061.14 | 88.214444 |
| Mumbai | 17:00-18:00 | day | orders | 107,202.00 | 22,071.00 | 0.00 | 0.00 | 0.00 | 303,183.69 | 96.157213 | 268,640.36 | 85.201511 |
| Mumbai | 18:00-19:00 | day | orders | 120,496.00 | 24,808.00 | 0.00 | 0.00 | 0.00 | 341,707.40 | 96.418565 | 309,350.68 | 87.288565 |
| Mumbai | 19:00-20:00 | day | orders | 137,292.00 | 28,266.00 | 0.00 | 0.00 | 0.00 | 398,154.38 | 98.601878 | 358,425.81 | 88.763203 |
| Mumbai | 20:00-21:00 | day | orders | 136,986.00 | 28,203.00 | 0.00 | 0.00 | 0.00 | 398,659.63 | 98.947538 | 361,732.91 | 89.782306 |
| Mumbai | 21:00-22:00 | day | orders | 123,012.00 | 25,326.00 | 0.00 | 0.00 | 0.00 | 354,973.39 | 98.113153 | 313,213.89 | 86.571003 |
| Mumbai | 22:00-23:00 | day | orders | 113,358.00 | 18,893.00 | 0.00 | 0.00 | 0.00 | 244,238.79 | 90.492328 | 213,548.09 | 79.121190 |
| Mumbai | 23:00-24:00 | day | orders | 76,986.00 | 12,831.00 | 0.00 | 0.00 | 0.00 | 165,477.60 | 90.276925 | 143,416.24 | 78.241267 |
| Mumbai | IDLE_STORE_NIGHT | night | idle_store_nights | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | NULL | 0.00 | NULL |

### Appendix C — Validated producing SQL reference copies

These existing SQL files are reproduced for traceability and were **not executed** during Stage 5. Run them only in the validated analytical workflow with the required source files and relative paths.

#### C1 — Stage 1 data-quality and Q1/Q10/Q11 producing SQL

```sql
-- Zippto Stage 1: data quality only. Run from the repository root.
-- Raw files are read-only. created_at_ist is a naive IST timestamp.
-- Night interval is [00:00, 04:00) IST; launch is 2026-09-28 00:00 IST.

CREATE OR REPLACE VIEW raw_orders AS
SELECT *
FROM read_csv_auto('dataset/orders.csv', header = true, all_varchar = true);

CREATE OR REPLACE VIEW normalized_orders AS
SELECT
    order_id,
    customer_id,
    store_id,
    rider_id,
    city AS city_raw,
    CASE
        WHEN lower(trim(city)) IN ('blr', 'bangalore', 'bengaluru') THEN 'Bengaluru'
        WHEN lower(trim(city)) IN ('bombay', 'mumbai') THEN 'Mumbai'
        WHEN lower(trim(city)) IN ('gurgaon', 'gurugram') THEN 'Gurugram'
        WHEN lower(trim(city)) IN ('hyd', 'hyderabad') THEN 'Hyderabad'
        ELSE trim(city)
    END AS city,
    created_at AS created_at_raw,
    source_system,
    status,
    TRY_CAST(gmv AS DOUBLE) AS gmv,
    TRY_CAST(discount AS DOUBLE) AS discount,
    TRY_CAST(delivery_fee AS DOUBLE) AS delivery_fee,
    promo_code,
    TRY_CAST(promised_minutes AS INTEGER) AS promised_minutes,
    TRY_CAST(delivered_minutes AS DOUBLE) AS delivered_minutes,
    TRY_CAST(is_test AS BOOLEAN) AS is_test,
    created_at LIKE '%Z' AS raw_utc_flag,
    CASE
        WHEN source_system = 'legacy_pos' AND created_at LIKE '%Z' THEN
            TRY_CAST(replace(replace(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP)
            + INTERVAL '5 hours 30 minutes'
        WHEN source_system = 'app' AND created_at NOT LIKE '%Z' THEN
            TRY_CAST(replace(replace(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP)
        ELSE NULL
    END AS created_at_ist
FROM raw_orders;

-- One canonical row per order/status. App is preferred for lineage; normalized
-- payload equality is validated separately before this deduplication is accepted.
CREATE OR REPLACE VIEW deduped_orders AS
SELECT *
FROM normalized_orders
QUALIFY row_number() OVER (
    PARTITION BY order_id, status
    ORDER BY
        CASE source_system WHEN 'app' THEN 0 WHEN 'legacy_pos' THEN 1 ELSE 2 END,
        created_at_raw, city_raw, source_system
) = 1;

-- Refund adjustments remain separate transactions. The base order_id is the
-- original order_id with the terminal -R removed; refund timestamps are event times.
CREATE OR REPLACE VIEW cleaned_refunds AS
SELECT
    order_id AS refund_order_id,
    regexp_replace(order_id, '-R$', '') AS order_id,
    customer_id,
    store_id,
    rider_id,
    city,
    created_at_ist AS refund_created_at_ist,
    source_system,
    status,
    gmv AS refund_gmv,
    discount AS refund_discount,
    delivery_fee AS refund_delivery_fee,
    promo_code,
    promised_minutes,
    delivered_minutes,
    is_test
FROM deduped_orders
WHERE status = 'REFUNDED' AND NOT is_test;

-- Aggregate only after deduplication so multiple legitimate adjustments cannot
-- multiply the original order row.
CREATE OR REPLACE VIEW refund_by_order AS
SELECT
    order_id,
    sum(refund_gmv) AS refund_gmv,
    sum(refund_discount) AS refund_discount,
    sum(refund_delivery_fee) AS refund_delivery_fee,
    count(*) AS refund_row_count
FROM cleaned_refunds
GROUP BY order_id;

CREATE OR REPLACE VIEW cleaned_orders AS
SELECT
    d.order_id,
    d.customer_id,
    d.store_id,
    d.rider_id,
    d.city,
    d.created_at_ist,
    d.source_system,
    d.status,
    d.gmv,
    d.discount,
    d.delivery_fee,
    d.promo_code,
    d.promised_minutes,
    d.delivered_minutes,
    d.is_test,
    (d.created_at_ist >= date_trunc('day', d.created_at_ist)
        AND d.created_at_ist < date_trunc('day', d.created_at_ist) + INTERVAL '4 hours') AS is_night,
    (d.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') AS since_launch,
    coalesce(r.refund_gmv, 0.0) AS refund_gmv,
    coalesce(r.refund_discount, 0.0) AS refund_discount,
    coalesce(r.refund_delivery_fee, 0.0) AS refund_delivery_fee,
    coalesce(r.refund_row_count, 0) AS refund_row_count
FROM deduped_orders d
LEFT JOIN refund_by_order r USING (order_id)
WHERE d.status = 'DELIVERED' AND NOT d.is_test;

-- Requested verification answers. Q10 uses the all-raw-status duplicate-row rule;
-- non-refund and delivered-only alternatives are reported in data_quality_report.md.
CREATE OR REPLACE VIEW q1_answer AS
SELECT count(*) AS cleaned_delivered_orders FROM cleaned_orders;

CREATE OR REPLACE VIEW q10_answer AS
SELECT
    (SELECT count(*) FROM raw_orders) - (SELECT count(*) FROM deduped_orders)
        AS duplicate_rows_removed_all_statuses;

CREATE OR REPLACE VIEW q11_answer AS
SELECT count(*) AS raw_utc_rows_before_filtering
FROM raw_orders
WHERE created_at LIKE '%Z';

COPY (SELECT * FROM cleaned_orders) TO 'cleaned_orders.parquet' (FORMAT PARQUET);
COPY (SELECT * FROM cleaned_refunds) TO 'cleaned_refunds.parquet' (FORMAT PARQUET);

```

#### C2 — Stage 2 unit-economics and business-question producing SQL

```sql
-- Stage 2: M2 unit economics and M3 business questions, corrected audit version.
-- Run from the workspace root with DuckDB. Stage 1 parquet files are read-only.
-- Primary margin follows cost_sheet.json literally. Refund-adjusted margin is a
-- separately labelled sensitivity; refunds remain unchanged for Q2 and Q9.

CREATE OR REPLACE VIEW stage2_costs AS
SELECT gross_margin_on_goods,
       packaging_cost_per_order,
       night_store_cost_per_store_per_night_inr
FROM read_json_auto('dataset/cost_sheet.json');

CREATE OR REPLACE VIEW cleaned_orders AS
SELECT * FROM read_parquet('cleaned_orders.parquet');

CREATE OR REPLACE VIEW stage2_order_base AS
SELECT
    o.order_id, o.customer_id, o.store_id, o.rider_id, o.city,
    o.created_at_ist, o.gmv, o.discount, o.delivery_fee,
    o.refund_gmv, o.promised_minutes, o.delivered_minutes,
    o.is_night, o.since_launch,
    hour(o.created_at_ist) AS placement_hour,
    lpad(hour(o.created_at_ist)::VARCHAR, 2, '0') || ':00-' ||
        lpad((hour(o.created_at_ist) + 1)::VARCHAR, 2, '0') || ':00' AS hour_band,
    CASE WHEN o.is_night THEN 'night' ELSE 'day' END AS night_day,
    CASE WHEN o.is_night THEN date(o.created_at_ist) END AS night_date,
    o.gmv + o.refund_gmv AS net_gmv,
    c.gross_margin_on_goods * (o.gmv - o.discount) AS goods_margin,
    c.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee AS net_revenue,
    r.rider_cost_per_order AS rider_cost,
    c.packaging_cost_per_order AS packaging_cost
FROM cleaned_orders o
CROSS JOIN stage2_costs c
JOIN read_csv_auto('dataset/cost_rider_by_hour.csv', header = true) r
    ON r.hour = hour(o.created_at_ist)
WHERE o.since_launch;

CREATE OR REPLACE VIEW stage2_orders AS
SELECT *, net_revenue + refund_gmv AS net_revenue_after_refund
FROM stage2_order_base;

CREATE OR REPLACE VIEW stage2_enabled_stores AS
SELECT store_id, city
FROM read_csv_auto('dataset/stores.csv', header = true)
WHERE night_enabled;

CREATE OR REPLACE VIEW stage2_calendar_bounds AS
SELECT DATE '2026-09-28' AS calendar_start_date,
       (SELECT max(date(created_at_ist)) FROM cleaned_orders WHERE since_launch) AS calendar_end_date;

CREATE OR REPLACE VIEW stage2_calendar AS
SELECT cast(d AS DATE) AS night_date
FROM stage2_calendar_bounds b,
     generate_series(b.calendar_start_date, b.calendar_end_date, INTERVAL '1 day') t(d);

-- BEGIN STORE_NIGHTS_VIEW
CREATE OR REPLACE VIEW store_nights AS
WITH order_counts AS (
    SELECT store_id, night_date, count(*) AS order_count
    FROM stage2_orders WHERE is_night GROUP BY store_id, night_date
), calendar AS (
    SELECT s.store_id, s.city, c.night_date
    FROM stage2_enabled_stores s CROSS JOIN stage2_calendar c
), assembled AS (
    SELECT c.store_id, c.city, c.night_date, coalesce(o.order_count, 0) AS order_count
    FROM calendar c
    LEFT JOIN order_counts o ON o.store_id=c.store_id AND o.night_date=c.night_date
)
SELECT a.store_id, a.city, a.night_date,
       a.night_date::TIMESTAMP AS night_start_ist,
       a.night_date::TIMESTAMP + INTERVAL '4 hours' AS night_end_ist,
       a.order_count, a.order_count>0 AS occupied,
       c.night_store_cost_per_store_per_night_inr AS store_night_cost,
       CASE WHEN a.order_count>0 THEN c.night_store_cost_per_store_per_night_inr ELSE 0.0 END AS allocated_store_night_cost,
       CASE WHEN a.order_count=0 THEN c.night_store_cost_per_store_per_night_inr ELSE 0.0 END AS idle_store_night_cost,
       CASE WHEN a.order_count>0 THEN c.night_store_cost_per_store_per_night_inr/a.order_count ELSE 0.0 END AS allocated_cost_per_order
FROM assembled a CROSS JOIN stage2_costs c;
-- END STORE_NIGHTS_VIEW

-- Primary and sensitivity order margins. No refund is deducted in primary margin.
CREATE OR REPLACE VIEW margin_orders AS
SELECT
    o.order_id, o.customer_id, o.store_id, o.rider_id, o.city,
    o.created_at_ist, o.placement_hour, o.hour_band, o.night_day, o.night_date,
    o.gmv, o.discount, o.delivery_fee, o.refund_gmv, o.net_gmv,
    o.goods_margin, o.net_revenue, o.net_revenue_after_refund,
    o.rider_cost, o.packaging_cost, o.promised_minutes, o.delivered_minutes,
    o.is_night, o.since_launch,
    CASE WHEN o.is_night THEN sn.allocated_cost_per_order ELSE 0.0 END AS allocated_store_night_cost,
    o.net_revenue - o.rider_cost - o.packaging_cost -
        CASE WHEN o.is_night THEN sn.allocated_cost_per_order ELSE 0.0 END
        AS primary_contribution_margin,
    o.net_revenue_after_refund - o.rider_cost - o.packaging_cost -
        CASE WHEN o.is_night THEN sn.allocated_cost_per_order ELSE 0.0 END
        AS refund_adjusted_contribution_margin
FROM stage2_orders o
LEFT JOIN store_nights sn
    ON o.is_night AND sn.store_id=o.store_id AND sn.night_date=o.night_date;

-- One component row per order plus one idle-cost row per city.
CREATE OR REPLACE VIEW margin_components AS
SELECT city, night_day, 1 AS order_count,
       gmv AS gross_gmv, discount AS discounts, goods_margin,
       delivery_fee AS delivery_fees, net_revenue, refund_gmv,
       net_revenue_after_refund, rider_cost, packaging_cost,
       allocated_store_night_cost, 0.0 AS idle_store_night_cost,
       primary_contribution_margin, refund_adjusted_contribution_margin
FROM margin_orders
UNION ALL
SELECT city, 'night', 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
       0.0, 0.0, 0.0, sum(idle_store_night_cost), 0.0, 0.0
FROM store_nights GROUP BY city;

CREATE OR REPLACE VIEW margin_aggregate AS
WITH aggregated AS (
    SELECT city, night_day, sum(order_count) AS order_count,
           sum(gross_gmv) AS gross_gmv, sum(discounts) AS discounts,
           sum(goods_margin) AS goods_margin, sum(delivery_fees) AS delivery_fees,
           sum(net_revenue) AS net_revenue, sum(refund_gmv) AS refund_gmv,
           sum(net_revenue_after_refund) AS net_revenue_after_refund,
           sum(rider_cost) AS rider_cost, sum(packaging_cost) AS packaging_cost,
           sum(allocated_store_night_cost) AS allocated_store_night_cost,
           sum(idle_store_night_cost) AS idle_store_night_cost,
           sum(primary_contribution_margin) AS primary_order_margin,
           sum(refund_adjusted_contribution_margin) AS refund_adjusted_order_margin
    FROM margin_components GROUP BY city, night_day
), calculated AS (
    SELECT *, allocated_store_night_cost+idle_store_night_cost AS store_costs,
           primary_order_margin-idle_store_night_cost AS primary_total_contribution,
           refund_adjusted_order_margin-idle_store_night_cost AS refund_adjusted_total_contribution,
           (primary_order_margin-idle_store_night_cost)/NULLIF(order_count,0) AS primary_margin_per_order,
           (refund_adjusted_order_margin-idle_store_night_cost)/NULLIF(order_count,0) AS refund_adjusted_margin_per_order
    FROM aggregated
)
SELECT *, primary_margin_per_order-refund_adjusted_margin_per_order AS difference_per_order
FROM calculated;

CREATE OR REPLACE VIEW national_margin AS
WITH aggregated AS (
    SELECT night_day, sum(order_count) AS order_count,
           sum(gross_gmv) AS gross_gmv, sum(discounts) AS discounts,
           sum(goods_margin) AS goods_margin, sum(delivery_fees) AS delivery_fees,
           sum(net_revenue) AS net_revenue, sum(refund_gmv) AS refund_gmv,
           sum(net_revenue_after_refund) AS net_revenue_after_refund,
           sum(rider_cost) AS rider_cost, sum(packaging_cost) AS packaging_cost,
           sum(allocated_store_night_cost) AS allocated_store_night_cost,
           sum(idle_store_night_cost) AS idle_store_night_cost,
           sum(primary_contribution_margin) AS primary_order_margin,
           sum(refund_adjusted_contribution_margin) AS refund_adjusted_order_margin
    FROM margin_components GROUP BY night_day
), calculated AS (
    SELECT *, allocated_store_night_cost+idle_store_night_cost AS store_costs,
           primary_order_margin-idle_store_night_cost AS primary_total_contribution,
           refund_adjusted_order_margin-idle_store_night_cost AS refund_adjusted_total_contribution,
           (primary_order_margin-idle_store_night_cost)/NULLIF(order_count,0) AS primary_margin_per_order,
           (refund_adjusted_order_margin-idle_store_night_cost)/NULLIF(order_count,0) AS refund_adjusted_margin_per_order
    FROM aggregated
)
SELECT 'ALL' AS city, *, primary_margin_per_order-refund_adjusted_margin_per_order AS difference_per_order
FROM calculated;

-- Complete city × one-hour IST band grid, including zero-order combinations.
CREATE OR REPLACE VIEW stage2_cities AS
SELECT DISTINCT city FROM read_csv_auto('dataset/stores.csv', header=true);

CREATE OR REPLACE VIEW stage2_hours AS
SELECT hour FROM generate_series(0, 23) t(hour);

CREATE OR REPLACE VIEW city_hour_grid AS
SELECT c.city, h.hour AS placement_hour,
       lpad(h.hour::VARCHAR,2,'0')||':00-'||lpad((h.hour+1)::VARCHAR,2,'0')||':00' AS hour_band,
       CASE WHEN h.hour<4 THEN 'night' ELSE 'day' END AS night_day
FROM stage2_cities c CROSS JOIN stage2_hours h;

CREATE OR REPLACE VIEW margin_hour_order_aggregates AS
SELECT city, placement_hour, hour_band, night_day, count(*) AS order_count,
       sum(gmv) AS gross_gmv, sum(discount) AS discounts,
       sum(goods_margin) AS goods_margin, sum(delivery_fee) AS delivery_fees,
       sum(net_revenue) AS net_revenue, sum(refund_gmv) AS refund_gmv,
       sum(net_revenue_after_refund) AS net_revenue_after_refund,
       sum(rider_cost) AS rider_cost, sum(packaging_cost) AS packaging_cost,
       sum(allocated_store_night_cost) AS allocated_store_night_cost,
       sum(primary_contribution_margin) AS primary_order_margin,
       sum(refund_adjusted_contribution_margin) AS refund_adjusted_order_margin
FROM margin_orders
GROUP BY city, placement_hour, hour_band, night_day;

CREATE OR REPLACE VIEW margin_hour_components AS
WITH grid_rows AS (
    SELECT g.city, g.placement_hour, g.hour_band, g.night_day, 'orders' AS row_type,
           coalesce(a.order_count,0) AS order_count,
           coalesce(a.gross_gmv,0.0) AS gross_gmv, coalesce(a.discounts,0.0) AS discounts,
           coalesce(a.goods_margin,0.0) AS goods_margin, coalesce(a.delivery_fees,0.0) AS delivery_fees,
           coalesce(a.net_revenue,0.0) AS net_revenue, coalesce(a.refund_gmv,0.0) AS refund_gmv,
           coalesce(a.net_revenue_after_refund,0.0) AS net_revenue_after_refund,
           coalesce(a.rider_cost,0.0) AS rider_cost, coalesce(a.packaging_cost,0.0) AS packaging_cost,
           coalesce(a.allocated_store_night_cost,0.0) AS allocated_store_night_cost,
           0.0 AS idle_store_night_cost,
           coalesce(a.primary_order_margin,0.0) AS primary_order_margin,
           coalesce(a.refund_adjusted_order_margin,0.0) AS refund_adjusted_order_margin
    FROM city_hour_grid g
    LEFT JOIN margin_hour_order_aggregates a
      ON a.city=g.city AND a.placement_hour=g.placement_hour
), idle_rows AS (
    SELECT city, NULL AS placement_hour, 'IDLE_STORE_NIGHT' AS hour_band,
           'night' AS night_day, 'idle_store_nights' AS row_type,
           0 AS order_count, 0.0 AS gross_gmv, 0.0 AS discounts, 0.0 AS goods_margin,
           0.0 AS delivery_fees, 0.0 AS net_revenue, 0.0 AS refund_gmv,
           0.0 AS net_revenue_after_refund, 0.0 AS rider_cost, 0.0 AS packaging_cost,
           0.0 AS allocated_store_night_cost, sum(idle_store_night_cost) AS idle_store_night_cost,
           0.0 AS primary_order_margin, 0.0 AS refund_adjusted_order_margin
    FROM store_nights GROUP BY city
)
SELECT * FROM grid_rows UNION ALL SELECT * FROM idle_rows;

CREATE OR REPLACE VIEW margin_city_hour_bridge AS
SELECT city, placement_hour, hour_band, night_day, row_type, order_count,
       gross_gmv, discounts, goods_margin, delivery_fees, net_revenue,
       refund_gmv, net_revenue_after_refund, rider_cost, packaging_cost,
       allocated_store_night_cost, idle_store_night_cost,
       allocated_store_night_cost+idle_store_night_cost AS store_costs,
       primary_order_margin-idle_store_night_cost AS total_contribution,
       refund_adjusted_order_margin-idle_store_night_cost AS refund_adjusted_total_contribution,
       (primary_order_margin-idle_store_night_cost)/NULLIF(order_count,0) AS contribution_per_order,
       (refund_adjusted_order_margin-idle_store_night_cost)/NULLIF(order_count,0) AS refund_adjusted_contribution_per_order
FROM margin_hour_components
ORDER BY city, placement_hour NULLS LAST, hour_band, night_day, row_type;

-- Unaffected business answers use the same validated base population.
CREATE OR REPLACE VIEW q2_answer AS
WITH x AS (SELECT city, sum(net_gmv) AS net_gmv FROM margin_orders GROUP BY city)
SELECT row_number() OVER (ORDER BY net_gmv DESC) AS rank, city, net_gmv
FROM x ORDER BY net_gmv DESC;

CREATE OR REPLACE VIEW q3_answer AS
SELECT 100.0*count(*) FILTER(WHERE is_night)/count(*) AS night_order_share_pct,
       count(*) AS total_orders, count(*) FILTER(WHERE is_night) AS night_orders
FROM stage2_orders;

CREATE OR REPLACE VIEW q4_answer AS
SELECT night_day, count(*) AS order_count, avg(gmv) AS aov_gmv
FROM stage2_orders GROUP BY night_day ORDER BY night_day;

CREATE OR REPLACE VIEW q5_answer AS
SELECT night_day,
       100.0*sum(CASE WHEN delivered_minutes<=promised_minutes THEN 1.0 ELSE 0.0 END)/count(*) AS on_time_pct,
       count(*) AS order_count
FROM stage2_orders GROUP BY night_day ORDER BY night_day;

CREATE OR REPLACE VIEW q6_answer AS
SELECT night_day, order_count, primary_total_contribution, primary_margin_per_order,
       refund_adjusted_total_contribution, refund_adjusted_margin_per_order, difference_per_order
FROM national_margin ORDER BY night_day;

CREATE OR REPLACE VIEW q7_city_rankings AS
SELECT city, order_count, primary_total_contribution, primary_margin_per_order,
       refund_adjusted_total_contribution, refund_adjusted_margin_per_order,
       row_number() OVER (ORDER BY primary_margin_per_order ASC) AS primary_rank,
       row_number() OVER (ORDER BY refund_adjusted_margin_per_order ASC) AS refund_adjusted_rank
FROM margin_aggregate WHERE night_day='night';

CREATE OR REPLACE VIEW q7_answer AS
SELECT 'primary' AS convention, city, order_count, primary_total_contribution AS total_contribution,
       primary_margin_per_order AS margin_per_order, primary_rank AS rank
FROM q7_city_rankings WHERE primary_rank=1
UNION ALL
SELECT 'refund_adjusted', city, order_count, refund_adjusted_total_contribution,
       refund_adjusted_margin_per_order, refund_adjusted_rank
FROM q7_city_rankings WHERE refund_adjusted_rank=1;

CREATE OR REPLACE VIEW q8_answer AS
WITH night_customers AS (
    SELECT customer_id, count(*) AS night_order_count
    FROM stage2_orders WHERE is_night GROUP BY customer_id
)
SELECT 100.0*count(*) FILTER(WHERE night_order_count>=2)/count(*) AS night_repeat_rate_pct,
       count(*) AS customers_with_night_order,
       count(*) FILTER(WHERE night_order_count>=2) AS repeat_customers
FROM night_customers;

CREATE OR REPLACE VIEW q9_answer AS
SELECT night_day, sum(gmv) AS gross_gmv, -sum(refund_gmv) AS refunded_gmv,
       100.0*(-sum(refund_gmv))/sum(gmv) AS refund_rate_pct, count(*) AS order_count
FROM stage2_orders GROUP BY night_day ORDER BY night_day;

CREATE OR REPLACE VIEW q12_per_user AS
SELECT a.customer_id, a.experiment_group, coalesce(n.night_orders,0) AS night_orders
FROM read_csv_auto('dataset/experiment_assignment.csv', header=true) a
LEFT JOIN (
    SELECT customer_id, count(*) AS night_orders FROM stage2_orders
    WHERE is_night GROUP BY customer_id
) n ON n.customer_id=a.customer_id;

CREATE OR REPLACE VIEW q12_group_metrics AS
SELECT experiment_group, count(*) AS assigned_users, sum(night_orders) AS night_orders,
       avg(night_orders) AS night_orders_per_assigned_user,
       count(*) FILTER(WHERE night_orders=0) AS zero_order_users
FROM q12_per_user GROUP BY experiment_group;

CREATE OR REPLACE VIEW q12_answer AS
WITH p AS (
    SELECT max(CASE WHEN experiment_group='free_delivery' THEN night_orders_per_assigned_user END) AS free_delivery_rate,
           max(CASE WHEN experiment_group='control' THEN night_orders_per_assigned_user END) AS control_rate,
           max(CASE WHEN experiment_group='free_delivery' THEN assigned_users END) AS free_delivery_users,
           max(CASE WHEN experiment_group='control' THEN assigned_users END) AS control_users,
           max(CASE WHEN experiment_group='free_delivery' THEN night_orders END) AS free_delivery_orders,
           max(CASE WHEN experiment_group='control' THEN night_orders END) AS control_orders
    FROM q12_group_metrics
)
SELECT free_delivery_users, free_delivery_orders, free_delivery_rate,
       control_users, control_orders, control_rate,
       100.0*(free_delivery_rate/control_rate-1.0) AS pct_lift
FROM p;

COPY (SELECT * FROM margin_orders) TO 'margin_orders.parquet' (FORMAT PARQUET);
COPY (SELECT * FROM store_nights) TO 'store_nights.parquet' (FORMAT PARQUET);

```

#### C3 — Stage 3 experiment producing SQL

```sql
-- Stage 3: M4 experiment analysis only. Run from the workspace root with DuckDB.
-- Reuses corrected Stage 2 parquet artifacts; does not clean or recalculate them.

CREATE OR REPLACE VIEW assignment_base AS
SELECT a.customer_id, a.experiment_group, a.assigned_at, c.city
FROM read_csv_auto('dataset/experiment_assignment.csv', header=true) a
LEFT JOIN read_csv_auto('dataset/customers.csv', header=true) c
  ON c.customer_id=a.customer_id;

CREATE OR REPLACE VIEW night_customer_metrics AS
SELECT customer_id,
       count(*) AS night_orders,
       sum(gmv) AS gross_gmv,
       sum(primary_contribution_margin) AS primary_margin,
       sum(refund_adjusted_contribution_margin) AS refund_adjusted_margin
FROM read_parquet('margin_orders.parquet')
WHERE since_launch AND is_night
GROUP BY customer_id;

CREATE OR REPLACE VIEW prelaunch_customer_metrics AS
SELECT customer_id,
       count(*) AS prelaunch_orders,
       sum(gmv) AS prelaunch_gmv,
       count(*) FILTER(WHERE is_night) AS prelaunch_night_orders
FROM read_parquet('cleaned_orders.parquet')
WHERE NOT since_launch
GROUP BY customer_id;

-- One row per assigned customer; missing order aggregates are zero, not dropped.
CREATE OR REPLACE VIEW experiment_customer AS
SELECT a.customer_id, a.experiment_group, a.assigned_at, a.city,
       coalesce(n.night_orders,0) AS night_orders,
       coalesce(n.gross_gmv,0.0) AS gross_gmv,
       coalesce(n.primary_margin,0.0) AS primary_margin,
       coalesce(n.refund_adjusted_margin,0.0) AS refund_adjusted_margin,
       CASE WHEN coalesce(n.night_orders,0)>0 THEN 1 ELSE 0 END AS converted,
       coalesce(p.prelaunch_orders,0) AS prelaunch_orders,
       coalesce(p.prelaunch_gmv,0.0) AS prelaunch_gmv,
       coalesce(p.prelaunch_night_orders,0) AS prelaunch_night_orders,
       CASE WHEN coalesce(p.prelaunch_orders,0)>0 THEN 1 ELSE 0 END AS prelaunch_converted
FROM assignment_base a
LEFT JOIN night_customer_metrics n ON n.customer_id=a.customer_id
LEFT JOIN prelaunch_customer_metrics p ON p.customer_id=a.customer_id;

-- Eight complete post-launch weeks: [week_start, week_end).
CREATE OR REPLACE VIEW experiment_weeks AS
SELECT 1 AS week, DATE '2026-09-28' AS week_start, DATE '2026-10-05' AS week_end
UNION ALL SELECT 2, DATE '2026-10-05', DATE '2026-10-12'
UNION ALL SELECT 3, DATE '2026-10-12', DATE '2026-10-19'
UNION ALL SELECT 4, DATE '2026-10-19', DATE '2026-10-26'
UNION ALL SELECT 5, DATE '2026-10-26', DATE '2026-11-02'
UNION ALL SELECT 6, DATE '2026-11-02', DATE '2026-11-09'
UNION ALL SELECT 7, DATE '2026-11-09', DATE '2026-11-16'
UNION ALL SELECT 8, DATE '2026-11-16', DATE '2026-11-23';

CREATE OR REPLACE VIEW weekly_orders AS
SELECT customer_id,
       floor(date_diff('day', DATE '2026-09-28', date(created_at_ist))/7)+1 AS week,
       count(*) AS night_orders,
       sum(gmv) AS gross_gmv,
       sum(primary_contribution_margin) AS primary_margin,
       sum(refund_adjusted_contribution_margin) AS refund_adjusted_margin
FROM read_parquet('margin_orders.parquet')
WHERE since_launch AND is_night
  AND created_at_ist>=TIMESTAMP '2026-09-28 00:00:00'
  AND created_at_ist<TIMESTAMP '2026-11-23 00:00:00'
GROUP BY customer_id, week;

-- Complete assigned-customer × week panel; zero-order customers remain present.
CREATE OR REPLACE VIEW experiment_weekly_customer AS
SELECT a.customer_id, a.experiment_group, w.week, w.week_start, w.week_end,
       coalesce(o.night_orders,0) AS night_orders,
       coalesce(o.gross_gmv,0.0) AS gross_gmv,
       coalesce(o.primary_margin,0.0) AS primary_margin,
       coalesce(o.refund_adjusted_margin,0.0) AS refund_adjusted_margin,
       CASE WHEN coalesce(o.night_orders,0)>0 THEN 1 ELSE 0 END AS converted
FROM assignment_base a
CROSS JOIN experiment_weeks w
LEFT JOIN weekly_orders o
  ON o.customer_id=a.customer_id AND o.week=w.week;

CREATE OR REPLACE VIEW weekly_group_metrics AS
SELECT week, week_start, week_end, experiment_group,
       count(*) AS assigned_users,
       sum(converted) AS converting_customers,
       sum(night_orders) AS night_orders,
       sum(gross_gmv) AS gross_gmv,
       sum(primary_margin) AS primary_margin,
       sum(refund_adjusted_margin) AS refund_adjusted_margin
FROM experiment_weekly_customer
GROUP BY week, week_start, week_end, experiment_group;

-- Early = weeks 1–2; late = weeks 7–8. All assigned customers have both periods.
CREATE OR REPLACE VIEW period_orders AS
SELECT customer_id,
       CASE WHEN created_at_ist<TIMESTAMP '2026-10-12 00:00:00' THEN 'early' ELSE 'late' END AS period,
       count(*) AS night_orders,
       sum(gmv) AS gross_gmv,
       sum(primary_contribution_margin) AS primary_margin,
       sum(refund_adjusted_contribution_margin) AS refund_adjusted_margin
FROM read_parquet('margin_orders.parquet')
WHERE since_launch AND is_night
  AND ((created_at_ist>=TIMESTAMP '2026-09-28 00:00:00'
        AND created_at_ist<TIMESTAMP '2026-10-12 00:00:00')
    OR (created_at_ist>=TIMESTAMP '2026-11-09 00:00:00'
        AND created_at_ist<TIMESTAMP '2026-11-23 00:00:00'))
GROUP BY customer_id, period;

CREATE OR REPLACE VIEW experiment_period_customer AS
SELECT a.customer_id, a.experiment_group,
       coalesce(e.night_orders,0) AS early_night_orders,
       coalesce(e.gross_gmv,0.0) AS early_gross_gmv,
       coalesce(e.primary_margin,0.0) AS early_primary_margin,
       coalesce(e.refund_adjusted_margin,0.0) AS early_refund_adjusted_margin,
       coalesce(l.night_orders,0) AS late_night_orders,
       coalesce(l.gross_gmv,0.0) AS late_gross_gmv,
       coalesce(l.primary_margin,0.0) AS late_primary_margin,
       coalesce(l.refund_adjusted_margin,0.0) AS late_refund_adjusted_margin,
       CASE WHEN coalesce(e.night_orders,0)>0 THEN 1 ELSE 0 END AS early_converted,
       CASE WHEN coalesce(l.night_orders,0)>0 THEN 1 ELSE 0 END AS late_converted
FROM assignment_base a
LEFT JOIN period_orders e ON e.customer_id=a.customer_id AND e.period='early'
LEFT JOIN period_orders l ON l.customer_id=a.customer_id AND l.period='late';

CREATE OR REPLACE VIEW assignment_timing AS
SELECT count(*) AS assignments,
       count(DISTINCT customer_id) AS unique_customers,
       min(assigned_at) AS min_assigned_at,
       max(assigned_at) AS max_assigned_at,
       count(*) FILTER(WHERE assigned_at<DATE '2026-09-28') AS before_launch,
       count(*) FILTER(WHERE assigned_at=DATE '2026-09-28') AS on_launch,
       count(*) FILTER(WHERE assigned_at>DATE '2026-09-28') AS after_launch
FROM assignment_base;

-- Observable fee compliance among night orders. Zero-order customers cannot
-- be observed for fee compliance, but remain in the ITT analysis above.
CREATE OR REPLACE VIEW night_order_compliance AS
SELECT a.experiment_group,
       count(*) AS night_orders,
       sum(CASE WHEN (a.experiment_group='free_delivery' AND o.delivery_fee=0)
                  OR (a.experiment_group='control' AND o.delivery_fee=25)
                THEN 1 ELSE 0 END) AS compliant_orders,
       sum(CASE WHEN a.experiment_group='free_delivery' AND o.delivery_fee=0 THEN 1 ELSE 0 END) AS zero_fee_orders,
       sum(CASE WHEN a.experiment_group='control' AND o.delivery_fee=25 THEN 1 ELSE 0 END) AS fee25_orders,
       avg(o.delivery_fee) AS average_delivery_fee
FROM assignment_base a
JOIN read_parquet('margin_orders.parquet') o ON o.customer_id=a.customer_id
WHERE o.since_launch AND o.is_night
GROUP BY a.experiment_group;

```

### Appendix D — Validation registers

### Stage 2 validation — corrected audit version

| Validation | Result |
|---|---|
| Stage 1 artifacts preserved | PASS; 5/5 SHA-256 checks |
| Unaffected store-night parquet preserved | PASS; SHA-256 unchanged |
| Margin order grain | PASS; 173,726 rows / 173,726 distinct order IDs |
| Independent primary/sensitivity component reconciliation | PASS; maximum absolute difference 0.00000006 |
| Previous full-refund sensitivity | PASS; maximum absolute difference 0.00000011 |
| Fixed-cost reconciliation | PASS; total INR 2,060,800.00 = occupied INR 2,060,800.00 + idle INR 0.00; order allocation INR 2,060,800.00 |
| City/national reconciliation | PASS; orders, net revenue, primary/sensitivity totals, and store costs reconcile |
| Unaffected answers unchanged | PASS; Q2–Q5, Q8, Q9, Q12 direct base-query results match pre-correction results |
| Displayed answers vs actual queries | PASS; 12/12 sections checked; Q10/Q11 retained values match Stage 1 state |
| City rankings | PASS; rankings change: No |
| Complete city/hour bridge | PASS; 100 rows = 4 cities × 24 hours + 4 idle rows; 12 zero-order rows |
| NULLIF zero denominators | PASS; 0 violations |
| Financial bridge identities | PASS; 0 violations; bridge totals reconcile to national totals |
| Fixed costs | PASS; occupied + idle = total eligible store-night cost; idle included in aggregate margins |
| Night margin-positive answer | NO under primary and refund-adjusted sensitivity |
| Scope | PASS; no Stage 3, dashboard, bonus, or CFO report work |

### Stage 3 validation — M4 experiment analysis

All checks were executed by `run_stage3.py` using DuckDB, Python, NumPy, pandas, and SciPy. “Note” identifies a substantive caveat, not a failed structural reconciliation.

| Check | Expected | Observed | Status |
|---|---|---|---|
| Preserved Stage 1/2 files | 16 hashes unchanged | 16/16 unchanged after outputs | PASS |
| Assignment grain | 42,000 rows / 42,000 unique customers | 42,000 / 42,000; all customer references resolved | PASS |
| Assignment groups | control 20,902; free_delivery 21,098 | control 20,902; free_delivery 21,098 | PASS |
| 50:50 sample ratio | No evidence against 50:50 | exact binomial p=0.341349405; chi-square p=0.338879239 | PASS |
| Assignment timing | All on 2026-09-28; none before/after | min=2026-09-28; max=2026-09-28; before=0; after=0 | PASS |
| City balance | No material imbalance | chi-square p=0.492489478; max abs(SMD)=0.012928 | PASS |
| Pre-launch behavior balance | Report any small imbalance | orders p=0.825681; GMV p=0.533723; conversion SMD=0.030584, p=0.001727862 | NOTE |
| Night-order compliance | 29,343/29,343 match assigned fee | 29,343/29,343; day fee violations=0 | PASS |
| ITT population and zeros | 42,000 assigned customers; zeros retained | 42,000 rows; zero-order users=33,032 (control 16,476; treatment 16,556) | PASS |
| Night-order total | 29,343 | customer view=29,343; weekly panel=29,343; source night orders=29,343 | PASS |
| Q12 frequency and lift | 0.650129 / 0.746706 orders/user; lift ≈14.855% | control=0.650129174; treatment=0.746705849; lift=14.854997819% | PASS |
| Weekly panel | 336,000 customer-week rows; 8 weeks; 29,343 orders | 336,000; weeks=8; orders=29,343 | PASS |
| Early/late panel | 42,000 customers; early 7,712; late 7,105 night orders | 42,000; early=7,712; late=7,105 | PASS |
| CI denominators | Mean n=20,902/21,098; ratio orders=13,589/15,754 | All seven overall rows checked; weekly and early/late panels retain assigned-customer n | PASS |
| Margin order grain | 173,726 rows / 173,726 distinct order IDs | 173,726 / 173,726 | PASS |
| Corrected primary margin | Night total -631,513.429600; -21.521775/order | total=-631513.429600; per order=-21.521775 | PASS |
| Refund-adjusted sensitivity | Night total -1,010,511.709600; -34.437914/order | total=-1010511.709600; per order=-34.437914 | PASS |
| Margin formula identities | 0 primary and 0 sensitivity violations | primary=0; sensitivity=0 | PASS |
| Fixed-cost reuse | INR 2,060,800 allocated + INR 0 idle | allocated=2060800.00; idle=0.00; order allocation=2060800.00; store-nights=896; zero-order nights=0 | PASS |
| No duplicate parquet files | Parquet filename set unchanged | 4/4 filenames unchanged after outputs | PASS |

#### Statistical method checks

- Mean metrics use customer-level Welch standard errors and two-sided t inference. Ratio metrics use `sum(y)/sum(x)` with customer-level linearized influence `z=(y-R*x)/mean(x)` and `Var(R)≈Var(z)/n`; the treatment–control interval combines the independent group variances with a Welch t approximation.
- Early/late mean outcomes use each customer’s late-minus-early change. Ratio outcomes difference the early and late linearized influences within customer, preserving covariance; no order-level bootstrap or order-as-participant inference is used.
- The overall conversion endpoint is ever-converted since launch. Weekly conversion is week-specific; it must not be summed to reconstruct the overall endpoint.
- The pre-launch conversion imbalance is disclosed in `experiment_report.md`; it is not silently removed or adjusted away. Per-order ratios and compliance among ordering customers can be subject to selection bias; they are not substituted for the all-customer ITT estimates.

#### Output checklist

- `stage3_experiment.sql`
- `run_stage3.py`
- `experiment_report.md`
- `experiment_metrics.csv`
- `weekly_experiment.csv`
- `stage3_validation.md`
- `STATE.md`



### Appendix E — Source register

- Business context: `uploads/Overview.txt`.
- Data quality: `data_quality_report.md`.
- Answers and queries: `answer_table.md`.
- Unit economics and complete bridge: `unit_economics.md`.
- Experiment evidence: `experiment_report.md`, with existing aggregate CSV outputs retained in the workspace.
- AI corrections: `ai_judgment_log.md`.
- Dashboard verification: `dashboard_validation.md`.
- Producing SQL: `analysis.sql`, `stage2_analysis.sql`, and `stage3_experiment.sql`.

### Appendix F — Demand and customer behavior

#### Daytime orders were almost identical

Over eight weeks, 8,968 night buyers averaged 3.439 daytime orders versus 3.437 among 33,032 other customers. The gap was 0.002 orders per customer (95% CI -0.069 to +0.073, p = 0.96). The comparison includes 4,420 customers with no post-launch orders. Adjusting for baseline frequency and city also showed no clear difference. Night use was self-selected, so do not budget for additional daytime demand on this evidence.

#### Plan for 14,152 night orders over four weeks

The forecast made at the 22 November data cutoff repeats the last observed week by weekday. For 23 November to 20 December 2026, that gives 3,538 orders each week across Bengaluru (1,223), Mumbai (1,111), Gurugram (619) and Hyderabad (585). These are planning estimates under unchanged operating conditions.

#### How much confidence to place in the forecast

Seasonal naive had the lowest daily error among three methods. Daily WAPE was 3.66% in four rolling one-week tests and 4.09% in the single four-week test. The shaded range of 3,516 to 3,615 orders per week illustrates past errors. It has no guaranteed coverage. Update staffing weekly as new orders arrive, particularly if fee policy changes.

#### Ask the Data

The fourth dashboard tab answers supported questions from validated aggregates. Try 'What is the night repeat rate?' followed by 'What about Mumbai?' or ask for a four-week forecast. The guided assistant keeps context within the session. It uses fixed calculations and no external language model. Clear the conversation to reset its scope.
