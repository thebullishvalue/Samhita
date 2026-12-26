# Samhita · Product vision, second version

**Samhita becomes the family's own MProfit.** The same jobs, the same depth, for one family instead of thousands, inside Samhita, on
Streamlit Community Cloud, with its data in a private repository.

This version starts from MProfit itself: its screens, menus, reports and help articles were read one by one, and Samhita's design follows
from them. Nothing here is built yet. What runs today is described in [`GUIDE.md`](GUIDE.md) and [`VISION.md`](VISION.md).

**Contents**
**A. MProfit** · 1 How it is built · 2 What we take, change and leave
**B. Samhita, screen by screen** · 3 The shape · 4 Portfolio · 5 One holding's ledger · 6 Dashboard · 7 Exposure and risk · 8 Import · 9 Corporate actions · 10 Reconcile · 11 Reports · 12 Plan · 13 Tools and settings
**C. What is underneath** · 14 Records · 15 Every asset class · 16 Every event · 17 Every formula · 18 Tax · 19 Storage, privacy, prices · 20 Rules never broken
**D. Getting there** · 21 Releases · 22 Parity list · 23 Risks · 24 Decisions · Sources

---

# A. MProfit

## 1. How it is built

MProfit is one ledger with two faces.

- **The working screen** ("classic view") is where data lives: a dense table of everything owned, with menus to add, import and correct.
- **Analytics** is the newer face, for looking rather than working: three views, *Today*, *Holdings* and *Performance*.

Around them sit three things that make it an institution's tool: **Import**, **Reports** and **Tools**.

| Part of MProfit | What is in it |
|---|---|
| **Left rail** | The family; its groups, portfolios and entities; the Sensex and Nifty |
| **Asset tabs** | Stocks & ETFs · Equity funds · Debt funds · SIF · Banks · NPS/ULIP · Insurance · Private equity · FDs · Traded bonds · NCDs · Gold · Property · AIF and others |
| **The table** | Asset class → asset. Quantity over average price, invested, current price, today's gain, unrealised gain, current value. Net worth fixed at the foot |
| **A holding opened** | Its ledger for a period: opening balance, each transaction with a running quantity, closing balance |
| **Menu on a holding** | Buy or sell, bonus, split, demerger, merger, off-market (IPO or rights, instalment, opening balance, buyback), income, dividend reinvested, transfer |
| **Actions** | All transactions, auto corporate actions, copy or move a portfolio, bulk delete |
| **Tools** | Global reports, client sharing, access control, corporate actions, asset search, auto-transfer of charges, F&O settlement, masters, reconcile, cash flows, goals and strategies, tasks |
| **Reports** | Prime · Performance · Capital gains · Transactions · Advanced · Tax software formats · Income and other · Batch |
| **Analytics** | Today, Holdings, Performance; by category or asset class; equity exposure; custom categories; benchmarks; adviser tags |

**The loop its user lives in:** import trades → apply corporate actions → reconcile with the broker → read a report. Everything else hangs from it.
Samhita must do that loop first and best.

### Five ideas in MProfit worth more than any one feature

1. **People, accounts and strategies are three different things.** A *portfolio* is a real demat account or PAN. An *entity* gathers one person's
   portfolios. A *strategy or goal* is laid over them: trades are tagged to it, even in part, without disturbing the tax record.
2. **The ledger is always one step away.** Click a holding and its transactions are there, with a running balance. There is no separate "back office".
3. **A report is a saved question.** Period, grouping, sort, benchmark and filters are chosen, named and kept; next month it is one click.
4. **Its benchmark gets the same money.** The family's cash flows are replayed in the index, so the comparison answers "would an index fund have done better?"
5. **It proves itself against the broker.** Reconcile lists what does not match, what the app lacks and what the file lacks.

---

## 2. What we take, change and leave

**Take:** the loop, the five ideas, the table, the holding's ledger, the report library, every asset class, and its import steps.

**Change, because one family can have better**

| In MProfit | In Samhita |
|---|---|
| Two faces that look like two products | One product, one design. Dashboard and Portfolio share the scope and the period |
| Corporate actions are applied in one go, then listed, with *Undo Task* | Shown first with shares and cost before and after, then approved. Undo stays |
| Moving charges into cost "is irreversible" (its own words) | Charges are always kept apart; a switch shows either view. Nothing is destroyed |
| Under a year, the user picks annualised or simple return | Always simple. Annualising three good weeks misleads, and the GIPS standards forbid it |
| Records are edited and deleted; an audit trail can be switched on | A correction cancels and replaces. The trail is always on |
| Reports are lists of figures | Each opens with the answer in one sentence, on screen, before the file |
| Any gap shows as a number | A missing cost or price is named, and only the figures that depend on it wait |
| Help articles tell the user what to do next | The app does: *Needs you* lists what is waiting |

**Add, because MProfit does not show it:** a planner for the monthly purchase; risk in rupees (a bad day, replayed market falls, days to sell); contribution, adding up to
the return; the book as it stood on any past day, on screen.

**Leave, and why**

| Left out | Why |
|---|---|
| Templates for 1,500 brokers | One family has a handful. Two readers now, and any other by matching columns once |
| Tally vouchers, trial balance, balance sheet | Book-keeping for firms. The accountant's file covers a family. Can be reopened if a company or trust is added |
| Adviser business: AUM gadgets, client branding, client billing | There are no clients |
| A phone app | The web page is made to work at phone width |
| Automatic feeds from brokers and fund registrars | They need paid or contracted access. Files first; see 8.4 |

