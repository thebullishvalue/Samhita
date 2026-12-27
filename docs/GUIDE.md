# Samhita · Guide

How Samhita is built, how to use each mode, what it reads and how to configure it. The
[README](../README.md) is the overview; this is the detail.

## Architecture

```
┌───────────────────────────────────────────────────────────────┐
│                        SAMHITA Application                    │
├───────────────────────────────────────────────────────────────┤
│                                                               │
│  ┌──────────────────┐         ┌──────────────────────────┐    │
│  │  Data Sources    │         │   UI Layer               │    │
│  │                  │         │                          │    │
│  │  • Excel File    │         │  • Dashboard             │    │
│  │  • Yahoo Finance │         │  • Analytics, Position   │    │
│  │    (primary)     │         │                          │    │
│  │  • NSE/BSE       │         │                          │    │
│  │    fallback      │         │                          │    │
│  └────────┬─────────┘         └──────────┬───────────────┘    │
│           │                               │                   │
│           ▼                               │                   │
│  ┌──────────────────┐                     │                   │
│  │  Data Fetching   │                     │                   │
│  │  Layer           │                     │                   │
│  │                  │                     │                   │
│  │  • Current       │◄────────────────────┘                   │
│  │    Prices        │                                         │
│  │  • Previous      │                                         │
│  │    Close         │                                         │
│  │  • Historical    │                                         │
│  │    Data          │                                         │
│  └────────┬─────────┘                                         │
│           │                                                   │
│           ▼                                                   │
│  ┌──────────────────┐         ┌──────────────────────────┐    │
│  │  Metrics Engine  │────────►│  Visualization Layer     │    │
│  │                  │         │                          │    │
│  │  • Portfolio     │         │  • Metric Cards          │    │
│  │    Calculations  │         │  • Interactive Charts    │    │
│  │  • Risk Metrics  │         │  • Tables & Heatmaps     │    │
│  │  • Benchmark     │         │  • Export Functions      │    │
│  │    Comparison    │         │                          │    │
│  └──────────────────┘         └──────────────────────────┘    │
│                                                               │
└───────────────────────────────────────────────────────────────┘
```

### Core Modules

| Module | Description |
|---|---|
| **Data Fetching Layer** | Real-time price retrieval via yfinance (primary) renewed every 5 minutes in market hours, NSE/BSE suffix mapping and holiday alignment. Resilient fallback fills any unpriced symbols from secondary sources — NSE live (NseKit) + EOD bhavcopy (jugaad-data); BSE live + EOD bhavcopy (`bse`) — live-first with an EOD backstop. All diagnostics stream to a curated terminal log |
| **Metrics Calculation Engine** | Portfolio-level P&L, weights, returns, risk-adjusted ratios (Sharpe, Sortino, Calmar, etc.), benchmark-relative metrics (Alpha, Beta, R²) |
| **Visualization Layer** | Interactive Plotly charts (treemaps, heatmaps, scatter plots, waterfall charts), formatted HTML tables, downloadable Excel exports |
| **UI Orchestration** | Streamlit-based sidebar controls, tab navigation, metric cards, timeframe selectors, anchor date configuration |

### Data Flow

1. **Input**: Portfolio data loaded from `Summary Report.xlsx` (asset names, symbols, quantities, average prices)
2. **Price Enrichment**: Real-time current prices and previous close fetched from Yahoo Finance (primary); any symbols Yahoo cannot price are resolved from secondary NSE/BSE sources (live-first, EOD bhavcopy backstop), with anything still unresolved falling back to the holding's average price. **Once a session is over, the price is the exchange's official close** from the NSE's or BSE's own file for that day; until that file is out in the evening, the last quote stands
3. **Metrics Calculation**: Per-holding and portfolio-level metrics computed (values, gains, weights, returns)
4. **Page**: Dashboard, Analytics or Position, from the sidebar; each has its own address
5. **Visualization**: Interactive charts and tables rendered in the family design system (Paper and Slate appearances)
6. **Analytics and Position**: ten years of history fetched once, every window cut from it, benchmark comparison computed, advanced analytics rendered

## Usage

### Getting Started

