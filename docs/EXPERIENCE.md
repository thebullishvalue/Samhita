# Samhita · Experience

Where everything stands, how one thing leads to the next, and the rules that keep it so. [PRODUCT.md](PRODUCT.md) says what Samhita does;
this says how a person moves through it. Where the two differ on layout, this one holds. Status: **stages 1 to 4 of 5 are built (4.6).** Stage 5 is design.

---

## 1. What is wrong today

Every page was opened with a full record and every control on it listed. The parts work. They were added release by release, each beside the
last, and nobody drew the whole. Seven causes explain almost everything that feels random.

| Cause | What it looks like |
|---|---|
| **1. Ten equal places** | Looking (Performance), doing (Import) and setting up (Tools) stand in one flat list. Nothing says where to begin |
| **2. One question, several pages** | *How are we doing?* is answered on Portfolio, Performance, Dashboard and Analytics. The current value is printed nine times on five pages |
| **3. Two answers that seem to disagree** | Performance gives the return on the money truly put in. Analytics carries today's holdings back through the past. One can be a gain and the other a loss, and neither page mentions the other |
| **4. One share, two pages** | Its transactions open from Portfolio. Its price chart is on Position, chosen again from a list |
| **5. The upkeep is scattered** | Import is a page, corporate actions a page, reconciling is the fifth tab of Tools, and missing purchases are a button that comes and goes |
| **6. Button first, thing second** | *Change one*, *Look at one*, *Undo an import*: press, then find in a list what was in plain sight in the table above |
| **7. Standing problems shout everywhere** | The same warning heads three pages, and names four shares *and so many more*, with no way from it to the rest |

Also found: `/portfolio`, the address of the main page, opens on *Page not found*; the chooser of whose portfolio disappears on two pages; the
older pages (Dashboard, Analytics, Position) have another heading, other cards and a moving ticker, so the app reads as two; the 24 reports sit
inside two boxes; nine tools share one row of tabs, from *Portfolios* to *My account*.

## 2. Who comes, and for what

| Who | Comes for | How often | Should take |
|---|---|---|---|
| **The keeper** (owner) | A look at the day | Daily | Seconds, on the first screen, with no click |
| | Bringing in trades | After trading | One place, one direction, an end that says *up to date* |
| | Putting right what is missing | When it arises | From the count to the cure in two clicks |
| **The keeper, or the family** | One share: what was paid, what it did | Often | One click from wherever its name stands |
| | How we are doing, against the market | Monthly | One page, one answer first |
| | Finding or correcting an entry | Now and then | Search, open, change |
| **The family** (may only read) | What is mine worth? | Now and then | The first screen, with nothing on it they cannot use |
| **The accountant** | Capital gains, dividends, for the year | Yearly | Reports, *For tax*, the year, download |
| **The keeper** | People, portfolios, access | Rarely | Out of the way, easy to find |

**The conclusion that orders everything:** reading is daily, upkeep is weekly, setting up is yearly. The app must be three things in that order,
not ten things side by side.

---

## 3. The structure

```
 READ       Overview        What do we have, what changed, what needs me?
            Holdings        What is held, and where is it concentrated?      ›  one share
            Performance     How are we doing, against what, and why?
            Transactions    What was done, and when?
            Reports         Something to keep, send or file                  ›  one report
 KEEP       Update     (5)  Is the record complete and right?
 SET UP     Settings        Whose, who may see, and how it is kept
```

**Ten places become seven**, and each is a question. Two more are reached by opening something: a share, and a report.

### 3.1 Why these, and not others

- **Performance and Analytics become one.** They answer one question by two methods. Side by side, as *Return* and *Risk*, the second can say
  plainly what it is: *today's holdings, carried back*.
- **Position disappears into the share itself.** A share is a thing one opens, not a place one goes.
- **Dashboard divides.** What changed today goes to Overview; what each holding brought, to Performance; where the money sits, to Holdings.
- **Upkeep becomes one place, in order.** MProfit's own cycle is trades, then corporate actions, then reconcile. Order matters: a bonus found
  before the trades are in is worked out on the wrong quantity. A list of pages cannot say that. Four steps can.
