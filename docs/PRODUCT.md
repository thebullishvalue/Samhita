# Samhita · Product vision, third version

**The goal is one sentence: Samhita does what MProfit does, the way MProfit does it.** Same purpose, same structure, same screens in the same
order, same menus, same steps, same reports with the same columns. The owner's standard is an exact copy, and every choice below is measured against that.

**Its purpose is MProfit's purpose:** keep every investment of the family in one record, value it, report its performance, and produce its tax figures. It records and
reports. It does not plan, advise or trade.

Nothing here is built yet. What runs today is described in [`GUIDE.md`](GUIDE.md) and [`VISION.md`](VISION.md).

**What "exact" covers.** Function, structure, workflow, fields, calculations and report contents: all of it. What stays Samhita's own is the name, logo, colours, artwork and help
wording, because those belong to MProfit as a brand.

**The one addition:** Samhita's present risk ratios and correlations stay, by the owner's decision, as a fourth view in Analytics. The purchase planner and the other extras of version two are gone.

**Proven, not assumed.** The rules here were run over a real MProfit export and set beside MProfit's own reports for it. See 21.1. The first release is planned in [`PLAN.md`](PLAN.md).

**Contents**
**A. The product** · 1 The whole of it on one page · 2 Users and access · 3 Families, entities, portfolios, groups, strategies
**B. The working screen** · 4 Layout · 5 The holdings table · 6 A holding's transactions · 7 Adding and changing · 8 Actions, Preferences, Tools
**C. Import and upkeep** · 9 Import · 10 Corporate actions · 11 Reconcile
**D. Analytics** · 12 Dashboard: Today, Holdings, Performance · 13 Equity exposure · 14 Categories, benchmarks, advisers
**E. Reports** · 15 The report window · 16 The library
**F. Assets** · 17 Bonds and NCDs · 18 Every other class
**G. Beneath** · 19 Records · 20 Calculations · 21 Tax · 22 Storage, sign-in, prices
**H. Getting there** · 23 From today's workbook · 24 Releases · 25 Parity list · 26 Where a copy cannot be exact · 27 What only your login can show · 28 Decisions · Sources

---

# A. The product

## 1. The whole of it on one page

```
TOP BAR     Import · Analytics · Tools ▾ · Help · signed-in user ▾
FAMILY BAR  Family ▾                                             Search portfolios and families
─────────────────────────────────────────────────────────────────────────────────────────────────
LEFT RAIL   │ Portfolio: Name                          Search · ⊕ · XIRR ▾ · Actions ▾ · Preferences ▾ · Reports ▾
 INV | F&O  │ Asset class tabs  ‹ Stocks & ETFs · MF (Equity) · MF (Debt) · Bonds · NCD · FDs · … ›
 Sensex     │
 Nifty      │ Holdings table
 All ▾      │
 Group      │
 Portfolios │
 + Add      │ NET WORTH, fixed at the foot
```

| Surface | For | Section |
|---|---|---|
| **Working screen** | Where data is entered, corrected and read. The app opens here, as MProfit does | 4 to 8 |
| **Import** | Broker files, opening balances, statements | 9 |
| **Analytics** | Today, Holdings, Performance, Portfolio, Equity exposure | 12 to 14 |
| **Reports** | A window over the current portfolio or group | 15, 16 |
| **Tools** | Access, corporate actions, reconcile, global reports, masters | 8 |

**The user's cycle:** import the trades → apply corporate actions → reconcile with the broker → generate a report.

---

## 2. Users and access

*Your answers 1 and 3.* Nothing about people is fixed in code. All of it is created in the app, by whoever has the right to.

**Tools → Access control**

```
Access control                                               Active users: 3    [ Add new user ]
 User                     Type        Access
 owner@…                  Owner       Everything
 second@…                 Admin ▾     Everything
 third@…                  User ▾      1 family · Read
```

| Type | Can |
|---|---|
| **Owner** | Everything, including users. Exactly one; can be handed over |
| **Admin** | Full operational access to every family |
| **User, with custom access** | Only what is ticked |

**Adding a user:** email, confirm email, Save → *Make admin* or *Custom access*. Custom access has MProfit's grid:

| Family / category | Read | Write | Import |
|---|---|---|---|
| Family one | ☑ | ☑ | ☐ |
| Family two | ☐ | ☐ | ☐ |

Then **Preview changes → Save changes**. A second tab, *Operational access*, says which tools a user may open.

- A new user sees nothing until given access.
- **Sharing one portfolio** with someone, reading only, is MProfit's *Client sharing*. Here it is a row beneath the family in the same grid.
- The rights are checked where data is read and written, not only by hiding buttons.
- MProfit emails sign-in instructions. Samhita shows a one-time code to pass on, and the user sets a password at first sign-in. (22.2)
- Several people can work at once. (22.1)

---

## 3. Families, entities, portfolios, groups, strategies

*Your answer 1: all created, chosen and changed by the user.*

| | What it is | Rule | Made from |
|---|---|---|---|
| **Family** | The top of everything. There can be several, chosen in the family bar | Holds portfolios | Family menu |
| **Portfolio** | One person's, or one broker account's, holdings. Every transaction lives in exactly one | Tax matching happens inside it | ⊕ or *Add portfolio* in the rail |
| **Entity** | One person or company, gathering their portfolios | A portfolio has at most one entity | ⊕, then *Edit portfolio* |
| **Group** | Any mix of portfolios, seen as one. *Family group* always exists | A portfolio can be in many groups | Portfolio menu → New group |
| **Strategy or goal** | Laid over the portfolios. Transactions are assigned to it, in whole or part | Does not change the portfolio beneath | ⊕, tick *Strategy / goal* |
| **Broker, bank, adviser** | Names chosen from lists | Added with `(+)` beside the list | Anywhere it is asked for |

**A portfolio's form**, as in MProfit: name · full name · strategy or goal · managed account (PMS) · trading portfolio · *Additional options:* entity, resident individual for tax on dividends, its percentage and threshold, address.

