# Dashboard: Ireland's meat and vegetables, 2015-2025

One-page Streamlit dashboard built on the star schema (`dim_*` and `fact_*` tables) in the clean PostgreSQL database.
One set of sidebar filters (years, industry, category, trade partner, tonnes or €) drives every chart.

## Run it

From the project folder, with the project's `.venv` active:

```
pip install -r dashboard/requirements.txt
streamlit run dashboard/app.py
```

The connection details come from the same `.env` file as `config/Postgres_neonconnector.ipynb`
(`POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_CLEAN_DB`).
Run `notebook/03_analysis/01_build_dims_facts.ipynb` first so the star schema exists.

## Sections

1. Headline numbers: meat produced, vegetables produced, exports, imports, net trade (last year vs first year)
2. Production: meat and vegetables per year, meat seasonality, carcass weight, vegetable winners and losers
3. Farm prices: price indices (2020 = 100) and crop terms of trade
4. Trade: exports and imports, trade balance per year and by product, UK share of exports (Brexit), top 10 partners
5. Self-sufficiency: by category in the last year and over time
6. The filtered data as tables, with CSV download
