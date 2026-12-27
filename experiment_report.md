# Stage 3 — Experiment Analysis (M4)

## Scope and definitions

- Reused the corrected Stage 2 `margin_orders.parquet`, `store_nights.parquet`, Stage 1 `cleaned_orders.parquet`, and the existing assignment/customer files. Stage 1 and Stage 2 processing were not rerun.
- Launch is **2026-09-28 00:00 IST**; night is **[00:00, 04:00) IST**. The eight-week analysis window ends at 2026-11-23 00:00 IST (exclusive).
- ITT includes **all 42,000 assigned customers**, including customers with zero night orders. Customers are the independent units; orders are aggregated to customers before inference.
- Conversion means at least one night order since launch (ever-converted); weekly conversion means at least one night order in that week. Frequency is night orders per assigned user. AOV and per-order margins are ratios of customer-aggregated totals, with customer-level delta-method inference.
- Primary margin uses the corrected literal cost-sheet calculation. Refund-adjusted margin is a separate sensitivity: negative aggregated refund GMV is applied exactly once. The refund convention remains underspecified; Q2/Q9 are unchanged.

## Randomization, assignment, and compliance

| Check | Result |
|---|---|
| Unique assignment | PASS — 42,000 rows / 42,000 distinct customers; all customer references resolved |
| 50:50 sample ratio | PASS — control 20,902, free_delivery 21,098; exact two-sided binomial p = 0.341349 (chi-square p = 0.338879) |
| Assignment timing | PASS — all assignments dated 2026-09-28; before launch 0, after launch 0 |
| Night-order treatment compliance | PASS — 29,343/29,343 night orders match the assigned fee rule |

Compliance is observable only on orders. Treated night orders have delivery fee INR 0; control night orders have INR 25. Day orders retain INR 15 in both groups. Zero-order customers remain in ITT but cannot be observed for fee compliance.

### City balance

Overall city × assignment chi-square p = **0.492489**. Standardized differences (SMD) use the pooled customer-level standard deviation; all are below 0.1 in absolute value.

| City | Control share | Treatment share | SMD | p |
|---|---:|---:|---:|---:|
| Bengaluru | 34.058942% | 34.387146% | +0.006917 | 0.478444 |
| Gurugram | 18.170510% | 17.674661% | -0.012928 | 0.185281 |
| Hyderabad | 17.849967% | 17.665182% | -0.004835 | 0.620282 |
| Mumbai | 29.920582% | 30.273012% | +0.007683 | 0.431100 |

### Pre-launch behavior balance

| Measure | Control | Treatment | Difference | SMD | p |
|---|---:|---:|---:|---:|---:|
| Pre-launch delivered orders | 3.414123 | 3.407574 | -0.006549 | -0.002149 | 0.825681 |
| Pre-launch GMV | INR 1,972.91 | INR 1,961.78 | INR -11.13 | -0.006074 | 0.533723 |
| Pre-launch any-order conversion | 85.766912% | 86.818656% | +1.051744 pp | +0.030584 | 0.001728 |
| Pre-launch night orders | 0.000000 | 0.000000 | +0.000000 | NA (zero variance) | 1.000000 |

**Balance caveat:** prior orders and GMV are balanced, and all estimable SMDs are below 0.1, but pre-launch any-order conversion differs by 1.051744 percentage points (SMD 0.030584; p = 0.001728). This is a small statistically detectable imbalance, so the analysis does not claim perfect randomization. Pre-launch night orders are structurally zero.

### Sample sizes and ITT totals

| Group | Assigned | Ever converted | Zero night-order users | Night orders | GMV (INR) | Primary margin (INR) | Refund-adjusted margin (INR) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Control | 20,902 | 4,426 | 16,476 | 13,589 | 6,448,561.05 | -112,991.48 | -289,353.75 |
| Free delivery | 21,098 | 4,542 | 16,556 | 15,754 | 7,491,593.21 | -518,521.94 | -721,157.95 |

## Overall ITT results

Estimates retain full precision in `experiment_metrics.csv`. Conversion effects are shown in percentage points; other absolute effects use the units in the metric name. Relative lift is shown only where the control baseline is positive and meaningful.

| Metric | Control | Treatment | Absolute effect [95% CI] | Relative lift | Two-sided p | Interpretation |
|---|---:|---:|---:|---:|---:|---|
| night_conversion | 21.175007% | 21.528107% | +0.353100 pp [-0.430746 to +1.136946 pp] | +1.667531% | 0.377278 | No overall ever-conversion increase detected. |
| night_frequency | 0.650129 | 0.746706 | +0.096577 [+0.066960 to +0.126193] | +14.854998% | 1.661e-10 | Significant frequency increase; Q12 reconciles. |
| night_aov | INR 474.542722 | INR 475.535941 | INR +0.993219 [INR -4.206611 to +6.193049] | +0.209300% | 0.708121 | No AOV increase detected. |
| primary_margin_per_assigned_user | INR -5.405774 | INR -24.576829 | INR -19.171055 [INR -20.499974 to -17.842137] | — (negative/undefined baseline) | 4.881e-174 | Significantly more negative margin under treatment. |
| primary_margin_per_night_order | INR -8.314923 | INR -32.913669 | INR -24.598747 [INR -26.169417 to -23.028076] | — (negative/undefined baseline) | 1.175e-204 | Significantly more negative margin under treatment. |
| refund_adjusted_margin_per_assigned_user | INR -13.843353 | INR -34.181342 | INR -20.337990 [INR -22.228804 to -18.447175] | — (negative/undefined baseline) | 4.099e-98 | Significantly more negative margin under treatment. |
| refund_adjusted_margin_per_night_order | INR -21.293234 | INR -45.776181 | INR -24.482947 [INR -26.686197 to -22.279697] | — (negative/undefined baseline) | 1.369e-104 | Significantly more negative margin under treatment. |