**`(+)` is everywhere.** Wherever a list asks for a family, portfolio, broker, bank or asset, the plus sign beside it creates one without leaving the form. That includes the middle of an import. This is what makes MProfit's
set-up painless: there is no separate set-up stage.

**Portfolio menu** (▾ beside each name in the rail): Edit portfolio · New portfolio · New group · Copy or move to another family · Lock · Delete.

> **One portfolio for each demat account** is advised in the form's help line, because tax law matches sales to purchases account by account. MProfit allows a portfolio per PAN too, and so does Samhita.

---

# B. The working screen

## 4. Layout

| Zone | Contents | Behaviour |
|---|---|---|
| **Top bar** | Import, Analytics, Tools, Help, user | On every screen |
| **Family bar** | Family chooser; search for portfolios and families | |
| **Left rail** | INV and F&O switch · Sensex and Nifty with change · filter (*All, groups, entities, portfolios, strategies*) · the list · Add portfolio | The chosen one is highlighted. It folds away |
| **Toolbar** | `Portfolio: name` · search · ⊕ · XIRR · Actions · Preferences · Reports | Acts on the chosen portfolio, group or entity |
| **Asset tabs** | One for each asset class held | Scroll sideways; jump to that class |
| **Table** | Section 5 | |
| **Foot** | Net worth: invested, today's gain, unrealised gain, current value | Always in view |

On a phone the rail becomes a chooser at the top, and each row folds to name, value and gain, opening for the rest.

---

## 5. The holdings table

The same six columns, each gain with its percentage beneath it. (Figures invented.)

```
 ⊖ Search assets          Qty.          Amt.      Current      Today's     Unrealised       Current
                     Avg. price     invested        price         gain           gain         value
 ▾ EQ  Stocks & ETFs              1,40,000.00                 +440.00     +21,000.00   1,61,000.00
                                                                0.27%         15.00%
       A Ltd                100     50,000.00       650.00     +650.00     +15,000.00     65,000.00
                         500.00                                  1.01%         30.00%
       B Ltd                200     60,000.00       285.00     −400.00      −3,000.00     57,000.00
                         300.00                                 −0.70%         −5.00%
       Gold ETF             500     30,000.00        78.00     +190.00      +9,000.00     39,000.00
                          60.00                                  0.49%         30.00%
 ▾ BND Traded bonds                 50,000.00                  +25.00      +1,000.00     51,000.00
       Bond X                50     50,000.00     1,020.00      +25.00      +1,000.00     51,000.00
                       1,000.00                                  0.05%          2.00%
 ▾ NCD NCD / Debentures           1,00,000.00                    0.00           0.00   1,00,000.00
       NCD 1                100   1,00,000.00     1,000.00        0.00           0.00   1,00,000.00
                       1,000.00
 ────────────────────────────────────────────────────────────────────────────────────────────────────
 NET WORTH                        2,90,000.00                 +465.00     +22,000.00   3,12,000.00
                                                                0.15%          7.59%
```

- **⊖** closes or opens every asset class. Each class row opens and closes by itself.
- Sort by any column. Search narrows the table.
- **In a group,** a holding opens to show each portfolio that has it.
- **Hide zero values** removes what has been sold out, and matured deposits.
- Pointing at the current value shows the holding's XIRR, as in MProfit. On a phone it is in the opened row.
- Choosing an asset opens its transactions. **▾** beside it opens its menu.

**The asset menu,** in MProfit's order:

| Item | Opens |
|---|---|
| **View transactions** | Section 6 |
| **Buy / Sell** | The contract note form |
| **Other transactions ▸** | Bonus received · Split · Demerger · Merger · Off-market (IPO or rights, instalment, buy off-market or opening balance, sell off-market, buyback) · Income for asset · Dividend reinvested |
| **Corporate actions** | Those found for this asset, each to approve |
| **Set current price · Set historical prices** | For assets with no market price |
| **All transactions** | The register, filtered to this asset |
| **Advanced ▸** | Transfer to another portfolio (or *Other / Gift*) · Transfer contract note charges · Write off |

---

## 6. A holding's transactions

```
← Back   INV › Stocks › A Ltd                                    Period ▾ 01/04/25 to 31/03/26

 Trans. type ▾     Date ↓     Quantity     Price     Brokerage       Amount     Balance qty.
 Opening balance   01/04/25       0.00                                 0.00
 Buy               01/05/25     100.00    100.00          0.00    10,000.00           100.00
 Buy               01/08/25      50.00    120.00          0.00     6,000.00           150.00
 Bonus             01/10/25     150.00      0.00          0.00         0.00           300.00
 Closing balance   31/03/26     300.00                             16,000.00

 Current price: 80.00                                             Current value: 24,000.00
                                                             Buy / Sell · Other transactions ▾
```

- **Period** opens on the current financial year, with *All to date* one choice away.
- Filter by transaction type; order by date.
- Each line's menu: **Edit record · Delete record · Add to strategy or goal.** Changing or deleting asks once.
- *Show transferred charges* gives the split of charges for a line.

---

## 7. Adding and changing

**⊕** offers MProfit's list: Add transaction · Add transaction (guided) · Add portfolio · Add group · Add strategy or goal portfolio · Add entity · Add international portfolio · Add to strategies or goals.

**Stocks, ETFs and traded bonds: the contract note form.** One form for a whole day's note, exactly as the paper reads:

```
Date  [01/03/2024]   Broker [ Upstox  ▾ ](+)   Contract note [        ]   Settlement no. [        ]

 PURCHASES   Asset name            Quantity      Price     Brokerage          Amount
             Infosys             1,000.00     850.00         50.00     8,50,050.00
             ⊕ Add row
 SALES       Asset name            Quantity      Price     Brokerage          Amount
             ⊕ Add row

 STT [    ]   Stamp [    ]   GST [    ]   Transaction charges [    ]   Other [    ]
 [ Save ]  [ Cancel ]      ☐ Automatically transfer charges
```

- Amount fills itself from quantity, price and brokerage; it can be typed over.
- **Automatically transfer charges** shares them across the note by value: added to purchases, taken from sales. STT is included only if chosen, since tax law does not allow it. MProfit calls its transfer irreversible; Samhita keeps the
  original charges beneath, so it can be undone, with the same figures on screen.
