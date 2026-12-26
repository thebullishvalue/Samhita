# Samhita 3.0 · The working screen: build plan

The first release of [`PRODUCT.md`](PRODUCT.md). At its end the family's holdings, built from their real history, sit on MProfit's working screen, for several users, in a private store.

**Stocks and ETFs only, by the owner's decision.** Bonds, NCDs and deposits found in a file are set aside and counted, not lost: importing the same file again, once they are supported, brings them in. Where this plan
speaks of NCDs it describes that later step.

## What changes in the order

**MProfit's transaction export comes in with this release.** It was tested on a real portfolio, and holdings, gains and income rebuilt from it agree with MProfit's own reports. It holds the whole history, so opening
balances are needed only for exceptions. Brokers' own trade files stay in the second phase.

## The build, in seven steps

Each step ends in something that can be checked, on the working branch. The live app does not change until the last.

| | Step | Contents | Done when |
|---|---|---|---|
| 1 | **The engine** | Transactions in, holdings and matched sales out. Intraday then oldest first; bonus, split, merger, demerger, transfer; any date | The private MProfit check passes; every rule has a small invented case; ten years of 50,000 rows in under two seconds |
| 2 | **The store** | SQLite in `samhita-data`; read at start, saved as a version; queue, clash and retry; audit; restore | Two saves at once lose nothing. Storage down: nothing opens empty |
| 3 | **Users** | First owner by set-up code; sign-in; owner, admin, custom access; read, write, import | A user cannot reach another family by link, export or search |
| 4 | **Masters** | Family, entity, portfolio, group; brokers; assets with ISIN, symbol and class; `(+)` in every list; firm's name for reports | A family is set up without leaving the import |
| 5 | **Import** | MProfit's export, many files; opening balances; mapping, preview, duplicates, log, undo | Each file twice adds nothing. Undo returns the exact state before |
| 6 | **The working screen** | Rail, toolbar, tabs, table, net worth, asset menu, transactions, contract note, off-market, prices by hand | Matches MProfit's portfolio summary. Usable at 320 pixels and by keyboard |
| 7 | **Report and release** | Portfolio summary in Excel and PDF; guide, changelog; every page checked in all themes and widths | The owner compares it with MProfit and approves |

## How it is put together

| Module | Does | Never does |
|---|---|---|
| `core/engine.py` | Every calculation | Read files, or draw |
| `core/store.py` | Load, save, versions, clash | Calculate |
| `core/ledger.py` | Records, audit, checks before saving | Draw |
| `core/access.py` | Users, passwords, rights. Every read and write passes through it | |
| `core/importers/` | One reader for each file kind, giving the same rows | Save |
| `core/listing.py` | Finds each share's symbol by name, and only when certain | Guess |
| `core/reports.py` | Excel and PDF | Calculate |
| `views/` | One file for each screen | Calculate |
| `samhita.py` | Start, navigation, today's four price sources, and today's pages | |

Today's pages keep running from their present code until replaced; Analytics stays, as Risk.

**Records:** user · access · family · entity · portfolio · group · broker · asset · asset name match · transaction · price by hand · import · audit · setting. Money and quantities are stored as exact decimals, never as floating numbers. Changes to the layout are numbered and applied at start, after a copy
is kept.

## Decisions a real export forced

| Found | Decision |
|---|---|
| The export names no portfolio | Read family and portfolio from the file's name, and ask to confirm |
| It has no ISIN for shares | Match by name, once, against the exchanges' lists; anything unsure is asked |
| Amount includes charges; price does not | Cost is the amount. The difference is kept as charges, unsplit |
| NCDs carry rate and maturity in their name, ISIN in the reference | Read both into the asset, shown for checking |
| A demerger does not say which share it came from | Paired by date; if two fall on one day, asked |
| Sales exist with no purchase behind them, most likely IPO shares | Listed in the preview and on the screen, with *Add IPO allotment* beside each |
| An amount can be plainly wrong against quantity × price | The preview marks any row more than 5% apart |
| Interest on NCDs is often not entered | Shown as *no interest recorded since …*. Nothing is filled in by itself |
| An NCD can pass its maturity and still be held | Marked *matured*, with *Record redemption* beside it |

## Safety

- Real files are used only on the developer's side to check the engine. No name, amount or holding enters this repository; its tests use invented ones.
- The key to `samhita-data` is made for that repository alone, and is typed by the owner into Streamlit's secrets. It is never sent in chat.
- Before the new version goes live, this code repository should be made private, since its workbook and its history show the family's holdings. Streamlit can run from a private repository.

## What the owner does, and when

| When | What |
|---|---|
| Any time | Export each other portfolio's transactions from MProfit |
| At step 2 | Nothing. It is tested with a throwaway store |
| At step 7 | Make the key, put it and a set-up code into Streamlit's secrets ([steps](GUIDE.md#the-ledger)), sign in, import, compare |

---

# Samhita 3.1 · Import and reconcile