MProfit's name, look and wording are its own. Samhita matches what it **does**, in Samhita's design.

---

# B. Samhita, screen by screen

## 3. The shape

Seven places, in the order of MProfit's own bar. Version one had fifteen pages; seven is closer to the work.

| Place | Question | MProfit's equivalent |
|---|---|---|
| **Dashboard** | How are we doing? | Analytics: Today, Holdings, Performance |
| **Portfolio** | What exactly do we own, and how did it get here? | The working screen and its ledgers |
| **Exposure** | What are we really exposed to, and what could hurt? | Equity exposure, plus risk |
| **Plan** | What should we buy next? | None |
| **Import** | Bring trades in | Import, import log |
| **Reports** | Give me the document | Reports, global reports, batch |
| **Tools** | Keep it right | Actions, Tools, Preferences |

### Always present

```
┌ sidebar ───────────┐ ┌ top of every page ─────────────────────────────────────────────┐
│ Dashboard          │ │ Whose ▾ Family     What ▾ All assets     Period ▾ All to date    │
│ Portfolio          │ │ Prices of 24 Dec, 15:30        2 need you        + Add          │
│ Exposure           │ └────────────────────────────────────────────────────────────────┘
│ Plan               │
│ Import             │   Whose:  Family · a group · a person · one account · a strategy
│ Reports            │   What:   all · one asset class · one category
│ Tools              │   Period: to date · this or last financial year · quarter · month · custom
└────────────────────┘
```

- **Whose, What and Period are chosen once** and hold everywhere, including reports. The address keeps them, as codes, so Back and refresh work.
- **+ Add** opens the one entry form from any page: trade, income, corporate action, opening balance, transfer, person, account, strategy.
- **Search** finds a holding, a person or a report by name.

---

## 4. Portfolio: the working screen

The heart of the product. MProfit's table, in Samhita's design. (Figures invented.)

```
Holdings of the family are worth ₹1,61,000: ₹21,000 above cost, up ₹440 today.

 All · Stocks 2 · ETFs 1 · Funds · Bonds · Deposits · Gold · Insurance · Retirement · Property · Private

 Holding            Quantity   Avg price   Invested   Price     Today          Unrealised gain    Value
 ▾ Stocks                                  1,10,000             +250   0.21%   +12,000  10.91%    1,22,000
     A Ltd               100      500.00     50,000   650.00    +650   1.01%   +15,000  30.00%      65,000
     B Ltd               200      300.00     60,000   285.00    −400  −0.70%    −3,000  −5.00%      57,000
 ▾ ETFs                                      30,000             +190   0.49%    +9,000  30.00%      39,000
     Gold ETF            500       60.00     30,000    78.00    +190   0.49%    +9,000  30.00%      39,000
 ─────────────────────────────────────────────────────────────────────────────────────────────────────────
 Net worth                                 1,40,000             +440   0.27%   +21,000  15.00%    1,61,000
```

| Feature | MProfit | Samhita |
|---|---|---|
| Group rows that open and close | Yes | Yes. Group by asset class, category, person, account, sector or strategy |
| Same share in several portfolios | One line, opening to each | Same |
| Today, gain and value, sortable | Yes | Yes |
| Net worth at the foot | Yes | Yes |
| Choose columns | Preferences | Yes: XIRR, realised gain, income, weight, days held, days to long-term, ISIN |
| Hide zero holdings | Yes | Yes, as *Show exited* |
| **As on a past date** | A report | A date on this screen. The whole table goes back |
| Export | CSV, reports | Excel and CSV of exactly what is on screen |

**In place of the right-click menu,** which a web page on a phone does not have: choosing a row shows its actions beneath it: *Open ledger · Buy or sell · Income · Corporate
action · Transfer · Tag to strategy*.

---

## 5. One holding's ledger

What MProfit shows on clicking a holding, and the reason its users trust it: a passbook for each share.

```
A Ltd · Account 1                                                    Period ▾ All to date
You hold 140 shares worth ₹11,200 at ₹80. You are ₹8,000 up overall.

 Date        What            Quantity    Price     Amount     Charges    Balance
 01 May 25   Buy                 +100   100.00   −10,000          —         100
 01 Aug 25   Buy                  +50   120.00    −6,000          —         150
 01 Oct 25   Bonus 1:1           +150        —         —          —         300
 15 May 26   Sell                −160    80.00   +12,800          —         140
 ──────────────────────────────────────────────────────────────────────────────
 Closing 24 Dec 26                                                          140

 [ Ledger ]  [ Lots ]  [ Sales and gains ]  [ Income ]  [ Price chart ]  [ Source files ]
```

`11,200 now + 12,800 received − 16,000 paid = 8,000.` Every headline here can be checked by eye from its own table, and that is the rule for all of them.

- **Ledger** opens at the period's *opening balance* and ends at its *closing balance*, as MProfit's does.
- **Lots** show what is left of each purchase: date, cost, gain, and the day it turns long-term.
- **Sales and gains** show, for each sale, the purchases it used.
- **Price chart** marks every purchase, sale and corporate action.
- **Source files** name the import and the row each line came from. MProfit's import log knows the file; Samhita also knows the row.
- **Correct** on any line shows the effect on holding, gain and tax before it is saved.

---

## 6. Dashboard

MProfit's three views, kept in the same order, because they match how often each is wanted: daily, weekly, quarterly.