- Something unusual, such as a purchase with no price, gets a warning with **Ignore** and **Go back**, as in MProfit, not a refusal.

**Other assets** have one form each, with their own fields (17, 18). **Guided** asks the same things one at a time.

---

## 8. Actions, Preferences, Tools

**XIRR ▾** for the chosen portfolio: overall and by asset class, for active or all assets.

| Actions ▾ | |
|---|---|
| **View all transactions** | Every transaction in the portfolio: filter by asset type, transaction type, period; **Export to CSV**; download the strategy template |
| **Auto corporate actions** | Section 10 |
| **Copy or move portfolio** | To another family |
| **Edit portfolio details · Edit broker or other entity** | |
| **Bulk delete transactions** | By asset class and period. Shows how many first, and asks |

| Tools ▾ | |
|---|---|
| **Global reports** | Section 16 |
| **Client sharing · Access control** | Section 2 |
| **Corporate actions** | One action, for every portfolio that held the asset |
| **Global asset search** | Who holds this, across all families |
| **Auto-transfer of charges** | Turn on for each portfolio |
| **Portfolio masters** | Families, portfolios, entities, groups, brokers, banks: list, edit, merge |
| **Reconcile holdings** | Section 11 |
| **Portfolio cash-flow tracking** | Money in and out of a portfolio, for PMS |
| **Goal and strategy tracking** | Assign in bulk, by form or by CSV |
| **F&O auto-settlement** | With the F&O release |
| **Lock and unlock** | Close a portfolio up to a date, so nothing before it can change |
| **Audit trail** | Who changed what, and when |

**Preferences ▾:** hide zero values · short or full names · show ISIN · managed accounts as one line in groups · include or leave out past realised gain · decimals.

---

# C. Import and upkeep

## 9. Import

```
Import                                                    Import log   [search templates]
 ⊕ Add a new import template
 MY TEMPLATES                       Auto   Type   Format        ┌─────────────────────────┐
 ◉ Zerodha – Tradebook                      EQ    Excel   ⓘ     │       Upload file       │
 ○ Trade History Cash                       EQ    Excel   ⓘ     │   or drop files here    │
 ○ Samhita – Opening balances               EQ    Excel   ⓘ     └─────────────────────────┘
                                              [ Portfolio mapping ]   [ Asset mapping ]
```

**Adding a template:** choose the asset type → search the broker → choose from its statements, one marked *Recommended* → it joins *My templates*. ⓘ describes it and gives a sample.

**Four steps,** shown as a line of four that fills: **File uploaded → Mappings complete → Preview generated → Data imported.**

| Step | What happens |
|---|---|
| **1 Upload** | One or several files, or several sheets of one workbook |
| **2 Mapping** | *Set family and portfolio mapping*: the name or client code in the file → **Family ▾ (+)** → **Portfolio ▾ (+)** → Save. Then broker, then any asset it does not know. **Asked once**, then remembered; both maps can be opened and corrected |
| **3 Preview** | Every row: asset, date, quantity, price, brokerage, amount. **Select/Unselect · Hide duplicates · Show duplicates only.** Rows that could not be read are listed with the reason |
| **4 Import** | **Confirm import** → *Import complete* → **View imported data** or **Back to portfolio** → offered next: corporate actions, then reconcile |

**Import log:** every file, its state, who, when, how many rows. A half-finished import can be resumed. **Undo last import** removes one file's rows whole.

**Templates**

| Template | Release |
|---|---|
| **MProfit's own transaction export**, several files at once, one for each portfolio | **3.0** |
| Opening balances, date-wise, by Excel: for stocks and ETFs | 3.0 |
| Zerodha tradebook · Trade History Cash, the two files supplied | 3.1 |
| Samhita transactions, by Excel: stocks and ETFs by matching columns; other classes with their release | 3.1 |
| Any other broker, by matching its columns once and keeping it as a template | 3.1 |
| Holding statements, for reconciling | 3.1 |
| Mutual fund statement from CAMS or KFintech | 3.4 |
| Contract notes in PDF, for the family's brokers, bonds included | 3.4 |

**MProfit's export, as it really is.** Columns: date, transaction type, asset type, asset, quantity, price, amount, bank narration, bank reference, folio or reference. It names neither the portfolio nor the ISIN, so:
the family and portfolio are offered from the file's name and confirmed; assets are matched by name, once; an NCD's rate and maturity are read from its name and its ISIN from the reference column. *Amount* already includes charges;
*price* does not. MProfit exports one portfolio at a time; Samhita takes all the files together, and its own *All transactions* works on a group and a family as well.

**History comes first.** As MProfit advises, the first step for each account is its whole trade history from the broker. You have said the trades before April 2025 can be had, so opening balances are for exceptions only.

*Learned from the two files:* six rows had shifted columns; one file cuts names short and has no ISIN; one adds brokerage to the price. Such rows are repaired only when the other cells prove the value, and are marked in the preview.

---

## 10. Corporate actions

**Actions → Auto corporate actions**

```
Apply for      ○ Entire family   ◉ Current portfolio
Time period    ◉ From start date   ○ Custom          Start date [01/04/2016]
               [ Apply ]  [ Cancel ]
```

→ "This will add all applicable corporate actions. Please make sure all transactions have been imported. Continue?" → **Yes** → the list of what was added: date, portfolio, asset, action, quantity or amount → **Undo task** or **Continue**.

- Kinds: dividend, split, bonus, merger, demerger; for REITs and InvITs, their distributions too.
- Tax deducted on dividends is worked out from the portfolio's percentage and threshold.
- Running it again adds only what is new.
- **From an asset's menu** the action is shown first, with ratio and cost split, then **Approve → Confirm → Add selected records.**
- **Tools → Corporate actions → Add manually** enters one by hand and applies it to every portfolio that held the asset, listed for ticking.
- **By MProfit's own methods:** a rights entitlement merges into the partly paid share; instalments add cost; that merges into the full share. A capital reduction is entered as a split or a demerger.

---

## 11. Reconcile