- **Transactions stays a place.** It is MProfit's register and the proof behind every figure.
- **Settings holds only what is set once.** Reconcile leaves it. One's own account moves to one's name, at the foot of the rail.

### 3.2 Weighed and refused

| Idea | Why not |
|---|---|
| MProfit's layout exactly: a list of portfolios at the left, menus across the top | Made for a wide screen and for firms with hundreds of clients. Its five menus hide what they hold, and on a phone neither fits. Its functions, order of work and fields are kept |
| Nivesa's layout: 23 pages under six headings | Right for a ledger of bonds, where each page is one question. Here it would keep the ten and add more. What is taken from it: headings that say what kind of place it is, no dead ends, and a notice read once |
| The list of portfolios in the rail | It stood beside seven places and read as more of them, and on a phone it was three taps away. In the header it is two, everywhere |
| Tabs across the top instead of a rail | Seven names and a count do not fit beside the header on a laptop at 125% |
| Numbered steps that lock until the last is done | Upkeep is resumed, not performed. Every step stays open; the order is advised, never forced |

---

## 4. The frame, the same on every page

```
┌─────────────┬──────────────────────────────────────────────────────────────────┐
│ SAMHITA     │ [M] Mehta family   ▾                                 ⟳  [ + Add ]│  1  header
│             │     24 Dec, close                                                │
├─────────────┼──────────────────────────────────────────────────────────────────┤
│ Overview    │ Holdings                                                         │  2  title and answer
│ Holdings    │ 10 shares, worth ₹40,75,630. The largest is 19% of it.           │
│ Performance │                                                                  │
│ Transactions│ By kind ▾                            Search   Held ▾    Export  │  3  tabs and controls
│ Reports     │ ────────────────────────────────────────────────────────────────│
│ ─────────── │                                                                  │  4  one main thing
│ Update   5  │                                                                  │
│ Settings    │                                                                  │
│ ─────────── │                                                                  │
│ Asha ▾      │                                                                  │
└─────────────┴──────────────────────────────────────────────────────────────────┘
```

1. **Header: whose, as of when, and Add.** Whose at the left, under a mark of its first letter; what can be done at the right. One band, the same on every page, going on from the name's band over the rail; it stays while the page
   moves. It does not say what the portfolio is worth: that is Overview's answer. The chooser lists the family, its groups, people, strategies and portfolios, each with its value. It
   never moves or disappears. In Settings and in *Update*, which are about the whole record, it rests, greyed, and says so.
2. **Title and answer.** The place's name, and one sentence in the record's own figures. Someone who reads only that has been told.
3. **Tabs and controls.** Tabs change the view; controls narrow it. One row. Whatever acts on a table stands on that table.
4. **One main thing.** One table or one chart. Not five panels.

**Add** is the only way in for something new, on every page, for whoever may write: *Buy or sell · Import files · Dividend · Bonus or split ·
Something else*. From a share's page it is already filled with that share.

**On a phone** the same rail is folded behind ☰ at the top left, and folds again once a place is chosen. Its button stands in the header's band, with the chooser, the day and Add: one bar.
*Tried and dropped:* a bar at the foot. It was a second navigation, with two places hidden under *More*, and it sat over the host's own badge.

### 4.1 The rules

1. **One question, one place. One figure, one place.** A page may name another's figure only to lead there.
2. **Act on the thing itself.** Open the row, or its ⋮. No button that then asks *which one?*
3. **A name is a door.** A share's name opens the share wherever it stands: a mover, a report line, a transaction, a problem.
4. **One main button on a page**, and never a second in the same colour. Deleting is never it.
5. **A problem is told where it is cured.** The full list lives in *Update*. Elsewhere, one quiet line, only where it changes the figure shown, with a
   link to the cure.
