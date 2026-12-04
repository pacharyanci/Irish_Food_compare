"""
Ireland meat & vegetables 2015-2025: one-page Streamlit dashboard.

Reads the star schema (dim_* and fact_* tables) in the CLEAN PostgreSQL database.
One set of filters in the sidebar drives every chart on the page.

Run from the project folder:
    streamlit run dashboard/app.py
"""
import os
from pathlib import Path
from urllib.parse import quote_plus

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import create_engine

st.set_page_config(page_title="Ireland meat & vegetables 2015-2025", layout="wide")

# ---------------------------------------------------------------------------
# Connection (same .env as config/Postgres_neonconnector.ipynb)
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")


def setting(name):
    """Read a setting from .env (on the laptop) or from Streamlit secrets (when hosted online)."""
    if os.environ.get(name):
        return os.environ[name]
    try:
        return st.secrets[name]
    except Exception:
        raise KeyError(f"{name} is missing: add it to .env or to the app's secrets") from None


@st.cache_resource
def get_engine():
    url = os.environ.get("DASHBOARD_DB_URL")          # optional override (e.g. a local test database)
    if not url:
        user = quote_plus(setting("POSTGRES_USER"))
        password = quote_plus(setting("POSTGRES_PASSWORD"))
        host = setting("POSTGRES_HOST")
        database = setting("POSTGRES_CLEAN_DB")
        url = (f"postgresql+psycopg2://{user}:{password}@{host}/{database}"
               "?sslmode=require&channel_binding=require")
    return create_engine(url, pool_pre_ping=True)


def query(sql):
    df = pd.read_sql(sql, get_engine())
    # PostgreSQL NUMERIC columns arrive as Decimal: make every number a float
    for col in df.columns:
        if df[col].dtype == object and col not in ("date",):
            converted = pd.to_numeric(df[col], errors="coerce")
            if converted.notna().sum() == df[col].notna().sum() and df[col].notna().any():
                df[col] = converted
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"])
    return df


# ---------------------------------------------------------------------------
# Data: read each fact once with its dimensions (cached for an hour)
# ---------------------------------------------------------------------------
@st.cache_data(ttl=3600, show_spinner="Loading meat production...")
def load_meat():
    return query("""
        SELECT m.date, m.year, m.month_num, a.animal_type, a.is_total, f.category_id,
               f.head_count, f.tonnes
        FROM fact_meat_production f
        JOIN dim_month  m ON m.month_id = f.month_id
        JOIN dim_animal a ON a.animal_type_id = f.animal_type_id
    """)


@st.cache_data(ttl=3600, show_spinner="Loading vegetable production...")
def load_veg():
    return query("""
        SELECT f.year, f.crop_code, d.crop_name, d.level, d.group_code, f.category_id,
               f.area_ha, f.production_tonnes, f.yield_t_per_ha
        FROM fact_veg_production f
        JOIN dim_crop d ON d.crop_code = f.crop_code
    """)


@st.cache_data(ttl=3600, show_spinner="Loading prices...")
def load_prices():
    return query("""
        SELECT m.date, m.year, s.item, f.index_2020_100
        FROM fact_price_index f
        JOIN dim_month        m ON m.month_id = f.month_id
        JOIN dim_price_series s ON s.item_id = f.item_id
    """)


@st.cache_data(ttl=3600, show_spinner="Loading trade...")
def load_trade():
    parts = []
    for flow, table in [("Exports", "fact_export"), ("Imports", "fact_import")]:
        parts.append(f"""
            SELECT '{flow}' AS flow, m.date, m.year, p.product_name, f.category_id,
                   k.country_name, k.partner_group, f.tonnes, f.value_eur
            FROM {table} f
            JOIN dim_month   m ON m.month_id = f.month_id
            JOIN dim_product p ON p.product_code = f.product_code
            JOIN dim_country k ON k.country_code = f.country_code
            WHERE p.level = 'Heading'
        """)
    return query(" UNION ALL ".join(parts))


@st.cache_data(ttl=3600)
def load_categories():
    return query("SELECT category_id, category, industry, is_aggregate FROM dim_category")


