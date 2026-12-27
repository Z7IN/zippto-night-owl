# Zippto Night Owl

[Open the live Streamlit dashboard](https://zippto-night-owl-z7in.streamlit.app/)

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
python -X utf8 bonus_daytime.py
python -X utf8 bonus_forecast.py
python -X utf8 validate_dashboard.py
python -X utf8 validate_chat.py --dashboard-regression-pass
python -m streamlit run app.py --server.address 127.0.0.1
~~~

| Step | Method | Local output |
|---|---|---|
| 1 | Normalize timestamps and cities, audit duplicates, separate refunds | Clean orders and refund tables, quality report |
| 2 | Apply hourly costs and a full calendar of eligible store-nights | All 12 answers, city-hour bridge and margin tables |
| 3 | Compare assigned customers including zero buyers, test early vs late effects | Experiment report, overall and weekly estimates |
| Dashboard | Filter city, hour, week, group and day/night. Drill into a city and store. | Interactive Streamlit app |

Select **Night** to check 29,343 orders, ₹475.08 average GMV, −₹21.52 contribution per order, 85.72% repeat and 80.31% on time. Experiment results retain the full assigned population.

The primary margin follows the supplied revenue formula. The alternative charges refunds in full. Duplicate counts include all statuses before exclusions. See the report for assumptions, confidence intervals, query definitions and AI verification.


## Bonus analyses and guided questions

See [page 36](report/final_report.pdf#page=36) for the forecast chart and business implications.

* [Daytime behavior](report/bonus_daytime.md) compares 8,968 night buyers with 33,032 other customers. No clear daytime frequency advantage was detected.
* [Demand forecast](report/bonus_forecast.md) projects 14,152 orders over the four weeks after the data cutoff. Only one full-horizon backtest was possible.
* **Ask the Data** uses a deterministic intent engine. Try ?What is the night repeat rate?? then ?What about Mumbai?? or ?Forecast for Bengaluru?. Use Clear chat to start over. The assistant supports predefined aggregates and follow-ups. It does not execute user code.

The local release passed 10 KPI checks, nine filter comparisons, 12 dashboard interactions and [121 chat checks](report/chat_validation.md). The [earlier dashboard baseline](report/dashboard_baseline.md) is kept separately from current test outputs.

## Server inputs

Keep runtime data off public Git. Run the pipeline in a private working directory before starting the server, or securely provision the generated margin_orders.parquet, dataset/experiment_assignment.csv, experiment_metrics.csv, weekly_experiment.csv, bonus_daytime_metrics.csv, forecast_daily.csv, forecast_weekly.csv, answer_table.md and experiment_report.md at those relative paths. Launch from the project root to load the light theme. Expose only the dashboard through the host. Do not serve the project directory as static files.

### Streamlit Community Cloud

Choose main and app.py. Set the top-level Streamlit secret `ZIPPTO_LOAD_DATA = "1"` to enable the competition archive download on first startup. The server checks the archive digest and builds the order table locally. Only aggregate reports are included here. Leave static file serving disabled. No private ZIP upload is needed.