| Question | Settled |
|---|---|
| One line for each trade, or each day? | Each share, side and day, as MProfit's export has them. Every trade's mark is kept in `trade`, so files may overlap |
| A trade number that comes twice in one file | Two trades: some brokers split a trade between two rates of brokerage |
| The same trades from two sources | Compared by day, share, side and total quantity. Equal: left out. Different: shown, and left out unless ticked |
| Shortened names without an ISIN | The exchange's daily files: a share must have traded at those prices on every day looked at, up to six, and its name must fit. One candidate is certain; otherwise the reader chooses |
| Lines whose cells have moved | Mended only when the lines of one order agree on side and price; else set aside |
| A name in full that is new to the record | Taken for a share already here only when the exchange's list gives one share for it, and never when both names are in one file |
| A name that means nothing certain | Told by the prices paid, against the exchange's daily files; what remains is named on the Import page |
| Two shares that are one | Joined by a person, never by itself, and refused when their symbols differ or one came from the other |
| Prices on a past date | The exchange's own close, unadjusted, so that it agrees with the quantity held on that day |

`core/market.py` reads the exchange's daily files, `core/importers/broker.py` the brokers', `core/statements.py` makes the
reports and `views/reconcile.py` sets a statement beside the record.

---

# Samhita 3.2 · Corporate actions, income and tax

Stocks and ETFs only. Due dates belong to bonds and wait for them.

| Question | Settled |
|---|---|
| Where the actions come from | The NSE's daily bulletin, `PR…zip`, which lists every ex-date. Kept for years at one address, and free. Only the small list inside is read, so eight years take under a minute |
| Who gets one | Whoever held the share at the close of the day before the ex-date. Actions build on each other: a bonus found first counts for the dividend after it |
| Is it in the record already? | An entry of its kind from three days before the ex-date to seventy-five after, since some records use the day of payment. An entry on another action's own ex-date belongs to that one. A different amount is shown and never changed |
| Fractions of a bonus share | Dropped. The company pays them in cash, which is entered as it comes |
| Rights, buybacks, demergers, mergers | Listed, not applied. The first two depend on the owner's choice, and the bulletin gives no terms for the others |
| Shares since renamed | The exchange's list of symbol changes leads from the old symbol to the present one |
| Tax on dividends | 10% once a company pays over ₹5,000 in the year, ₹10,000 from April 2025; 7.5% from 14 May 2020 to March 2021. The payment that crosses the limit bears the tax of those before it; later ones bear their own. Portfolios under one *Person or company* share the limit |
| Which rule for a sale | That of the day of sale: `core/tax.py` holds each change with its date. Sections are those of the 1961 Act until March 2026 and of the 2025 Act since |
| 31 January 2018 | The day's highest price from the exchange's file, followed through later splits, mergers and demergers. A price typed by hand for that day comes first |
| Bonus stripping | On, as in MProfit, with a switch. Bought within three months before, sold within nine after, some bonus shares still held: the loss is set aside and joins their cost |
| Gold, silver, debt and overseas funds | Told by the fund's name, changed by hand, reported apart from equity |
| An ex-date that was moved | The bulletin keeps the old day too. The same bonus or split within thirty days, or the same dividend in the same words within ten, counts once, on the later day |
| Two dividends on one day | Each is entered. If the record has them as one sum, both are taken as there |
| Funds sold before 23 July 2024 after three years | Cost raised by the inflation index, from the notified table |
| Schedule 112A | One line for each purchase made by 31 January 2018, since the return compares cost and that day's price line by line |
| A file is undone after its actions were found | Actions that Samhita added go too, where nothing was held the day before. What a person typed stays |
| Portfolios kept for trading | Business income: out of the gains reports, with a report of stock in trade |

**Checked.** MProfit's four worked examples are tests, with its figures. On the private record every line of MProfit's gains report agrees, intraday, short and long, and so does income. The exchange's
dividends equal those MProfit had added.

---

# Samhita 3.3 · Analytics and performance

| Question | Settled |
|---|---|
| Where a period opens | At the closing prices of the day before it, from the exchange's file of that day, with the quantities held then |
| Shares that moved without money | A transfer, merger or demerger is taken out of one line and put into another: at that day's price within a period, for *All to date* a demerged or merged share is bought at its part of the cost, on the day the old one was, as in MProfit; a transfer is at cost. Inside the chosen portfolios the two cancel |
| Under a year | The plain return, as MProfit starts. A yearly rate is a choice. Each figure says which it is |
| Beside an index | The same rupees, on the same days, in the index. A blend is bought in its parts each time and never evened out after |
| Dividends of an index | Not in it: the exchange's total-return service no longer answers. Every screen says so |
| Which benchmark | The portfolio's own, else its group's, its family's, the one for everything, and at last the Nifty 50 |
| Bad closes in an index's history | One that stands a quarter off both its neighbours is dropped |
| Strategy or goal | Purchases, sales and transfers are given to it, whole or in part. A transfer between two portfolios of the family comes with both halves; shares that were never the strategy's own are money put in where they arrive. The rest follows in the part of the holding it had the day before. Tax is worked out on whole accounts, so tax reports are not made for it. No targets: nothing here plans |
| Who sees a strategy | Whoever may see the whole family; whoever may change the family may change it. The same as groups |
| The report log | Goes in with the next change saved, since a download is not worth a version of the record |
| A share with no price on a day | Its last close of the week before, unless a split or bonus came between; else it stands at cost, and the page says how many do |
| Waiting for 3.4 | Custom categories, equity exposure and the global reports |
