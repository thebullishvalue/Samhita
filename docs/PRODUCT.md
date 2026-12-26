# Samhita · Product vision

What Samhita is to become, in enough detail to build from and to argue with. Nothing here is built yet. What runs today
is described in [`GUIDE.md`](GUIDE.md) and [`VISION.md`](VISION.md); this page replaces the second when its first release
ships.

**Contents** · 1 The product · 2 Who asks what · 3 What the evidence says · 4 Rules that are never broken · 5 The records ·
6 What can happen to a holding · 7 How every figure is worked out · 8 The pages · 9 The journeys · 10 Import · 11 Storage ·
12 Privacy and access · 13 Prices · 14 Speed and quality · 15 From today's Samhita · 16 Beside MProfit · 17 Releases ·
18 What could go wrong · 19 Decisions

---

## 1. The product

**Samhita is the family's investment record. Trades go in; every answer comes out.**

Today it reads a workbook of holdings. It knows what is held, not when it was bought, what was sold, what was earned or what is
owed. So it cannot say how the family has really done; it can only say how today's holdings would have done.

The change is one idea applied without exception: **trades and events are the only things stored. Holdings, cost, gains, tax,
income, returns and risk are never typed and never stored as truth: they are worked out, and any figure can be opened
down to the entries behind it.**

Three things follow, and they are the product:

1. **It can go back.** The book as it stood on any past date is the same sum, stopped at that date.
2. **It can be checked.** Two independent sources, the ledger and the broker's own holding statement, must agree.
3. **It can be trusted when it is incomplete.** What is missing is named, and only the figures that depend on it are held back.

### What it is not

Not a trading terminal, not a tax return, not advice, and not a service for the public. It serves one family, on Streamlit
Community Cloud, at no running cost.

---

## 2. Who asks what

| Who | When | What they ask | They leave satisfied when |
|---|---|---|---|
| The owner | Each day, on a phone, for a minute | What are we worth? What moved? Does anything need me? | The first screen has answered all three |
| The owner | Each month, when buying | What should I buy with this amount? | They hold a list of orders that adds up to it |
| The owner | After buying | Is the ledger up to date and right? | File in, preview read, saved, and reconciled in under five minutes |
| The owner | Each quarter | Did we beat the index, and what did it? | One sentence says so, with the sum behind it |
| The accountant | March, June, July | What was gained, of what kind, by whom? | One file, needing no retyping |
| A family member | Now and then | How is mine doing? | They see their own accounts and nobody else's |
| Anyone, doubting | Any time | Where does this number come from? | Two taps lead to the trades |

---

## 3. What the evidence says

The design rests on what was found, not on what was assumed. Two real broker files (4,865 trades, financial year 2025–26) and
every saved version of Samhita's workbook were examined.

| Found | So the product must |
|---|---|
| One broker's export puts six sale rows in the wrong columns | Read rows defensively, repair only what can be proved, and say what was repaired |
| One broker gives no symbol and no ISIN, only a cut-off name ("NIPPON INDIA MF") | Match names to securities, suggest from price, let the owner confirm, and remember it |
| One broker's price includes brokerage, the other's does not | Keep price and charges apart, and know which each file gives |
| About one sale in eleven is of shares bought before the file begins | Treat "cost unknown" as a proper state, not an error or a zero |
| Companies in the files have since been renamed, merged or delisted, and Yahoo no longer prices them | Keep its own record of prices, and key securities by ISIN with a history of names |
| Several shares were split or gave a bonus within a year | Corporate actions belong in the core, not in a later release's extras |
| 86 times, a share was both bought and sold on one day | Separate intraday from delivery, as tax does |
| Nearly every holding changes at each update of the workbook, about monthly | Samhita is a basket bought regularly: planning the next purchase is a main job, not an extra |
| The two files do not account for the workbook's holdings | Ask which accounts make up the portfolio; never infer it |
| 4,865 trades take half a megabyte | One small database file is enough for decades |

---

## 4. Rules that are never broken

These outrank convenience, speed and looks. Each has a test.

1. **No figure without a source.** What cannot be worked out is a dash with its reason. An estimate is labelled one.
2. **Nothing is lost.** An entry is never edited or deleted in place. A correction cancels the old entry and adds a new one;
   both remain in the trail.