1. **Prepare your data**: Create an Excel file named `Summary Report.xlsx` with the required columns
2. **Place the file**: Ensure the Excel file is in the same directory as `samhita.py`
3. **Launch the app**: Run `streamlit run samhita.py`
4. **View your portfolio**: The app will automatically fetch real-time prices and calculate metrics

### Sidebar Controls

- **Refresh Prices**: Clear cached prices and fetch fresh data from Yahoo Finance
- **Pages**: Dashboard, Analytics and Position
- **Measure from a date** (Analytics only): a start date in place of the 1W to MAX window
- **Appearance**: Paper or Slate

In market hours an open page renews itself every five minutes, without dimming or moving. The appearance,
window, start date and holding are kept in the address (`/position?symbol=ONGC&window=6M`) and in a cookie
in that browser, so a refresh returns to the same view.

### Dashboard Tabs

- **Performance Analysis**: What each holding did in the latest session, then performance since purchase
- **Portfolio Details**: The holdings table (select a heading to sort by it) and its Excel export
- **Holdings Analytics**: Concentration and diversification metrics

### Position

- Pick a holding: its value, price, average cost, gain and today's move
- Its daily close over any window, with your average cost drawn across it, and its highest and lowest close

### Analytics

- Select a timeframe using the buttons (or pick a start date in the sidebar)
- Review the normalized performance chart vs NIFTY 50
- Analyze risk-adjusted metrics, benchmark comparison, and attribution analysis
- Explore rolling analytics, monthly heatmap, and detailed statistics

What the numbers are:

- **Today's quantities over past prices.** The page shows how the current holdings would have done, not the
  account's record. Past trades and dividends are not in it.
- **A window starts at the last close on or before its first day**; YTD at the last close of the year before.
- **A dash means not measurable.** Beta, alpha, capture and the other benchmark statistics need at least six
  daily returns, so 1W shows only the two returns and their difference. Sharpe and Sortino need twenty.
- **Nothing under a year is annualised**, as the GIPS standards require. CAGR, Calmar, the Information Ratio and
  Treynor wait for a year of data; alpha over less is for the period itself.
- **Up and down capture** compare the average day, compounded, on the days the NIFTY 50 rose or fell.
- **Large one-day moves are named, not corrected.** Yahoo does not adjust for a demerger, so the parent's fall
  counts as a loss. A run of bad prints that comes back within five sessions is dropped.

## Data Input

Place your portfolio data in `Summary Report.xlsx` with the following columns:

| Column | Description | Example |
|---|---|---|
| **ASSET NAME** | Full name of the Asset | "NIFTY 50 ETF" |
| **SYMBOL** | Ticker symbol. No suffix → NSE (`.NS` applied automatically); `.BO` suffix → BSE; an NSE SME share takes `-SM` | "NIFTYBEES", "NSDL.BO", "EEPL-SM" |
| **QUANTITY** | Number of units held, above zero | 150 |
| **AVERAGE PRICE** | Average purchase price per unit | 185.50 |

A row without a symbol, a quantity or a price (a total, a note) is left out and named on the page.

**Note**: The `CURRENT PRICE` column is fetched automatically at runtime — Yahoo Finance first, then NSE/BSE secondary sources for any gaps. The symbol convention is unchanged: bare symbols resolve on NSE, `.BO` symbols on BSE.

## The ledger

With a private store, Samhita keeps the transactions itself. Without one it reads `Summary Report.xlsx`.

### Setting it up, once

1. **Make a private repository** on GitHub to hold the record, with a README so that it is not empty.
2. **Make a key for that repository alone.** GitHub → Settings → Developer settings → Personal access tokens →
   Fine-grained tokens → Generate new token. *Repository access*: Only select repositories, and choose that one.
   *Permissions* → Repository permissions → **Contents: Read and write**. Nothing else. Copy the key, and note the
   day it expires: on that day the app says the store cannot be reached until you put a new one in.
3. **Give it to the app.** Streamlit Community Cloud → the app → Settings → Secrets:

   ```toml
   [store]
   repo = "owner/private-repository"
   token = "the key"
   setup_code = "a phrase of your own, 8 characters or more"
   ```
