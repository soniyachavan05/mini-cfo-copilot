from agent.tools import DataContext, revenue_vs_budget, ebitda_value, gross_margin_trend

def _ctx(tmp_path):
    # You can also point this at the real fixtures folder (faster for you):
    a = tmp_path / "actuals.csv"
    b = tmp_path / "budget.csv"
    fx = tmp_path / "fx.csv"
    c = tmp_path / "cash.csv"

    a.write_text(
        """month,entity,account_category,amount,currency
2025-06,ParentCo,Revenue,780000,USD
2025-06,ParentCo,COGS,117000,USD
2025-06,ParentCo,Opex:Marketing,156000,USD
2025-06,ParentCo,Opex:Sales,93600,USD
2025-06,ParentCo,Opex:R&D,62400,USD
2025-06,ParentCo,Opex:Admin,46800,USD
2025-06,EMEA,Revenue,212000,EUR
2025-06,EMEA,COGS,33920,EUR
2025-06,EMEA,Opex:Marketing,31800,EUR
2025-06,EMEA,Opex:Sales,21200,EUR
2025-06,EMEA,Opex:Admin,10600,EUR
"""
    )

    b.write_text(
        """month,entity,account_category,amount,currency
2025-06,ParentCo,Revenue,819000,USD
2025-06,EMEA,Revenue,228960,EUR
"""
    )

    fx.write_text(
        """month,currency,rate_to_usd
2025-06,USD,1
2025-06,EUR,1.108
"""
    )

    c.write_text(
        """month,entity,cash_usd
2025-09,Consolidated,4165000
2025-10,Consolidated,4105000
2025-11,Consolidated,4050000
2025-12,Consolidated,3990000
"""
    )

    return DataContext.from_csv(str(a), str(b), str(fx), str(c))


def test_revenue_vs_budget_june_2025(tmp_path):
    ctx = _ctx(tmp_path)
    res = revenue_vs_budget(ctx, "2025-06")
    # Pre‑computed: Actual ≈ 1,014,896; Budget ≈ 1,072,687.68
    assert round(res["actual"]) == 1014896
    assert round(res["budget"]) == 1072688
    # delta negative (under budget)
    assert res["delta"] < 0


def test_ebitda_positive(tmp_path):
    ctx = _ctx(tmp_path)
    val = ebitda_value(ctx, "2025-06")
    assert val > 0


def test_gm_trend_length(tmp_path):
    ctx = _ctx(tmp_path)
    s = gross_margin_trend(ctx, n_months=1)
    assert len(s) == 1