3. **Nothing is saved unseen.** Every import and every form is read back before it is stored.
4. **Importing twice changes nothing.** Overlapping files are safe.
5. **Quantities are conserved.** Bought, plus received, less sold and given up, equals held: for every security, account and date.
6. **Parts equal the whole.** Accounts sum to people, people to family; contributions to return; lots to holdings. To the paisa.
7. **One figure, one definition.** Defined once in section 7, computed by one function, the same on every page.
8. **A gap stays local.** One holding with an unknown cost does not blank the family's value; it is left out of gain, and counted.
9. **The app never guesses about tax.** Rules are a dated table, and the result is a working for the accountant.
10. **Private by default.** No holding, name or amount in the code repository, the address bar, a cookie or a log.

---

## 5. The records

### 5.1 The hierarchy

```
Family
 └─ Person            who pays the tax
     └─ Account       one demat account at one broker
         └─ Entry     one trade or event in one security

Portfolio             a grouping across accounts: "Samhita", "Long term"
```

**One awkward question, settled.** Tax law matches sales to purchases inside one demat account. A strategy may want a sale to
come from its own shares. If one account could hold the same share for two strategies, the app would need two different gains
for one sale. So: **an account's holding of a security belongs to exactly one portfolio at a time.** The default is set for
the account, and can be set for a security. Every figure then has a single value.

### 5.2 What is stored

| Record | Holds | Known by |
|---|---|---|
| **Person** | Name, kind (individual, HUF, company), a colourless short code | Own id |
| **Account** | Person, broker, client code, opening date, default portfolio | Broker and client code |
| **Portfolio** | Name, benchmark, target weights | Own id |
| **Security** | ISIN, names and symbols with their dates, exchange, kind, sector, tax class with dates | ISIN |
| **Name match** | A broker's wording and the security it means, and who confirmed it | Broker and wording |
| **Entry** | See 5.3 | Own id, and a fingerprint of its source row |
| **Corporate action** | Security, kind, ex-date, terms, source, status (suggested, approved, dismissed) | Security, kind and date |
| **Import** | File name, its fingerprint, who, when, rows read, added, repeated, repaired and refused; the original file | File fingerprint |
| **Statement** | A broker's own holding list on a date, for reconciling | Account and date |
| **Settings** | Limits, tax rules, preferences | Name |
| **Trail** | Every change to any of the above: who, when, before, after | Running number |

Prices are kept apart (section 13): they are public, large, and can be fetched again.

### 5.3 An entry

Date and time · account · security · kind · quantity · price · charges (brokerage, taxes, stamp duty; **securities
transaction tax on its own**) · broker's trade number · the import it came from · the entry it cancels, if any · note.

STT stands apart because it cannot be deducted when a capital gain is taxed. So there are two honest results for one sale,
and they never share a name: **Gain** (what you made) and **Taxable gain** (what is taxed).

### 5.4 What makes a trade the same trade

- With a trade number: account, exchange, date, number, security and side.
- Without one: account, date, security, side, quantity and price, **counted**. Two identical rows in one file are two trades;
  the same two rows in a second file are the same two trades.
- If a later file covers a day already imported and its rows differ, the difference is shown and the owner chooses. Neither
  version wins silently.

---

## 6. What can happen to a holding

Every event states its effect on three things: shares, cost, and the date that decides the tax. If an event cannot be
described by this table, the app does not offer it.

| Event | Shares | Cost | Acquired on | Money |
|---|---|---|---|---|
| **Opening, with lots** | + | As given | As given | none |
| **Opening, average only** | + | As given | Unknown | none |
| **Opening, no cost** | + | Unknown | Unknown | none |
| **Buy** | + | Price and charges, less STT | Trade date | out |
| **Sell** | − first in, first out | Leaves with the lot | unchanged | in |
| **Split, consolidation** | × ratio | Same total | Unchanged | none |
| **Bonus** | + new lot | **Nil** | Allotment date | none |
| **Rights** | + new lot | Amount paid | Allotment date | out |
| **IPO allotment** | + new lot | Amount paid | Allotment date | out |
| **Dividend** | none | None | none | in, as income |
| **Merger** | Old out, new in by ratio | Carried over | Carried over | cash part, if any |
| **Demerger** | New shares added | **Divided** in the company's published ratio | Carried over | none |
| **Buyback accepted** | − | By the law on that date | unchanged | in |
| **Transfer between own accounts** | Moves | Carried over | Carried over | none |
| **Gift in, inheritance** | + | Previous owner's | Previous owner's | none |
| **Return of capital** (some trusts) | none | Reduced | Unchanged | in |
| **Written off** | − | Loss | unchanged | none |