4. **Open the app.** It asks for the set-up phrase, your email and a password, and makes you the owner. After that
   the phrase does nothing.

Never put the key in a file of this repository, or send it to anyone.

### Finding your way

Seven places stand at the left, or behind ☰ on a phone:

| Place | Answers |
|---|---|
| **Overview** | What is it all worth, how did it get there, what did today do, and what needs me? Press a portfolio to see it alone, a holding to open it |
| **Holdings** | What is held? *Held · Sold out · All*; open a share for its transactions and its price. Grouped by kind, portfolio or person, with each one's weight under its value; *Collapse all* leaves the groups alone |
| **Performance** | What was earned (*Return*), and how rough is it (*Risk*)? |
| **Transactions** | What was done, and when? |
| **Reports** | Something to keep, send or file |
| **Update** | Is the record complete and right? Four sections, to open in any order: *Trades*, *Corporate actions*, *Check with broker*, *Unresolved*. The number is what waits for you |
| **Settings** | Whose, who may see, and how is it kept? |

- **Whose** holdings are shown is chosen at the top left, on every page: the family, a portfolio, a group, a person, a strategy or goal.
- **Add** at the top right enters anything new. With a share open, that share is already filled in.
- **⟳** beside the date reads the prices again. In market hours that happens by itself every five minutes.
- **Your name**, at the foot of the menu: Paper or Slate, password, sign out. You stay signed in until the browser is closed, or for half a day without use; tick "Stay signed in" for 30 days.
- What is open stands in the address, so it can be kept or sent, and the browser's **Back** returns to it. Addresses kept from earlier versions
  still lead to the same thing.

Someone who may only read sees no *Add* and no *Update*.

### Bringing in MProfit's record

In MProfit open one portfolio's transactions, choose all dates and export. Then *Add › Import files* in Samhita. Choose the
family and portfolio, or type new names, read the preview, and import. Do the same for each portfolio.

- Rows that are not stocks or ETFs, such as NCDs and deposits, are set aside and counted.
- Importing a file again adds only what is new. **Undo** in its row takes a whole import back out.
- *Sales with no purchase* are most often shares allotted in an IPO. *Update › To settle* lists them, each with **Enter purchase**.

### Bringing in a broker's trades

*Update › Trades* takes a broker's trade file: Excel, CSV, or a web page saved under an Excel name. Zerodha's tradebook and Religare's trade book (*Trade History Cash*) are known. Any other
file asks once which broker it is from and which column is which, and is kept as that broker's template.

- A share's trades on one day become one purchase and one sale at their average price. A file that repeats some of
  them adds only the rest.
- *Shares in this file* shows what each name was taken for. Correct one there if it is wrong. A name that is not
  certain is asked for, and its trades wait until it is chosen.
- A file whose columns were matched wrongly has **Match its columns again** beside it.
- MProfit's export and the broker's files may come in either order. If a share still stands under two names, **Join**
  makes them one: *To settle* lists those it finds, and *Correct* on a share's page offers it.
- Bonds, and sheets whose columns differ from the first, are set aside and named.
- **The client code finds the portfolio.** It is read above the heading, in the lines or in the file's name. A code that is on a portfolio's form
  goes there and nowhere else; **Open its form** is beside it, should it be wrong. A code not seen before is kept with the portfolio you choose, and need not be entered by hand.
- **When a broker changes its file** it is still read if every column can be told, by its heading and by what stands under it. The page says what is new and what is gone:
  look at a few lines before importing. *Match its columns yourself* is there if one was taken wrongly. If a column cannot be told, you are asked once.
  Trades that came in by the old form are not added again by the new.
- Bring in the *trade book*, not the order book: an order may have been rejected. If a file has a column for the order's status, those not carried out are left aside.
- Several files may be added at once, also of several families, each going to its own portfolio. A file with more than one client's trades is refused.
- Trades already here from MProfit's export or typed by hand are left out, unless you tick them under *See the lines*.
- A share the file calls by another name than the record does is known by its trades: the same quantity for the same amount on the same days. It is said with a tick; take the tick off if they are two shares.
- The portfolio that holds most of the file's trades already is suggested, and choosing another is warned of.
- A broker's *ledger* lists money, not shares, and cannot be read as trades. Ask for the *trade book*.
- **Bring in the earliest year first.** A sale of shares bought before the file begins has no purchase behind it.