**Q12 reconciliation:** control = 13,589 / 20,902 = 0.650129 orders/user; free delivery = 15,754 / 21,098 = 0.746706. Lift = 100 × ((15,754/21,098)/(13,589/20,902) − 1) = **14.854998%**. Zero-order users are included in both denominators (16,476 control; 16,556 free delivery).

## Novelty: all eight post-launch weeks

Weekly analyses use the complete assigned-customer panel each week. Weekly conversion is week-specific and is not additive to ever-conversion. Weekly and early/late p-values are unadjusted; the requested early/late comparison is the focused novelty check. Full estimates and intervals for every metric are in `weekly_experiment.csv`.

### Conversion and frequency gaps

| Week (dates) | Conversion control → treatment | Gap [95% CI], pp | p | Frequency control → treatment | Gap [95% CI] | p |
|---|---|---|---|---|---|---|
| 1 (2026-09-28 to 2026-10-05) | 6.6118% → 8.5743% | +1.9625 [+1.4563, +2.4687] | 3.054e-14 | 0.079370 → 0.108399 | +0.029029 [+0.022236, +0.035821] | 5.608e-17 |
| 2 (2026-10-05 to 2026-10-12) | 6.7458% → 8.1430% | +1.3972 [+0.8954, +1.8990] | 4.868e-08 | 0.078892 → 0.100341 | +0.021449 [+0.014909, +0.027990] | 1.307e-10 |
| 3 (2026-10-12 to 2026-10-19) | 7.0854% → 7.6690% | +0.5835 [+0.0836, +1.0835] | 0.022160 | 0.085111 → 0.095364 | +0.010253 [+0.003652, +0.016854] | 0.002333 |
| 4 (2026-10-19 to 2026-10-26) | 6.7458% → 7.4841% | +0.7384 [+0.2467, +1.2300] | 0.003246 | 0.079035 → 0.090435 | +0.011400 [+0.005114, +0.017685] | 3.788e-04 |
| 5 (2026-10-26 to 2026-11-02) | 6.7840% → 7.3135% | +0.5294 [+0.0399, +1.0190] | 0.034035 | 0.080136 → 0.088302 | +0.008166 [+0.001853, +0.014479] | 0.011233 |
| 6 (2026-11-02 to 2026-11-09) | 6.8893% → 7.5410% | +0.6517 [+0.1569, +1.1465] | 0.009845 | 0.081475 → 0.091667 | +0.010192 [+0.003811, +0.016573] | 0.001745 |
| 7 (2026-11-09 to 2026-11-16) | 6.7697% → 7.1903% | +0.4206 [-0.0668, +0.9079] | 0.090770 | 0.081858 → 0.087970 | +0.006112 [-0.000306, +0.012530] | 0.061954 |
| 8 (2026-11-16 to 2026-11-23) | 7.1668% → 6.9248% | -0.2420 [-0.7315, +0.2476] | 0.332692 | 0.084250 → 0.084226 | -0.000024 [-0.006317, +0.006268] | 0.993956 |

### AOV and margin gaps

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

### First two weeks versus final two weeks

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

## Business interpretation

- **Conversion:** the waiver does not significantly increase ever-conversion over the full eight weeks (absolute effect 0.353100 pp; 95% CI includes zero). The early weekly lift fades, so a sustained conversion claim is unsupported.
- **Frequency:** the waiver increases night orders per assigned user by 0.650129 → 0.746706, an absolute +0.096577 and **14.854998% relative lift**. This is statistically significant overall, but the early/late DiD shows that the effect is not sustained at the initial magnitude.
- **AOV:** no statistically significant AOV increase is detected; the waiver should not be described as increasing basket value.
- **Profitability:** treatment is significantly worse for primary and refund-adjusted margin per assigned user and per night order. The waiver increases order volume but does not improve contribution profitability under the corrected cost allocation.
- **Randomized versus observational:** these ITT estimates identify the effect of assigning the delivery-fee waiver. They do not identify a causal night-versus-day delivery effect. The Stage 2 night margin result (primary INR -21.521775/order; refund-adjusted INR -34.437914/order) is observational and may reflect customer, order, city, and cost-mix differences.
- **Shared fixed costs:** the existing allocation applies INR 2,300 per enabled store-night, including zero-order nights, equally across occupied orders and preserves idle costs separately. Reused totals are INR 2,060,800.00 allocated and INR 0.00 idle across 896 store-nights (0 with zero orders); Stage 2 was not recomputed.
- **Limitations and selection bias:** the refund convention is underspecified; compliance is observable only for customers with orders; ratio/per-order outcomes condition on ordering, and because the waiver changes ordering, this conditioning can induce selection bias. Weekly and early/late p-values are unadjusted; the small pre-launch conversion imbalance plus attenuation warrant caution. No causal sustained-effect or night-delivery profitability claim is made.

## Validation and files

`stage3_validation.md` contains the independent reconciliation and preservation checks. The requested outputs are `stage3_experiment.sql`, `run_stage3.py`, `experiment_report.md`, `experiment_metrics.csv`, `weekly_experiment.csv`, and `stage3_validation.md`; `STATE.md` is updated. No dashboard, forecast, bonus analysis, CFO memo, or visualization was produced.