### 6.1 Today

| Panel | MProfit | Samhita |
|---|---|---|
| Current value, today's gain, unrealised gain | Yes | Yes, and in a sentence: "The family is worth ₹X, down ₹Y today. SILVER cost the most." |
| Today against the indices | Yes | Yes |
| Asset allocation ring | Yes | A bar, easier to compare and to read on a phone |
| What moved | Lists | Each holding's effect in rupees |
| **Needs you** | Separate tools | Corporate actions to approve; accounts not reconciled this month; unmatched sales; deposits maturing; lots turning long-term within 30 days; prices missing; limits passed |

### 6.2 Holdings

Value and cost by category, asset class, person, account, sector, market size and strategy. Click a part, and the Portfolio screen opens on it.

### 6.3 Performance

| Panel | MProfit | Samhita |
|---|---|---|
| **XIRR against the index with the same money** | Its headline | Its headline. "You earned 14.2% a year; the same money in a Nifty 50 fund would have earned 11.9%." |
| Several indices, and blends of up to five by weight | Yes | Yes, saved and named |
| A benchmark for each category and portfolio, falling back to a default | Yes | Yes, same fallback: account → person → family → default |
| XIRR by portfolio: money in, money out, income, closing value, gain, XIRR | *View table* | On the page |
| Returns across periods | Multi-period report | On the page: 1, 3 and 6 months; 1, 2, 3 and 5 years; each financial year |
| Skill apart from timing | No. It calls time-weighted return "simplistic" for managed accounts | Both. Each answers a question of its own (17.3) |
| What made the return | No | Contribution of each holding, adding to the return exactly |
| How today's holdings *would* have done | No | Samhita's present Analytics page, kept and labelled *What if* |

---

## 7. Exposure and risk

**Exposure is MProfit's best analytical idea: see through the wrapper.** A share is owned directly, inside a mutual fund and inside an ETF; the three are added up.

- **By company:** "10.4% of the family is in HDFC Bank: 6.0% direct, 4.4% through three funds."
- **By sector** and **by market size** (large, mid, small), the same way.
- **Gold, silver, cash and debt funds** are seen as what they hold, not as "shares".

*Where it comes from.* Fund houses publish what their funds hold each month, and AMFI links to them. A file covers a fund for a month; its date is always shown.
A fund with no file stays whole, as "not seen through", and the share of the book in that state is stated. MProfit supplies this for every fund; Samhita gathers it only
for the funds that are held.

**Risk is Samhita's addition.** A bad day in rupees · each holding's share of risk beside its share of value · what moves together · the market's worst falls replayed on today's book ·
days to sell · the owner's own limits, and where each stands.

---

## 8. Import

MProfit shows four steps: *File uploaded → Mappings complete → Preview generated → Data imported*. The same four, with the work each hides made visible.

| Step | MProfit | Samhita |
|---|---|---|
| **1 File** | Choose asset, broker and template; upload | Upload. The heading row tells which broker and report it is. An unknown layout is matched by hand once, and remembered |
| **2 Mapping** | One time: name in file → family and portfolio; broker; asset | Same. Client code → account, wording → security. Never guessed; a likely match is offered with its reason |
| **3 Preview** | Rows with quantity, price and amount; *hide duplicates*, *show duplicates only*, select | Same filters: New · Already here · Different · Repaired · Cannot read. Also what the holdings, gains and unmatched sales will become |
| **4 Import** | Confirm; view imported data; back to portfolio | Confirm. Then the next two jobs are offered at once, as MProfit does after its Zerodha sync: **corporate actions**, then **reconcile** |

### 8.1 Ways in, and when each is right

| Way | For |
|---|---|
| Broker's trade file | The usual one. First: Zerodha's tradebook, and the other broker's *Trade History Cash* |
| **Opening balances, date-wise** | Old purchases whose files are gone: security, date, quantity, price. MProfit's own answer to this very problem, and ours |
| Samhita's own Excel template | Anything else: other brokers, old notes, other asset classes |
| Today's `Summary Report.xlsx` | Once, as an opening balance without dates |
| The form | One trade, with contract note number and each charge |
| Mutual fund statement (CAMS and KFintech) | Every fund, for one PAN, in one file |

### 8.2 The log
Every import is listed: file, account, when, by whom, rows added, repeated, repaired, refused. **Undo** takes back the whole of one. The original file can be downloaded.

### 8.3 What the real files taught us
Two broker files, 4,865 trades. Six rows had their columns shifted. One file gives a cut-off name, no symbol and no ISIN. One adds brokerage to the price, the other does not.
One sale in eleven is of shares bought before the file begins. So: rows are read by their headings, repaired only when other cells prove the value, and each repair is listed.
Importing the same file twice adds nothing.

### 8.4 Without lifting a finger, later
MProfit forwards contract notes by email, and can sign in to Zerodha. Streamlit cannot receive email. A scheduled job in the private repository could read a mailbox kept for this
alone, and leave the files waiting in *Needs you* for a yes. Worth doing only once the manual loop is trusted.

---

## 9. Corporate actions

MProfit: *Actions → Auto corporate actions →* whole family or this portfolio, from a start date (its data begins April 2016) *→ apply → list → continue, or undo.*

Samhita: the same reach, with the order turned round.