# ---------------------------------------------------------------------------
# Names and colours (colour follows the category, so filters never repaint a series)
# ---------------------------------------------------------------------------
SHORT = {11: "Beef", 12: "Pork", 13: "Sheep meat", 14: "Poultry", 19: "Other meat",
         21: "Potatoes", 22: "Brassicas", 23: "Leafy veg", 24: "Fruit veg",
         25: "Root veg", 26: "Fresh pulses", 28: "Other fresh veg", 29: "Processed veg"}
INDUSTRY = {"meat": "Meat", "vegetable": "Vegetables"}

BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET, RED = (
    "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")
GREY = "#8a8a8a"
CATEGORY_COLORS = {"Beef": BLUE, "Pork": ORANGE, "Sheep meat": AQUA, "Poultry": YELLOW,
                   "Potatoes": MAGENTA, "Brassicas": GREEN, "Fruit veg": VIOLET, "Root veg": RED,
                   "Leafy veg": GREY, "Other meat": GREY, "Fresh pulses": GREY,
                   "Other fresh veg": GREY, "Processed veg": GREY}
INDUSTRY_COLORS = {"Meat": BLUE, "Vegetables": AQUA}
FLOW_COLORS = {"Exports": BLUE, "Imports": ORANGE}
PARTNER_COLORS = {"EU27": BLUE, "United Kingdom": ORANGE, "Rest of world": AQUA}
PRICE_SERIES = {"Potatoes": "Potatoes",
                "Fruit and vegetables (vegetables only to 2013)": "Fruit & vegetables",
                "Crop output": "Crop output",
                "All agricultural inputs": "All inputs",
                "Fertilisers": "Fertilisers",
                "Energy": "Energy"}
PRICE_COLORS = dict(zip(PRICE_SERIES.values(), [MAGENTA, VIOLET, GREEN, BLUE, ORANGE, YELLOW]))


def style(fig, height=360, y_title=None, legend=True):
    fig.update_traces(selector=dict(type="scatter"), line=dict(width=2), marker=dict(size=8))
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=40, b=10),
                      legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title=None),
                      showlegend=legend, hoverlabel=dict(namelength=-1))
    fig.update_xaxes(title=None, showgrid=False)
    fig.update_yaxes(title=y_title, gridwidth=0.5, zeroline=False)
    return fig


def show(fig):
    try:
        st.plotly_chart(fig, width="stretch", theme="streamlit")
    except Exception:                                   # older Streamlit versions
        st.plotly_chart(fig, use_container_width=True, theme="streamlit")


def fmt(value, unit):
    if value is None or pd.isna(value):
        return "–"
    if unit == "€":
        return f"€{value / 1e6:,.1f} m"
    return f"{value:,.0f} t"


# ---------------------------------------------------------------------------
# Load everything
# ---------------------------------------------------------------------------
try:
    meat_raw, veg_raw, prices_raw, trade_raw, categories = (
        load_meat(), load_veg(), load_prices(), load_trade(), load_categories())
except Exception as error:
    st.error("Could not read the star schema from the clean PostgreSQL database. "
             "Check the .env file in the project folder and that `01_build_dims_facts` has been run.")
    st.exception(error)
    st.stop()

categories["name"] = categories["category_id"].map(SHORT).fillna(categories["category"])
categories["industry_name"] = categories["industry"].map(INDUSTRY)
cat_name = categories.set_index("category_id")["name"].to_dict()
cat_industry = categories.set_index("category_id")["industry_name"].to_dict()

for df in (meat_raw, veg_raw, trade_raw):
    df["category"] = df["category_id"].map(cat_name)
    df["industry"] = df["category_id"].map(cat_industry)

# ---------------------------------------------------------------------------
# One set of filters for the whole page
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("Filters")
    st.caption("Every chart on the page uses these filters.")
    all_years = sorted(set(meat_raw["year"]) | set(veg_raw["year"]) | set(trade_raw["year"]))
    year_from, year_to = st.select_slider("Years", options=[int(y) for y in all_years],
                                          value=(int(min(all_years)), int(max(all_years))))
    industries = st.multiselect("Industry", ["Meat", "Vegetables"], default=["Meat", "Vegetables"])

    in_data = set(meat_raw["category_id"]) | set(veg_raw["category_id"].dropna()) | set(trade_raw["category_id"])
    options = categories[(categories["is_aggregate"] == "N")
                         & categories["industry_name"].isin(industries)
                         & categories["category_id"].isin(in_data)]
    chosen = st.multiselect("Category", options["name"].tolist(), default=options["name"].tolist())
    partners = st.multiselect("Trade partner", list(PARTNER_COLORS), default=list(PARTNER_COLORS))
    measure = st.radio("Trade measure", ["Tonnes", "Value (€)"], horizontal=True)

    st.divider()
    st.caption("Sources: CSO (meat production, farm prices), Eurostat (vegetable production, "
               "Comext trade). Built on the project's star schema.")