**A bonus is not a split,** though price services report them alike. Worked through:

> 100 shares bought at ₹100 on 1 May 2025, and 50 at ₹120 on 1 August 2025. A 1:1 bonus on 1 October 2025. 160 sold at ₹80 on
> 15 May 2026.
>
> | Taken from | Shares | Proceeds | Cost | Result | Term |
> |---|---|---|---|---|---|
> | First purchase | 100 | ₹8,000 | ₹10,000 | −₹2,000 | Long |
> | Second purchase | 50 | ₹4,000 | ₹6,000 | −₹2,000 | Short |
> | Bonus | 10 | ₹800 | nil | +₹800 | Short |
>
> A loss of ₹3,200. Treated as a split, the same sale shows a long-term **gain of ₹4,800**.

**Who decides.** Corporate actions are found automatically and **suggested**. The owner sees shares and cost before and after,
and approves. A demerger's cost ratio is never estimated: until it is entered from the company's notice, both companies'
costs read "awaiting ratio", and their gains are dashes.

---

## 7. How every figure is worked out

### 7.1 Lots

For each account and security, in date order: apply corporate actions effective that morning; match the day's sales to the same
day's purchases (**intraday**); match remaining sales to the oldest lot (**delivery**); keep what is left as lots.

A sale with no lot behind it is **unmatched**. Its proceeds are counted as money received, its gain is unknown, and it is
listed by name until older trades or an opening balance explain it.

### 7.2 Value and cost

| Figure | Definition |
|---|---|
| Value | Shares held × latest price. No price: valued at cost, said so |
| Invested | Cost of the lots still held |
| Unrealised gain | Value less invested, for lots whose cost is known |
| Realised gain | Proceeds less all charges, less cost, for matched sales |
| Income | Dividends and interest received |
| **Total gain** | Realised + unrealised + income |
| Today | Shares held at yesterday's close × change in price, plus trades made today from their own price to the last |

### 7.3 Return: two honest answers to two questions

| | Asks | Method | Used for |
|---|---|---|---|
| **Your return** (money-weighted, XIRR) | What did my money earn, given when I put it in? | The yearly rate at which every purchase, sale and dividend, with today's value, nets to nothing | "How have we done?" |
| **Portfolio return** (time-weighted) | How good were the choices, whatever the timing? | Each day's change, purchases counted from the open and sales to the close, linked day to day | "Did we beat the index?" |

- A day: `(closing value + sales + dividends) ÷ (opening value + purchases) − 1`.
- **Only the time-weighted return is compared with an index.** For the money-weighted one, the fair comparison is the same
  money on the same dates in an index fund. Both are offered; they are never mixed.
- **Nothing under a year is annualised,** as the GIPS standards require.
- **Dividends match on both sides.** With dividends in the portfolio, the index is a total-return one, for which an index
  fund's adjusted price stands in and is named. Without them, a price index. A mixed comparison is not offered.
- Returns begin at the first trade, or at the opening balance valued at that day's market price. Never earlier.
- The return of today's holdings carried back, which is what Samhita shows now, stays as a separate view called **What if**.

### 7.4 Contribution

Each holding's daily share of the return, linked so that all of them add up to it exactly. The same method Samhita has now,
fed with what was actually held each day.

### 7.5 Tax

A dated table of rules, never figures scattered through the code. A sale is taxed by the rule in force on its date.

| Listed equity and equity funds, individuals | From 23 July 2024 |
|---|---|
| Held 12 months or less | 20% |
| Held longer | 12.5% above ₹1.25 lakh a year, for each person |
| Intraday | Business income, at the person's own rate |

