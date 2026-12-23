# compounderStocks
Comgest Compounder Stock picking

## Setup

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and sync the project environment:

```powershell
uv sync --group test
```

Run the tests and application with:

```powershell
uv run --group test pytest
uv run python -m src.main          # Analyse aller Indexwerte + Portfolio-Vorschlag
uv run python -m src.portfolio     # nur Portfolio neu berechnen (aus letzter Ergebnisdatei, ohne Download)
```

Dependencies are declared in `pyproject.toml` and pinned in `uv.lock`.

Pandas is currently restricted to `>=2.2,<3.0` for compatibility with yfinance
0.2.x, which calls `Timestamp.utcnow()` (deprecated since pandas 3.0). This
avoids the warning without modifying installed libraries or hiding warnings.
Run `uv sync --group test` after updating the project to apply the lockfile.

## Investment workflow (annual rebalance)

1. **Universe:** members of the indices in `src/symbols.py`. The Yahoo symbol of
   the home exchange is preferred (e.g. `LRCX`, `AZN.L`, `ASML.AS`); thinly
   traded secondary quotes (Frankfurt `.F` for foreign stocks, OTC ADRs,
   LSE order-book codes like `0M2B.L`) are only used as a last resort, because
   stale quotes distort the market capitalisation and thus the FCF yield.
2. **Metrics:** seven per company (table below), including the FCF yield as the
   only valuation measure.
3. **Exclusion** (`AUSSCHLUSS` in `src/thresholds.py`): non-equities, companies
   without a sector (investment trusts), the Energy sector, banks, insurers,
   asset managers and commodity producers (gold, silver, copper, steel, ...).
   Their metrics are not comparable. Filtering is by Yahoo *industry*, so
   Visa (Credit Services) or Deutsche Börse (Financial Data & Stock Exchanges)
   remain eligible. Excluded companies keep their metrics and an `ausschluss`
   reason in the results.
4. **Score** (`src/scoring.py`): percentile rank of each metric within the
   eligible universe, weighted by `SCORE_GEWICHTE` (ROIC 25%, FCF yield 25%,
   FCF margin 15%, revenue growth 15%, EPS growth 10%, debt/equity 10%).
   Growth above `SCORE_WACHSTUM_CAP` (50%) earns no extra credit; missing
   values rank worst. The result is `rank_score` in 0..1. ROE is not scored
   (largely redundant with ROIC and inflated by buybacks/leverage) but remains
   a screening criterion.
5. **Qualification:** at least `MINDEST_KRITERIEN` (5 of 7) thresholds met and
   all `PFLICHT_KRITERIEN` (ROIC) met. Qualified companies get a `rang`.
6. **Portfolio** (`src/portfolio.py`, parameters in `PORTFOLIO`): 10 equally
   weighted titles, at most 3 per Yahoo sector and 2 per industry. **Buffer
   rule:** current holdings are kept while they remain qualified and rank
   within the top 25; only then are free slots filled with the best-ranked
   candidates that fit the caps. This avoids selling winners (and paying
   capital-gains tax) because they slipped from rank 9 to 12.

Current holdings are read from `portfolio/holdings.json` (names or Yahoo
symbols, see `portfolio/holdings.example.json`; the file is git-ignored). A
missing file means a new portfolio. Each run writes
`compounder_analysis/portfolio_YYYYMMDD_HHMMSS.json` with buy/hold/sell actions,
reasons, skipped candidates and the sector distribution. Keep these files: they
are the forward test of the strategy against a benchmark such as an MSCI World
Quality ETF.

`python -m src.portfolio` re-scores the latest saved results with the current
configuration, so weights, exclusions and caps can be tuned without
downloading data again. Result files created before this version contain no
master data (sector, market cap) and must be regenerated with `src.main`.

## Analysis output

The application writes UTF-8 JSON to
`compounder_analysis/results_YYYYMMDD_HHMMSS.json` under the project root.
Missing parent directories are created automatically. The default output path
is independent of the working directory used by the terminal or IDE, and the
saved file path is printed after the analysis finishes. Explicit custom prefixes
passed to `_store_results_to_json` may be strings or `Path` objects; relative
custom prefixes remain relative to the caller's working directory.

## Financial meaning and calculation conventions