value_col, unit = ("tonnes", "t") if measure == "Tonnes" else ("value_eur", "€")
in_years = lambda df: df[(df["year"] >= year_from) & (df["year"] <= year_to)]

# Filtered data used by every section
meat = in_years(meat_raw[meat_raw["category"].isin(chosen)])
meat_totals = meat[meat["is_total"] == "Y"]
veg = in_years(veg_raw[veg_raw["category"].isin(chosen)])
veg_groups = veg[veg["level"].isin(["Group"]) | (veg["crop_code"] == "R1000")]
trade_all_partners = in_years(trade_raw[trade_raw["category"].isin(chosen)])
trade = trade_all_partners[trade_all_partners["partner_group"].isin(partners)]
prices = in_years(prices_raw[prices_raw["item"].isin(PRICE_SERIES)]).assign(item=lambda d: d["item"].map(PRICE_SERIES))

# ---------------------------------------------------------------------------
# Header and headline numbers
# ---------------------------------------------------------------------------
st.title("Ireland's meat and vegetables, 2015–2025")
st.caption(f"{year_from}–{year_to} · {', '.join(industries) or 'no industry'} · "
           f"{len(chosen)} categories · partners: {', '.join(partners) or 'none'} · trade in {measure.lower()}")

if not chosen:
    st.warning("Choose at least one category in the sidebar.")
    st.stop()


def first_last(series_by_year):
    s = series_by_year.dropna()
    if s.empty:
        return None, None
    return s.get(year_from), s.get(year_to)


def delta(first, last):
    if first in (None, 0) or last is None or pd.isna(first) or pd.isna(last):
        return None
    return f"{(last - first) / abs(first) * 100:+.1f}% vs {year_from}"


meat_by_year = meat_totals.groupby("year")["tonnes"].sum()
veg_by_year = veg_groups.groupby("year")["production_tonnes"].sum()
flow_by_year = trade.pivot_table(index="year", columns="flow", values=value_col, aggfunc="sum")
exports_by_year = flow_by_year.get("Exports", pd.Series(dtype=float))
imports_by_year = flow_by_year.get("Imports", pd.Series(dtype=float))
net_by_year = exports_by_year.sub(imports_by_year, fill_value=0)

k = st.columns(5)
for col, label, series, u in [
    (k[0], f"Meat produced, {year_to}", meat_by_year, "t"),
    (k[1], f"Vegetables produced, {year_to}", veg_by_year, "t"),
    (k[2], f"Exports, {year_to}", exports_by_year, unit),
    (k[3], f"Imports, {year_to}", imports_by_year, unit),
    (k[4], f"Net trade, {year_to}", net_by_year, unit),
]:
    first, last = first_last(series)
    col.metric(label, fmt(last, u), delta(first, last), border=True)

# ---------------------------------------------------------------------------
# 1. Production
# ---------------------------------------------------------------------------
st.header("Production")
c1, c2 = st.columns(2)

with c1:
    st.subheader("Meat produced per year")
    if meat_totals.empty:
        st.info("No meat category selected.")
    else:
        d = meat_totals.groupby(["year", "category"], as_index=False)["tonnes"].sum()
        show(style(px.line(d, x="year", y="tonnes", color="category", markers=True,
                           color_discrete_map=CATEGORY_COLORS), y_title="Tonnes"))

with c2:
    st.subheader("Vegetables produced per year")
    if veg_groups.empty:
        st.info("No vegetable category selected.")
    else:
        d = veg_groups.groupby(["year", "category"], as_index=False)["production_tonnes"].sum()
        d = d[d.groupby("category")["production_tonnes"].transform("sum") > 0]   # skip groups Ireland doesn't grow
        show(style(px.line(d, x="year", y="production_tonnes", color="category", markers=True,
                           color_discrete_map=CATEGORY_COLORS), y_title="Tonnes"))

