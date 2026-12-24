# Tomato Ads Analytics

End-to-end analytics project for the India AI Open Tomato Ads challenge.

## Status
- Phase 1: source inventory and initial data-quality investigation completed.
- Phase 2: DuckDB star-schema foundation and metric definitions scaffolded.
- Causal analysis, dashboards, API and AI analyst are next.

## Setup (Windows 11 / Python 3.12)

1. Create and activate a virtual environment:
   ```powershell
   py -3.12 -m venv .venv
   .venv\Scripts\Activate.ps1
   ```
2. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
3. Extract the supplied ZIP and place the seven CSV files in `data/raw/`.
4. Build the database:
   ```powershell
   python scripts/build_database.py
   ```
5. Run tests:
   ```powershell
   pytest -q
   ```

## Data policy
- Raw data is not committed to the public repository.
- Raw source tables are preserved in DuckDB for auditability.
- Restaurant master city is used as the canonical city for restaurant-linked orders; original city is retained.
- Duplicate order IDs are resolved deterministically, preferring a populated customer ID and the restaurant master city.
- Both gross and net item GMV are retained for sensitivity analysis.
- Clicks and impressions outside campaign dates are retained and flagged, not silently deleted.

## Initial conventions (subject to sensitivity analysis)
- Reporting week: sequential Monday-to-Sunday weeks, Week 1 starts 6 April 2026.
- Delivered orders contribute realised GMV.
- Merchandise value excludes delivery fees; gross and net-of-discount item value are both retained.
- CTR uses served impressions; viewable CTR is a sensitivity metric.
- Campaign start/end dates are inclusive.
- Click attribution window and last-click policy will be documented and sensitivity-tested.
