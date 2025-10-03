from __future__ import annotations
import io
from dataclasses import dataclass
import numpy as np
import pandas as pd
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas


@dataclass
class DataContext:
    actuals: pd.DataFrame
    budget: pd.DataFrame
    fx: pd.DataFrame
    cash: pd.DataFrame
    consolidated_actuals: pd.DataFrame
    consolidated_budget: pd.DataFrame

    @staticmethod
    def from_csv(actuals_path: str, budget_path: str, fx_path: str, cash_path: str) -> "DataContext":
        def _load(path):
            """
            Load CSV/TSV robustly:
            - Auto-detect delimiter (comma or tab) via engine='python'
            - Strip BOM/quotes/whitespace, lowercase headers
            - Retry TSV if the header came in as a single column
            - Skip comment lines starting with '#'
            """
            # 1) Try automatic delimiter sniffing
            try:
                df = pd.read_csv(path, sep=None, engine="python", comment="#")
            except Exception:
                df = None

            # 2) If failed, try explicit tab then comma
            if df is None:
                for sep in ("\t", ","):
                    try:
                        df = pd.read_csv(path, sep=sep, comment="#")
                        break
                    except Exception:
                        df = None

            # 3) If still None, raise a clear error
            if df is None:
                raise ValueError(f"Could not read file: {path}. Check delimiter and encoding.")

            # 4) Normalize headers
            df.columns = [
                str(c).replace("\ufeff", "").strip().strip('"').strip("'").lower()
                for c in df.columns
            ]

            # 5) If header collapsed into one column, re-read as TSV explicitly
            if len(df.columns) == 1 and "\t" in df.columns[0]:
                df = pd.read_csv(path, sep="\t", comment="#")
                df.columns = [
                    str(c).replace("\ufeff", "").strip().strip('"').strip("'").lower()
                    for c in df.columns
                ]

            return df

        a = _load(actuals_path)
        b = _load(budget_path)
        fx = _load(fx_path)
        cash = _load(cash_path)

        # Validate required columns with a helpful error
        for name, df, cols in [
            ("actuals", a, {"month", "entity", "account_category", "amount", "currency"}),
            ("budget",  b, {"month", "entity", "account_category", "amount", "currency"}),
            ("fx",      fx, {"month", "currency", "rate_to_usd"}),
            ("cash",    cash, {"month", "entity", "cash_usd"}),
        ]:
            missing = cols - set(df.columns)
            if missing:
                raise ValueError(f"{name}.csv is missing columns {missing}. Found {list(df.columns)}")

        # Types
        a["amount"] = pd.to_numeric(a["amount"], errors="coerce")
        b["amount"] = pd.to_numeric(b["amount"], errors="coerce")
        fx["rate_to_usd"] = pd.to_numeric(fx["rate_to_usd"], errors="coerce")
        cash["cash_usd"] = pd.to_numeric(cash["cash_usd"], errors="coerce")

        # Convert to USD by joining FX on (month, currency)
        def _to_usd(df):
            merged = df.merge(fx, on=["month", "currency"], how="left")
            merged["amount_usd"] = merged["amount"] * merged["rate_to_usd"]
            return merged[["month", "entity", "account_category", "amount_usd"]]

        a_usd = _to_usd(a)
        b_usd = _to_usd(b)

        # Consolidate across entities and sort by month for plotting
        a_cons = (
            a_usd.groupby(["month", "account_category"], as_index=False)["amount_usd"]
            .sum()
            .sort_values("month")
        )
        b_cons = (
            b_usd.groupby(["month", "account_category"], as_index=False)["amount_usd"]
            .sum()
            .sort_values("month")
        )
        cash = cash.sort_values("month")

        return DataContext(a, b, fx, cash, a_cons, b_cons)


# ---------- Helpers ----------

def _pivot_month(ctx: DataContext, month: str) -> pd.Series:
    """Return a Series indexed by account_category for a given YYYY-MM month."""
    df = ctx.consolidated_actuals
    s = df[df["month"] == month].set_index("account_category")["amount_usd"]
    return s


def latest_month(month_series: pd.Series | list[str]) -> str | None:
    try:
        return list(month_series)[-1]
    except Exception:
        return None


# ---------- Required Metrics ----------

