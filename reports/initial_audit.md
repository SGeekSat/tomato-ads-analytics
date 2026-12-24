# Tomato Ads — Initial Data Audit

## Inventory

| File | Rows |
|---|---:|
| orders.csv | 813,135 |
| ad_clicks.csv | 804,876 |
| ad_impressions.csv | 30,821 |
| campaigns.csv | 411 |
| restaurants.csv | 1,080 |
| sessions.csv | 4,920 |
| calendar.csv | 1,638 |
| **Total CSV rows** | **1,656,881** |

## Findings

1. **Duplicate orders:** 1,200 repeated rows across 600 duplicated order IDs (each ID appears twice). There are 1,195 exact duplicate rows; five duplicated IDs have non-identical records. Two differ only by the Bangalore/Bengaluru alias; three have a null customer ID in one copy and a populated customer ID in the other.
2. **City aliases:** 369 orders differ from the restaurant master city: New Delhi/Delhi (102), Calcutta/Kolkata (100), Bangalore/Bengaluru (86), Bombay/Mumbai (81).
3. **Click timing:** 368 click rows occur before their campaign start date.
4. **Impression timing:** 271 campaign-day impression rows occur before their campaign start date.
5. **Customer identifiers:** 400 raw order rows have null customer IDs. After deduplicating repeated order IDs and preferring the populated customer ID where duplicate copies disagree, 397 distinct order records remain without customer IDs.
6. **Healthy checks:** no missing values in clicks, impressions, campaigns, restaurants or sessions; no orphan restaurant/campaign keys in the initial checks; no negative order monetary values; no negative impressions; no viewable-impression count above served impressions; no invalid campaign date ranges.

## Week-21 diagnostic lead

Sequential Monday-start Week 21 is 24–30 August 2026.

Using deduplicated delivered orders and net item value (items value less discount, excluding delivery fees):
- Kolkata Week 20 GMV: ₹18,30,667.
- Kolkata Week 21 GMV: ₹14,48,970.
- Change: -₹3,81,697 (-20.85%).
- All-India Week 20 GMV: ₹1,66,77,289.
- All-India Week 21 GMV: ₹1,67,77,403.
- Change: +₹1,00,114 (+0.60%).

Kolkata Android app version 7.4.0 has 1,374 order attempts in Week 21: 710 delivered, 46 cancelled and 618 payment_failed. Its payment-failure rate is 44.98%. Of the 618 failed attempts, 606 used UPI. The other Kolkata Android versions in Week 21 have a combined payment-failure rate of approximately 1.30%.

This is a diagnostic lead, not yet a causal estimate. The 618 failed attempts contain ₹3,55,402 net item value. Comparing the 7.4.0 failure rate with the 1.30% rate in other Android versions gives approximately 600 excess failed attempts. At the failed-basket average net value, that corresponds to approximately ₹3,45,104 of potentially missed GMV (about 90.4% of the observed city decline). Validate payment-method mix, retries and counterfactual assumptions before making a causal claim.