**Tools → Reconcile holdings:** choose the statement's template → upload → **Start recon** → map to a portfolio the first time → the report.

| Tab | Shows |
|---|---|
| **Unreconciled** → All · Not matching · Missing in Samhita · Missing in file | Asset and ISIN, date, portfolio, family, quantity here, quantity in file, difference, **Go to asset** |
| **Reconciled** | What agrees |

**Refresh report** after a correction · **Download Excel.** Templates: each broker's holdings, and the depositories' monthly statement (NSDL, CDSL), which covers every broker of one PAN.

---

# D. Analytics

A second face for reading, not entering. Its rail: family and portfolio chooser · Dashboard · Portfolio · *Category | Asset class | Adviser* · Equity exposure · an index card. **Working screen** returns, as *Classic view* does.

## 12. Dashboard

### Today
Name and kind (*Group, Entity, Portfolio*) · current value · today's gain · unrealised gain · **Today's performance**, stocks and ETFs beside the indices, as bars · **Asset allocation** ring · today's gainers and losers.

### Holdings
*View by: category | asset class | adviser.* Allocation ring, by current value or invested · amount invested · current value · unrealised gain and its percentage · **Current holdings** table, opening category → sub-category → asset · download.

### Performance

| Panel | Contents |
|---|---|
| **Period** | All to date · to a chosen date · financial year · calendar year · month · trailing (1, 2, 3, 5 years) · custom. And which asset classes |
| **Summary** | Opening value, inflow, outflow, income, closing value, total gain, XIRR |
| **My XIRR against index CAGR** | Up to five indices |
| **XIRR comparison** | My XIRR against **the same cash flows put in the index**. *Change benchmark:* single index, or **blends** of up to five by percentage that must total 100, saved |
| **By asset class, by asset, by portfolio, by adviser** | *View table:* opening valuation, total inflow, total outflow, income, closing valuation, total gain and percentage, XIRR. *Summary* or *Details*. Each row opens to the next level |

### Risk *(Samhita's own)*
Today's Analytics page: volatility, drawdown, Sharpe and its relatives, beta and correlations. It describes *today's holdings carried back*, and says so.

### Portfolio
The holdings table again, in this face, by asset, category or adviser, with *Actions* (tag adviser) and *Preferences*.

---

## 13. Equity exposure

How much of each company the family owns, **directly, through mutual funds, through ETFs and through managed accounts.**

- **View by:** asset · sector · market size. A ring above, a table beneath.
- Open a company: its share by route, then `(+)` to the portfolios that hold it directly, and to the funds that hold it.
- Download.

It rests on each fund's published monthly holdings (22.3).

---

## 14. Categories, benchmarks, advisers

| Setting | As in MProfit |
|---|---|
| **Custom categories** | Asset class → category → sub-category; *By asset class* or *By asset*; new category; **Category master**; *Reset all to default*. Starts with: Cash, Debt, Equity, Gold+, International, Real estate, Retirement, Other |
| **Benchmark settings** | *Category-wise*: sub-category, else its category, else the default. *Portfolio-wise*: portfolio, else group, else family, else the default |
| **Advisers** | Add with name, email, phone. Tag chosen assets or a whole portfolio: all, or only untagged. *No adviser* catches the rest |

---

# E. Reports

## 15. The report window

**Reports ▾** opens three columns over the current screen:

```
 Reports              Performance                     Portfolio summary
 ─────────            ─────────────                   Family: …   Portfolio: …        ✕
 Prime                Portfolio summary       ◂       [All assets] [Stocks & ETFs] [MF (Equity)] [MF (Debt)]
 Performance       ◂  Annualised return (XIRR)        ▣ Saved settings
 Capital gains        Transaction-wise returns        An overview of the active holdings with current
 Transactions         Historical valuation            valuations. Sort, filter, and save as Excel or PDF.
 Income & other       P&L summary                     ┌ sample report ┐
 Advanced
 Tax software formats                                 Report log
```

**Then a form:** period or date · asset type · *Additional options* (sort by, direction, show ISIN, short or full names, address, exited assets, invested by FIFO) · **Save settings** · **Generate report.**

**Then the report,** on screen, with **Back · Customise · Print · Download Excel · Download PDF.**

- **Saved settings** belong to the report: load, update, save as new.
- **Report log:** what was generated and when, to download again.
- **Periods:** current or last financial year, a chosen year, month, quarter, custom, all to date.
- **In a group** the window offers group reports: Prime, Performance, Income & other, **Batch** (one report for every portfolio, in a zip, in PDF and Excel).
- Screen and report use the same calculation, so they always agree.

---

## 16. The library

| Report | Columns or contents | Release |
|---|---|---|
| **PRIME** | | |
| Advanced performance review | Category, sub-category, asset class, asset, holding %, first transaction, return, benchmark return, return type, benchmark, invested (FIFO), closing valuation, quantity, average price, current price, total inflow, total outflow, net inflow, absolute gain and %, realised, unrealised, total income. *Grouped by asset, entity, asset with portfolio split, portfolio with asset split, or adviser* | 3.3 |
| Advanced performance snapshot | The same, one line for each category, portfolio, entity or adviser | 3.3 |
| Multi-period returns | Return for each period, side by side: 1 and 3 months, 1 and 2 years, or by month, quarter, financial or calendar year | 3.3 |
| Multi-period, detailed | Period, opening and closing valuation, inflow, outflow, net inflow, income, gain, return, benchmark return, return type | 3.3 |
| **PERFORMANCE** | | |
| Portfolio summary | Name, folio or reference, quantity, average price, invested, current price, value, gain. As of any date | 3.0 |
| Annualised return (XIRR) | By asset, with quantity; active or all | 3.3 |
| Transaction-wise returns | Class, type, open or closed, asset, quantity, bought on, price, amount, sold on or today, price, value, gain, gain %, CAGR, days held | 3.1 |
| Historical valuation | Quantity and value on a past date | 3.2 |
| Profit and loss summary | Realised, unrealised, income | 3.2 |
| Holding period | Days held, by lot | 3.1 |
| **CAPITAL GAINS** | *For stocks, equity funds, debt funds, REITs and InvITs, traded bonds* | |
| Summary | Intraday, short and long, by the five advance-tax periods | 3.2 |
| ITR format | Asset, ISIN, bought and sold dates, quantity, amounts, the 31 January 2018 price, cost of acquisition, gain. With or without the bonus-stripping effect | 3.2 |
| Schedule 112A format | The return's own columns | 3.2 |
| Unrealised capital gains | Short and long, if sold today | 3.2 |
| **TRANSACTIONS** | | |
| Transactions · stock register · closing balance · contract notes · **contract note charges** | | 3.1 |
| **INCOME & OTHER** | | |
| Income, summary and detailed | Dividend, interest and other, with tax deducted | 3.2 |
| Due dates | Maturities, premiums, lock-ins, interest | 3.2 for bonds and NCDs |
| Deposits · insurance and ULIP | | 3.5 |
| **TAX SOFTWARE FORMATS** | ClearTax · Winman, each in its own columns | 3.2 |
| **GLOBAL** (Tools) | Total assets · by family and portfolio · allocation · weights · top five · **asset-wise: who holds what** · family-wise · portfolio-wise · closing balances · sector-wise stocks · global positions · global cash flows | 3.4 |

