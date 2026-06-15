import pandas as pd
import numpy as np
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
from pathlib import Path

st.set_page_config(page_title="Arrow Platforms P&L Dashboard", page_icon="📊", layout="wide")

DATA_PATH = Path(__file__).with_name("pnl_budget2026_raw.csv")

@st.cache_data
def load_data() -> pd.DataFrame:
    df = pd.read_csv(DATA_PATH)
    for col in ["CF Type", "P&L Group", "P&L Item", "Platform", "Country", "Platform Category"]:
        df[col] = df[col].astype(str).str.strip()
    df["Cost Abs EUR"] = np.where(df["CF Type"].eq("2. Cost (-)"), -df["EUR"], 0.0)
    df["Cost Abs GBP"] = np.where(df["CF Type"].eq("2. Cost (-)"), -df["GBP"], 0.0)
    df["Revenue EUR"] = np.where(df["CF Type"].eq("1. Revenue +"), df["EUR"], 0.0)
    df["Revenue GBP"] = np.where(df["CF Type"].eq("1. Revenue +"), df["GBP"], 0.0)
    df["Profit Row EUR"] = np.where(df["CF Type"].eq("3. Profit"), df["EUR"], 0.0)
    df["Profit Row GBP"] = np.where(df["CF Type"].eq("3. Profit"), df["GBP"], 0.0)
    return df

def format_money(value: float, currency: str) -> str:
    symbol = "€" if currency == "EUR" else "£"
    abs_value = abs(value)
    sign = "-" if value < 0 else ""
    if abs_value >= 1_000_000:
        return f"{sign}{symbol}{abs_value/1_000_000:,.1f}M"
    if abs_value >= 1_000:
        return f"{sign}{symbol}{abs_value/1_000:,.1f}K"
    return f"{sign}{symbol}{abs_value:,.0f}"

def add_bar_labels(fig):
    fig.update_layout(
        margin=dict(l=10, r=10, t=40, b=10),
        legend_title_text="",
        xaxis_title="",
        yaxis_title="",
    )
    return fig

def multiselect_filter(label, series, default_all=True):
    options = sorted(series.dropna().unique().tolist())
    default = options if default_all else []
    return st.sidebar.multiselect(label, options=options, default=default)

def filtered_data(df):
    st.sidebar.header("Filtros")
    currency = st.sidebar.radio("Moeda", ["EUR", "GBP"], horizontal=True)
    country = multiselect_filter("Country", df["Country"])
    platform = multiselect_filter("Platform", df["Platform"])
    cf_type = multiselect_filter("CF Type", df["CF Type"])
    pnl_group = multiselect_filter("P&L Group", df["P&L Group"])
    platform_category = multiselect_filter("Platform Category", df["Platform Category"])
    pnl_item = multiselect_filter("P&L Item", df["P&L Item"])
    mask = (
        df["Country"].isin(country)
        & df["Platform"].isin(platform)
        & df["CF Type"].isin(cf_type)
        & df["P&L Group"].isin(pnl_group)
        & df["Platform Category"].isin(platform_category)
        & df["P&L Item"].isin(pnl_item)
    )
    return df.loc[mask].copy(), currency