Ratios are returned as decimal fractions (`0.15` means 15%). Debt/equity is
a multiple (`0.8` means 0.80 of interest-bearing debt per 1.00 of equity), not
total liabilities/equity. Monetary amounts must use the same currency and units.

| Metric | Business interpretation | Calculation |
| --- | --- | --- |
| ROE | Profit generated for shareholders per unit of their book equity. Buybacks and leverage can increase ROE without improving operations. | Yahoo's reported `returnOnEquity` (TTM), otherwise latest annual net income attributable to shareholders / average opening and closing shareholders' equity. |
| ROIC | After-tax operating return on capital supplied by shareholders and lenders. Compare with the cost of capital, not just a fixed screening threshold. | `Operating income × (1 − tax rate) / average cash-adjusted invested capital`. |
| FCF margin | How much revenue becomes cash after capital investment, available for debt repayment, distributions or reinvestment. | Reported free cash flow / revenue, otherwise `(operating cash flow − abs(capital expenditure)) / revenue`. |
| Revenue growth | Historical expansion of the business, which can also reflect acquisitions, inflation and currency movements. | Compound annual growth rate (CAGR) over the most recent unbroken run of consecutive fiscal years. |
| EPS growth | Growth in earnings **per share**, including the effects of dilution and buybacks. | **Median** of valid consecutive annual `(current EPS − prior EPS) / prior EPS` changes, preferring reported diluted EPS, then reconstructible diluted EPS, then basic EPS. Reconstruction requires common-shareholder net income and positive weighted-average shares. |
| Debt/equity | Financial leverage measured against shareholders' book equity; lower is generally safer. | Reported total debt / positive shareholders' equity. If total debt is absent, use long-term debt plus current debt, without adding overlapping aliases. |
| FCF yield | Valuation: free cash flow per unit of market value (inverse of P/FCF). Quality bought at any price tends to disappoint. | Latest annual free cash flow (same definition as FCF margin), converted from the reporting currency (`financialCurrency`) into the trading currency (`currency`) at the current Yahoo FX rate, / Yahoo `marketCap`. |

### Important assumptions and limitations

- Calculations use `yfinance` annual statements (`financials`, `balance_sheet`,
  `cashflow`), not quarterly statements. Periods are sorted by date. Flows and
  balance-sheet values must match the same fiscal year end; adjacent annual
  periods allow 350–380 days to accommodate 52/53-week fiscal years.
- Yahoo provides only about four annual statements, i.e. three growth rates.
  An arithmetic mean of three rates is dominated by a single recovery year
  (e.g. +266% EPS after a weak base year). Revenue therefore uses **CAGR**:
  +50% followed by −20% is a two-year CAGR of about 9.54%, not the arithmetic
  mean of 15%. EPS uses the **median** rate, which ignores a single outlier and,
  unlike CAGR, remains defined when the latest EPS is a loss. With two rates the
  median equals their mean.
- Gaps are never bridged. A positive prior value is required: percentage
  growth from a loss or zero base is not a comparable growth measure. EPS may
  decline into a loss; revenue may fall to zero but must not be negative. If the
  most recent year is unusable, the most recent older valid run/pair is used.
- The FCF yield needs a positive market cap and both currencies. Sub-unit
  quotes (`GBp`, `GBX`, `ZAc`, `ILA`) are normalised to their main unit because
  Yahoo reports the market cap in the main unit. Without a valid FX rate the
  yield is unavailable rather than computed with mixed currencies. The market
  cap is current while FCF is from the last fiscal year.
- EPS forecasts (`forwardEps` versus `trailingEps`) are **not** substituted for
  historical EPS growth. Net-income growth without share counts is **not** EPS
  growth. Reconstructed diluted EPS is an approximation when conversion-related
  numerator adjustments are unavailable; reported EPS is preferred. Provider
  EPS must be adjusted consistently for stock splits across the history.
- ROE's manual fallback requires positive equity at both year ends and excludes
  equity including minority interests. Negative/near-zero equity makes ordinary
  ROE comparisons misleading. A finite provider ROE is accepted as supplied;
  its underlying TTM periods and accounting adjustments are not independently
  audited, and it can differ from the annual fallback.