---

# F. Assets

## 17. Bonds and NCDs

**Kept out for now, by the owner's decision.** Release 3.0 holds stocks and ETFs. NCD rows in an imported file are set aside and counted; importing the file again later brings them in.

*Your answer 6: these come with the first release, beside stocks and ETFs.* MProfit keeps them apart because they behave apart, and so does Samhita.

| | **Traded bonds** (BND) | **NCD / debentures** (NCD) |
|---|---|---|
| What goes here | Listed bonds, government securities, treasury bills, state loans, sovereign gold bonds | Debentures not traded, or held to maturity |
| Chosen from | A list, by name or ISIN | Created by name: *New asset*, reference number, bank, agent |
| Entered by | The contract note form: quantity, price, brokerage | Type (buy, bonus, redeem), **interest rate, cumulative or payout, how often paid, maturity date, lock-in**, date, quantity, rate, **face value**, amount, note |
| Price | The exchange's day-end price, else set by hand | **Set by hand, with its effective date** |
| Past values | *Set historical prices:* year-end, month-end or a chosen day | The same |
| Interest | *Add income for asset:* date, amount, tax deducted | The same, or *Interest (cumulative)* |
| Bonus debentures | — | A buy with quantity and no amount |
| Sale or maturity | Sell; capital gains report for traded bonds | Redemption, partial or full |
| Appears in | Due dates, income, capital gains | Due dates, income |

- A price set by hand always shows its date, on screen and in reports.
- An asset can be moved from one of these classes to the other, as MProfit allows.
- Many listed bonds trade rarely. If the exchange has no price that day, the last one is used, with its date.
- Yield, duration and cash-flow schedules are not in MProfit, so not here; Nivesa has them.

---

## 18. Every other class

All of MProfit's tabs are in scope. The order follows what the family owns.

| Class | Fields beyond date and amount | Valued by | Release |
|---|---|---|---|
| **Stocks & ETFs** | Broker, quantity, price, charges | Market | 3.0 |
| **Traded bonds · NCD** | Section 17 | Exchange, or by hand | Later, when the owner asks |
| **REITs, InvITs** | As stocks; income split; return of debt | Market | 3.2 |
| **Mutual funds: equity, debt** (and SIF) | Folio, units, price; dividend paid or reinvested; switch; scheme merger | AMFI's daily price | 3.4 |
| **FDs, recurring deposits, post office, deposits and loans** | Rate, cumulative or payout, frequency, maturity, lock-in; renewal | Principal and interest | 3.5 |
| **PPF, EPF, NPS, ULIP, insurance** | Contributions or premiums, interest, bonuses, withdrawals | Balance, unit price, or by hand | 3.5 |
| **Banks, gold and silver, jewellery, property, private equity, other** | As MProfit's forms | By hand; metals by rate | 3.5 |
| **AIF** | Commitment, drawdowns, distributions | By hand | 3.6 |
| **PMS** | A portfolio of its own: cash in and out, trades, fees, cash on hand; XIRR on cash flows | Shares and cash | 3.6 |
| **International** | Its own currency; exchange rate | Market | 3.6 |
| **F&O** | Its own side of the working screen: contracts, mark-to-market, settlement, charges, turnover | Settlement price | 3.6 |
| **Accounts** | Vouchers and ledgers, trial balance, balance sheet, **Tally export** | — | 3.7 |

---

# G. Beneath

## 19. Records

```
User ──(access)── Family ── Portfolio ── Transaction
                     ├─ Entity      (gathers portfolios)
                     ├─ Group       (a view over portfolios)
                     └─ Strategy    (tags on transactions)
```

| Record | Holds |
|---|---|
| **User, access** | Email, password hash, type; family or portfolio, read, write, import |
| **Family, entity, portfolio, group, strategy** | As section 3 |
| **Asset** | ISIN, names and symbols with dates, class, category, sector, tax class; for NCDs and deposits, rate, terms, maturity |
| **Transaction** | Portfolio, asset, date, kind, quantity, price, amount, each charge, tax deducted, broker, contract note, note, import and row |
| **Assignment** | Transaction, strategy, quantity |
| **Corporate action · price set by hand** | Terms and dates; asset, date, price |
| **Template, mapping, import, statement** | As sections 9 and 11 |
| **Saved settings, report log, locks, audit** | As sections 8 and 15 |

**Only transactions are stored. Quantity, cost, value, gain, tax and XIRR are always worked out from them,** which is why any table can be shown as of any date.

**Duplicates.** With a broker's trade number: account, exchange, date, number, asset, side. Without one: portfolio, date, asset, side, quantity and price, **counted**, so two equal rows in one file stay two.

**Transfers carry their history.** Moved between portfolios, shares keep their purchase dates and costs.

---

## 20. Calculations