def platform_metrics(df, currency):
    v = currency
    revenue = df[df["CF Type"].eq("1. Revenue +")].groupby("Platform")[v].sum()
    cost_signed = df[df["CF Type"].eq("2. Cost (-)")].groupby("Platform")[v].sum()
    base = pd.concat([revenue.rename("Revenue"), (-cost_signed).rename("Cost")], axis=1).fillna(0)
    base["Profit"] = base["Revenue"] - base["Cost"]
    base["Profit Margin"] = np.where(base["Revenue"].abs() > 0, base["Profit"] / base["Revenue"], np.nan)
    base["Cost Ratio"] = np.where(base["Revenue"].abs() > 0, base["Cost"] / base["Revenue"], np.nan)
    total_profit = base["Profit"].sum()
    total_revenue = base["Revenue"].sum()
    total_cost = base["Cost"].sum()
    base["Profit Share"] = np.where(total_profit != 0, base["Profit"] / total_profit, np.nan)
    base["Revenue Share"] = np.where(total_revenue != 0, base["Revenue"] / total_revenue, np.nan)
    base["Cost Share"] = np.where(total_cost != 0, base["Cost"] / total_cost, np.nan)
    avg_profit = base["Profit"].mean() if len(base) else np.nan
    avg_margin_weighted = total_profit / total_revenue if total_revenue else np.nan
    avg_cost_ratio_weighted = total_cost / total_revenue if total_revenue else np.nan
    base["Profit vs Média"] = base["Profit"] / avg_profit if avg_profit and not np.isnan(avg_profit) else np.nan
    base["Margin vs Média Ponderada"] = base["Profit Margin"] / avg_margin_weighted if avg_margin_weighted else np.nan
    base["Cost Efficiency vs Média Ponderada"] = avg_cost_ratio_weighted / base["Cost Ratio"].replace(0, np.nan) if avg_cost_ratio_weighted else np.nan
    base["Performance Score"] = 100 * (
        0.50 * base["Profit vs Média"].replace([np.inf, -np.inf], np.nan).fillna(0)
        + 0.30 * base["Margin vs Média Ponderada"].replace([np.inf, -np.inf], np.nan).fillna(0)
        + 0.20 * base["Cost Efficiency vs Média Ponderada"].replace([np.inf, -np.inf], np.nan).fillna(0)
    )
    conditions = [base["Performance Score"] >= 130, base["Performance Score"] <= 70]
    base["Classificação"] = np.select(conditions, ["Boa performance", "Má performance"], default="Neutra")
    return base.reset_index(), {
        "avg_profit": avg_profit,
        "avg_margin_weighted": avg_margin_weighted,
        "avg_cost_ratio_weighted": avg_cost_ratio_weighted,
    }

def top_items_by_cf(df, currency, top_n=5):
    d = df.copy()
    d["Business Value"] = np.select(
        [d["CF Type"].eq("2. Cost (-)")],
        [-d[currency]],
        default=d[currency],
    )
    out = d.groupby(["CF Type", "P&L Item"], as_index=False)["Business Value"].sum()
    totals = out.groupby("CF Type")["Business Value"].transform("sum")
    out["% CF Type"] = np.where(totals != 0, out["Business Value"] / totals, np.nan)
    return out.sort_values(["CF Type", "Business Value"], ascending=[True, False]).groupby("CF Type").head(top_n)

def item_summary(df, currency, cf_type, top_n=10):
    s = df[df["CF Type"].eq(cf_type)].groupby("P&L Item", as_index=False)[currency].sum()
    if cf_type == "2. Cost (-)":
        s["Value"] = -s[currency]
    else:
        s["Value"] = s[currency]
    total = s["Value"].sum()
    s["% Total"] = np.where(total != 0, s["Value"] / total, np.nan)
    return s.sort_values("Value", ascending=False).head(top_n)

raw = load_data()
df, currency = filtered_data(raw)

value_col = currency
revenue = df[df["CF Type"].eq("1. Revenue +")][value_col].sum()
cost_abs = -df[df["CF Type"].eq("2. Cost (-)")][value_col].sum()
profit_calc = revenue - cost_abs
profit_row = df[df["CF Type"].eq("3. Profit")][value_col].sum()
reconciliation_delta = profit_calc - profit_row

st.title("Arrow Platforms P&L Dashboard")
st.caption("Dashboard dinâmico baseado no ficheiro P&L Budget 2026. A métrica central usa a ponte: Revenue - Cost = Profit.")

k1, k2, k3 = st.columns([1, 0.15, 1])
with k1:
    st.metric("1. Revenue +", format_money(revenue, currency))
with k2:
    st.markdown("<h2 style='text-align:center; margin-top:25px;'>−</h2>", unsafe_allow_html=True)
