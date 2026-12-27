# Stage 6A — Bonus Analysis 1: Do night users order more during the day too?

## Scope and definitions

- Reused `cleaned_orders.parquet`, `dataset/customers.csv`, and `dataset/experiment_assignment.csv`; no Stage 1–4 pipeline was rerun.
- The eligible population is all **42,000 customers** in `customers.csv`. The assignment file is a one-to-one eligibility check, not a treatment variable.
- **Night users** have at least one cleaned delivered night order since launch (00:00–04:00 IST): **8,968**. **Non-night users** are the remaining **33,032**, including **4,420 customers with zero post-launch orders**.
- Daytime means **04:00–24:00 IST** (everything outside night). GMV is gross GMV before refund adjustments. Pre and post windows are eight weeks each: **[2026-08-03, 2026-09-28)** and **[2026-09-28, 2026-11-23)**.
- AOV is total daytime GMV / total daytime orders. Repeat rate is the percentage of customers with at least one daytime order who placed at least two. Orders and GMV per customer include zero-order customers.

## Post-launch comparison

| Measure | Night users | Non-night users | Night − non-night [95% CI] | p |
|---|---:|---:|---:|---:|
| Eligible customers | 8,968 | 33,032 | — | — |
| Daytime orders/customer | 3.4391 [3.3760, 3.5022] | 3.4373 [3.4042, 3.4704] | +0.0018 [-0.0694, +0.0731] | 0.960211 |
| Daytime GMV/customer (INR) | 1,976.54 [1,938.83, 2,014.26] | 1,978.02 [1,958.20, 1,997.84] | -1.48 [-44.08, +41.12] | 0.945835 |
| Daytime AOV (INR/order) | 574.72 [571.68, 577.77] | 575.46 [573.87, 577.04] | -0.73 [-4.17, +2.70] | 0.675835 |
| Daytime repeat rate (%) | 80.4134 [79.5291, 81.2978] | 80.1447 [79.6824, 80.6069] | +0.2687 [-0.7291, +1.2666] | 0.597561 |

Group cells show mean [95% CI]. For orders/GMV, the customer denominators are 8,968 and 33,032. AOV uses customer-level delta-method intervals. Repeat-rate denominators are 7,740 and 28,612 active daytime customers. Tests are two-sided and unadjusted for multiplicity.

**Observed association:** night users averaged 3.4391 daytime orders/customer versus 3.4373 for non-night users; the difference was +0.0018 [-0.0694, +0.0731] orders/customer (p=0.960211). Daytime GMV/customer and AOV are shown above rather than interpreted as causal effects.

## Pre-launch comparison

| Measure | Night users | Non-night users | Night − non-night [95% CI] | p |
|---|---:|---:|---:|---:|
| Daytime orders/customer | 3.4539 [3.3910, 3.5169] | 3.3991 [3.3663, 3.4320] | +0.0548 [-0.0162, +0.1258] | 0.130179 |
| Daytime GMV/customer (INR) | 1,991.08 [1,953.40, 2,028.75] | 1,960.87 [1,941.07, 1,980.67] | +30.21 [-12.35, +72.77] | 0.164133 |
| Daytime AOV (INR/order) | 576.46 [573.37, 579.56] | 576.87 [575.27, 578.48] | -0.41 [-3.89, +3.08] | 0.818032 |
| Daytime repeat rate (%) | 80.6174 [79.7385, 81.4962] | 79.6621 [79.1945, 80.1297] | +0.9553 [-0.0402, +1.9507] | 0.059993 |

These are pre-existing differences between future night users and other eligible customers. They help describe selection; they do not show that night delivery caused daytime habits.

## Eight-week frequency change and weekly profile

| Population / contrast | Pre mean | Post mean | Change [95% CI] | p |
|---|---:|---:|---:|---:|
| Night users | 0.4317 | 0.4299 | -0.0019 [-0.0086, +0.0049] | 0.591367 |
| Non-night users | 0.4249 | 0.4297 | +0.0048 [+0.0012, +0.0083] | 0.008058 |
| Night − non-night (difference in changes) | +0.0069 | +0.0002 | -0.0066 [-0.0143, +0.0010] | 0.088898 |

Change is post minus pre, measured in daytime orders/customer/week. Group intervals use paired customer-level changes; the final row is the night-group change minus the non-night-group change (Welch interval). Weekly rates below include zero-order customers in every denominator.

| Week in period | Pre-launch dates [start, end) | Pre: night | Pre: non-night | Post-launch dates [start, end) | Post: night | Post: non-night |
|---|---|---:|---:|---|---:|---:|
| 1 | 2026-08-03 00:00:00 to 2026-08-10 00:00:00 | 0.4344 | 0.4249 | 2026-09-28 00:00:00 to 2026-10-05 00:00:00 | 0.4277 | 0.4290 |
| 2 | 2026-08-10 00:00:00 to 2026-08-17 00:00:00 | 0.4342 | 0.4222 | 2026-10-05 00:00:00 to 2026-10-12 00:00:00 | 0.4298 | 0.4326 |
| 3 | 2026-08-17 00:00:00 to 2026-08-24 00:00:00 | 0.4295 | 0.4250 | 2026-10-12 00:00:00 to 2026-10-19 00:00:00 | 0.4285 | 0.4339 |
| 4 | 2026-08-24 00:00:00 to 2026-08-31 00:00:00 | 0.4271 | 0.4288 | 2026-10-19 00:00:00 to 2026-10-26 00:00:00 | 0.4306 | 0.4309 |
| 5 | 2026-08-31 00:00:00 to 2026-09-07 00:00:00 | 0.4281 | 0.4274 | 2026-10-26 00:00:00 to 2026-11-02 00:00:00 | 0.4243 | 0.4262 |
| 6 | 2026-09-07 00:00:00 to 2026-09-14 00:00:00 | 0.4296 | 0.4226 | 2026-11-02 00:00:00 to 2026-11-09 00:00:00 | 0.4377 | 0.4309 |
| 7 | 2026-09-14 00:00:00 to 2026-09-21 00:00:00 | 0.4302 | 0.4190 | 2026-11-09 00:00:00 to 2026-11-16 00:00:00 | 0.4348 | 0.4263 |
| 8 | 2026-09-21 00:00:00 to 2026-09-28 00:00:00 | 0.4408 | 0.4293 | 2026-11-16 00:00:00 to 2026-11-23 00:00:00 | 0.4257 | 0.4274 |

## Robustness check

| Specification | Night-user association (orders/customer/week) | 95% CI | p |
|---|---:|---:|---:|
| Unadjusted post-launch difference | +0.0002 | [-0.0087, +0.0091] | 0.960211 |
| Adjusted for baseline daytime frequency and city | -0.0042 | [-0.0111, +0.0027] | 0.237113 |

The adjusted specification is OLS of post-launch daytime orders/customer/week on night-user status, pre-launch daytime orders/customer/week, and city fixed effects, with HC3 robust standard errors. This checks sensitivity to observed baseline frequency and city only.

## Interpretation and business recommendation

- **Association, not causation.** Night-user status is observed after launch and is self-selected. Customers with stronger daytime habits may be more likely to order at night (reverse causality), and unobserved preferences or availability can confound both.
- Baseline and city adjustment do not remove residual confounding. The experiment assignment file was not used to claim a night-delivery treatment effect.
- **Recommendation:** do not use this analysis alone to justify night delivery as a daytime-growth lever. If daytime frequency is a strategic goal, evaluate a day-focused retention or offer intervention with randomization; assess night delivery separately on its own economics.