6. **Every task has an end.** It says what was done, offers Undo, and names the next step.
7. **Nothing is lost by leaving.** The portfolio, period, tab and share stand in the address. Back goes back. Old addresses lead to the new places.
8. **No dead ends.** An empty page says why, and holds the button that fills it.
9. **Only what you may do.** Someone who may only read sees no Add, no *Update*, no ⋮ that would refuse them.
10. **Say which kind of return.** *XIRR*, *over the period* or *today's holdings carried back* is written beside the figure, every time.
11. **The trade's own terms, sentence case, with plain words beneath.** *Maximum drawdown*, *Opening value*, *Top contributors*: what a statement calls them. The line
    under a term says it plainly. Buttons are verbs: *Import 312 transactions*, not *Submit*. No spaced capitals.
    One face, Inter, for words and figures alike; its figures are all of one width, so columns line up. Only the name over the rail keeps the family's lettering.
12. **Colour means one thing.** Green and red are gain and loss; blue can be pressed; amber needs you.
13. **A page's figures are one statement.** One frame, divided by hairlines, the first figure leading; not a row of coloured cards. A panel is white from head to foot,
    and grey is kept for groups and totals. Amber is the only tinted box.
14. **One thing has one name, on every page and in every report.** *Current value* is what is held at today's prices, and *Closing value* at the end of a past period. *Invested* is what the
    holdings cost. *Weight* is a holding's part of the whole. *Purchases*, *Sales* and *Dividends* are the money in and out. *Unrealised*, *Realised* and *Total gain* are never just "gain" where
    two could be meant. A table's last line is *Total*. A change in price is named after its day: *Today* only when it is today's.
15. **One frame.** A panel is whole in itself. Its name, its chart's lines and whatever narrows or acts on it stand in its head; what must be known to read it stands in its foot; nothing
    about it lies loose on the page. Every left edge is 16px in. A count carries its noun (*12 items*), and a box has no label above it when its own words say what it is (*Every share*).
    Every chart has the same dates beneath it, its scale at the right and no toolbar. A sentence said on every row is a column.
    The family puts a panel's buttons in its foot. Here only a form does: most panels are long tables, and a button beneath one is found last.

---

## 5. The places

### Overview — *what do we have, what changed, what needs me?*

| Order | Part | Leads to |
|---|---|---|
| 1 | Current value, large; today's change in rupees and per cent, beside the Nifty's | |
| 2 | Total gain since the start, and XIRR | Performance |
| 3 | **What needs you**: at most three amber lines, each with what it costs to leave and its button. Gone when there is nothing | *Update*, at that step |
| 4 | **Portfolio value**: one chart, the value of what was held beside what was invested in it, over 1, 3 or 5 years or the whole record (*MAX*). Both lines move with a purchase or a sale; the space between is the unrealised gain | |
| 5 | **Accounts**: each portfolio's value, today, gain, XIRR | Choosing one makes it the portfolio everywhere |
| 6 | **What moved today**: the five largest effects in rupees, up and down | The share |

With one portfolio chosen, *Accounts* gives way to its largest holdings. The figures and what needs attention are on the first screen, and the chart begins there. It is what the app opens on.
The chart is drawn last, as past prices are read the first time they are asked for; nothing waits for it.

### Holdings — *what is held, and where is it concentrated?*

One table, and no tabs. MProfit's six columns, unchanged, with the total at the foot, and under each value its weight. *Held · Sold out · All*, the grouping and *Download* stand in the table's own head. A row opens the share.
*Sold out* has columns of its own: when it was last sold, what it had cost, what it brought, and the realised gain. *Download* gives the list that is open.

Grouped, as MProfit's own list is, with a subtotal for each: *by kind* (single companies; broad market, sector and theme, overseas, gold and silver, and debt funds),
*by portfolio*, *by person*, or not at all. *Collapse all* leaves the groups alone, and that is the allocation.

*Tried and dropped:* a second tab, *Allocation*. It was the same holdings in a second table, so it broke the first rule of 4.1; and remarks on what stands out
are analysis, which this record does not offer.

### A share — *what did we pay, what is it worth, what did it do?*

Opened from any name. Its header says the price and all that was gained on it; then what it is worth, the gain on what is held, the gain on what was sold, dividends, and XIRR.
The three gains add up to the one in the header, and every share's to the whole on Overview. Two tabs:

| Tab | Holds |
|---|---|
| **Overview** | Its price, with our cost and every buy and sale marked on it. Then what is left of each purchase, under the portfolio that holds it: date, days held, cost, gain, value, and whether a sale now is of the short or the long term |
| **Transactions** | Its register, with the balance after each |

*Who holds it* and *Lots* were to be two things in two tabs. Purchases that stand under their portfolio answer both.
*Tried and dropped:* a tab of *Details*, with forms for the name and the price. It answered no question, and asked for a price the market gives. What identifies a share stands
on one line above its name; *Correct* mends a wrong one; *Set price* is offered only where the market has none.

### Performance — *how are we doing, against what, and why?*

| Tab | Answers | Method, as written on the page |
|---|---|---|
| **Return** | Money put in, taken out, income, gain, XIRR; the same money in the index | Your money, on its own days |
| **Attribution** | The gain by share, portfolio, person, kind or adviser | The same, divided |
| **Risk** | Falls from the peak, swings, months, beta | *Today's holdings, carried back. Not your record* |

The period is chosen once for the first two. *Save as report* carries it to Reports. Of the old Analytics' eight sections, those that answer *how far
could it fall, and how rough is it?* open the tab; the rest stand under *More measures*.

*Learnt in building it:* eight figures in a row said nothing first. **Return** opens on four, then one sum from what stood at the start to what stands now, beside the
same money in the index. **Attribution** names the best and the worst in its first sentence, and each share is a door. **Risk** says each measure in words, its trade name after it.
*Tried and dropped:* the bars and the table of indices were one thing drawn twice, so the bars stand in the table; the moving Sharpe and beta, with a *target* line, judge a manager, which
this record does not; nine windows from a week up, since a week has no risk to tell.
A price source that has missed a split makes a fall that never was: every move of over 40% in a day is asked of the record, then of the exchange, before it is counted.

### Transactions — *what was done, and when?*

Search first, then kind and period, in one row; the table is named after the days it shows. A row's ⋮ edits or deletes. *Delete these* and *Spread charges* are in the
table's head, under *The 312 you may change*, and act on exactly those.

### Reports — *something to keep, send or file*

**Two steps, not two boxes.** First the library, on one page, by purpose; then the report.

| Shelf | Reports |
|---|---|
| **For tax** (8) | Capital gains summary · ITR format · Schedule 112A · Unrealised capital gains · ClearTax · Winman · Income summary · Income, detailed |
| **For review** (8) | Performance review · Performance snapshot · Multi-period returns · Multi-period, detailed · XIRR · Profit and loss · Transaction-wise returns · Historical valuation |
| **For the record** (8) | Portfolio summary · Holding period · Stock in trade · Transactions · Stock register · Closing balance · Contract notes · Contract note charges |

Above them, *Used lately*, which is the report log, and saved settings. A report opens with its choices in one row, the table, and one **Download**: Excel, PDF,
CSV, or one of each for every portfolio.

*Learnt in building it:* the shelves need no search box, for all 24 fit one screen, each with a line on what it tells. A report's table is the app's own: it is searched and
sorted, a share in it opens, and on a phone one figure stays beside each name and the line opens for the rest.

### Update — *is the record complete and right?*

```
  Trades                Corporate actions        Check with broker        Unresolved
  In up to 22 Dec       3 to approve             Matched on 12 Dec        2 to settle
```

| Section | Does | Says when done |
|---|---|---|
| **Trades** | Drop files; preview; import. Earlier imports below, each with *Undo* in its row | *312 came in* |
| **Corporate actions** | Finds dividends, bonuses and splits for what was held; approve all or leave some out; by hand | *3 added* |
| **Check with broker** | The broker's holdings beside ours; only what differs is shown, each with its likely cause | *All 14 agree*, or *2 to settle* |
| **Unresolved** | Everything the record cannot decide alone, one line each, with its own button | *Nothing to resolve. The record is up to date* |