with k3:
    st.metric("2. Cost (-)", format_money(cost_abs, currency))
st.markdown("<h2 style='text-align:center; margin-top:-10px;'>=</h2>", unsafe_allow_html=True)
st.metric("3. Profit", format_money(profit_calc, currency), help="Profit calculado como Revenue - Cost. O delta face às linhas de CF Type=Profit é mostrado abaixo.")
st.caption(f"Reconciliação com linhas de Profit do ficheiro: {format_money(reconciliation_delta, currency)}")

platform_df, refs = platform_metrics(df, currency)

st.subheader("Leitura executiva")
if not platform_df.empty:
    best = platform_df.sort_values("Profit", ascending=False).iloc[0]
    worst = platform_df.sort_values("Profit", ascending=True).iloc[0]
    c1, c2, c3 = st.columns(3)
    c1.metric("Melhor Platform por Profit", best["Platform"], format_money(best["Profit"], currency))
    c2.metric("Platform mais preocupante por Profit", worst["Platform"], format_money(worst["Profit"], currency))
    c3.metric("Média ponderada Profit Margin", f"{refs['avg_margin_weighted']:.1%}" if pd.notna(refs['avg_margin_weighted']) else "n/a")

# Main charts
st.subheader("Ranking de Platforms por Profit")
rank_profit = platform_df.sort_values("Profit", ascending=False)
col1, col2 = st.columns(2)
with col1:
    fig = px.bar(rank_profit, x="Profit", y="Platform", orientation="h", title="Ranking em valores", text_auto=".2s")
    fig.update_yaxes(categoryorder="total ascending")
    st.plotly_chart(add_bar_labels(fig), use_container_width=True)
with col2:
    fig = px.bar(rank_profit, x="Profit Share", y="Platform", orientation="h", title="% de participação no Profit", text_auto=".1%")
    fig.update_yaxes(categoryorder="total ascending")
    fig.update_xaxes(tickformat=".0%")
    st.plotly_chart(add_bar_labels(fig), use_container_width=True)

st.subheader("Business questions")
tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "Top P&L Item por CF Type",
    "Revenue drivers",
    "Cost pressure",
    "Performance global",
    "Top 3 Revenue vs Cost",
])

with tab1:
    st.markdown("**Quais os 5 principais P&L Item em cada CF Type em valores e % sobre o total de cada CF Type?**")
    top_cf = top_items_by_cf(df, currency, 5)
    fig = px.bar(top_cf, x="Business Value", y="P&L Item", color="CF Type", facet_col="CF Type", orientation="h", text_auto=".2s")
    fig.update_yaxes(matches=None, showticklabels=True, categoryorder="total ascending")
    st.plotly_chart(add_bar_labels(fig), use_container_width=True)
    st.dataframe(top_cf.assign(**{"% CF Type": top_cf["% CF Type"].map(lambda x: f"{x:.1%}" if pd.notna(x) else "n/a")}), use_container_width=True, hide_index=True)

with tab2:
    st.markdown("**Platforms com maior volume de Revenues e P&L Item maiores geradores de Revenues.**")
    rev_platform = platform_df.sort_values("Revenue", ascending=False).head(10)
    rev_items = item_summary(df, currency, "1. Revenue +", 10)
    c1, c2 = st.columns(2)
    with c1:
        fig = px.bar(rev_platform, x="Revenue", y="Platform", orientation="h", title="Top Platforms por Revenue", text_auto=".2s")
        fig.update_yaxes(categoryorder="total ascending")
        st.plotly_chart(add_bar_labels(fig), use_container_width=True)
    with c2:
        fig = px.bar(rev_items, x="Value", y="P&L Item", orientation="h", title="Top P&L Item por Revenue", text_auto=".2s")
        fig.update_yaxes(categoryorder="total ascending")
        st.plotly_chart(add_bar_labels(fig), use_container_width=True)

