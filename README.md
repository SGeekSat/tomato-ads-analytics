# Tomato Ads Analytics

An end-to-end analytics project developed for the India AI Open Tomato Ads Challenge. The project investigates advertising performance, measures the incremental impact of Boost campaigns, investigates an unexplained GMV decline, and provides interactive dashboards and a read-only AI analyst API.

## Project Status

- **Data Engineering:** DuckDB star schema, data cleaning, deduplication and data-quality tests.
- **Business Analytics:** SQL analysis answering 15 business questions.
- **Incrementality Analysis:** Difference-in-Differences analysis of the staggered Boost rollout.
- **Root Cause Analysis:** Investigation of the Week 21 GMV decline in Kolkata.
- **Dashboards:** Separate dashboards for the Ads Team and restaurants.
- **AI Analyst:** Read-only question-answering API using a semantic layer and SQL validation.
- **Testing:** Automated model and AI analyst tests.

## Key Findings

- Total net GMV: ₹425.56 million.
- Campaign-window ad spend: ₹7.77 million.
- Overall CTR: 2.29%.
- Attributed orders: 42,014.
- Attributed ROAS: 3.01x.
- Estimated incremental ROAS: 0.48x, with substantial statistical uncertainty.
- Kolkata's Week 21 GMV declined by 20.85% compared with Week 20. The investigation identified unusually high UPI payment failures on Android app version 7.4.0 as the likely cause.

*Attribution and incrementality estimates depend on documented analytical assumptions and limitations.*

## Tech Stack

- Python
- SQL
- DuckDB
- Pandas, NumPy
- Statsmodels, SciPy
- Streamlit
- FastAPI
- SQLGlot
- Pytest

## Project Setup

### Requirements
- Python 3.12
- Git

### Installation (Windows PowerShell)

1. Clone the repository:

   `git clone https://github.com/SGeekSat/tomato-ads-analytics.git`

2. Navigate into the project:

   `cd tomato-ads-analytics`

3. Create and activate a virtual environment:

   `py -3.12 -m venv .venv`

   `.\.venv\Scripts\Activate.ps1`

4. Install dependencies:

   `pip install -r requirements.txt`

5. Extract the supplied dataset ZIP and place the seven CSV files inside `data/raw/`.

6. Build the DuckDB database:

   `python scripts/build_database.py`

7. Run automated tests:

   `pytest -q`

## Running the Applications

### Ads Team Dashboard

`streamlit run dashboards/ads_dashboard.py`

### Restaurant Dashboard

`streamlit run dashboards/restaurant_dashboard.py`

### AI Analyst API

`uvicorn api.main:app --reload`

The API documentation is available at `http://127.0.0.1:8000/docs`.

The question endpoint is `POST /api/ask`.

## Data Policy and Modelling Decisions

- Raw data is not committed to the public repository.
- Raw source tables are preserved in DuckDB for auditability.
- Restaurant master city is used as the canonical city for restaurant-linked orders; the original city is retained.
- Duplicate order IDs are resolved deterministically.
- Both gross and net item GMV are retained.
- Clicks and impressions outside campaign dates are retained and flagged.
- Delivered orders contribute realised GMV.
- Net GMV excludes delivery fees and discounts from item value.
- CTR uses served impressions.
- Reporting weeks run Monday to Sunday, with Week 1 beginning 6 April 2026.
- Attribution uses a 24-hour latest-click approach for the same customer and restaurant, excluding orders with null customer IDs.

## Repository Structure

- `analytics/` – Business questions, incrementality and root-cause analysis.
- `ai_analyst/` – AI analyst query engine and SQL validation.
- `api/` – FastAPI application.
- `dashboards/` – Ads and restaurant dashboards.
- `data/raw/` – Location for the supplied raw CSV files.
- `reports/` – Analysis outputs and executive report.
- `scripts/` – Database construction scripts.
- `semantic_layer/` – Metric definitions and business logic.
- `sql/` – Database models.
- `tests/` – Automated tests.