1. **Found** each evening for every security held: dividend, split, bonus, rights, merger, demerger, buyback.
2. **Shown** with source and dates, and shares and cost before and after, for each account.
3. **Approved**, one at a time or all together, for the family or one account. One action reaches every account that held the share on the record date.
4. **Kept**, with who approved it. It can be undone.

- A demerger carries its cost ratio from the company's notice. MProfit's own example: Reliance keeps 95.32% and Jio Financial takes 4.68%. Without a ratio, both read "awaiting ratio".
- Dividends come with tax deducted: rate and threshold are settings for each person, as in MProfit, with dates.
- If a broker's file already shows the split shares, the double count is caught here.
- Rare cases use the same building blocks MProfit teaches: a rights entitlement merges into the partly paid share, instalments add cost, and that merges into the full share. Samhita gives them their own names.

---

## 10. Reconcile

Upload the broker's holding statement, or the depositories' monthly statement (NSDL or CDSL), which covers every broker of one PAN at once. Three lists, as in MProfit, each with *Go to holding*:

| List | Usually means | Offered |
|---|---|---|
| **Quantity differs** | A missed corporate action, or a missed file | The action or the gap in dates that would explain it |
| **In the statement, not here** | An old purchase, an IPO, a transfer in | An opening balance or an off-market entry |
| **Here, not in the statement** | A sale not imported, or a transfer out | The same |

The result is dated and kept: "Account 1 agreed with its broker on 30 November: 30 of 30." It stands beside every figure for that account. **This is the page that turns a tracker into a record.**

---

## 11. Reports

MProfit's true product. A library in groups; choose one, set it, read it on screen, take it away.

**The library**

| Group | Report | Contents | Release |
|---|---|---|---|
| **Main** | **Family statement** | Cover, net worth, allocation, performance against benchmark, top holdings, income, gains, what is incomplete. The one to print. *(New)* | 3.3 |
| | **Performance review** | Per asset: share of book, first bought, return, benchmark's return, invested, value, quantity, average and current price, money in and out, realised, unrealised, income. Grouped by asset, person, account, category or strategy | 3.3 |
| | **Performance snapshot** | The same, one line for each group | 3.3 |
| | **Returns over periods** | For each period or portfolio: opening value, money in, money out, income, gain, closing value, return, benchmark | 3.3 |
| **Performance** | Portfolio summary | The Portfolio screen, on paper | 3.0 |
| | XIRR · XIRR over 1, 2, 3 and 5 years · by financial year | By asset and in total | 3.3 |
| | Each purchase's return | Open and closed: bought, sold, days held, gain, yearly rate | 3.1 |
| | Value on a past date | Any day, at that day's prices | 3.3 |
| | Profit and loss | Realised, unrealised, income, charges, for a period | 3.2 |
| **Capital gains** | Summary | Intraday, short, long; split into the five advance-tax periods | 3.2 |
| | Sale by sale | Each sale against its purchases | 3.1 |
| | **For the return** | Headings of the tax form, with ISIN; the 2018 price where it applies | 3.2 |
| | Unrealised | What selling today would realise, short and long. For choosing losses to take | 3.2 |
| **Transactions** | Register · holding ledger · charges paid · holding period | | 3.1 |
| **Income** | Dividends and interest, by month and by payer, with tax deducted | | 3.2 |
| | Due dates | Maturities, premiums, lock-ins ending | 3.5 |
| **Records** | Reconciliation · corporate actions · audit trail · closing balances | | 3.1, 3.2 |
| **Everyone** | Net worth of all · **who holds this share** · by sector | | 3.4 |

**How each behaves**
- **Settings are saved by name**: "Q3 review", "Mother's gains". Opening one runs it for the current period.
- **On screen first**, with its answer in a sentence. Then Excel, or PDF for those that are printed.
- **All at once**: one report for every person, in one zip.
- **A foot on every page**: prices as of, accounts reconciled to, and anything left out and why.
- **It agrees with the screen.** Report and page call the same function.

---

## 12. Plan

MProfit has nothing here, and the workbook's history says it is the owner's main monthly job: nearly every holding changes at each update.

Set target weights for a strategy. Enter an amount. Receive whole-unit orders that bring it closest to target, with cost, money left, and weights after. Download as a list for the broker.
After trading, the import fills it in: planned against done. Selling is never proposed unless asked for, and then its tax is shown beside it.

---

## 13. Tools and settings

| Tool | What it does | From MProfit |
|---|---|---|
| **People and accounts** | Person, kind, account, broker, investing or trading | Entities, portfolios, masters |
| **Groups** | Any mix of accounts, for viewing | Group portfolio |
| **Strategies and goals** | Tag trades, in whole or part. A default for each account, so most need no tagging | Same |
| **Categories** | Asset class → category → sub-category, for a class or for one asset; back to default | Same |
| **Benchmarks** | By category and by account; blends | Same |
| **Advisers** | A label on an account or asset, for comparing | Adviser tagging. A plain label here |
| **Lock a year** | After the return is filed, its entries cannot change without unlocking, with a reason | Data lock |
| **Charges** | Show results before or after charges | Transfer of charges, but reversible |
| **Trail** | Every change: who, when, before, after | Audit trail |
| **Access** | Who may see whom, reading only or not | Access control, sharing |
| **Backup and restore** | Download everything; return to any past save | Undo, backup |

---

# C. What is underneath

## 14. Records

**Trades and events are the only things stored. Holdings, cost, gain, tax and return are always worked out from them.** That is what lets the table go back to any date.