| Figure | Definition |
|---|---|
| **Matching** | Same-day purchase and sale first (intraday), then oldest first, within a portfolio. A trading portfolio may use FIFO alone |
| **Amount invested** | Cost of what is still held |
| **Average price** | Amount invested ÷ quantity |
| **Current value** | Quantity × current price |
| **Today's gain** | Quantity × change since the last close |
| **Unrealised gain** | Current value − amount invested |
| **Realised gain** | Sale amount − cost of what was matched |
| **Total gain** | Closing value + outflow + income − inflow − opening value. **Percentage:** over the money put in |
| **XIRR** | The yearly rate at which every inflow, outflow and income, with the closing value, nets to nothing. Net of charges. For a period, the opening value counts as put in at the close of the day before it |
| **Under twelve months** | The report's own choice, as in MProfit: absolute gain or XIRR. Samhita starts on **absolute** |
| **Benchmark return** | The same cash flows, on the same dates, in the index or blend; then its XIRR |
| **Index CAGR** | The index's own yearly growth over the period |

**Effect of each transaction**

| Kind | Quantity | Cost | Purchase date |
|---|---|---|---|
| Buy, IPO, rights, opening balance | + | Amount | Its date |
| Instalment | — | + amount | Unchanged |
| Sell, buyback, redemption | − oldest first | Leaves with the lot | — |
| Bonus | + | Nil | Allotment |
| Split, consolidation | × ratio | Same total | Unchanged |
| Merger | Old out, new in | Carried over | Carried over |
| Demerger | New added | Divided by the published ratio | Carried over |
| Transfer, gift in | Moves | Carried over | Carried over |
| Dividend, interest | — | — | — |
| Dividend reinvested | + | Amount | Its date |
| Return of capital | — | Reduced | Unchanged |
| Write-off | − | A loss | — |

**A sale with nothing behind it** is shown as a short balance, as in MProfit, and listed until the older purchase is imported. Its gain is not guessed.

---

## 21. Tax

Rules sit in one table with dates; a sale follows the rule of its date. Listed rules are for individuals.

| Asset | Long-term after | Short | Long |
|---|---|---|---|
| Listed shares, equity funds, REITs and InvITs | 12 months | 20% | 12.5% above ₹1.25 lakh a year |
| **Listed bonds and debentures** | 12 months | Own rate | 12.5%, no indexation |
| **Unlisted bonds and debentures** | Never | Own rate | — |
| Debt funds bought from April 2023 | Never | Own rate | — |
| Gold and other listed funds | 12 months | Own rate | 12.5% |
| Sovereign gold bonds | 12 months if sold | Own rate | 12.5%. From April 2026, redemption is free of tax only for the first subscriber who holds to maturity |
| Interest, dividends, intraday, F&O | — | Own rate, as income | — |

*Equity, listed bond and gold rates are for sales from 23 July 2024. Unlisted: from the same date.* So the asset's record must say **listed or not**; an NCD can be either.

Also as in MProfit: the 31 January 2018 price · **bonus stripping**, on or off · STT never deducted · five advance-tax periods · trading portfolios as business income, with year-end stock at cost or market, whichever is lower · section numbers of the year
concerned (the 2025 Act makes 111A and 112A into 196 and 198).

### 21.1 What was proven

One real portfolio, exported from MProfit: seven years, over 1,500 rows, shares, ETFs, NCDs and deposits, bonuses, a demerger. The rules of section 20 were run on the export alone and compared with MProfit's reports.

| Compared with MProfit's | Result |
|---|---|
| Portfolio summary | Every holding agrees in quantity and cost; the total to the paisa, less one of rounding |
| Capital gains, ITR format | Every sale and purchase pair in the report agrees: intraday, short and long |
| Income summary | Agrees |

It also settled details no help page states:
- **Same-day purchases and sales are matched first,** then the oldest. Bonus shares wait their turn by their own date, at no cost.
- **A demerger** is two lines on one day: the old share restated at its reduced cost, and the new one, which keeps the *old purchase date*.
- **The *Stocks* gains report leaves out gold, silver and overseas ETFs.** They are not equity for tax, and belong with the debt and hybrid report.
- **A sale with no purchase behind it is left out of the gains report without a word.** Samhita lists it above the total. This is the one place a faithful copy should not be faithful.

### 21.2 MProfit's worked examples

**Its help pages' own cases are acceptance tests too**

| Case | Input | Answer |
|---|---|---|
| Demerger | Reliance, 100 at ₹100; Jio Financial split 95.32 to 4.68 | ₹95.32 a share |
| Merger | HDFC Bank, 100 at ₹50, then 84 from HDFC at ₹71.43; 150 sold | 100 at ₹50, then 50 at ₹71.43 |
| 2018 price | Infosys, bought ₹1,100; that day ₹1,166.60; sold ₹1,500 | Cost ₹1,166.60 |
| Bonus stripping | Allcargo, 100 at ₹50; bonus 300; 100 sold at ₹20 | Loss of ₹3,000 becomes nil |
| Charges | ₹500 on a note of ₹1,20,000 and ₹90,000 | ₹285.71 and ₹214.29 |
| Total gain | ₹1,00,000 in; ₹40,000 and ₹10,000 out; ₹75,000 now | ₹25,000, 25% |

---

## 22. Storage, sign-in, prices

### 22.1 Storage
Streamlit Community Cloud does not promise to keep files, so everything lives in the private repository `samhita-data`: `ledger.db` (one SQLite file), `imports/`, `prices/`, `funds/`.

- **Many users at once:** all of them share one running app, so saves queue and each is applied to the newest record. If two people edit the same transaction, the second is told and shown the first's change.
- A save that fails is shown as **not saved**, with a retry. If storage is down at the start the app says so, and never opens an empty record.
- Every save is a version that can be restored. **Edit and Delete work as in MProfit**; beneath, the audit trail keeps what was there.
- 4,865 trades take half a megabyte. If it ever becomes too busy, one module moves it to a database server.

### 22.2 Sign-in
The owner's first sign-in is set up with a code kept in Streamlit's secrets. After that, users are made in the app. Passwords are stored only as salted hashes; repeated wrong tries wait; a session ends after being idle. Nothing loads before sign-in. The app refuses to
open if `samhita-data` is ever found public. PAN, phone and bank numbers found in a file are not kept unless the user enters them.