c1, c2 = st.columns(2)
with c1:
    st.subheader("Seasonality of meat production")
    st.caption("Average tonnes in each month as % of that category's average month (100 = normal month).")
    if meat_totals.empty:
        st.info("No meat category selected.")
    else:
        d = meat_totals.groupby(["month_num", "category"])["tonnes"].mean().unstack()
        d = (d / d.mean() * 100).stack().rename("pct").reset_index()
        fig = px.line(d, x="month_num", y="pct", color="category", markers=True,
                      color_discrete_map=CATEGORY_COLORS)
        fig.add_hline(y=100, line_dash="dot", line_color=GREY, line_width=1)
        fig.update_xaxes(tickmode="array", tickvals=list(range(1, 13)),
                         ticktext=["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                                   "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])
        show(style(fig, y_title="% of average month"))

with c2:
    st.subheader("Average carcass weight")
    st.caption("Tonnes ÷ animals slaughtered, per year. Each panel has its own scale.")
    if meat_totals.empty:
        st.info("No meat category selected.")
    else:
        d = meat_totals.groupby(["year", "category"], as_index=False)[["tonnes", "head_count"]].sum()
        d["kg"] = d["tonnes"] * 1000 / d["head_count"]
        fig = px.line(d, x="year", y="kg", color="category", facet_col="category", markers=True,
                      color_discrete_map=CATEGORY_COLORS, facet_col_spacing=0.09)
        fig.update_yaxes(matches=None, showticklabels=True)
        fig.for_each_annotation(lambda a: a.update(text=a.text.split("=")[-1]))
        show(style(fig, y_title=None, legend=False).update_yaxes(title=None))

st.subheader("Winners and losers: change in vegetable production")
st.caption(f"Single vegetables, {year_from} vs {year_to}. Blue = grew, red = fell.")
items = veg[(veg["level"] == "Item")]
first_year = items[items["year"] == year_from].set_index("crop_name")["production_tonnes"]
last_year = items[items["year"] == year_to].set_index("crop_name")["production_tonnes"]
change = ((last_year - first_year) / first_year * 100).replace([float("inf"), -float("inf")], pd.NA).dropna()
change = change[first_year.reindex(change.index) > 0].sort_values()
if change.empty or year_from == year_to:
    st.info("Pick a vegetable category and a range of at least two years.")
else:
    d = change.rename("change").reset_index()
    d["direction"] = d["change"].map(lambda v: "Grew" if v >= 0 else "Fell")
    fig = px.bar(d, x="change", y="crop_name", orientation="h", color="direction",
                 color_discrete_map={"Grew": BLUE, "Fell": RED}, text=d["change"].map(lambda v: f"{v:+.0f}%"))
    fig.update_traces(textposition="outside", cliponaxis=False)
    fig.add_vline(x=0, line_color=GREY, line_width=1)
    show(style(fig, height=max(300, 28 * len(d) + 80), y_title=None, legend=False)
         .update_xaxes(title="% change", ticksuffix="%"))

# ---------------------------------------------------------------------------
# 2. Farm prices
# ---------------------------------------------------------------------------
st.header("Farm prices")
c1, c2 = st.columns(2)
yearly_prices = prices.groupby(["year", "item"], as_index=False)["index_2020_100"].mean()
with c1:
    st.subheader("Price index (2020 = 100)")
    st.caption("Yearly average of the monthly CSO index: what farmers get vs what they pay.")
    if yearly_prices.empty:
        st.info("No price data in this range.")
    else:
        fig = px.line(yearly_prices, x="year", y="index_2020_100", color="item", markers=True,
                      color_discrete_map=PRICE_COLORS, category_orders={"item": list(PRICE_SERIES.values())})
        fig.add_hline(y=100, line_dash="dot", line_color=GREY, line_width=1)
        show(style(fig, y_title="Index"))