def revenue_vs_budget(ctx: DataContext, month: str | None) -> dict:
    if not month:
        # pick latest common month across actuals/budget
        months = set(ctx.consolidated_actuals["month"]) & set(ctx.consolidated_budget["month"])
        month = sorted(months)[-1]
    a = ctx.consolidated_actuals
    b = ctx.consolidated_budget
    actual = float(a[(a.month == month) & (a.account_category == "Revenue")]["amount_usd"].sum())
    budget = float(b[(b.month == month) & (b.account_category == "Revenue")]["amount_usd"].sum())
    delta = actual - budget
    delta_pct = (actual / budget - 1.0) if budget else np.nan
    return {
        "month": month,
        "actual": actual,
        "budget": budget,
        "delta": delta,
        "delta_pct": delta_pct,
    }


def gross_margin_trend(ctx: DataContext, n_months: int = 3) -> pd.Series:
    a = ctx.consolidated_actuals.pivot(index="month", columns="account_category", values="amount_usd").fillna(0)
    a["gm_pct"] = (a.get("Revenue", 0) - a.get("COGS", 0)) / a.get("Revenue", 1)
    series = a["gm_pct"].dropna()
    return series.tail(n_months)


def opex_breakdown(ctx: DataContext, month: str | None) -> pd.DataFrame:
    if not month:
        month = ctx.consolidated_actuals["month"].max()
    df = ctx.consolidated_actuals
    out = df[(df.month == month) & (df.account_category.str.startswith("Opex"))]
    out = out.sort_values("account_category").rename(columns={"account_category": "category"})
    return out[["category", "amount_usd"]].reset_index(drop=True)


def ebitda_value(ctx: DataContext, month: str | None) -> float:
    if not month:
        month = ctx.consolidated_actuals["month"].max()
    s = _pivot_month(ctx, month)
    revenue = float(s.get("Revenue", 0.0))
    cogs = float(s.get("COGS", 0.0))
    opex = float(s[[k for k in s.index if k.startswith("Opex:")]].sum())
    return revenue - cogs - opex


def cash_runway(ctx: DataContext) -> tuple[float, float]:
    """Return (runway_months, avg_monthly_burn). Burn = average of last 3 MoM cash decreases."""
    cash = ctx.cash.sort_values("month")["cash_usd"].tolist()
    if len(cash) < 4:
        return float("nan"), float("nan")
    burns = []
    for i in range(-4, -1):  # last 3 intervals
        burns.append(cash[i] - cash[i + 1])
    avg_burn = float(np.mean(burns))
    current_cash = float(cash[-1])
    runway = (current_cash / avg_burn) if avg_burn > 0 else float("inf")
    return runway, avg_burn


# ---------- Optional PDF export ----------

def export_pdf(ctx: DataContext) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    width, height = letter

    # Header
    c.setFont("Helvetica-Bold", 16)
    c.drawString(40, height - 50, "Finance Snapshot")
    c.setFont("Helvetica", 10)
    c.drawString(40, height - 65, "Auto-generated by Mini CFO Copilot")

    # Revenue vs Budget (latest)
    months = sorted(set(ctx.consolidated_actuals["month"]) & set(ctx.consolidated_budget["month"]))
    if months:
        m = months[-1]
        rvb = revenue_vs_budget(ctx, m)
        c.setFont("Helvetica-Bold", 12)
        c.drawString(40, height - 100, f"Revenue vs Budget — {m}")
        c.setFont("Helvetica", 11)
        c.drawString(40, height - 115, f"Actual: ${rvb['actual']:,.0f}  Budget: ${rvb['budget']:,.0f}  ({rvb['delta_pct']:+.2%})")

    # Opex breakdown (latest)
    m2 = ctx.consolidated_actuals["month"].max()
    opex = opex_breakdown(ctx, m2)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(40, height - 150, f"Opex Breakdown — {m2}")
    c.setFont("Helvetica", 10)
    y = height - 165
    for _, row in opex.iterrows():
        c.drawString(50, y, f"{row['category']}: ${row['amount_usd']:,.0f}")
        y -= 12

    # Cash runway
    runway, burn = cash_runway(ctx)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(40, y - 10, "Cash Runway")
    c.setFont("Helvetica", 11)
    c.drawString(40, y - 25, f"Runway: ~{runway:.1f} months  |  Avg monthly burn: ${burn:,.0f}")

    c.showPage()
    c.save()
    buf.seek(0)
    return buf.read()