- **Other listed funds** (gold, silver, overseas): 12 months; long at 12.5%; short at the person's own rate. **Debt-heavy funds**
  bought from April 2023 are short-term however long they are held. The class is a property of the security, confirmed by the
  owner, never read from its name.
- **Buybacks changed twice**, so there are three rules by date: before 1 October 2024; from then to 31 March 2026, taxed as a
  dividend with the cost becoming a capital loss; and from 1 April 2026, capital gains again.
- **Shares held on 31 January 2018** may take that day's highest price as their cost, within the law's limits.
- **Setting off.** A short-term loss goes against any capital gain, a long-term loss only against long-term gain. What is left is
  carried forward eight years. Example: a ₹40,000 short-term loss and a ₹2,00,000 long-term gain leave ₹1,60,000; less ₹1,25,000,
  taxed at 12.5%: ₹4,375.
- The exemption and set-off belong to a **person**, across all their accounts.
- Surcharge, cess and each person's slab are not worked out. The page says so beside the figure.

### 7.6 Risk

| Figure | Definition |
|---|---|
| Ordinary day | Standard deviation of a day's return on today's holdings, over a year, in rupees |
| Bad day | The loss exceeded one day in twenty, from the same history |
| Share of risk | Each holding's part of the portfolio's volatility; the parts add to 100% |
| Moves together | Holdings grouped by how closely their returns follow each other |
| Market falls | The worst falls of the index in ten years, replayed on today's holdings. A holding too young for one uses its sensitivity to the index, and the share estimated this way is stated |
| Days to sell | Shares ÷ 10% of an ordinary day's volume. For funds, an upper bound: their makers can redeem |

### 7.7 The next purchase

Given target weights, today's values and an amount: buy what is furthest below its target first, in whole units, never above
target, until less than one unit's price remains. It shows each order, the cost, the money left and the weights after.
Selling is never proposed by itself; when asked for, its tax is shown beside it.

---

## 8. The pages

Fifteen pages in five groups. **Every page opens on a sentence that answers its question,** then figures, then a chart, then detail.
The person, account and portfolio being looked at are chosen once, at the top, and hold on every page.

### Overview

**Today** · *What are we worth, what moved, does anything need me?*
> "The family is worth ₹X, down ₹Y today. SILVER cost the most. Two things need you."

Value by person; what each holding did, in rupees; **Needs you**, a short list with a link each: a corporate action to approve,
an account not reconciled this month, a limit passed, a lot that turns long-term within 30 days, trades older than a month.

**Holdings** · *What do we hold, and where?*
Grouped by person, account, portfolio, kind or sector. A row opens to its lots: date, shares, cost, gain, days to long-term. The
same share in three accounts is one line that opens to three.

**Security** · *What about this one?*
Price with every purchase and sale marked on it, lots, income, corporate actions, total gain and return.

### Performance

**Returns** · *Did we beat the index, and what did it?*
Both returns of 7.3, each labelled by its question; the growth of the actual book beside its benchmark; contribution; by year
and month; the What if view.

**Risk** · *What could hurt, and how much?*
A bad day in rupees, share of risk against share of value, what moves together, replayed falls, days to sell, and limits with
where they stand.

**Plan** · *What should I buy next?*
Target weights, how far each holding is from its own, an amount, and the resulting order list to download. New in Samhita, because
the evidence says it is a monthly job.

### Money

**Gains** · *What have we gained, and of what kind?*
By financial year and person; each sale opens to the lots it used. Unmatched sales stand above the total, not under it.

**Income** · *What does it pay?*
Received by month and holding; expected, where declared.

**Tax** · *Where does each person stand this year?*
Short, long, intraday; exemption used and left; losses available; lots about to turn long-term; and the accountant's file.

### Records

**Import** · **Trades** · **Corporate actions** · **Reconcile** · **Audit** — how they work is sections 9 and 10. Each opens on its state:
"Up to date to 24 December. One account is three weeks behind."

**Settings** · People, accounts, portfolios, targets, limits, benchmarks, access, backup and restore.

### States every page has