### Corporate actions

*Update › Corporate actions* looks up the dividends, bonuses, splits and trusts' distributions that the NSE listed, for what each portfolio held the day before. Bring in every trade first.
The first time reads every day since your first trade and takes up to a minute or two; after that it happens by itself, only for the days since. **Add all** approves what is listed, less what you **Leave out**.
What is left out is not asked again, and stands under *Left out* to be brought back. *Undo* takes a run out, now or later under *Added earlier*. If a trade of the past is added or changed, the time since is looked through again.

- **Rights and buybacks** are listed under *Needs your entry*: **Enter it** if you took part, or say that it does not apply.
- **Demergers and mergers** need the company's ratio and split of cost. *Enter one by hand* enters one once, for every portfolio that held the share.
- **Tax deducted on dividends** is worked out where a portfolio asks for it: open the portfolio in *Settings*. Give all the accounts of one person the same *Person or company* there: the yearly limit is one for them all.

### Tax reports

*Reports › Capital gains* uses the law of each day of sale. Shares and equity funds stand apart from gold, silver, debt and overseas funds; if one is on the wrong side, change it with *Correct* on its page. A sale with no purchase in the record is named above the report and is not counted.

The ClearTax and Winman files have the columns of those programs' own sheets. Copy the figures across and leave blank columns blank. The return's Schedule 112A has its own template on the portal, which changes by year.

**Have a chartered accountant look before you file.** Still open: bonus stripping under the 2025 Act, how long bonus and demerged shares count as held, overseas funds, and buybacks since October 2024.

### Checking against the broker

*Update › Check with broker* takes holding statements: any sheet with an ISIN, symbol or name and a quantity. The page says which column it took for the quantity held; free and pledged shares are added together. Each finds its portfolio by its client code, which decides, or else by what it holds.
If a portfolio has accounts with two brokers, add both statements at once and they are counted together;
look that it is right, give the day it was drawn up, and press **Check**. Pledged shares are counted as held. Only what differs is shown, with its likely cause. The statement is kept, so once a
difference is settled it is gone from the list.

### To settle

*Update › To settle* holds what the record cannot decide alone, the costliest first: sales with too few held, shares with no symbol or price, one share under two names, lines that stand twice, amounts that do not add up,
and what differs from the broker. Each line's button opens the form filled in. An amount that is right though it looks odd: ⋮ › *It is right as it is*. When nothing is left, the record is up to date.

### Reports

Press a report on its shelf, then choose its period or date. *Download* makes Excel, PDF or CSV from what is on the screen. For a past date
the prices are the NSE's closing prices of that day; a share not traded that day has its last close of the week
before, and one with none stands at cost, and the page says so.

Choices can be kept under *Saved settings*, and then stand above the shelves. *Used lately* and *All downloads* bring back what you downloaded before. With several
portfolios in view, *Download › One for each portfolio* makes the report for each of them, in one zip.

### Performance
*Return*: choose a period and up to five indices. *The same money in an index* gives the index every rupee you put in or took out, on the same day. *What brought it*
tells the same gain by share, portfolio, person, kind of asset or adviser. A return over less than a year is not made yearly unless you ask.

*Risk* takes today's holdings and carries them back over a window: it says how rough they are, not what you earned.
Each figure under *More measures* has its meaning beside it. A move of over 40% in a day is checked against the record and the exchange first: a price source sometimes misses a split.

### Strategies, advisers and benchmarks
- **Strategy or goal**: *Settings › Add a strategy or goal*, then choose the purchases and sales that belong to it; or a transaction's menu, for one or a part of one. It then stands in the list at the top left.
- **Adviser**: *Settings › Add an adviser*, then say what they advised on: whole portfolios, single shares, or both. A share's own adviser comes before its portfolio's.
- **Benchmark**: in *Settings*, open the portfolio, group or family, or *For everything*. A blend joins two to five indices.

### How it counts