### 22.3 Prices

| Need | Source |
|---|---|
| Shares and ETFs now | Samhita's present four sources |
| Shares and listed bonds, any day | The exchange's day-end file, kept as our own record, unadjusted |
| Mutual funds | AMFI's daily list |
| NCDs and others | Set by hand |
| Corporate actions | Exchange announcements, checked against a second source |
| What each fund holds | Fund houses' monthly files, for the funds held |

---

# H. Getting there

## 23. From today's workbook

*Your answer 2: it is one consolidated sheet of the family's holdings*, thirty lines with asset, symbol, quantity and average price, and no owner, account or date.

1. The first time the owner signs in, the workbook is offered as an opening balance into one portfolio, **Consolidated**. The family sees today's Samhita value, to the paisa, from the first day.
2. The owner creates the real portfolios and imports each one's history.
3. **While both exist, the same shares would be counted twice.** So *Consolidated* stands outside the family's net worth as soon as a real portfolio has data, and a page compares the two: what the real portfolios now explain, and what is still missing.
4. When nothing is missing, *Consolidated* is retired and kept only for the record.

That comparison answers, by itself, the question of which accounts make up the sheet.

**What the sheet turned out to be.** Every one of its lines appears in the one portfolio examined, which holds a little over a quarter of it. So it is one strategy spread over several portfolios, and in Samhita it becomes a **strategy** (section 3), which needs no typing once
each portfolio is imported.

**The present Dashboard and Position pages** stay until their MProfit counterparts are approved, then go. **Analytics stays,** as the Risk view.

---

## 24. Releases

| Release | Delivers | Finished when |
|---|---|---|
| **3.0 The working screen** | `samhita-data`; sign-in, **users and access**; families, entities, portfolios, groups; the table, asset menu, transactions; contract note form; **stocks, ETFs, traded bonds, NCDs**; prices by hand; **MProfit's export**; opening balances; the workbook brought in; portfolio summary; audit | Value equals today's Samhita to the paisa. Two users save at once and nothing is lost. A user sees only what was ticked |
| **3.1 Import and reconcile** | Broker templates and both broker files; reconcile; transaction reports | Files import; again, nothing changes. Quantities equal the broker's. **Built** |
| **3.2 Corporate actions, income and tax** | Auto and manual actions; interest and dividends; capital gains reports; ClearTax and Winman; due dates; lock | MProfit's examples pass. One year agrees with MProfit's own report, line by line |
| **3.3 Analytics and performance** | Dashboard's three views; XIRR; benchmarks and blends; Prime reports; saved settings; batch; strategies and goals; advisers | XIRR agrees with MProfit's for the same transactions. **Built**; MProfit's own XIRR report is still awaited for the comparison |
| **3.4 Funds and exposure** | Mutual funds and their statement; equity exposure; categories; global reports; PDF contract notes | Exposure adds up to the holdings |
| **3.5 All other savings** | Deposits, retirement, insurance, gold, property, private equity | The whole net worth on one screen |
| **3.6 PMS, AIF, international, F&O** | | |
| **3.7 Accounts and Tally** | | |

Version two's order is kept: the working screen first, brokers' trade files second. Users, bonds and MProfit's export have moved into the first release: the export carries the real history, and typing it again would be waste. The live app does not change until each release is approved.

---

## 25. Parity list

Everything in MProfit's menus, and when it arrives.

| Area | Arrives |
|---|---|
| Users, admins, custom access, sharing | 3.0 |
| Families, entities, portfolios, groups, brokers, `(+)` everywhere | 3.0 |
| Working screen, tabs, net worth, asset menu, transactions, contract note, off-market, transfers, gifts | 3.0 |
| Set current and historical prices | 3.0 |
| Traded bonds, NCDs | Later, when the owner asks |
| Import mapping, preview, duplicates, log, undo | 3.0 |
| Broker templates | 3.1 |
| Firm's name, address and email on every report | 3.0 |
| Reconcile with broker and depository | 3.1 |
| All transactions, CSV export, bulk delete, transfer of charges | 3.1 |
| Auto corporate actions, by asset, by hand in bulk | 3.2 |
| Income, tax deducted, due dates | 3.2 |
| Capital gains: summary, ITR, 112A, unrealised, bonus stripping, 2018 price, tax software | 3.2 |
| Lock and unlock, stock-in-trade | 3.2 |
| Today, Holdings, Performance | 3.3 |
| XIRR, index comparison, blends, benchmark settings | 3.3 |
| Performance review, snapshot, multi-period; saved settings, report log, batch | 3.3 |
| Strategies, goals, adviser tags | 3.3 |
| Mutual funds, equity exposure, custom categories, global reports | 3.4 |
| Deposits, PPF, EPF, NPS, ULIP, insurance, gold, property, private equity | 3.5 |
| PMS, AIF, international, F&O | 3.6 |
| Accounts, trial balance, balance sheet, Tally | 3.7 |

---

## 26. Where a copy cannot be exact

Said now, so that none is a surprise later.

| MProfit | Why it differs here | What you get instead |
|---|---|---|
| 1,500+ brokers' files | A team has built those since 2009 | Your brokers' files, and any other by matching its columns once |
| Contract notes by email forwarding | Streamlit cannot receive email | Upload. A nightly job reading a mailbox kept for it is possible later |
| Live feeds from Zerodha and for mutual funds | Need their agreements or paid keys | Files and statements |
| Phone apps | Streamlit makes web pages | The same pages, fitted to a phone |
| Right-click, double-click, shortcuts | Not available in Streamlit | A ▾ menu on each row |
| Corporate actions since 2016, ready made | MProfit maintains that data | Gathered from the exchange, for what you hold; older ones need more checking by hand |
| Prices for every bond | Many do not trade daily | The last traded price with its date, or by hand |
| Always awake | The free service sleeps after 12 idle hours | The first visit of a day waits a little |
| Name, logo, colours, artwork, help text | MProfit's property | Samhita's own, on the same layout |

---

## 27. What only your login can show

**Received:** one portfolio's transactions, portfolio summary, capital gains and income. They settled the rules (21.1).