with tab3:
    st.markdown("**Platforms e P&L Item com maior peso em Cost; custos que pressionam Profit.**")
    cost_platform = platform_df.sort_values("Cost", ascending=False).head(10)
    cost_items = item_summary(df, currency, "2. Cost (-)", 10)
    c1, c2 = st.columns(2)
    with c1:
        fig = px.bar(cost_platform, x="Cost", y="Platform", orientation="h", title="Top Platforms por Cost", text_auto=".2s")
        fig.update_yaxes(categoryorder="total ascending")
        st.plotly_chart(add_bar_labels(fig), use_container_width=True)
    with c2:
        fig = px.bar(cost_items, x="Value", y="P&L Item", orientation="h", title="Top P&L Item por Cost", text_auto=".2s")
        fig.update_yaxes(categoryorder="total ascending")
        st.plotly_chart(add_bar_labels(fig), use_container_width=True)
    pressure = cost_items.copy()
    pressure["Impacto no Profit"] = np.where(profit_calc != 0, pressure["Value"] / abs(profit_calc), np.nan)
    st.dataframe(pressure[["P&L Item", "Value", "% Total", "Impacto no Profit"]].style.format({"Value":"{:,.0f}", "% Total":"{:.1%}", "Impacto no Profit":"{:.1%}"}), use_container_width=True, hide_index=True)

with tab4:
    st.markdown("**Melhores 3 Platforms e 3 mais preocupantes numa análise global entre Revenue, Cost e Profit.**")
    st.caption("Score: 50% Profit vs média simples + 30% Profit Margin vs média ponderada + 20% eficiência de custos vs média ponderada. Threshold: >=130 boa performance; <=70 má performance.")
    top3 = platform_df.sort_values("Performance Score", ascending=False).head(3)
    bottom3 = platform_df.sort_values("Performance Score", ascending=True).head(3)
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Top 3 global**")
        st.dataframe(top3[["Platform", "Revenue", "Cost", "Profit", "Profit Margin", "Performance Score", "Classificação"]].style.format({"Revenue":"{:,.0f}", "Cost":"{:,.0f}", "Profit":"{:,.0f}", "Profit Margin":"{:.1%}", "Performance Score":"{:,.1f}"}), use_container_width=True, hide_index=True)
    with c2:
        st.markdown("**3 mais preocupantes**")
        st.dataframe(bottom3[["Platform", "Revenue", "Cost", "Profit", "Profit Margin", "Performance Score", "Classificação"]].style.format({"Revenue":"{:,.0f}", "Cost":"{:,.0f}", "Profit":"{:,.0f}", "Profit Margin":"{:.1%}", "Performance Score":"{:,.1f}"}), use_container_width=True, hide_index=True)
    fig = px.scatter(platform_df, x="Revenue", y="Profit", size="Cost", color="Classificação", hover_name="Platform", title="Revenue vs Profit, com Cost como dimensão")
    st.plotly_chart(add_bar_labels(fig), use_container_width=True)

with tab5:
    st.markdown("**Top 3 P&L Item em Revenues e Top 3 P&L Item em Cost em valores e %.**")
    rev_top3 = item_summary(df, currency, "1. Revenue +", 3)
    cost_top3 = item_summary(df, currency, "2. Cost (-)", 3)
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Top 3 Revenue Items**")
        st.dataframe(rev_top3[["P&L Item", "Value", "% Total"]].style.format({"Value":"{:,.0f}", "% Total":"{:.1%}"}), use_container_width=True, hide_index=True)
    with c2:
        st.markdown("**Top 3 Cost Items**")
        st.dataframe(cost_top3[["P&L Item", "Value", "% Total"]].style.format({"Value":"{:,.0f}", "% Total":"{:.1%}"}), use_container_width=True, hide_index=True)

st.subheader("Dados filtrados")
st.dataframe(df, use_container_width=True, hide_index=True)

csv = df.to_csv(index=False).encode("utf-8")
st.download_button("Download dos dados filtrados", csv, "pnl_filtered.csv", "text/csv")