- ROIC uses operating income or EBIT. A pretax-income-plus-net-interest fallback
  is only an approximation (other non-operating items may remain); missing
  interest income is assumed zero. Reconstructing from revenue requires cost of
  revenue **and total operating expenses**. Partial expense rows or normalized
  net income cannot replace operating income.
- ROIC uses the effective tax rate (`tax provision / positive pretax income`)
  only when it lies between 0% and 100%. Otherwise it uses a **25% normalized
  assumption**, including for losses, tax benefits and exceptional tax charges.
  This is an estimate, not a company-specific statutory tax calculation.
- ROIC defines capital as `equity + interest-bearing debt − cash`, averaged over
  opening and closing year ends. If there is no prior annual balance sheet,
  closing capital alone is used as an approximation. Yahoo's `Invested Capital`
  field is treated as gross equity-plus-debt capital and receives the same cash
  deduction. Undisclosed cash is not deducted. Cash aliases are alternatives,
  not additive; short-term investments are included only in the combined-field
  fallback. Deducting all cash rather than only excess cash is a simplifying
  choice and can materially increase ROIC for cash-rich businesses.
- `Total Capitalization` can omit current debt, while `Total Assets − cash`
  fails to subtract non-interest-bearing operating liabilities. Neither is a
  valid substitute for invested capital. Zero/negative invested capital is
  reported as unavailable rather than a positive quality signal.
- Missing debt is unknown, not zero: either an explicit total (including zero)
  or both current and long-term components are required. The legacy
  `Short Long Term Debt` label is a last-resort current-debt proxy; depending on
  the provider it may cover only current maturities, not all short-term debt.
- Missing/non-finite values produce `(None, reason)` when no supported fallback
  or valid annual pair exists. Negative profits and free cash flows remain
  negative; `abs()` must not turn them into positive performance.

### Screening thresholds versus financial correctness

Thresholds in `src/thresholds.py` are configurable investment-policy choices,
not universal definitions of a good company. The screening limits remain ROE
15%, ROIC 16%, FCF margin 10%, revenue growth 8%, EPS growth 10%, and maximum
debt/equity 0.8; the FCF yield must be at least 3% (P/FCF ≤ 33, "not
excessively expensive"), 5% is rated "Günstig". A stricter 5% minimum would
exclude almost every high-quality company; higher yields are rewarded through
the score instead. Rating-only bands distinguish strong EPS growth (15%) from good
(10%) and very conservative debt/equity (at most 0.5) from conservative (at most
0.8); the previous equal/reversed bands made intermediate ratings unreachable.

Thresholds act as a minimum gate only; the ranking uses the continuous
percentile score, so 15.9% vs. 16.0% ROIC no longer creates a cliff.

These measures are most comparable across non-financial businesses with similar
accounting policies. Banks and insurers need sector-specific leverage/capital
metrics and are therefore excluded; leases, goodwill, acquisition accounting
and exceptional cash flows can also distort comparisons. Passing these rules
does not establish durable competitive advantage or investment suitability.

## Tests

`tests/test_metrics.py` uses hand-calculated financial statements and local
ticker doubles. No Yahoo requests or credentials are needed. It covers formulas,
dilution, sign conventions, date ordering and alignment, missing/invalid data,
fallbacks, CAGR/median growth, FCF yield currency conversion and inclusive
classification boundaries. `tests/test_analysis.py` checks the seven metrics
together, master data, screening and the batch ranking. It also guards against
two ranking defects: ignoring debt/equity through a mismatched metric name and
giving zero debt the worst rather than best leverage score. Regression tests
were first run against the old implementations to verify that they detect the
defects.

`tests/test_scoring.py` covers exclusions, percentile scoring (direction,
growth cap, missing values), the qualification gate and ordering.
`tests/test_portfolio.py` covers sector/industry caps, the buffer rule, sell
reasons and the holdings file. `tests/test_symbols.py` covers the selection of
the home-exchange listing.

`tests/test_main.py` covers directory creation, timestamped UTF-8 output, stable
default paths and the mocked application entry point.
`tests/test_yfinance_compatibility.py` exercises yfinance's annual, quarterly and
trailing financial-statement parsing with simulated responses and warnings as
errors, without making network requests.

Run the complete suite, treating warnings as errors:

```powershell
uv run --group test python -m pytest -q -W error
```