**Still useful, in this order**
1. **The same transaction export for each other portfolio.** MProfit gives it one portfolio at a time; there is no family-wide one. This is all 3.0 needs to hold the family's whole history.
2. For the portfolio already sent: **XIRR**, and **capital gains for debt and hybrid funds** (where gold, silver and overseas ETFs should appear).
3. **Pictures of the menus:** *Preferences*, *XIRR ▾*, and each group in the Reports window, above all *Capital gains, Transactions, Advanced*.

They are never put in a repository's code or tests. **Never send the password.**

---

## 28. Decisions

**Settled by the owner:** an exact copy of MProfit in function and purpose · inside Samhita · its own `samhita-data`, nothing from `nivesa-data` · users, families and portfolios created in the app · several users · no planner · bonds and NCDs matter first after stocks · risk ratios stay · trade
files in the second phase.

**Taken here, open to change**

| Decision | Because |
|---|---|
| The app opens on the working screen | MProfit does |
| Samhita keeps its own name and colours on MProfit's layout | Those are MProfit's property |
| Returns under a year start as absolute | MProfit offers both; this is the honest one to start with |
| Charges can be un-transferred; Edit and Delete leave a trail | The user sees MProfit's behaviour; nothing is lost beneath |
| Sales with no purchase are listed above the gains total | MProfit leaves them out silently |

**3.0 to 3.3 are built**, for stocks and ETFs. Next is 3.4. `samhita-data` exists and is private. Names of people and accounts are entered in the app, never in the code.

---

## Sources

**MProfit,** read December 2026; its app was not used. [For investors](https://www.mprofit.in/investors) · [family offices](https://www.mprofit.in/family-offices) · [version history](https://www.mprofit.in/version-history). Help articles:
[users and access](https://help.mprofit.in/support/solutions/articles/82000091518) · [portfolios and groups](https://help.mprofit.in/support/solutions/articles/82000908721) · [entities](https://help.mprofit.in/support/solutions/articles/82000926215) ·
[strategies and goals](https://help.mprofit.in/support/solutions/articles/82000883861) · [adding stock transactions](https://help.mprofit.in/support/solutions/articles/82000026716) · [off-market](https://help.mprofit.in/support/solutions/articles/82000027179) ·
[transfers](https://help.mprofit.in/support/solutions/articles/82000914581) · [charges](https://help.mprofit.in/support/solutions/articles/82000914839) · [opening balances](https://help.mprofit.in/support/solutions/articles/82000027149) · [export](https://help.mprofit.in/support/solutions/articles/82000026970) ·
[corporate actions](https://help.mprofit.in/support/solutions/articles/82000920076), [by hand](https://help.mprofit.in/support/solutions/articles/82000034224) · [reconcile](https://help.mprofit.in/support/solutions/articles/82000516898) ·
[traded bonds](https://help.mprofit.in/support/solutions/articles/82000070436), [their past prices](https://help.mprofit.in/support/solutions/articles/82000920632) · [NCDs](https://help.mprofit.in/support/solutions/articles/82000115099), [their interest](https://help.mprofit.in/support/solutions/articles/82000115946), [their price](https://help.mprofit.in/support/solutions/articles/82000118003) ·
[performance review](https://help.mprofit.in/support/solutions/articles/82000927806) · [multi-period](https://help.mprofit.in/support/solutions/articles/82000927812) · [transaction-wise returns](https://help.mprofit.in/support/solutions/articles/82000924020) · [saved settings](https://help.mprofit.in/support/solutions/articles/82000924684) · [batch](https://help.mprofit.in/support/solutions/articles/82000926651) ·
[global reports](https://help.mprofit.in/support/solutions/articles/82000912013) · [benchmarks](https://help.mprofit.in/support/solutions/articles/82000927803) · [blends](https://help.mprofit.in/support/solutions/articles/82000917115) · [categories](https://help.mprofit.in/support/solutions/articles/82000920462) · [advisers](https://help.mprofit.in/support/solutions/articles/82000925818) ·
[exposure](https://help.mprofit.in/support/solutions/articles/82000908308) · [bonus stripping](https://help.mprofit.in/support/solutions/articles/82000901658) · [2018 price](https://help.mprofit.in/support/solutions/articles/82000902695) · [gains after corporate actions](https://help.mprofit.in/support/solutions/articles/82000902696) · [Tally](https://help.mprofit.in/support/solutions/articles/82000912279).

**Tax:** [unlisted bonds, section 50AA](https://www.incometaxindia.gov.in/w/section-50aa-2) · [listed bonds, reckoner](https://freefincal.com/wp-content/uploads/2025/03/Capital-Gains-Ready-reckoner-budget-FY-2025-2026.pdf) · [gold bonds from April 2026](https://www.nism.ac.in/how-budget-2026-changes-sovereign-gold-bond-sgb-taxation/) ·
[bonus stripping](https://cleartax.in/s/bonus-stripping), [its section](https://www.incometaxindia.gov.in/w/section-94-58) · [section 196](https://www.incometaxindia.gov.in/w/section-196-78) and [198](https://www.incometaxindia.gov.in/w/section-198-78) of the 2025 Act · [equity rates](https://www.businesstoday.in/personal-finance/tax/story/capital-gain-tax-after-budget-2025-latest-ltcg-stcg-rates-on-various-assets-post-budget-2025-463274-2025-02-03) ·
[buybacks from April 2026](https://taxguru.in/income-tax/buyback-taxation-shifted-dividend-capital-gains-1st-april-2026.html). **Others:** [what funds hold, AMFI](https://www.amfiindia.com/online-center/portfolio-disclosure) · [files on Streamlit Cloud](https://docs.streamlit.io/develop/concepts/connections/connecting-to-data).

**To confirm with a chartered accountant, before a return is filed from these reports:** gold bonds redeemed early after April 2026 (sources disagree) · bonus stripping for shares under the 2025 Act · holding period of bonus and demerged shares · overseas funds · buybacks between October 2024 and March 2026. MProfit's own help page on bonds still shows the
rates from before July 2024, so its reports, not that page, are the test.