```
Family
 └─ Person ............ pays the tax                         (MProfit: entity)
     └─ Account ....... one demat account or folio           (MProfit: portfolio)
         └─ Entry ..... one trade or event

Laid over them, changing nothing beneath:
 Group ................ a set of accounts, for viewing       (MProfit: group)
 Strategy or goal ..... a set of tagged trades               (MProfit: strategy/goal)
```

**A change from version one.** It said a holding could belong to only one strategy, to keep one gain for one sale. MProfit's way is better, and is adopted: the account follows tax law; the strategy
is laid over it and matches its own sales to its own purchases. The two may split a gain differently between *realised* and *unrealised*, but **the total gain is always the same**, because it is only what
came out, plus what is left, less what went in. **Tax is shown for people and accounts, never for a strategy.** Trades with no tag appear as *Untagged*, so strategies always add up to the whole.

| Record | Holds |
|---|---|
| **Person · Account · Group · Strategy** | As above. Account: broker, client code, opening date, investing or trading |
| **Security** | ISIN, names and symbols with dates, asset class, category, sector, tax class with dates |
| **Name match** | A broker's wording, the security it means, who confirmed it |
| **Entry** | Date, account, security, kind, quantity, price, each charge apart, broker's number, import and row, entry it replaces |
| **Tag** | Entry, strategy, quantity |
| **Corporate action** | Security, kind, dates, terms, source, status |
| **Import · Statement · Saved report · Setting · Trail** | As described in 8, 10, 11 and 13 |

**When is a trade the same trade?** With a broker's number: account, exchange, date, number, security, side. Without: account, date, security, side, quantity and price, **counted**: two identical
rows in one file are two trades; the same two in a second file are the same two. If a file disagrees with what is stored, the owner chooses.

---

## 15. Every asset class

MProfit's fourteen or more tabs need only **six kinds of arithmetic**. Build the kind once, and each class is a form and a label.

| Kind | Classes | What is entered | How it is valued | Release |
|---|---|---|---|---|
| **1 Units at a price** | Shares, ETFs, REITs and InvITs, mutual funds, gold bonds, listed bonds, physical gold | Trades | Units × market price, fund value, or a price entered by hand | 3.0 to 3.2; funds and bonds 3.5 |
| **2 Money at a rate** | Fixed and recurring deposits, NCDs, PPF, EPF, post office, loans, bank balances | Principal, rate, how it compounds, maturity | Principal and interest to date; EPF and bank by balance entered | 3.5 |
| **3 Policies** | Insurance, ULIP, NPS | Premiums, bonuses, dates | Value entered, or units × price for ULIP and NPS | 3.5 |
| **4 Committed money** | AIF, private equity, property | Commitment, drawdowns, payouts | Value entered, with its date | 3.5 |
| **5 Managed accounts** | PMS | Cash in and out, trades inside, fees | Shares and cash inside. Return from cash in and out, after fees | Later |
| **6 Contracts** | Futures and options | Contracts, expiry, daily settlement | Marked to market. Business income, with turnover | Later |

- **A value entered by hand carries its date** and is called old after ninety days. It is never mixed silently with a live one.
- **Bonds stay simple here.** Yield, duration and schedules are Nivesa's work.
- **Foreign holdings** keep their own currency and are turned to rupees at the day's rate, stated.
- **Kinds 5 and 6 are designed for and not scheduled** until the family owns one. Nothing in the record prevents them.

---

## 16. Every event

Each states its effect on shares, cost and the date that decides tax. If it is not in this table, it is not offered.

| Event | Shares | Cost | Acquired on | Money |
|---|---|---|---|---|
| **Opening balance**, dated | + | As given | As given | none |
| **Opening balance**, undated or no cost | + | As given, or unknown | Unknown | none |
| **Buy** | + | Price and charges, less STT | Trade date | out |
| **Sell** | − first in, first out | Leaves with the lot | unchanged | in |
| **Split, consolidation** | × ratio | Same total | Unchanged | none |
| **Bonus** | + new lot | **Nil** | Allotment | none |
| **IPO, rights** | + new lot | Amount paid | Allotment | out |
| **Instalment** | none | + amount | Unchanged | out |
| **Dividend, interest** | none | none | none | in, less tax deducted |
| **Dividend reinvested** | + new lot | Amount | That day | in, then out |
| **Merger** | Old out, new in | Carried over | Carried over | cash part |
| **Demerger** | New shares added | Divided in the published ratio | Carried over | none |
| **Capital reduction** | − or none | By its terms | Unchanged | maybe |
| **Buyback** | − | By the law on that date | unchanged | in |
| **Transfer between own accounts** | Moves | Carried over | Carried over | none |
| **Gift in, inheritance** | + | Previous owner's | Previous owner's | none |
| **Gift out** | − | Leaves, with no gain | — | none |
| **Return of capital** (REIT, InvIT) | none | Reduced | Unchanged | in |
| **Written off** | − | Loss | unchanged | none |

---

## 17. Every formula

### 17.1 Lots
For each account and security, by date: apply that morning's corporate actions; match the day's sales to the day's purchases (**intraday**); match the rest to the oldest lots (**delivery**). A sale with no lot behind it is
**unmatched**: its money counts, its gain is unknown, and it is listed until older trades explain it.

### 17.2 Value and gain

