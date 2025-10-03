import io
import re
from datetime import datetime

import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt

from agent.intent import parse_intent
from agent.tools import (
    DataContext,
    revenue_vs_budget,
    gross_margin_trend,
    opex_breakdown,
    ebitda_value,
    cash_runway,
    latest_month,
    export_pdf,
)

st.set_page_config(page_title="Mini CFO Copilot", layout="wide")
st.title("Mini CFO Copilot")
st.caption("Ask finance questions on your CSVs. Returns board‑ready answers + charts.")

# --- Sidebar: data paths ---
st.sidebar.header("Data Sources")
actuals_path = st.sidebar.text_input("actuals.csv path", "fixtures/actuals.csv")
budget_path  = st.sidebar.text_input("budget.csv path",  "fixtures/budget.csv")
fx_path      = st.sidebar.text_input("fx.csv path",      "fixtures/fx.csv")
cash_path    = st.sidebar.text_input("cash.csv path",    "fixtures/cash.csv")

@st.cache_data(show_spinner=False)
def load_context(_a, _b, _fx, _c):
    return DataContext.from_csv(_a, _b, _fx, _c)

ctx = load_context(actuals_path, budget_path, fx_path, cash_path)

# --- Chat box ---
with st.container():
    st.subheader("Ask a question")
    q = st.text_input("", placeholder="e.g., What was June 2025 revenue vs budget in USD?")
    colA, colB = st.columns([1,1])
    with colA:
        run_clicked = st.button("Run", type="primary")
    with colB:
        if st.button("Export PDF "):
            pdf_bytes = export_pdf(ctx)
            st.download_button("Download finance_snapshot.pdf", data=pdf_bytes, file_name="finance_snapshot.pdf")

# --- Router ---
if run_clicked and q.strip():
    intent = parse_intent(q)
    st.write(f"**Intent:** `{intent['name']}` — {intent.get('args',{})}")

    if intent["name"] == "revenue_vs_budget":
        month = intent["args"]["month"]
        res = revenue_vs_budget(ctx, month)
        st.success(
            f"**Revenue (USD) — {month}**: Actual ${res['actual']:,.0f} vs Budget ${res['budget']:,.0f}  "
            f"({res['delta_pct']:+.2%} vs budget)"
        )
        # Chart
        fig, ax = plt.subplots()
        ax.bar(["Actual", "Budget"], [res['actual'], res['budget']])
        ax.set_ylabel("USD")
        ax.set_title(f"Revenue vs Budget — {month}")
        st.pyplot(fig, use_container_width=True)

    elif intent["name"] == "gross_margin_trend":
        n_months = intent["args"].get("n_months", 3)
        series = gross_margin_trend(ctx, n_months=n_months)
        st.info(f"**Gross Margin % (last {n_months} months)**")
        # Chart
        fig, ax = plt.subplots()
        ax.plot(series.index, series.values)
        ax.set_ylabel("Gross Margin %")
        ax.set_title("Gross Margin % — Recent Trend")
        ax.set_ylim(0, 1)
        ax.grid(True, linestyle=":", linewidth=0.5)
        st.pyplot(fig, use_container_width=True)
        # Table
        st.dataframe((series*100).round(2).rename("GM %"))

    elif intent["name"] == "opex_breakdown":
        month = intent["args"]["month"]
        df = opex_breakdown(ctx, month)
        st.warning(f"**Opex breakdown — {month} (USD)**")
        fig, ax = plt.subplots()
        ax.bar(df["category"], df["amount_usd"])
        ax.set_ylabel("USD")
        ax.set_title(f"Opex by Category — {month}")
        ax.tick_params(axis='x', rotation=30)
        st.pyplot(fig, use_container_width=True)
        st.dataframe(df)

    elif intent["name"] == "cash_runway":
        runway_months, avg_burn = cash_runway(ctx)
        as_of = latest_month(ctx.cash["month"]) or "N/A"
        st.success(
            f"**Cash runway**: ~{runway_months:.1f} months (avg monthly net burn: ${avg_burn:,.0f}).  As of {as_of}."
        )
        # chart cash trend
        fig, ax = plt.subplots()
        ax.plot(ctx.cash["month"], ctx.cash["cash_usd"])
        ax.set_title("Cash Trend (USD)")
        ax.set_ylabel("USD")
        ax.grid(True, linestyle=":", linewidth=0.5)
        st.pyplot(fig, use_container_width=True)

    elif intent["name"] == "ebitda":
        month = intent["args"]["month"]
        val = ebitda_value(ctx, month)
        st.info(f"**EBITDA (proxy) — {month}**: ${val:,.0f}")

    else:
        st.error("Sorry — I didn’t recognize that. Try asking about revenue vs budget, gross margin trend, opex breakdown, EBITDA, or cash runway.")

# Small footer
st.caption("Built for Finn AI coding assignment — rule‑based intent + pandas tools + Streamlit UI.")



'''What was June 2025 revenue vs budget in USD?
“Show Gross Margin % trend for the last 3 months.”
“Break down Opex by category for June.”
“What is our cash runway right now?”'''