| State | What is shown |
|---|---|
| Nothing entered yet | Why it is empty, and the one page that fills it |
| Partly known | The figure for what is known, what share of the book that is, and what is missing |
| Prices late | The last saved close and its date; never called live |
| Prices out | Values from saved closes; nothing reads zero |
| Storage out | Reading goes on; saving is off, and says so |
| Being worked out | The progress card, and the page stays still |

---

## 9. The journeys

**First use.** Add a person, then an account. Choose how to begin: *I have every trade* (import them); *I have a holding statement*
(opening balance with a date); *I have the old workbook* (opening balance, dates unknown, the limits of that explained). Finish on
Today, with real figures.

**Each month.** Plan → amount → order list. Trade at the broker. Import → drop the file → preview → save. Upload the holding
statement → "Agrees: 30 of 30." Target: five minutes at the screen.

**Putting a mistake right.** Find the trade, choose Correct, change it, see what it does to holding, gain and tax, save. The old entry
stays in the trail, struck through.

**A corporate action.** Today says one is waiting. Before and after are shown, with the source. Approve or dismiss. If broker files
already contain its effect, the double count is caught here.

**Year end.** Tax → a person → the year. A checklist first: every account reconciled at 31 March, nothing unmatched, no action
waiting. Then the file, which states anything still open.

**Going back.** Settings → Restore → choose a saved state → see what would change → confirm. The present state is saved first.

---

## 10. Import

Six steps, always visible, and nothing is stored before the last.

| Step | What happens | What can stop it |
|---|---|---|
| **1 Recognise** | The heading row says which broker and report it is | Unknown layout: match its columns by hand, once; it is remembered |
| **2 Read** | Each row becomes a trade, with where it stood in the file | A row that cannot be read is listed with its number and reason |
| **3 Belong** | The client code picks the account | Unknown code: choose or add an account. Never assumed |
| **4 Match** | Names become securities, by ISIN, remembered match, then symbol | A suggestion from price waits for a yes |
| **5 Compare** | New, already here, or different from what is here | A difference waits for a choice |
| **6 Preview** | Counts, and holdings, gains and unmatched sales before and after | **Save** does nothing until all questions are answered, or their rows are set aside |

- One save per import. **Undo** removes the whole of one, leaving a cancellation in the trail.
- The original file is kept with the record, so any entry can be checked against its row.
- A row is repaired only when other cells prove it. For the shifted rows found, quantity and amount were both present and the price is their
  quotient. Every repair is listed.

First formats: Zerodha's tradebook and the other broker's Trade History Cash; then their holding statements; then dividends.
Any other broker comes through column matching.

---

## 11. Storage

**The app keeps nothing.** Streamlit Community Cloud does not promise that files survive, so the record lives in a private repository,
`samhita-data`.

```
samhita-data   (private)
 ├─ ledger.db            everything in 5.2
 ├─ imports/2026/…       the brokers' files, as received
 ├─ prices/2026.csv      closes, as traded
 └─ README.md            what this is, and how to recover without the app
```

| Question | Answer |
|---|---|
| Why one database file? | Small, needs no server, and Nivesa proves the pattern in the family. Samhita's is written afresh, sharing no code or data |
| How is it saved? | Check the rules of section 4, write a full copy, send it with the version it was based on |
| Two people save at once? | The second is refused, reloads, and is shown what changed. Nothing is overwritten |
| A save fails? | The entry stays on screen, the banner says **not saved**, with a retry and a download |
| Storage is down at the start? | The app says so. It never opens an empty book, which a later save would put over the real one |
| Backups? | Every save is a version, kept by GitHub. A monthly download is offered as well |
| Without the app? | The file opens in any SQLite reader, and a yearly export is plain CSV |
| How big? | Half a megabyte for 4,865 trades. GitHub serves files to 100 MB |
| When is this not enough? | Many people entering at once. Storage sits behind one module, so a database server can replace it |

**Saving is refused if it would break conservation, or lose entries.** A book that shrinks is a fault until the owner says otherwise.

---

## 12. Privacy and access

- `samhita-data` is private, from its first moment. The app reaches it with a key for that repository alone, held in Streamlit's secrets.
- **The code repository holds no data.** The workbook leaves it. Its past versions remain in the history, so the repository must be made
  private, or the history rewritten; the first is simpler and safer.