| Figure | Definition |
|---|---|
| Value | Units × latest price. With no price: at cost, said so |
| Invested | Cost of the lots still held |
| Average price | Invested ÷ units held |
| Unrealised gain | Value − invested, where cost is known |
| Realised gain | Proceeds − charges − cost, for matched sales |
| **Total gain** | Realised + unrealised + income |
| Today | Units held at yesterday's close × change in price, plus today's trades from their own price to the last |

### 17.3 Return

| | Asks | Method | Compared with |
|---|---|---|---|
| **Your return** (XIRR) | What did my money earn, given when it went in? | The yearly rate at which all money in and out, with today's value, nets to nothing | **The same money, on the same days, in the index** |
| **Portfolio return** (time-weighted) | How good were the choices, whatever the timing? | Each day: `(close + sales + income) ÷ (open + purchases) − 1`, linked | The index itself |

- Your return leads, as in MProfit. A return over a period starts from the value on its first day, as if bought then.
- **Nothing under a year is annualised.** For a shorter time, *your return* is the gain over the money at work, weighted by days.
- With dividends counted, the index is a total-return one. A mixed comparison is not offered.
- If the index has too little money in it to match a withdrawal, the comparison says it cannot be made.
- **Contribution** adds up to the portfolio return exactly.

### 17.4 Risk

| Figure | Definition |
|---|---|
| Ordinary day, bad day | Standard deviation, and the loss passed one day in twenty, of a year of today's holdings, in rupees |
| Share of risk | Each holding's part of the volatility; the parts add to 100% |
| Market falls | The index's worst falls in ten years, on today's holdings. A younger holding uses its sensitivity to the index, and how much was so estimated is stated |
| Days to sell | Units ÷ 10% of an ordinary day's volume |

---

## 18. Tax

A table of rules with dates, never figures scattered in code. A sale follows the rule of its date.

| Listed shares and equity funds, individuals | From 23 July 2024 |
|---|---|
| Held 12 months or less | 20% |
| Longer | 12.5% above ₹1.25 lakh a year, for each person |
| Intraday | Business income, at the person's own rate |

- **The law has a new name.** The Income-tax Act, 2025 renumbers the sections: listed shares move from 111A and 112A to 196 and 198. Reports carry the numbers of their own year.
- **Buybacks** have three rules by date: before October 2024; to March 2026 (a dividend, with the cost a capital loss); and from April 2026 (capital gains).
- **Shares held on 31 January 2018** may use that day's highest price as cost, within limits.
- **STT is no deduction** from a capital gain. So *gain* (what you made) and *taxable gain* (what is taxed) are two figures with two names.
- **Five advance-tax periods**: to 15 June, 15 September, 15 December, 15 March, 31 March.
- **Setting off**: short-term losses against any capital gain, long-term only against long-term, the rest carried forward.
- A sale by a **trading** account is business income; its shares at year end stand at cost or market, whichever is lower.
- Surcharge, cess and slabs are not worked out, and the page says so. **It is a working for the accountant, not a return.**

### 18.1 Bonus stripping, and a mistake in version one

Bought within three months before a bonus, sold at a loss within nine months after, while still holding bonus shares: **the loss is ignored for tax, and becomes the cost of the bonus shares kept.**
MProfit applies this rule. Version one of this vision missed it, and so its own worked example gave the wrong tax. Corrected, for the ledger in section 5:

| 160 sold at ₹80 on 15 May 2026, from | Shares | Proceeds | Cost | Gain | Taxable | Term |
|---|---|---|---|---|---|---|
| Bought 1 May 2025 at ₹100 | 100 | 8,000 | 10,000 | −2,000 | −2,000 | Long |
| Bought 1 Aug 2025 at ₹120, two months before the bonus | 50 | 4,000 | 6,000 | −2,000 | **0** | Short |
| Bonus of 1 Oct 2025 | 10 | 800 | nil | +800 | +800 | Short |
| **Total** | **160** | **12,800** | **16,000** | **−3,200** | **−1,200** | |

The ₹2,000 ignored becomes the taxable cost of the 140 bonus shares still held. Treating the bonus as a split would have shown a **gain of ₹4,800**.

### 18.2 MProfit's own examples, as tests

Its help pages work these through. Samhita must give the same answers.

| Case | Input | Answer |
|---|---|---|
| Demerger | Reliance, 100 at ₹100, then Jio Financial at 95.32 to 4.68 | Cost ₹95.32 a share |
| Merger | HDFC Bank, 100 at ₹50; then 84 more from HDFC at ₹71.43. 150 sold | 100 at ₹50, then 50 at ₹71.43 |
| 2018 price | Infosys, bought at ₹1,100, that day's high ₹1,166.60, sold at ₹1,500 | Cost ₹1,166.60 |
| Bonus stripping | Allcargo, 100 at ₹50, bonus of 300, 100 sold at ₹20 | Loss of ₹3,000 becomes nil |
| Total gain | ₹1,00,000 in; ₹40,000 and ₹10,000 out; ₹75,000 now | ₹25,000, or 25% |

---

## 19. Storage, privacy, prices

**Storage.** Streamlit Cloud does not promise to keep files, so the record lives in the private repository `samhita-data`:

```
samhita-data
 ├─ ledger.db         all records of section 14, in one SQLite file
 ├─ imports/2026/…    files as received
 ├─ prices/2026.csv   closes as traded
 └─ funds/2026-11/…   what each fund held, for Exposure
```

