# Answer table — M2/M3 (corrected Stage 2)

Primary margin follows `net_revenue = 0.22*(gmv-discount)+delivery_fee` literally. The full-refund calculation is retained only as a labelled sensitivity. Q2 and Q9 refund treatment is unchanged. Currency/rates are displayed to six decimals; calculations retain full precision.

Q2–Q9 and Q12 queries below were executed against the corrected artifacts. Q10/Q11 are retained Stage 1 answers; their actual producing SQL is included for reproduction but was not rerun in this correction. Shared base parquet files are referenced directly.

## Q1 — Cleaned delivered orders (all 16 weeks)

**Answer: 316,981**

```sql
SELECT count(*) FROM read_parquet('cleaned_orders.parquet');
```

## Q2 — Net GMV by city since launch, ranked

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

## Q3 — Night share of orders since launch

**Answer: 16.890391%** (29,343 night orders / 173,726 total orders).

```sql
SELECT 100.0*count(*) FILTER(WHERE is_night)/count(*) AS night_order_share_pct,
    count(*) AS total_orders,count(*) FILTER(WHERE is_night) AS night_orders
    FROM read_parquet('cleaned_orders.parquet') WHERE since_launch;
```

## Q4 — AOV by night/day since launch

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

## Q5 — On-time percentage by night/day since launch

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

## Q6 — Contribution margin per order under both conventions

| Night/day | Orders | Primary total | Primary/order | Refund-adjusted total | Refund-adjusted/order | Primary minus previous/order |
|---|---:|---:|---:|---:|---:|---:|
| day | 144,383 | 14,030,313.759200 | 97.174278 | 12,526,531.009200 | 86.759044 | 10.415234 |
| night | 29,343 | -631,513.429600 | -21.521775 | -1,010,511.709600 | -34.437914 | 12.916139 |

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

## Q7 — Most negative city night margin under both conventions

| City | Orders | Primary total | Primary/order | Previous full-refund/order | Difference/order | Primary rank | Refund-adjusted rank |
|---|---:|---:|---:|---:|---:|---:|---:|
| Hyderabad | 5,061 | -263,896.174400 | -52.143089 | -63.643010 | 11.499921 | 1 | 1 |
| Gurugram | 5,239 | -265,379.951800 | -50.654696 | -63.531850 | 12.877154 | 2 | 2 |
| Mumbai | 8,973 | -84,421.580600 | -9.408401 | -22.729320 | 13.320919 | 3 | 3 |
| Bengaluru | 10,070 | -17,815.722800 | -1.769188 | -15.056691 | 13.287503 | 4 | 4 |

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

## Q8 — Night repeat rate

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

## Q9 — Refund rate by original order night/day (unchanged)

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

## Q10 — Duplicate rows removed (retained primary)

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

## Q11 — Raw UTC rows before filtering (retained)

**Answer: 102,224**

```sql
SELECT count(*) FROM read_csv_auto('dataset/orders.csv',header=true,all_varchar=true) WHERE created_at LIKE '%Z';
```

## Q12 — Night orders per assigned user and lift (unchanged)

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