with c2:
    st.subheader("Crop terms of trade")
    st.caption("Crop output prices ÷ input prices × 100. Above 100: prices did better than costs (vs 2020).")
    tt = yearly_prices.pivot(index="year", columns="item", values="index_2020_100")
    if {"Crop output", "All inputs"} <= set(tt.columns):
        d = (tt["Crop output"] / tt["All inputs"] * 100).rename("terms").reset_index()
        d["side"] = d["terms"].map(lambda v: "Above 100" if v >= 100 else "Below 100")
        fig = px.bar(d, x="year", y="terms", color="side", color_discrete_map={"Above 100": BLUE, "Below 100": RED},
                     text=d["terms"].map(lambda v: f"{v:.0f}"))
        fig.update_traces(textposition="outside", cliponaxis=False)
        fig.add_hline(y=100, line_dash="dot", line_color=GREY, line_width=1)
        fig.update_yaxes(range=[min(80, d["terms"].min() - 5), d["terms"].max() + 10])
        show(style(fig, y_title="Terms of trade", legend=False))
    else:
        st.info("No price data in this range.")

# ---------------------------------------------------------------------------
# 3. Trade
# ---------------------------------------------------------------------------
st.header("Trade")
y_label = "Tonnes" if unit == "t" else "€"
c1, c2 = st.columns(2)
with c1:
    st.subheader("Exports and imports per year")
    st.caption("Each industry has its own scale.")
    if trade.empty:
        st.info("No trade for this selection.")
    else:
        d = trade.groupby(["year", "industry", "flow"], as_index=False)[value_col].sum()
        fig = px.line(d, x="year", y=value_col, color="flow", facet_col="industry", markers=True,
                      color_discrete_map=FLOW_COLORS, facet_col_spacing=0.09)
        fig.update_yaxes(matches=None, showticklabels=True, title=None)
        fig.for_each_annotation(lambda a: a.update(text=a.text.split("=")[-1]))
        style(fig, height=380).update_yaxes(title=None)
        fig.update_layout(legend=dict(y=1.14), margin=dict(t=70))
        show(fig)
with c2:
    st.subheader("Trade balance per year")
    st.caption("Exports minus imports. Above 0: Ireland sells more than it buys.")
    if trade.empty:
        st.info("No trade for this selection.")
    else:
        d = trade.assign(net=lambda x: x[value_col].where(x["flow"] == "Exports", -x[value_col]))
        d = d.groupby(["year", "industry"], as_index=False)["net"].sum()
        fig = px.bar(d, x="year", y="net", color="industry", barmode="group", color_discrete_map=INDUSTRY_COLORS)
        fig.add_hline(y=0, line_color=GREY, line_width=1)
        show(style(fig, y_title=y_label))

c1, c2 = st.columns(2)
with c1:
    st.subheader("Share of exports going to the UK")
    st.caption("Monthly, in tonnes, out of exports to all partners (so the partner filter does not apply). "
               "Dashed line = Brexit, January 2021.")
    d = trade_all_partners[trade_all_partners["flow"] == "Exports"]
    if d.empty:
        st.info("No exports for this selection.")
    else:
        uk = d.assign(uk=d["tonnes"].where(d["partner_group"] == "United Kingdom", 0))
        uk = uk.groupby(["date", "industry"], as_index=False)[["uk", "tonnes"]].sum()
        uk["share"] = uk["uk"] / uk["tonnes"] * 100
        fig = px.line(uk, x="date", y="share", color="industry", color_discrete_map=INDUSTRY_COLORS)
        fig.update_traces(marker=dict(size=4))
        if year_from <= 2021 <= year_to:
            fig.add_vline(x=pd.Timestamp("2021-01-01"), line_dash="dash", line_color=GREY, line_width=1)
        show(style(fig, y_title="% to the UK").update_yaxes(range=[0, 100], ticksuffix="%"))
with c2:
    st.subheader("Trade balance by product")
    st.caption(f"Exports minus imports in {year_to}.")
    d = trade[trade["year"] == year_to]
    if d.empty:
        st.info("No trade for this selection.")
    else:
        d = d.assign(net=d[value_col].where(d["flow"] == "Exports", -d[value_col]))
        d = d.groupby("product_name", as_index=False)["net"].sum().sort_values("net")
        d["side"] = d["net"].map(lambda v: "Surplus" if v >= 0 else "Deficit")
        fig = px.bar(d, x="net", y="product_name", orientation="h", color="side",
                     color_discrete_map={"Surplus": BLUE, "Deficit": RED})
        fig.add_vline(x=0, line_color=GREY, line_width=1)
        show(style(fig, height=max(300, 30 * len(d) + 80), legend=False).update_xaxes(title=y_label))

