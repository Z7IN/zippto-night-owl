# Zippto Night Owl

**Keep night service as a limited pilot. End the blanket fee waiver.** Across four cities, delivery between midnight and 04:00 IST lost ₹21.52 per order after allocated costs. The randomized waiver raised orders per assigned customer by 14.85% while reducing allocated contribution by ₹19.17 per assigned customer over eight weeks.

[Read the CFO memo](report/cfo_memo.pdf) · [Full report PDF](report/final_report.pdf) · [Searchable report](report/final_report.md) · [Review the SQL](stage2_analysis.sql)

The fee waiver was randomized. The decision to operate at night was observational. Allocated store costs may persist if service stops.

## Reproduce the analysis

Use a fresh clone and a virtual environment. Obtain the authorized Zippto Night Owl v1.1 archive from the competition. Place the seven original data files directly in the local dataset/ directory. These include orders, customers, stores, riders, experiment_assignment and cost_rider_by_hour CSVs plus cost_sheet.json. No customer records are tracked here.

Run from the project root. The scripts replace generated local outputs, so keep any manual edits elsewhere.

~~~sh
python -m pip install -r requirements.txt
python -X utf8 run_stage1.py
python -X utf8 run_stage2.py
python -X utf8 run_stage3.py
python -X utf8 validate_dashboard.py
python -m streamlit run app.py
~~~

| Step | Method | Local output |
|---|---|---|
| 1 | Normalize timestamps and cities, audit duplicates, separate refunds | Clean orders and refund tables, quality report |
| 2 | Apply hourly costs and a full calendar of eligible store-nights | All 12 answers, city-hour bridge and margin tables |
| 3 | Compare assigned customers including zero buyers, test early vs late effects | Experiment report, overall and weekly estimates |
| Dashboard | Filter city, hour, week, group and day/night. Drill into a city and store. | Interactive Streamlit app |

Select **Night** to check 29,343 orders, ₹475.08 average GMV, −₹21.52 contribution per order, 85.72% repeat and 80.31% on time. Experiment results retain the full assigned population.

The primary margin follows the supplied revenue formula. The alternative charges refunds in full. Duplicate counts include all statuses before exclusions. See the report for assumptions, confidence intervals, query definitions and AI verification.

