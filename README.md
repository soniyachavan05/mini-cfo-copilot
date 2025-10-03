# Mini CFO Copilot — Streamlit Agent

A small end‑to‑end Streamlit app that answers CFO‑style questions on monthly financials (from CSV) and returns concise text + charts. It includes:

- **Agent**: intent classifier + tool router
- **Tools**: metrics (Revenue vs Budget, Gross Margin %, Opex breakdown, EBITDA, Cash runway)
- **FX handling**: consolidates multi‑currency actuals/budget to USD using monthly fx
- **Charts**: matplotlib (inline)
- **Optional export**: 1–2 page PDF snapshot
- **Tests**: lightweight pytest for core metrics

## Quickstart

```bash
# 1) Create and activate a virtual env (recommended)
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 2) Install deps
pip install -r requirements.txt

# 3) Run tests
pytest -q

# 4) Launch the app
streamlit run app.py