- Each save sends the whole file with the version it was based on. If someone saved first, the second is refused and shown what changed.
- A failed save stays on screen as **not saved**, with a retry and a download. If storage is down at the start, the app says so and never opens an empty book.
- Every save is a version, so any can be restored. A save that would lose entries is refused.
- 4,865 trades take half a megabyte; the limit is 100 MB. If many people ever enter at once, one module changes to a database server.

**Privacy.** Sign-in before anything loads. Rights are checked where data is read, not by hiding buttons. PAN, phone and bank numbers in a file are not read. No name or amount in the address, the logs or the code
repository. The app checks at every start that `samhita-data` is private, and refuses to open if it is not. The workbook leaves the code repository, whose history must then be made private too.

**Prices.** Now: Samhita's four sources. Funds: AMFI's daily list. Past days: our own record, **as traded, not adjusted**, because the ledger holds the shares of that day; Yahoo's history is put back to traded prices after
splits. An evening job saves closes and looks for corporate actions; the app works without it.

**Speed.** Dashboard under two seconds once awake; page to page under one; 5,000 trades to preview under ten; a save under three.

---

## 20. Rules never broken

1. **No figure without a source.** What cannot be known is a dash with a reason; an estimate says so.
2. **Nothing is lost.** A correction cancels and replaces.
3. **Nothing is saved unseen.** Every import and form is read back first.
4. **Importing twice changes nothing.**
5. **Quantities are conserved,** for every security, account and day.
6. **Parts equal the whole,** to the paisa: accounts, people, strategies, contributions, lots.
7. **One figure, one function,** on every page and in every report.
8. **A gap stays local.** One unknown cost does not blank the family.
9. **Tax is never guessed.**
10. **Private by default.**

---

# D. Getting there

## 21. Releases

Each is useful if it were the last, and is not finished until its proof passes. Trade files come second, as decided.

| Release | Delivers | Proof |
|---|---|---|
| **3.0 The working screen** | `samhita-data`, sign-in, people and accounts; **Portfolio**, the holding's ledger, the entry form, opening balances by template; Dashboard's Today and Holdings; portfolio summary report; trail and restore | Family value equals the present app's, to the paisa. A save survives a restart. A forced clash loses nothing |
| **3.1 The loop** | **Import** for both brokers, lots, sales and gains, import log and undo, **Reconcile**, transaction reports | Both files import; again, and nothing changes. Holdings equal the broker's, or each difference is explained |
| **3.2 Tax** | **Corporate actions**, income, capital gains reports, year lock, accountant's file | MProfit's examples (18.2) pass. One past year equals the broker's tax report, or each difference is explained |
| **3.3 Performance** | XIRR against the same money in an index, both returns, periods, benchmarks and blends, strategies, contribution; **performance review, snapshot and family statement**; saved and batch reports | Parts sum to wholes. The index replay agrees with a hand-worked case |
| **3.4 Exposure and Plan** | Seeing through funds, categories, risk, limits; the monthly planner | One real purchase is planned, traded and imported |
| **3.5 Everything owned** | Funds with their statement, deposits, bonds, gold, retirement, insurance, property, private; due dates; viewers | The family's whole net worth on one screen |
| **Later** | Managed accounts, futures and options, mailbox import, Tally | When the family needs one |

**The check at each release:** do the same month's work in Samhita and in MProfit, if a trial is available, and compare the reports line by line.

Work happens on a branch; the live app does not change until the owner approves. Swing is not touched.

---

## 22. Parity list

● same or better · ◐ simpler · ○ left out

| MProfit | Samhita | Release |
|---|---|---|
| Family, group, portfolio, entity | ● | 3.0 |
| Summary table by asset class, net worth | ● and as on any date | 3.0 |
| Holding ledger with opening and closing balance | ● and to the source row | 3.0 |
| Manual entries, off-market, IPO, instalment, gift, transfer | ● | 3.0, 3.2 |
| Opening balances by Excel | ● | 3.0 |
| Broker file import, mapping, preview, duplicates, log, undo | ● for the brokers used | 3.1 |
| 1,500 broker templates | ◐ matched by hand once | 3.1 |
| Reconcile with broker or depository | ● | 3.1 |
| Auto corporate actions | ● approved first | 3.2 |
| Capital gains: summary, ITR, 2018 price, bonus stripping, advance-tax periods, unrealised | ● | 3.2 |
| Files for ClearTax, Winman and others | ◐ ITR-headed Excel; one of them on request | 3.2 |
| Income, tax deducted, charges | ● | 3.2 |
| XIRR, historical and by year | ● | 3.3 |
| Same cash flows in an index; blends; benchmark settings | ● | 3.3 |
| Performance review, snapshot, multi-period | ● | 3.3 |
| Strategies and goals, partial tags | ● | 3.3 |
| Saved settings, batch reports | ● | 3.3 |
| Equity exposure through funds | ◐ for funds with a file | 3.4 |
| Custom categories, adviser tags | ● | 3.4 |
| All asset classes | ◐ kinds 1 to 4 | 3.5 |
| International holdings | ◐ | 3.5 |
| Sharing and access | ● | 3.0 owner, 3.5 viewers |
| PMS, F&O | ○ until owned | Later |
| Email and API import | ○ | Later |
| Tally and accounts, adviser business, phone app | ○ | — |
| *Planner, risk, contribution, what-if* | *Only in Samhita* | 3.3, 3.4 |

---

## 23. Risks