**Unresolved** gathers what is now spread over five notices: a sale with no purchase; more sold than held; no symbol; no price; two names for one
share; an amount far from quantity × price. What each line costs to leave stands in its own column, *Left out of gains*, with the sum above; its button opens the form already filled.
The number on *Update* in the rail is what waits in *Corporate actions* and *Unresolved*, and nothing else.

*Changed by the owner:* these are sections, open in any order, not numbered steps. Each says where it stands; none says *Next*. Where this page says *step*, read *section*.

*Learnt in building it:* the app looks up corporate actions itself, so there is no *Find*, only what waits. *Up to date* must be reachable, so what a person leaves out, says does
not apply, or says is right is remembered and not asked again. Many short sales on one day have one cause, and are said to; which one the record cannot tell, so none is claimed. No section sends to the next: the four stand side by side. A day is never suggested where it decides tax.

### Settings — *whose, who may see, and how it is kept*

| Group | Holds |
|---|---|
| **Portfolios** | Families, portfolios, groups, strategies and goals, benchmarks, advisers. One table each; open a row to change it |
| **Brokers** | The accounts kept on the portfolios' forms, seen by broker, with how far each is in; nothing is entered here. File templates: how each broker's file is read |
| **People** | Who may see and do what |
| **Reports** | The name and address printed on them |
| **The record** | History of changes, a copy to keep, earlier versions |

**Your name**, at the foot of the rail: password, Paper or Slate, sign out.

*Learnt in building it:* what a portfolio is set beside, who advised on it and which groups it is in are asked in its own form, not in a form of each. What a thing leads to next is opened by itself: a new goal asks what belongs to it.
Those who may not change a line see it plain, and its ⋮ still leads to its holdings.

---

## 6. The flows

Clicks are counted from the first screen after sign-in, typing and choosing files left out.

| Flow | Today | New |
|---|---|---|
| **Morning look**: value, today, what moved, against the Nifty | 2 pages: Portfolio, then Dashboard | 0 clicks |
| **One share**: cost, price chart, transactions | 2 pages; found twice | 1 click |
| **After trading**: trades, actions, check | 3 pages, one of them a tab in Tools | 1 place, four sections |
| **Settle a sale with no purchase** | A button, then a box with every such sale in it | Overview › *Resolve* |
| **Rename a portfolio** | Tools › Change one › choose › change | Settings › the row › change |
| **Capital gains for the accountant** | Reports › kind › report › period › one of three buttons | Reports › the report › Download |

**First day.** Sign in → an empty Overview with one button, *Import your transactions* → drop the files; each becomes a portfolio, named there → *312 came
in* → approve → Overview, filled. Nothing need be visited in Settings first.

**After trading.** Add › *Import files*, or enter the note → *Corporate actions* → *Check with broker* → *Up to date*. Leaving half way is safe: each section says where it stands.

**A figure looks wrong.** Any figure → its share → *Transactions* → the line's ⋮ → *Edit* → *Saved · Undo* → back where it began.

**Someone new.** Settings › People › *Add someone* → what they may see → a code to pass on. They sign in to an Overview of what is theirs alone.

---

## 7. Where everything goes

Nothing is lost. Every page, tab and button of 3.3.3, and its place.