- **Sign-in before anything loads.** Names and totals are not on the first page. Several wrong tries wait.
- **Two kinds of access:** *owner* (everything), and *viewer* (chosen people's accounts, reading only). Checked where data is read, not by hiding
  buttons.
- PAN, bank details, phone and address found in a broker's file are not read.
- A link carries short codes, never names or amounts. Errors and logs carry neither.

---

## 13. Prices

| Need | Source | If it fails |
|---|---|---|
| Now | Samhita's four sources, as today | The last saved close, dated |
| Any past day | Our own record | Fetched once, then kept |
| Funds | AMFI's daily list | The last value, dated |
| Corporate actions | Exchange announcements, checked against Yahoo | Entered by hand |

**Prices are kept as they were traded, not adjusted.** On a past date the ledger holds the shares of that date, so they must meet the price of that
date. Yahoo rewrites old prices after each split; multiplying those by unadjusted shares would understate the past, which is an easy
error to make and a hard one to see. Yahoo's are therefore put back to their traded level, and checked against the exchange's own file.

A small job in `samhita-data`, run by GitHub each evening, saves the day's closes and looks for corporate actions while the app sleeps. The app works without it.

---

## 14. Speed and quality

| Measure | Target |
|---|---|
| Today, app awake | Under 2 seconds |
| Moving between pages | Under 1 second |
| Import of 5,000 trades to preview | Under 10 seconds |
| A save | Under 3 seconds, and it says when it is done |
| Lots for 50,000 trades | Not recomputed on opening: kept for each account, redone only where an entry changed. The draft takes about a second for 5,000 |

**Proof before release.** Section 6 is a table of tests, one row at least each, with answers worked by hand. Section 4's rules are checked on
thousands of invented ledgers. Real files never enter the repository; its tests use invented ones.

**Looks and words** follow the family's standards: the answer first, figures aligned, green and red for gain and loss alone, nothing lost on a
refresh, every page usable at 320 pixels and by keyboard.

---

## 15. From today's Samhita

| Today | Becomes |
|---|---|
| Dashboard | Today, and Holdings |
| Analytics | Returns; its present view is kept as What if |
| Position | Security |
| `Summary Report.xlsx` | An opening balance, once; afterwards an export |
| Prices, design system, address memory, exports | Kept |

Work happens on a branch, and the live app is unchanged until the owner approves each release. The first release must show **the same family value as the present
app, to the paisa,** from the same holdings and prices. Old links go to the page that replaced them. Swing is not touched; its book can be added as a portfolio if wanted.

---

## 16. Beside MProfit

Its published features, taken as a checklist of what is useful. Samhita has its own name, design and wording.

| MProfit offers | Samhita | Release |
|---|---|---|
| Shares and ETFs, FIFO, holdings | Yes | 1, 2 |
| Families, groups | People, accounts, portfolios | 1 |
| Broker files | The two in use, and any other by column matching | 2 |
| Capital gains by ITR heads | Yes | 2, 3 |
| Bonus, split, dividend, merger, demerger | Yes, approved by you | 3 |
| XIRR, income, holding period, due dates | Yes | 3 |
| Benchmarks, allocation, performance review | Yes | 4 |
| Mutual funds, fixed deposits, gold, other assets | Yes, simply | 5 |
| Bonds | A simple holding; the detail is Nivesa's work | 5 |
| Futures and options | Left out until traded: other tax, other arithmetic | — |
| Mail-in contract notes, 700+ brokers, Tally, client logins for advisers, mobile app | Left out: they serve businesses, or need servers | — |

**What Samhita adds:** every figure opens to its trades; the ledger is proved against the broker's statement; a planner for the monthly purchase; risk in rupees; and it
says what it does not know.

---

## 17. Releases

Each is complete in itself, and is not finished until its proof passes.

| Release | Delivers | Proof |
|---|---|---|
| **3.0 The record** | `samhita-data`, sign-in, people, accounts, portfolios, opening balances, manual trades, audit, backup and restore; Today, Holdings | Value equals the present app's to the paisa. A save survives a restart. A forced clash loses nothing |
| **3.1 Trades** | Import, name matching, lots, Gains, Trades, Reconcile | Both files import; again, and nothing changes. Holdings equal the broker's statement, or every difference is explained |
| **3.2 Money** | Corporate actions, Income, Tax, Security, both returns | One past year equals the broker's own tax report, or every difference is explained |
| **3.3 The institution** | Risk, limits, Returns with contribution and benchmark, Plan, the family statement | Parts sum to wholes. An order list is followed at a real purchase |
| **3.4 The whole** | Viewers, other assets, column matching, nightly job, alerts | The owner needs no other tool for a month |

**Why this order.** Nothing can be trusted without storage; no gain without lots; no return without corporate actions and income; no plan worth
following without all of these. Corporate actions follow import directly, because gains on a share that has split are wrong until they are in. Until 3.2, any
share with an action in its period shows a dash for its gain, not a wrong number.

---

## 18. What could go wrong

| Risk | How likely | Answer |
|---|---|---|
| Older trades cannot be found | High | Opening balances; "cost unknown" where even that is missing; only the affected figures wait |
| A broker changes its file | High | Recognised by headings, not positions; if unsure, it stops and asks |
| Yahoo is late, limited or gone | High | Our own price record; the exchanges' files behind it |
| Tax law changes | Certain | A dated table; a change adds a row, and past years do not move |
| A corporate action is missed | Medium | Reconciling shows it as a difference in shares |
| The access key lapses | Certain, yearly | A warning a month ahead; reading and saving say plainly when it has |
| The data repository is made public by mistake | Low, grave | Checked at every start: if it is not private, the app refuses to open |
| Streamlit changes or limits its free service | Medium | Data is outside it; the app runs on any computer with one command |
| It becomes too large to finish | Medium | Five releases, each useful if it were the last |

---

## 19. Decisions

**Settled by the owner**
- Built inside Samhita, not as a new app.
- Data in its own private repository, `samhita-data`. Nothing taken from `nivesa-data`; whatever is needed is written fresh.
- The vision comes before the build.

**Taken here, and open to change**
- One portfolio for each holding in an account (5.1). · Corporate actions are approved, not automatic (6). · An entry is cancelled, never deleted (4). ·
  Selling is never proposed unasked (7.7). · Futures and options are left out (16).

**Only the owner can answer**

| | Question | Needed for |
|---|---|---|
| 1 | Who are the people, and which accounts does each have? | 3.0 |
| 2 | Which accounts make up today's Samhita? The two files do not add up to it | 3.0 |
| 3 | Do family members sign in themselves, or does only the owner? | 3.0, as it shapes access |
| 4 | Can the trades before April 2025 be had, or a holding statement at 31 March 2025? | 3.1 |
| 5 | Does the monthly purchase follow set weights? Which? | 3.3 |

## Sources

GIPS standards, on not annualising under a year: [CFA Institute](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/overview-of-the-global-investment-performance-standards). ·
Equity rates and exemption: [Business Today](https://www.businesstoday.in/personal-finance/tax/story/capital-gain-tax-after-budget-2025-latest-ltcg-stcg-rates-on-various-assets-post-budget-2025-463274-2025-02-03). ·
Buybacks from April 2026: [Taxguru](https://taxguru.in/income-tax/buyback-taxation-shifted-dividend-capital-gains-1st-april-2026.html). ·
Gold funds: [Business Standard](https://www.business-standard.com/finance/personal-finance/gold-and-silver-surge-know-how-etfs-are-taxed-before-you-invest-in-them-125101000906_1.html). ·
Cost in mergers and demergers: [Income Tax Department, section 49](https://www.incometaxindia.gov.in/w/section-49-63). ·
Files on Streamlit Cloud: [Streamlit](https://docs.streamlit.io/develop/concepts/connections/connecting-to-data). ·
File sizes: [GitHub](https://docs.github.com/en/rest/repos/contents?apiVersion=2022-11-28). ·
MProfit: [features](https://www.mprofit.in/features/), [investors](https://mprofit.in/investors/).

**To confirm with a chartered accountant before 3.2:** the holding period of bonus and demerged shares, the treatment of overseas funds, the 2018 rule, and the
eight-year carry forward. They are written here from general knowledge; the searches made did not confirm them.