| Risk | Likely | Answer |
|---|---|---|
| Older trades cannot be found | High | Date-wise opening balances; "cost unknown" where even those fail |
| It is too much to finish | High | MProfit has been built since 2009. Six releases, each worth having alone; 3.0 to 3.2 already replace most of what a family uses it for |
| A broker changes its file | High | Read by headings; if unsure, stop and ask |
| Corporate actions are missed: MProfit keeps a full record since 2016, Samhita gathers its own | Medium | Two sources, and Reconcile shows any miss as a difference in shares |
| Tax law changes | Certain | A dated row; past years do not move |
| Yahoo fails | High | Our own price record |
| Storage key lapses, or the repository is made public | Certain; low but grave | A warning a month ahead; the app refuses to open |
| Streamlit's dense tables feel slow | Medium | Group rows closed at first; only what is open is drawn; tried on the real size in 3.0 |

---

## 24. Decisions

**Settled by the owner:** inside Samhita · its own `samhita-data`, nothing taken from `nivesa-data` · vision before building · trade files in the second phase · **the model is MProfit.**

**Changed in this version:** fifteen pages became seven, after MProfit's shape · strategies are laid over accounts · bonus stripping added and version one's example corrected · every asset class has a place · the main return is
XIRR against the same money in an index · futures and options moved from *never* to *when needed*.

**Taken here, open to change:** corporate actions are approved before they apply · nothing under a year is annualised · charges stay apart · Tally is left out · Dashboard opens first, though MProfit's working screen
does.

**Only the owner can answer**

| | Question | Needed for |
|---|---|---|
| 1 | Who are the people, and which accounts does each have? | 3.0 |
| 2 | Which accounts make up today's Samhita? The two files do not add up to it | 3.0 |
| 3 | Do family members sign in, or only the owner? | 3.0 |
| 4 | Can trades before April 2025 be had, or a holding statement at 31 March 2025? | 3.1 |
| 5 | Does the monthly purchase follow set weights? | 3.4 |
| 6 | Which asset classes does the family own beyond shares and ETFs? | Order of 3.5 |
| 7 | Do you use MProfit now, or can you open a trial? Its export would be the best import of all, and its reports the best test | 3.1 onward |

---

## Sources

**MProfit**, read December 2026. Pages: [investors](https://www.mprofit.in/investors), [family offices](https://www.mprofit.in/family-offices), [version history](https://www.mprofit.in/version-history).
Help articles: [portfolios and groups](https://help.mprofit.in/support/solutions/articles/82000908721) · [entities](https://help.mprofit.in/support/solutions/articles/82000926215) ·
[opening balances](https://help.mprofit.in/support/solutions/articles/82000027149) · [importing stocks](https://help.mprofit.in/support/solutions/articles/82000889343) ·
[Zerodha sync](https://help.mprofit.in/support/solutions/articles/82000900367) · [auto corporate actions](https://help.mprofit.in/support/solutions/articles/82000920076) ·
[reconcile](https://help.mprofit.in/support/solutions/articles/82000516898) · [charges](https://help.mprofit.in/support/solutions/articles/82000029061) ·
[gains after corporate actions](https://help.mprofit.in/support/solutions/articles/82000902696) · [2018 price](https://help.mprofit.in/support/solutions/articles/82000902695) ·
[bonus stripping](https://help.mprofit.in/support/solutions/articles/82000901658) · [gain in XIRR reports](https://help.mprofit.in/support/solutions/articles/82000901111) ·
[performance review](https://help.mprofit.in/support/solutions/articles/82000927806) · [multi-period returns](https://help.mprofit.in/support/solutions/articles/82000927812) ·
[benchmarks](https://help.mprofit.in/support/solutions/articles/82000927803) · [blends](https://help.mprofit.in/support/solutions/articles/82000917115) ·
[equity exposure](https://help.mprofit.in/support/solutions/articles/82000908308) · [strategies and goals](https://help.mprofit.in/support/solutions/articles/82000883861) ·
[saved reports](https://help.mprofit.in/support/solutions/articles/82000924684). These describe what MProfit says it does; its app itself was not used.

**Tax**: [bonus stripping](https://cleartax.in/s/bonus-stripping), [its section](https://www.incometaxindia.gov.in/w/section-94-58) · [short-term, section 196](https://www.incometaxindia.gov.in/w/section-196-78) and
[long-term, section 198](https://www.incometaxindia.gov.in/w/section-198-78) of the 2025 Act · [rates](https://www.businesstoday.in/personal-finance/tax/story/capital-gain-tax-after-budget-2025-latest-ltcg-stcg-rates-on-various-assets-post-budget-2025-463274-2025-02-03) ·
[buybacks from April 2026](https://taxguru.in/income-tax/buyback-taxation-shifted-dividend-capital-gains-1st-april-2026.html) · [cost in mergers and demergers](https://www.incometaxindia.gov.in/w/section-49-63).
**Others**: [GIPS on annualising](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/overview-of-the-global-investment-performance-standards) ·
[what funds hold, AMFI](https://www.amfiindia.com/online-center/portfolio-disclosure) · [files on Streamlit Cloud](https://docs.streamlit.io/develop/concepts/connections/connecting-to-data) ·
[GitHub file sizes](https://docs.github.com/en/rest/repos/contents?apiVersion=2022-11-28).

**To confirm with a chartered accountant before 3.2:** bonus stripping for shares under the 2025 Act (sources disagree on whether shares were covered before 2022; the statute's present text includes them), the holding period of bonus and demerged
shares, overseas funds, the 2018 price, and the carry forward of losses.