| Today | New place |
|---|---|
| **Portfolio** · value, today | Overview |
| · realised gain, dividends, XIRR | Performance › Return; XIRR and total gain also on Overview |
| · holdings table and its menu | Holdings |
| · Show sold out | Holdings, in its box |
| · Buy or sell · Other transaction · Import | Add |
| · Corporate actions · Enter missing purchases | *Update* |
| · All transactions | The rail |
| · a holding: figures, register, Set price | The share: header, Transactions; the price only where the market gives none |
| **Transactions** · table, kind, period | Transactions |
| · Delete many · Transfer charges | Transactions, under the table: what is done to all the lines shown |
| **Import** · files, preview, columns, names, symbols | *Update* › Trades |
| · Imports, Undo it | *Update* › Trades, in the row |
| · Join two names | *Update* › Unresolved |
| **Corporate actions** · From the exchange · By hand · Added earlier | *Update* › Corporate actions |
| **Reports** · 24 reports, their choices | Reports |
| · Saved settings · Report log | Reports, *Used lately*; the report's own menu |
| · Excel, PDF, CSV, Batch | Download |
| **Performance** · figures, indices | Performance › Return |
| · By share, portfolio, person, kind, adviser | Performance › Attribution |
| · Make it a report | *Save as report* |
| **Dashboard** · Today, In short, the index's day | Overview |
| · Best and worst, attribution | Performance, by share; its own tab in stage 4 |
| · Composition, concentration | Holdings, grouped |
| · Win rate, distribution, HHI, Gini, Lorenz curve | Go. They describe a list of trades, not a family's money |
| · Holdings table and export | Holdings |
| · The moving ticker | Goes. *What moved today* says it, and stands still |
| **Analytics** · all eight sections | Performance › Risk; the less asked for under *More measures* |
| **Position** | The share › Overview |
| **Tools** · Portfolios, Strategies, Advisers, Benchmarks | Settings › Portfolios |
| · Reconcile | *Update* › Check with broker |
| · Users | Settings › People |
| · Reports' heading | Settings › Reports |
| · History, copy, versions | Settings › The record |
| · My account | Your name |
| **Rail** · family and portfolios | Header chooser |
| · Sensex, Nifty | Overview, beside today's change |
| · Refresh prices | ⟳ in the header, beside Add |
| · Appearance | Your name |

**Old addresses:** `/portfolio`, `/dashboard` → `/overview` · `/position` → the share · `/analytics` → `/performance`, Risk · `/import`, `/actions` → `/update` · `/tools` →
`/settings`.

---

## 8. Building it

Nothing beneath changes: no calculation, record or right. Each stage can be released by itself, and the app is whole after each.

| Stage | Builds | Proven when |
|---|---|---|
| **1. The frame** (done, 4.0) | Rail in three parts, header with chooser and Add, addresses, old links | Every present page works inside it; every old address lands; Back returns to what was open |
| **2. Overview, Holdings, the share** (done, 4.4) | The two read most, and the share's page | Portfolio, Dashboard and Position can be removed, and every figure on them is found |
| **3. Update** (done, 4.5) | Four sections | A month of trades goes from file to *up to date* without leaving it |
| **4. Performance and Reports** (done, 4.6) | Three tabs; the library | Analytics can be removed; every report is two clicks away |
| **5. Settings and words** | Rows that open; every label, empty page and message read again | No button left that asks *which one?* |

**Checked on the Streamlit version in use** (1.51), with a small trial: an address for every place, the main one included; old addresses leading on; a rail in
parts with a count; the chooser in the header; the folded rail on a phone. One limit was found: when Back crosses from one page to another, the page
does not hear which share was open, though the address shows it. The app remembers the last view of each place, so Back opens it. Streamlit also adds an empty step at each change of page; it is held back (`frame.turn`).

**New to the record:** the day of the last check with the broker. Everything else shown is there already.

**Measured at the end of each stage:** the flows in section 6, walked in a browser at desktop and phone width by an owner and by someone who may only read,
counting clicks; and each figure compared with the page it came from.

## 9. Decided by the owner

All three as proposed, on 26 December 2026.

1. **The list of portfolios moves from the rail to the header.** MProfit keeps it at the left. This costs one click more on a computer, and saves one on a phone.
2. **The moving ticker goes.** It is a mark of the sister apps.
3. **Small spaced capitals leave the buttons**, for plain words. The sister apps keep them.

*Drawn from: every page of 3.3.3 with a full record; MProfit's own layout and order of work ([PRODUCT.md](PRODUCT.md), sections 4 to 11); Nivesa's rules for its pages;
[Sharesight](https://help.sharesight.com/show_portfolio), which keeps corporate actions as tasks apart from its reading pages; and
[Addepar's portal guide](https://info.addepar.com/rs/232-KUI-215/images/addepar-portal-quick-start-guide.pdf), which opens on one overview and leads from it to detail.*