c1, c2 = st.columns(2)
for col, flow, title in [(c1, "Exports", "Top 10 export markets"), (c2, "Imports", "Top 10 import suppliers")]:
    with col:
        st.subheader(title)
        st.caption(f"{year_to}, coloured by partner group.")
        d = trade[(trade["flow"] == flow) & (trade["year"] == year_to)]
        if d.empty:
            st.info(f"No {flow.lower()} for this selection.")
            continue
        d = (d.groupby(["country_name", "partner_group"], as_index=False)[value_col].sum()
             .nlargest(10, value_col).sort_values(value_col))
        fig = px.bar(d, x=value_col, y="country_name", orientation="h", color="partner_group",
                     color_discrete_map=PARTNER_COLORS, category_orders={"partner_group": list(PARTNER_COLORS)})
        style(fig, height=380).update_xaxes(title=y_label)
        fig.update_yaxes(title=None, categoryorder="total ascending")
        show(fig)

# ---------------------------------------------------------------------------
# 4. Self-sufficiency
# ---------------------------------------------------------------------------
st.header("Self-sufficiency")
st.caption("Production ÷ (production + imports − exports) × 100, using trade with all partners, in tonnes. "
           "Production is carcass/field weight and trade is product weight, so treat this as an indicator.")
production = pd.concat([
    meat_totals.groupby(["year", "category"])["tonnes"].sum(),
    veg_groups.groupby(["year", "category"])["production_tonnes"].sum(),
]).rename("production")
flows = trade_all_partners.pivot_table(index=["year", "category"], columns="flow", values="tonnes", aggfunc="sum")
ss = pd.concat([production, flows], axis=1).dropna(subset=["production"]).fillna(0)
for c in ("Exports", "Imports"):
    if c not in ss:
        ss[c] = 0.0
ss = ss[(ss["Exports"] > 0) | (ss["Imports"] > 0)]          # categories with trade data only
ss["use"] = ss["production"] + ss["Imports"] - ss["Exports"]
ss["pct"] = ss["production"] / ss["use"] * 100
ss = ss[ss["use"] > 0].reset_index()

c1, c2 = st.columns(2)
with c1:
    st.subheader(f"Self-sufficiency in {year_to}")
    d = ss[ss["year"] == year_to].sort_values("pct")
    if d.empty:
        st.info("No category with both production and trade data in this selection.")
    else:
        fig = px.bar(d, x="pct", y="category", orientation="h", color="category",
                     color_discrete_map=CATEGORY_COLORS, text=d["pct"].map(lambda v: f"{v:.0f}%"))
        fig.update_traces(textposition="outside", cliponaxis=False)
        fig.add_vline(x=100, line_dash="dot", line_color=GREY, line_width=1)
        show(style(fig, legend=False).update_xaxes(title="% of what Ireland uses", ticksuffix="%")
             .update_yaxes(title=None))
with c2:
    st.subheader("Self-sufficiency over time")
    if ss.empty:
        st.info("No category with both production and trade data in this selection.")
    else:
        fig = px.line(ss, x="year", y="pct", color="category", markers=True, color_discrete_map=CATEGORY_COLORS)
        fig.add_hline(y=100, line_dash="dot", line_color=GREY, line_width=1)
        show(style(fig, y_title="%").update_yaxes(ticksuffix="%"))

# ---------------------------------------------------------------------------
# Data behind the charts
# ---------------------------------------------------------------------------
with st.expander("See the filtered data"):
    tables = {
        "Meat production (monthly, animal totals)": meat_totals.drop(columns=["is_total"]),
        "Vegetable production (yearly)": veg,
        "Farm prices (monthly)": prices,
        "Trade (monthly, by product and partner)": trade,
        "Self-sufficiency (yearly)": ss,
    }
    name = st.selectbox("Table", list(tables))
    table = tables[name]
    try:
        st.dataframe(table, width="stretch", hide_index=True)
    except Exception:
        st.dataframe(table, use_container_width=True, hide_index=True)
    st.download_button("Download as CSV", table.to_csv(index=False).encode("utf-8"),
                       file_name=name.split(" (")[0].lower().replace(" ", "_") + ".csv", mime="text/csv")