- Sales are matched to the oldest purchase first, after purchases of the same day.
- Cost includes brokerage and charges. A bonus share costs nothing, and a split changes no cost.
- XIRR uses the dates and amounts of every purchase, sale and dividend, and today's value. Where several rates fit, the one on the side of the actual gain is given. A demerged share counts from the day the old one was bought.
- STT is kept but not counted in cost, as tax law has it, unless you tick it.
- A share without a symbol or a price of its own stands at cost, and the screen says so.

### People

*Settings › People › Add someone* shows a code once. They choose *First time here*, and enter the code and a
password of their own. *See* lets them look, *Change* add and change, *Import* bring in files, each on a whole
family or a single portfolio.

### Settings

Every line opens what it names: press a portfolio, a family, a group, a goal, an adviser or a person to change it. The ⋮ beside it holds what else can be done. One *Save* saves the whole form.

- **Lock** a portfolio to keep it as it is; it then opens to *Unlock* alone.
- **Leave out of the family's total** is for a list that repeats what other portfolios hold.
- **Reports** holds the name and address printed at the head of every report.

- **A portfolio's form is where its broker accounts are kept**: the broker and the client code, as many as it has.
- **Brokers** shows the same accounts by broker: whose they are, up to which day their trades are in, and when a file last came. Portfolios with none yet stand last. Press one to open its form.
  Below stand the file templates: how each broker's file is read. Open one of yours to rename it, change its broker, or forget it.

### If something goes wrong

*Settings › The record* lists every change, and every earlier version of the record. Any of the latest 30 can be
brought back, and a copy downloaded to keep; bringing one back is itself a save, so nothing is lost by it. Users, their passwords and rights, and
the list of changes stay as they are now.

## Configuration

### Constants

Defined in `samhita.py` (the version lives in `ui/theme.py`):

| Constant | Value | Description |
|---|---|---|
| `BENCHMARK_TICKER` | `^NSEI` | NIFTY 50 index ticker for benchmark comparison |
| `BENCHMARK_NAME` | `NIFTY 50` | The benchmark's display name |
| `RF_RATE` (`core/risk.py`) | `6.5%` | Annualised risk-free rate used in the Sharpe and Sortino ratios |
| `REFRESH_OPEN`, `REFRESH_CLOSED` | `300`, `900` | Seconds that prices and history are good for, in and out of market hours |
| `ANNUALISE_FROM_DAYS`, `MIN_RATIO_DAYS` (`core/risk.py`) | `350`, `20` | What a window needs before it is annualised, and before it has a Sharpe ratio |

### Customization

- **Theme**: The design system is `ui/theme.css` and `ui/theme.py`, shared with the rest of the family
- **Benchmark**: Change `BENCHMARK_TICKER` and `BENCHMARK_NAME` constants to compare against a different index
- **Data File**: Change `file_path` in `load_data()` to read a different Excel file from the app's folder

## Dependencies

| Package | Purpose |
|---|---|
| **streamlit** | Web application framework, caching, UI components |
| **pandas** | DataFrame operations, time series manipulation, resampling |
| **numpy** | Numerical operations (percentiles, covariance, standard deviation) |
| **plotly** | Interactive charting (bar, scatter, treemap, heatmap, line, histogram) |
| **yfinance** | Primary market data fetching (real-time prices, historical daily data, NSE + BSE) |
| **NseKit** | Secondary source — live NSE equity quotes (fallback) |
| **jugaad-data** (≥0.33.1) | Secondary source — NSE EOD bhavcopy, when the exchange's archive does not answer directly |
| **bse** | Secondary source — live BSE quotes and BSE EOD bhavcopy (fallback) |
| **openpyxl** | Excel file reading (input) and writing (export) |
| **reportlab** | PDF reports |
| **requests** | The private store, on GitHub |

All dependencies are listed in `requirements.txt`. Install with `pip install -r requirements.txt`.

## System Requirements

- **Python**: 3.11 to 3.13 (3.12 recommended); `requirements.txt` says why 3.14 cannot install
- **Operating System**: macOS, Linux, or Windows
- **Memory**: 2GB RAM minimum (4GB recommended for large portfolios)
- **Network**: Internet connection required for Yahoo Finance data fetching
- **Browser**: Modern web browser (Chrome, Firefox, Safari, Edge)
