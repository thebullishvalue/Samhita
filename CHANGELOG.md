# Changelog

All notable changes to **Samhita** are documented in this file.

The format is based on [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html).

---

## [v5.9.1] - 2026-12-31
### Fixed
- **The calendar's empty squares are empty again.** The days before the 1st and after the month's last were each drawn in a
  blue box, from 29 December. Only the highlighted day has a ring now.

## [v5.9.0] - 2026-12-30
### Changed
- **The app opens in Slate.** It is the default in every app of the family, first on the switch, and what the browser draws before the page.
  Paper is one press away and stays chosen in the browser that chose it.
- **The look an earlier version kept is not used.** The old default was written down for everyone, chosen or not, and
  would have hidden the new one. Whoever wants Paper chooses it once more.

### Fixed
- **A number box's − and + are seen in both looks when they are off,** at the end of the box's range. They took their
  colour from the browser's own theme and were lost on the look that theme is not. A heatmap's ticks and
  the loading ring took theirs there too.

## [v5.8.0] - 2026-12-29
### Changed
- **A page changes in one cut.** Each change went through an empty screen, with the footer thrown up it and the parts of the new page
  arriving one by one; the appearance changed in as many stages. Now the old picture stays until the new one is drawn,
  then gives way to it. Nothing fades or slides.
- **The ledger's places too.** A step from one to another was up to eight pictures, one of them nearly empty. It is one.
- **The menu marks a page at the press,** not when the server answers.
- **Nothing is washed out while it works.** A slow press faded the page to a third and back. It stays as it is; work past half a second
  is said by one still line at the top edge.
- **The first picture is light.** The app opened white, then black, then light.
- **A chart costs the browser far less to draw.** Some of the stylesheet's rules made it re-read the whole page for every label.
  They are written another way and look the same.
- **The appearance is changed by one drawing of the page.** Each press drew it twice, first in the old colours.
- **Less is sent.** The stylesheet goes without its notes, near half of it, and what the server sends is compressed.
### Fixed
- **A number being typed is not covered** by "Press Enter to submit form".

## [v5.7.1] - 2026-12-29
### Changed
- **The band at the top shows more than one thing.** Beside the portfolio's value it now gives the total return.
  On a phone they stand on two short lines; a warning about the data takes the second.
- **The summary bar of the portfolio-file pages gives the total return** as well.
### Fixed
- **The footer stays in one place.** It stood wherever the page ended, so on a short page it was part way up the screen. It now
  rests at the bottom of the screen there, and at the end of a longer page.

## [v5.7.0] - 2026-12-29
### Added
- **The band at the top says where you are.** On the portfolio-file pages, with the sidebar folded, it was empty. It gives the page's name, and once the
  summary bar has scrolled away it shows the portfolio's value, its move and whether prices are live,
  with a button back to the top. On a phone it keeps to what fits; a warning goes first.

## [v5.6.1] - 2026-12-29
### Fixed
- **The name at the top of the sidebar has one shape in every app of the family:** the name, then one line under it. That
  line was in wide capitals, broke in two on most sidebars, and came within 5px of the « button. It now gives the
  name in its own script and what the app is; on a tablet's narrow sidebar, the script alone.
- **The « is in the middle of its button.**

## [v5.6.0] - 2026-12-29
A pass over every page, form and message, to the family's standards.
### Fixed
- **Before the market opened, some prices were taken for today's.** From 9:00 to 9:15 the exchange tries out its opening
  prices, and Yahoo passes some on. Two such prices were enough to head the page with today's date and "close", and to leave
  every other holding without its move. Until 9:15 the last close stands, in the charts too.
- **On Python 3.11 the app did not start**, though the README names it. Five lines needed 3.12.
- **A share's price chart** had an empty month at each end.
- **Risk**: a loss too small to show is no longer "−0.00", and *Never below its peak* is said of the peak, as it was measured.
- **Performance**: the gain is told as a share of the opening value and purchases, where there was an opening value; it said
  purchases alone. *Under a year: absolute* is no longer cut, and the kinds of file in the upload box are not cut on a phone.
- **A page that fails** says so plainly and is told in the log. On the pages of the workbook it showed the program's own error.
### Changed
- **Counts carry their nouns, and one is not many**: *9 shares gained and 6 lost*, *1 line for an NCD, a deposit or the like*,
  *1 fall of 5% or more*.
- **Nothing stands loose on Update.** *Add all* and *None of these apply* are in the head of their panel; entering an action by
  hand is a panel of its own, with what is still needed in its foot; what must be known before an import or a check stands in
  notices with a title.
- **While something is read**, the words are in the page's own type, not in capitals.
- **The pages of the workbook** have the words, the page list, the notes on each card and the touch handling that Swing had:
  *In Profit*, *Days Up*, *Weight and Return*, *since purchase*; *Today* is *Last Session* when it was not today; one tap reads
  a chart and the page moves under a finger.
- **When the private store does not answer**, the message says what to do.

## [v5.5.2] - 2026-12-28
### Fixed
- **The log keeps to those who use the app.** Streamlit runs the app by itself every few minutes to see that it works, and
  each time read as a new visitor. The check is now said once, under the session `self`, and again only when its answer
  changes.

## [v5.5.1] - 2026-12-28
### Fixed
- **Settings on a phone: the fifth tab was cut in half** at the edge, even when it was the open one. All five fit now, and it is called *Record*.
- **Forms opened with the keyboard on a button**, at times on *Delete* or *Undo*, so that Enter pressed it. A form now opens on itself, and Tab goes to its first field.
- **Reports wider than the page** were squeezed as well as scrolled, and figures all but touched the next column's dates. They have room again.
- **Monthly returns on a phone** opened on January, with the newest months and the year out of sight. The year stays in view, and late in a year the newest months come first.
- **On a tablet** the third shelf of Reports left a hole beside it, the choices on Performance and Transactions took two lines, and the sections of Update were of unequal height.
- **Dates and quantities no longer break** over two lines ("28 Dec" and "2026").
- **Signing in with nothing filled in** said the password was not right. It says what is missing, and is not counted as a wrong try.
- **On a phone** the menus of a line, and the two buttons at the ends of the header, are large enough for a thumb; the sentences under *Unresolved* no longer run to the panel's edge.
- **A choice not made yet** was as dark as one that was made.
### Changed
- **Buttons say what they do.** *All 120 shown* is *Change these 120*, *Look through another time* is *Look up other dates*, *Take it out again* is *Undo this import*, *Beside* is *Compare with*, and *With what was sold out* is *Include what was sold out*. *Buy or sell* opens a form of that name, not *Contract note*.
- **Save is always there to press**, and says what is missing. In four forms it was grey without a reason.
- **Said once:** a report no longer names the portfolio that the header names, an empty one no longer repeats its own title, and *Items to resolve* no longer repeats the count above it.
- **Resolve** stands beside the sentence it belongs to.

## [v5.5.0] - 2026-12-28
### Added
- **The terminal says what was done with the app**, one line for each thing, always in the same columns: time, session, page,
  event, result, time taken, facts. Sign-ins, pages, saves and refusals, prices and how they were got, downloads and
  failures. A click that changes nothing adds no line, and nothing private is written: no share, client, email or amount. The
  log had named shares that found no price.
### Fixed
- Export Holdings gave its file a type no program knows. It is an Excel file's now.

## [v5.4.9] - 2026-12-28
### Fixed
- **A share the broker calls by another name was counted twice.** Where the record has one name, the broker's file another, and no list has the old one, trades already here were offered as new. Now the trades themselves tell: the same quantity for the same amount on the same days is the same share. Each is said in the file's panel with a tick that can be taken off, and the name is kept for the next file.
- **Where that has already happened, Unresolved says so**, with the two names, the number of days, and how to put it right.
- **A file that needs an answer no longer holds back the others.** Those that are ready can be imported, and it stays on the page.
- **Orders not carried out** are named as that. They were listed as lines to be entered by hand.
### Changed
- **A file with nothing new says "nothing new"**, and no longer warns of sales with no purchase. The tick that counts trades again stands under *See the lines*, away from the import button.
- **The portfolio comes first** in a file's panel, before what is in the file.

## [v5.4.8] - 2026-12-28
### Fixed
- **The first pages after an update were slow**: every price, past close and list of shares was thrown away and read again, since 5.4.4. They are kept now; only what the old version had worked out itself is let go.

## [v5.4.7] - 2026-12-28
### Fixed
- **A tab signed in without "Stay signed in" could cut short a sign-in made with it.** Left open and used again after half an hour, it put its half day in the place of the browser's 30 days, and one was signed out again. A renewal now never shortens a sign-in.

## [v5.4.6] - 2026-12-28
### Fixed
- **A tab left open could undo a sign-out made in another tab**: used again after half an hour, it wrote its sign-in back to the browser. Where someone else had signed in since, it took that person's place. A tab now renews only its own user's sign-in, and only while that is there.

## [v5.4.5] - 2026-12-28
### Fixed
- **A save made in the very moment of an update could go unseen until the next one.** It was stored, but the updated app had already read the record. The old record is now closed, after any save under way, before the new one is opened; a save that comes later is refused, and says so.
- Without "Stay signed in" ticked, the half day is counted from the last use, not from signing in: someone at work all day is not signed out.
- An update no longer drops the latest downloads from *Used lately* in Reports.

## [v5.4.4] - 2026-12-28
### Fixed
- **You were signed out whenever the connection dropped**: a phone put aside, a refresh, an update. Without "Stay signed in" ticked, nothing was kept in the browser. A sign-in now lasts until the browser is closed, for half a day at most; with it ticked, 30 days as before.
- "Stay signed in" was not always kept, Safari could drop it after a week, and changing your own password ended it.
- **An update while the app was open filled the log with errors** (`KeyError: 'ui.components'`, `module is None`, `'NoneType' object has no attribute '__dict__'`). Pages now load one at a time, and start again if the files changed under them.
- **After an update that changed how the record is kept, pages could fail until the app was rebooted** ("no such table"). The record is opened afresh by the new version.

## [v5.4.3] - 2026-12-27
### Added
- **Holding statements in other words are read too**: Net Quantity, Total Qty, Free Qty with Pledged Qty, Units, No. of Shares and the like. The page says which column was taken. Where two could be meant, it does not guess.

### Fixed
- **Two brokers' like trades, in files without trade numbers, were taken for one.** The same share, day, price and quantity at each of two brokers: the second was left out without a word, and could lead to another being counted twice.
- A trade book given to *Check with broker* was added up as if it were a list of what is held. It is now refused, and sent to *Trades*.

## [v5.4.2] - 2026-12-27
### Added
- *Leave it as it was read*, when you open the columns of a changed file and find nothing to correct.
- A file with no client code in it says so.

### Fixed
- **What was chosen for one file could pass to another.** With several files up, taking one out moved its portfolio, and its ticks, to the next. They now belong to the file.
- **Undoing an import that went to the wrong portfolio** left the client code with that portfolio when it had another broker's trades, and the file was sent there again. A code learnt from files now goes with the last of them.
- **The client code beside its label decides.** Another registered code above the heading, such as a branch's, could be taken in its place. Where each line names the client, the lines decide.
- **A list of orders** was read as trades, those rejected or cancelled too. It is now asked about, and orders not carried out are left aside.
- Dates with the month first and a short year (05/20/25) were read the wrong way round, or not at all.
- A share that stands in one file under its old symbol and its new, and is no longer listed, became two shares. It is one.
- In files of a broker you added, a day's trades at the second exchange could be taken for those of the first.

## [v5.4.1] - 2026-12-27
### Added
- **A broker may change its file and it is still read.** Columns renamed, moved, added or left out, another way of writing dates and numbers, a longer top, CSV for Excel, a web page saved as .xls: each is told by its heading and by what stands under it. The page says what changed. Where a column cannot be told for certain it asks, and never guesses.
- **Checks on what was read.** Quantity and price the wrong way round are refused. Amounts that are not quantity × price, and trades dated on many Saturdays and Sundays, are pointed out before importing.
- **Files of several families** may be brought in together; each goes to its own portfolio.
- A portfolio's form, and *Settings, Brokers*, say up to which day trades have come from each account.

### Changed
- **One place for broker accounts: the portfolio's form.** *Settings, Brokers* shows the same accounts by broker, with the portfolios that have none yet, and opens that form. It had a form of its own before.
- **A registered client code decides.** Its file goes to that portfolio and to no other; before, another could be chosen after a warning. The same holds for holding statements.
- "Religare" and "Religare Broking Ltd" are one broker.

### Fixed
- **Trades could count twice when a broker's file changed.** A file without trade numbers, or with them written otherwise, brought in before or after the usual one, was taken for new trades. They are now compared by day and quantity within the same account.
- Two brokers' trades alike in day and quantity were taken for one. They are now two.
- Dates with the month first were read with day and month the wrong way round.
- Trade numbers that Excel had rounded (2.1E+08) made different trades look the same.
- A web page saved as .xls stopped the import page.

## [v5.4.0] - 2026-12-27
### Added
- **Settings, Brokers: broker accounts.** Each has its broker, its client code and its portfolio. A portfolio may have accounts with several brokers, entered there or on its own form. It had one broker before, and no code.
- **A trade book finds its portfolio by its client code**, read above the heading, in the lines or in the file's name. A code not met before is kept with the portfolio chosen; one that is another portfolio's is warned of.
- **File templates**, listed by broker, with where each has the client code and when it was last brought in. Matching the columns of a new broker's file now asks for the broker, and keeps the template. Yours can be renamed or forgotten.
- **Check with broker** finds the portfolio by the client code too, and counts the statements of two brokers together for a portfolio that has both.
- A contract note opens on the portfolio's own broker, when it has one.

### Changed
- What was remembered of clients and brokers is carried over. Undoing an import no longer forgets an account that was entered by hand.

### Fixed
- A file with several clients' trades was read as one client's. It is now refused, and the clients are named.
- A holding statement with only a symbol and a quantity was refused, though the page said that is enough.

## [v5.3.0] - 2026-12-27
### Added
- **Religare's trade book** is known by its name, and its trades carry the broker. It was read before as *Trade History Cash*.
- **The portfolio is suggested by the trades.** When most of a file's trades are in one portfolio already, that one is chosen, and the page says why.
- **A warning when a file goes to the wrong portfolio**: how many of its trades another portfolio has already, on the same days and for the same amounts.
- **Perhaps entered twice**, under *Unresolved*: a purchase, sale or dividend that stands in one portfolio more than once, alike to the paisa. Delete one, or say that it is right.

### Fixed
- The import said *0 already here* above a line that said hundreds were. It now counts those that came from another file or by hand.
- A broker's ledger of money asked for its columns to be matched, and could never be read. The page now says what it is, and to bring the trade book.

## [v5.2.12] - 2026-12-27
### Fixed
- A move whose other portfolio is locked was refused with *This portfolio is locked*, in one that was not. The locked one is now named.

## [v5.2.11] - 2026-12-27
### Fixed
- Shares moved to another portfolio and back on one day could be given the wrong cost. What comes back now follows what went.
- One purchase that had moved in several pieces showed as several alike. A move now carries it as one.

## [v5.2.10] - 2026-12-27
### Fixed
- **What shares moved to another portfolio cost, and when they were bought, follows the portfolio they left.** Both were fixed on the day of entry, so an older purchase or sale entered later, or one
  mended, left the wrong cost in both places. They are now worked out from the record each time it is read. What was entered before comes right by itself, in a locked portfolio too.
- Where the purchase is missing, the cost entered with the move still stands. A portfolio deleted leaves the others with the cost known on that day.

## [v5.2.9] - 2026-12-27
### Fixed
- **Shares moved to another portfolio on a day they were also traded.** The move was worked out before that day's trades: shares bought and moved on one day stood in both portfolios, and shares sold and
  moved on one day gave the sale the wrong purchase, so the wrong gain. The move now follows the trades. What was entered so before comes right by itself.
- A merger or demerger dated the day the share was bought was taken, and did nothing. It is now refused, with the reason; and a split, call or return of capital of such a day is asked about.
- One dated the day the share was sold was refused; it is now taken, for what was held as that day began.
- The warnings, and *Unresolved*, called shares moved out or written off *sold*. They say what they were.

## [v5.2.8] - 2026-12-27
### Added
- *Edit transaction* asks about a bonus, split, dividend or other event moved to a day its share was not held, as a new one is asked about.
- *Delete*, *Edit* and *Undo* tell when a purchase taken away would leave a bonus on nothing: *shares that cost nothing*.

## [v5.2.7] - 2026-12-27
### Added
- **What a change would do to sales already recorded is said before it is made.** A purchase deleted, made smaller or moved past its sale left the sale with no purchase behind it, and out of the gains,
  without a word. *Delete*, and *Undo* of a file or of corporate actions, now name the sales they would leave so; *Edit transaction* too, with *Save anyway*; and so does a sale, buyback, transfer, merger or write-off entered of a day before one.

## [v5.2.6] - 2026-12-27
### Added
- **A bonus, split, dividend or other event on a share not held that day is asked about before it is saved**, as a sale of too many is: *Check the share and the date*, and *Save anyway*. A bonus with
  the wrong share or day made shares that cost nothing, and a split of before the purchase was saved and did nothing. So for a buyback of more than was held.
### Fixed
- *Only 0 were held on that day*: *None were held on that day*.

## [v5.2.5] - 2026-12-27
### Fixed
- **No form answers for you.** What had an answer in it before it was asked, and could be saved unread, now asks:
  - *Transfer to another portfolio* began with the first of the others in *To*;
  - *Split* began at 5 for 1;
  - *Any other* transaction began as an *IPO allotment*;
  - a new strategy, goal or group went to the first family, where there are more. It takes the one on screen, or asks.

## [v5.2.4] - 2026-12-27
### Fixed
- **A contract note's *Sell*, pressed twice, was entered as a purchase.** No side was marked, and the line counted as *Buy*. A pressed side now stays, until the other is pressed.
- In the same way *Admin* became *User* when a user was added or changed, *Goal* became *Strategy*, and *First time here* went back to the sign-in form.
- A test now keeps any such button from being added without this.

## [v5.2.3] - 2026-12-27
### Fixed
- **Back from *Sold out* or *All* returns to the list before it**, as Back from a tab does. It left Holdings altogether.
- **Pressing a marked button again keeps it, everywhere.** The period of *Portfolio value* lost its mark; *Attribution* by sector went back to shares; so did the funds of a tax report.
- **What is seen of a closed portfolio changes no other.** Opening one made *MAX* the period of every portfolio opened after it.
- A table being searched named the total of every row *Total* under the few it found: *Total of all 40*.
### Changed
- The period chosen for *Portfolio value* is kept while other pages are open, like the other choices.

## [v5.2.2] - 2026-12-27
### Fixed
- **Holdings, *Sold out*, stays open** when it is pressed again, and when the page is reloaded or its address is kept: `?show=sold-out`. Both went back to *Held*.
- **Sold on is the day of the sale.** A bonus or a return of capital entered after it moved the day. A write-off, a buyback, a merger and a transfer are each called by their name, in the file too.
- A portfolio that has sold everything opens on what it sold. It opened on an empty table, and its *Portfolio value* on a line at zero: it now shows the time shares
  were held.
- *12 shares sold out* read as a number of shares, not of companies: *12 holdings sold out*.

## [v5.2.1] - 2026-12-27
### Changed
- **Holdings, *Sold out*, tells what each share did.** When it was last sold, what the shares sold had cost, what they brought and the gain, the last to go first, with a total. It was a list of
  dashes. What was sold without a matching purchase is shown, and left out of the gain. Under *All* it is a table of its own beneath what is held.
- *Download* gives the list that is open. With *Sold out* open it still gave what is held.
- The list chosen is kept while a share is opened and closed again.
- What an imported file holds is shown in the app's own table. It was in the lettering of an older version.
### Fixed
- An index that lost was given a speck of a bar in *Benchmark comparison*. It has none.
- *4 with no price* did not say four of what: *4 holdings*.
- A tapped tab stayed shaded on a phone, and *Download* stood taller than the buttons beside it.

## [v5.2.0] - 2026-12-27
### Changed
- **Every panel is whole in itself.** Its name, its chart's lines and its buttons stand in its head, and what must be known to read it in its foot. Buttons stood beneath long tables, and notes lay loose
  between the panels.
- **All charts are drawn alike.** The lines are named beside the title instead of far to the right, the dates read the same way beneath each, the upright rules are gone, and so is the toolbar.
  The plot begins at the panel's own left edge. *All* is *MAX*, as on a share's page.
- **Overview.** The box of what needs you is one line with its button. The day's change has room for Sensex and Nifty beside it, and the four figures stand on one line.
- **Holdings.** *Held · Sold out · All*, the grouping and *Download* are the head of the table. On a phone the gain stands under each value; the weight is in the opened row.
- **Transactions and reports** are headed by the days they show, and boxes that explain themselves have lost their labels.
- **Update.** The four sections are one strip. What a sale without a purchase leaves out of the gains is a column with its sum, not a sentence on every row. The files are dropped inside the panel they
  belong to.
- **Settings.** Each *Add* stands in the head of its own table.
- **An empty page** holds its buttons in the same frame as its words, and on an upright tablet Overview shows every column of its tables.
- Counts say what they count: *12 items*, *3 files*, *8 purchases*. Panels side by side end together, and every table begins and ends 16px in, on a phone too.

## [v5.1.0] - 2026-12-27
### Added
- **Portfolio value on Overview: one chart over 1, 3 or 5 years, or all.** What was held on each day at that day's closing price, beside what was invested in it; the space between the lines is the
  unrealised gain. A year is drawn by week ends and more by month ends. It ends on the very figures at the head of the page. The past prices are read once, after the rest of the page is up. A day the
  exchange does not answer for is a gap, not a zero, and what has no price stands at cost and is named.
### Changed
- **One thing has one name on every page and in every report.** *Cost* and *Invested* are *Invested*; *Net worth* at the foot of Holdings is *Total*; *Income* is *Dividends*; *Put in* and *Taken out* are
  *Purchases* and *Sales*; *Of the whole* is *Weight*. *Closing value* is said only of a period that has ended.
- *Needs your entry*, *Added earlier*, *Differences*, *Purchases still held*, *People and access*, *Report letterhead* and *Versions* replace headings in home-made words.
- *Performance* calls its yearly return XIRR, as Overview does.
### Fixed
- Holdings and a share's page said *Today* over a change that was of an earlier day. They name the day, as Overview does; so does the Excel file.
- Overview stopped with an error when the source of Sensex and Nifty did not answer. Now they are left out, and the rest is shown.
- In market hours the prices of a page left open are read again by themselves, on Overview, Holdings and Performance, and never while a form is open. They had not been since 3.1.
- The header gave today's date when no prices could be read. It says *No prices*.
- The amount in *Needs attention* and the one in Performance differed by what is in a locked portfolio, and neither said so. Overview now gives that part too.

## [v5.0.1] - 2026-12-27
### Changed
- In the menu only the open page's name is in the heavier weight. All were, so colour alone told which was open.

## [v5.0.0] - 2026-12-27
### Changed
- **One typeface.** Figures stood in a programmer's typeface beside words in another, on every row. All of it is Inter now, with figures of one width, so columns still line up. The
  heads of columns are in sentence case, not in small spaced capitals.
- **The figures at the head of a page are one statement**, divided by hairlines, with the first leading. They were four cards of equal weight, each with a coloured edge.
- **Panels are white from head to foot.** Grey is kept for groups and totals, and the one tinted box is what needs attention. Text in a table lines up with its panel's title.
- **Buttons and fields in a row have one height and one corner.** They had seven heights and four corners.
- **The trade's own terms, with plain words beneath:** *Top contributors* and *Top detractors*, *Attribution*, *Change in value* from *Opening value* to *Current value*, *Benchmark
  comparison*, *Maximum drawdown*, *Volatility*, *Beta*, *Value at risk*, *Sharpe ratio*, *Import history*. *To settle* is *Unresolved*, as settling means something else in shares.
- *Overview*'s first sentence no longer repeats the figures under it. The foot of a page has the version, and not the second it was drawn.
### Fixed
- Addresses kept from before, with `tab=to-settle` or `tab=what-brought-it`, open the same tab under its new name.

## [v4.9.1] - 2026-12-27
### Changed
- **Whose portfolio it is has a mark: its first letter.** A change of portfolio is seen before it is read. *Update* and *Settings*, which are about every portfolio, have four squares.
- In the header, whose stands at the left and what can be done at the right: the prices again, and Add. On a phone Add is its sign alone.
- The lists that open from the header and elsewhere stand closer, and the amounts in them are level with the names.

## [v4.9.0] - 2026-12-27
### Changed
- **The header is one band, the same on every page.** It goes on from the name's band at the top of the menu: as high, on the same ground, with one line under both. At its left stands whose portfolio and, under the name, the day of its prices, as one button; beside it the prices are read again; at its right is Add. It stays in sight while the page moves.
- **On a phone the menu button, whose, the day and Add stand in that one bar.** They took three rows, one of them empty but for the menu button.
- The empty strip over every page on a wide screen is gone. A name too long for the bar ends in dots there; the list has it whole.

## [v4.8.12] - 2026-12-27
### Fixed
- The name at the top of the menu stands as in the rest of the family: the Sanskrit, its dot and the line run on, with the family's letters, and the « is back in its place.

## [v4.8.11] - 2026-12-27
### Changed
- The line under the name says what Samhita is: **Investment Ledger**. It said "Portfolio", which in the app is one person's account.

## [v4.8.10] - 2026-12-27
### Fixed
- On a tablet the menu's « folds it at the first tap. It was hidden until the menu was touched, so the first tap did nothing.

## [v4.8.9] - 2026-12-27
### Fixed
- **On a phone the menu button has a bar of its own.** It floated over the page with nothing behind it, and lay on whatever was scrolled under it. The same on a wide screen when the menu is folded away.

## [v4.8.8] - 2026-12-27
### Fixed
- Under a heading that opens, every row stands further in than the heading. On a phone, *To settle* had its shares to the left of theirs; on a wide screen the holdings of one portfolio, Settings and *To settle* stood level with it.
### Changed
- A share's chart: touching a bar tells the money too, which is what its height shows. In a week's window a trade is a bar and no longer a slab, bars are wider in the longer ones, days are written "19 Dec" as everywhere else, and the heading no longer repeats what the strip says of itself.

## [v4.8.7] - 2026-12-27
### Fixed
- **Turning an iPad in Chrome.** The page could keep the width and height of the way it was held, with the rest of the
  screen blank, also when its tab was in the background at the turn. It now takes the window's own size in one step.
- An address ending in `?turncheck` shows a small box with the sizes the device reports, for checking this on a real one.

## [v4.8.6] - 2026-12-27
### Changed
- **What you bought and sold stands in a strip under a share's price**, on the same days: bars up for bought, down for sold, as tall as the amount. The triangles on the line hid it and one another, were all of one size, and wore the colours of gain and loss. Point at a bar, or touch it, for the quantity and the price.
### Fixed
- On a phone what opens under a name stands under that name, not to the left of it, and a gain or a loss there has its colour. The lines of each portfolio under a share are moved in likewise, on a wide screen too.
- **On a phone or tablet a tap on a chart shows its figures**, until you touch elsewhere. They were gone before they could be seen, and 4.8.5 wrongly said they showed.
- The chart's chosen period keeps its mark when it is pressed again.

## [v4.8.5] - 2026-12-27
### Fixed
- **On a phone or tablet a chart no longer holds the page.** A finger moved up or down over it zoomed the chart, and the page stood still. Now the page moves, and a tap still shows the figures. With a mouse a chart zooms as before.
- **An iPhone no longer enlarges the page when a box is touched.** The letters in the boxes were smaller than it allows. They are larger on touch screens only.
- On a window about 1,000 wide, Update printed long file names over the next column and pushed *Undo* out of sight, and the last column of Holdings was cut.
### Changed
- A box for a quantity, price or amount brings up the number keys on a phone, and the email box starts without a capital.
- A long report's PDF says "Making the PDF", then "Save the PDF". It fell silent for some seconds and then changed one word.

## [v4.8.4] - 2026-12-27
### Fixed
- **On a phone, opening one share froze the whole table.** Its details did not open, and from then on no heading opened or closed, nothing sorted and the search found nothing, until the page was loaded again. It came with 4.8.2, wherever a table's rows open: holdings, transactions, reports, Update and Settings.
- **The host's own bar no longer covers the page.** Share, the star, the pencil and GitHub, shown only to the owner on Streamlit's cloud, lay over *Sold out*, *All* and *Add* and took their presses. They are in Streamlit's own dashboard.
- The eye that shows a password can be pressed after something is typed. "Press Enter to submit form" lay over it.
### Changed
- On a phone a heading opens and closes wherever its row is touched, its figures too, and answers as the finger lifts.
- Two quick taps are two presses. An iPhone took them for a double-tap and could withhold the second.
- On a phone the hint of a ? stays until you touch elsewhere. It was gone within a second.
- A press leaves no highlight behind on a phone, no hint opens under the finger, and the cross that shuts a form is easier to hit.

## [v4.8.3] - 2026-12-27
### Fixed
- **₹ looks the same on every device in tables too**: JetBrains Mono has none, so each device drew its own.
- **The family skill** checks both: every weight is loaded, and every sign has a face.

## [v4.8.2] - 2026-12-27
### Changed
- **Signing in is the name and the form, nothing else.** The sidebar there held only the appearance switch, and on a tablet it squeezed the form to 200px. It is gone at every width, and so is the header that said Samhita twice. The form has one width and a panel of its own on Paper. Setting up, and a record that cannot be opened, look the same. The sidebar comes with signing in and leaves with signing out.
- **One rule for type: words in Inter, in sentence case; figures and column heads in the even-width face.** Labels of figures and of fields, panel notes, choices, what is typed, and words in a table's cells were in the even-width face, many in small spaced capitals.
### Fixed
- Some headings asked for a weight that was not loaded, and were drawn bolder than meant. Bold words in tables were too.
- संहिता, the arrows that open a row, ⋮, ▲ and ▼ were drawn in whatever font a device had. They are now the same everywhere.

## [v4.8.1] - 2026-12-27
### Fixed
- **On a phone, a report's lines are told apart.** Reliance stood five times in Holding period with nothing between them. Each
  now has its day, portfolio or quantity under the name, where a report needs it.
- **Pressing one such line opens that line alone.** All of a share's lines opened together.
- A chart's scale and hover group as the page does: 1,30,000 where MRF's axis read 130,000.
- Contributions to the return are in points (pp) on the bars and in the hover, as their heading says. They read as %.
- A chosen index shows its whole name. "Gold, by its ETF" was cut with room to spare.

## [v4.8.0] - 2026-12-27
### Changed
- **Clear Sight, the family's look, in both appearances.** Every word reads at 7:1 or better on its ground, in seven sizes and never under 12px. Paper is a soft grey rather than white, Slate a dark blue-grey rather than black. Lines are fine, tints are pale, and colour is kept for what it means.
- What needs you is amber: a share that differs from the broker, a price that is missing. It was red, the colour of a loss.
- Names, notes and buttons are in Inter; figures keep the even-width face, so they line up.
- On a phone a sentence about a row has the row's whole width. Under *To settle* and *What differs* it ran to seven narrow lines. Forms stand in one column, menus at the foot of a table take its width, and a row's name and ⋮ are easier to press.
- *Under a year*, *Up to 5 years* and *Its own: Nifty 500* replace longer or unclear choices in Performance and Reports.
- An empty cell shows a dash everywhere. When prices are not today's, *Today* says of which day they are.
### Fixed
- **A share held at cost showed a gain it never had.** With no symbol, it stood at cost today but at the market's price on past days, and the difference was shown as its return, in one case 36%. It now stands at cost on both.
- More shares could be written off than were held.
- The ⋮ menu of a short table closed as soon as it opened.
- A file name with a date in it was shown with a stray backslash, and an email address in a form's title was a link that took the first press.
- Someone who may only read was told to set a price, and someone with nothing open to them that they may read "these portfolios".
- An error or warning still had a coloured edge, and stood high in its box.
- The wait for the exchange's lists was a black bar on Paper.
- Column names of an unknown broker's file are shown as in the file's own heading.
- In the workbook's pages, a hover wrote ₹104,581 for ₹1,04,581.
- Beside the menu on a phone held sideways, a report's choices were cut short.

## [v4.7.0] - 2026-12-27
### Changed
- **Settings** has four parts: *Portfolios*, *People*, *Reports* and *The record*. Portfolios, families, groups, strategies and goals, advisers and benchmarks each have a table on one page, and every line opens what it names. No button is left that asks *which one?*
- A portfolio's form holds all that is about it: its groups, benchmark and adviser too, each saying what it comes to when none is chosen. One *Save* saves the whole form, as one version of the record.
- A new goal goes straight on to what belongs to it, and a new adviser to what they advised, shown as it stands. An empty goal has the button on every page.
- Deleting says first what goes with it.
- *Read* and *Write* are called *See* and *Change*. The people's form has one line for each portfolio.
- The list of changes is searched, tells a portfolio's, a person's and a share's change from what to what, and names what was deleted. Earlier versions are listed at once, each with *Bring back*.
- An empty page says the same everywhere, with the button that fills it. *To settle* leads to the locked portfolio it skipped.
- Someone added by mistake who has never been in can be taken off the list.
### Fixed
- **After the market closes, prices are the exchange's official close.** The quote service used first states the last trade, which is not the close: on 24 December 2026 it differed from the NSE's own file for 36 of 40 shares, by up to 0.7%, and the same portfolio could read two values for one day. Now a quote gives way to the exchange's file as soon as that is out, in the evening. While the market trades nothing changes.
- The exchange's file for the day is asked for again until it is there; asked too early, it was not seen until the app restarted.
- On a phone the menu no longer covers the sign-in form after signing out.
- Before anything is entered every page says the same thing and offers the same two ways to begin, importing files or adding a portfolio.
- When the connection is lost, or an address is no page of ours, the message can be read in the light theme, and the first says in plain words that what you saved is safe and that the page comes back by itself. It asked you to run a command.
- On a tablet a table that is a little too wide moves its columns closer, so *Current value* is no longer cut off; on a narrow phone *How it came about* shows its figures whole. The whole height of a column's head sorts.
- Back and Forward take one press for each step. Between two pages they needed two, and the choice of a portfolio was no step at all.
- Saving any change to a portfolio that follows the general benchmark gave it that benchmark as its own.
- A form open on something that someone else deletes meanwhile says so, in place of an error or a "Saved" that saved nothing.
- A new portfolio could take the number of one that was deleted, and the list of changes then told of the old one under the new name.

## [v4.6.2] - 2026-12-27
### Changed
- *Transactions* leads with the share, and its name opens it. The days are chosen from the same list as in Performance and Reports, stand in the address, and are kept with the share and the kind while other pages are open.
- A search that finds nothing in the chosen days says when there are some, and shows them in one press.
- The Excel file of a report of over 2,000 lines is made when asked for, and takes a third of the time.
### Fixed
- A hint left open under the pointer could cover *Add* and take its press.
- A stored record that came damaged or cut short could open as an empty one, or stop the app. It is now refused, and nothing is written over it.
- Changing the charges of lines that have none wrote a line in the history.

## [v4.6.1] - 2026-12-27
### Fixed
- In Risk, the average part of each holding added up to more than the whole over a long time, where some were listed later. The page now also says how much of today's value the earliest days rest on.
- A report used lately for "today" was offered under the day it was made, but opened on today. It now says *Today*; one under *All downloads* opens on the very days its line names.
- An empty report says why, and what would give it a line. *Stock in trade* says it is for portfolios kept for trading.
- With no index chosen, *Return* said that none could be read.

## [v4.6.0] - 2026-12-26
### Added
- **Performance has three tabs.** *Return*: what was gained, how it came about from the start to now, and the same money in an index. *What brought it*: the same gain by share, portfolio, person,
  kind or adviser, the best and the worst named first. *Risk*: how far today's holdings could have fallen, the deepest falls and how long each took to come back, month by month, swings and beta.
- **Reports is a library**: all 24 on one page, *For tax*, *For review*, *For the record*, each with a line on what it tells. Above them, those used lately and your saved settings.
- A report opens by itself, with its choices in one row and one *Download*: Excel, PDF, CSV, or one for each portfolio in a zip. Its table is searched and sorted, a share in it opens that share, and on a phone each line opens for what does not fit.
- The open report, its days, and the days of Performance stand in the address: Back closes a report, and a link opens it as it was. The days chosen are kept while other pages are open.
### Changed
- What the figures leave out is told in one quiet line under them, with its cure, not in coloured boxes above.
- *Make it a report* is *Save as report*, and carries the days and the grouping with it. *Advanced performance review* and *snapshot* are called *Performance review* and *Performance snapshot*, on paper too.
- Risk is set beside the portfolio's own benchmark, not always the Nifty 50. Ratios stand under *More measures*, each explained in a line. The moving Sharpe and beta charts and the histogram of days are gone.
- On a phone a long table shows its first 40 lines, then *Show all*. *Performance* was 42,000 dots tall there.
### Fixed
- A split the price source had not allowed for counted as a loss of up to 90% in a day in Risk, and showed as one in a share's chart. It is mended from the record. In Risk, any other move of over 40% in a day is checked with the exchange, and left out, and said to be, when it knows of none.

## [v4.5.2] - 2026-12-26
### Changed
- *Needs you* counts only the sales you can settle, as *To settle* does, and says how many more stand in a locked portfolio. *To settle* names the portfolios it leaves out because they are locked.
- When the private store refuses its key, the message says that keys run out and who renews them.
- Files saved by Excel as *Unicode text*, and days Excel left as bare numbers, are read.
### Fixed
- *Undo* on an edited transaction could drop a strategy it was given afterwards. It is refused then, as it is when a deleted line has come in again from its file.
- *Undo* on a new transaction took away the name of a share that was there before and had no transactions left.
- A file with a share's name that is too long was refused only after its portfolio had been made, which stayed behind empty. It is refused in the preview, with its line.
- The preview of a file said *new* and *already here* before a portfolio was chosen to compare it with.
- What *Undo* could not do is said under it, not squeezed beside it.

## [v4.5.1] - 2026-12-26
### Added
- **Undo**: whatever is entered, edited or deleted says so at the top of the page, with *Undo* beside it until the page is left. It puts everything back as it was, both halves of a transfer or merger
  and the strategies included, and refuses when something in it has been changed since.
- *Transactions* can be narrowed to one or more shares. What is done to many lines at once (deleting them, counting contract charges in cost) now acts on exactly the lines the page shows, and says how many. The choice of share takes the place of the search box there.
### Changed
- *Other transaction* is called *Add a transaction*.
- Someone who may see only some of a family's portfolios reads *Part of* its name, not the whole family's worth.
- A locked portfolio no longer offers to add to it in *Holdings*.
### Fixed
- A price left blank was saved as ₹0. It is asked for; what cost nothing is entered as 0.
- A form that begins with a date opened with its calendar over the other fields. The calendar opens when it is pressed or reached with the Tab key.
- On a phone the last of a chart's periods was cut off. The menu button has a name for screen readers, and the chosen place is easier to read in Slate.

## [v4.5.0] - 2026-12-26
### Added
- **Update is four sections, each saying where it stands**: *Trades*, *Corporate actions*, *Check with broker*, *To settle*. The number beside *Update* is what waits to be approved and settled.
- **To settle**: everything the record cannot decide alone, one line each, costliest first, with what it costs to leave it and a button that opens the form filled in. Sales with too few held, no symbol or
  price, one share under two names, amounts that do not add up (*It is right as it is* ends the question), and what differs from the broker. Many short sales of one day are named as one likely cause.
- The broker's last statement is kept and set beside the record as it now stands, so a difference that is settled is gone without reading the file again. Several statements at once; each finds its own portfolio. Every difference has its likely cause.
### Changed
- **Corporate actions are looked up by themselves**, from the last time all were dealt with. A change in the past sets that day back. What is left out stays left out, and can be brought back.
- Rights, buybacks, demergers and the like wait until they are entered or said not to apply.
- An import, or a run of corporate actions, is undone from its own row, after a question.
- The form for a missing purchase takes all sales of the share at once, and no longer suggests a day: the day decides the tax.
- An import looks up symbols only for the shares in its files.
- When the exchange does not answer, the page says so within seconds and offers to try again, instead of *Nothing to approve*.
- *Needs you*, *Performance* and *Reports* count shares sold with too few held as *To settle* does, and lead there.
### Removed
- The lists of sales, shares with no symbol and doubled names under *Trades*, and *View what came in*: they stand under *To settle*, and in *Transactions*.
### Note
- The record gains three tables. An app older than this cannot open it afterwards.

## [v4.4.1] - 2026-12-26
### Changed
- **A price is asked for only where the market gives none**, or for 31 January 2018 on a share held since before it, which tax needs. Every other price comes by itself.
- A share's symbol, ISIN and kind stand on one line above its name, with *Correct* for a wrong name, symbol or tax class.
- The chart on a share's page has no toolbar over it.
- What is left of each purchase says, for each portfolio, how much would be sold as long and as short term. The chart says what its marks mean.
### Removed
- The share's *Details* tab. It was three repair forms, and answered no question.

## [v4.4.0] - 2026-12-26
### Added
- **A share's own page answers what was paid, what it is worth and what it did.** All that was gained on it, split into what is held, what was sold and dividends,
  for sold-out shares too; its price with every buy and sale marked; and what is left of each purchase, under the portfolio that holds it, with the days held and the day a sale becomes long term.
- *Details*: its name, symbol, tax class and price by hand in one place, and joining it with another. They were in separate forms.
### Changed
- **On a phone the menu is the same rail as on a computer**, behind ☰ at the top left. The bar at the foot is gone.
- A name opens the share at its overview. *View transactions* in its menu opens them.
### Fixed
- **A form closed without saving left its portfolio, share and amounts in the next one opened**, so *Bonus or split* could open as a dividend, or on another share. The same for *Delete many*: its tick no longer stays from the time before.
- XIRR of a share left out a portfolio that had sold all it had of it, so the family's figure could differ from Performance.
- Just after signing in, the first page could stand twice for a moment.
- While a share's prices were read, the page before it stayed beneath.

## [v4.3.0] - 2026-12-26
### Changed
- **Holdings is one page again.** *List* and *Allocation* were two tables of the same holdings. The list is now grouped, as MProfit's is, by kind,
  portfolio or person, each group with its own cost, day's change, gain and value, and every value has its part of the whole beneath it. *Close all* shows the groups alone.
- What is sold out stands under a heading of its own.
- *Kind of asset* under Performance and in its reports uses the same kinds, so that one word means one thing.
### Removed
- *What stands out*. Samhita keeps the record; it does not remark on it.
### Fixed
- A share opened from *Check with broker* could open at its price in place of its transactions.

## [v4.2.0] - 2026-12-26
### Changed
- **Holdings › Allocation is made anew**, from one question: what is the money made of, and how much rides on any one thing? Each holding is told apart as a
  single company or a broad market, sector and theme, overseas, gold and silver, or debt fund. One table, by *Kind*, *Holding*, *Portfolio* or *Person*, gives each line's part of the
  value beside its part of the cost, and opens to the holdings in it.
- **What stands out** is said in words: a single company that is a tenth or more, and who holds it; funds that follow the same index; how much the
  largest hold; how many are too small to matter.
### Removed
- The Dashboard's charts and measures that 4.1.0 had put under *More measures*: win rate, concentration indices, Lorenz curve, bubbles. What each holding
  gained is in *List* and under Performance.

## [v4.1.0] - 2026-12-26
Overview is built anew. It was the old Dashboard in a new frame, with a second table of holdings in it. No calculation is changed.
### Changed
- **Overview answers three things on one screen**: what it is all worth, what the latest session did, and what needs you. Current value, the day's change
  beside the Sensex and Nifty, total gain and XIRR; then each portfolio's own, or one portfolio's largest holdings; then the five holdings
  that added most and the five that took most, in rupees. Every line opens what it names.
- **Needs you** names what the record cannot settle alone, each with its button. It is not shown when there is nothing, or to one who may only read.
- **Holdings has two views.** *List* is the table alone: held, sold out or all, and *Download* as an Excel file. *Allocation* shows each holding's
  part of the whole. What the Dashboard alone had stands there under *More measures*.
- What was shown twice is shown once. Realised gain and dividends are under Performance.
### Fixed
- Holdings with no symbol were left out of Overview's value.
- In a narrow table, the arrow beside a row that hides nothing is gone.

## [v4.0.1] - 2026-12-26
A second audit of the new frame.
### Fixed
- **Choosing a portfolio and then opening a place seen before went back to the portfolio chosen when it was last seen.** Opening a place was
  taken for the browser's Back. The two are now told apart for certain, and the choice holds everywhere until it is changed.
- Back, pressed a second or two after opening a share, was passed over: the address changed and the page did not.
### Changed
- The browser's tab and its history name the place, so that they can be told apart.

## [v4.0.0] - 2026-12-26
A new frame: where everything stands, and how one thing leads to the next. The first of five stages set out in [EXPERIENCE.md](docs/EXPERIENCE.md).
No calculation, record or right is changed.
### Changed
- **Seven places in place of ten pages**: Overview, Holdings, Performance, Transactions, Reports, Update and Settings. Dashboard is Overview.
  Analytics is *Risk*, under Performance. Position is *Price*, on the share itself. Import, Corporate actions and Reconcile are the three tabs of Update.
- **Whose holdings are shown** is chosen at the top of every page, with what each portfolio is worth, in place of the list at the left.
- **One Add button**, on every page, for anything new. On a share's page that share is already filled in.
- **Each page opens with its answer** in one sentence.
- **On a phone** the places stand at the foot of the screen.
- Password, appearance and sign out are under your own name. Refresh stands beside the date of the prices.
- Buttons are written as sentences, and tabs look like tabs. The moving ticker is gone.
- Someone who may only read is no longer shown Update.
### Added
- **What is open stands in the address**: the share, the tab and the portfolio. Back closes a share, and from another page opens it again.
  Addresses kept from earlier versions still lead to the same thing.
### Fixed
- The address of the main page opened with *Page not found*.
- The sign-in form stayed in sight while the first page loaded.

## [v3.3.3] - 2026-12-26
Another pass on all four phases, with a whole family's record and MProfit's own detailed XIRR report beside it.
### Fixed
- **Several people, or one person's phone and computer, can use Samhita at the same moment.** Every screen read the record through one
  connection, and two readings at once spoiled each other: a page stopped with an error, or said that the sign-in had ended. Readings now take
  turns, and no page waits while another's save is being stored. Reports noted by two people saving together are no longer noted twice, or lost.
- **XIRR of a share traded many times.** Money that goes in and out often can have several yearly rates, and the wrong one could be given: a
  profit could read as −90%. The rate given is now on the side of what was truly earned. A loss of a few percent in a day or two, near −100% a
  year, was shown as blank.
- **XIRR of a demerged share** counts from the day the old share was bought, when its cost was paid, not from the demerger, and the old
  share's *put in* no longer includes what went to the new one. Both are as MProfit has them.
### Changed
- A yearly rate above 10,000% is written >10,000%, since a few days' gain says no more than that.
- Performance says how much money came from sales with no purchase in the period, which its gain leaves out.
- A report whose lines add up to more than its total, because a demerger or transfer moved shares between them, says so.
- Shares held in one portfolio stand in line with those held in several.

## [v3.3.2] - 2026-12-26
What came of entering a whole family's four accounts from MProfit's exports.
### Changed
- The import says which shares were sold with no purchase, and which amounts do not fit quantity × price.
- A portfolio's suggested name leaves out the family's, which MProfit puts before it in the file's name.
### Fixed
- **Splits in MProfit's export** are read. It writes one as all that is held after it; the ratio is worked out from what was held before, and only
  where quantity and cost both agree. Until now the line was left aside, so holdings after a split were too small and later sales had no purchase.
- Lines that have to be entered by hand are said on the page, not only under *See the lines*.

## [v3.3.1] - 2026-12-26
A second reading of 3.3, against returns worked out a second time by separate code.
### Changed
- A share that did not trade on a past day stands at its last close of the week before, not at its cost; and one that has since changed both its
  symbol and its ISIN is still found by its issuer. Initials are read as one word: *T.V. Today* is *TV Today*.
- A transfer between two portfolios of a family goes into a strategy, and comes out of it, with both its halves.
### Fixed
- Two portfolios of the same name in different families, two like imports, sales, tasks or saved versions read the same in a list, and choosing one
  could take the other. No two choices read the same now.
- A strategy given only a transfer overstated its gain: what the shares cost was not counted as put in.
- When the exchange's prices of a day cannot be read, Performance and the Prime reports say that their returns are not right.
- A benchmark goes when its portfolio, group or family is deleted; a new portfolio could take over an old one's.
- Lowering a transaction's quantity below a strategy's part of it brings the part down too.
- A batch of *Transactions* for a strategy came out empty.
- Many past days at once: none of those asked for is dropped to make room.
- On a phone, empty date boxes no longer leave a gap above the figures.
- A blend with something that is no number is refused in words. A file for a sheet writes no minus before a nought.

## [v3.3.0] - 2026-12-26
Analytics and performance: the fourth release of the ledger.
### Added
- **Performance**, a page for any period: opening value, put in, taken out, income, closing value, gain and XIRR; the return beside up to five
  indices given the same money on the same days; and what each share, portfolio, person, kind of asset or adviser brought.
- **Prime reports**: performance review, performance snapshot, multi-period returns, in short and in detail. *Annualised return (XIRR)* under Performance.
- **Strategies and goals**: purchases and sales given to one, whole or in part, are seen as a portfolio of their own. Dividends, bonuses,
  splits, mergers and demergers follow the shares.
- **Benchmarks** for everything, a family, a group or a portfolio, and **blends** of two to five indices.
- **Advisers**, set on a portfolio or on single shares.
- **Saved settings** for each report, a **report log**, and a **batch**: one report for every portfolio, in a zip.
- More periods: months, calendar years, and the last 3 months to 5 years.
- The dashboard sets the portfolio's day beside the Nifty 50 and the Sensex.
### Changed
- In a PDF, columns take the width their figures need: long figures and dates no longer break across lines.
### Fixed
- A company known by its symbol, such as *ONGC Limited*, and shares of the NSE's SME list are recognised, so they have prices on past days.

## [v3.2.3] - 2026-12-26
A fourth reading of 3.0, 3.1 and 3.2, by thousands of random records and damaged files.
### Fixed
- Bonus stripping: when a sale took bonus shares along with those sold at a loss, the loss was added to the cost of the bonus shares sold too.
  It now joins only those kept.
- Two bonuses or splits within some weeks, or two equal dividends on one day, found together: the second was taken for the first and left out.
- A split entered in another ratio than the exchange's is now shown as differing.
- A file with a date in the future, or before 1950, is refused with its line, as an entry by hand always was.
### Changed
- Finding corporate actions is about four times faster on a large record.

## [v3.2.2] - 2026-12-26
A third reading of 3.0, 3.1 and 3.2 together, for what one does to another.
### Added
- After an import, *Find corporate actions* leads straight to them.
### Fixed
- The yearly limit on dividends free of tax deducted is one for a person: accounts under one person are counted together.
- Undoing a file left behind the bonuses and dividends that had been found for its shares.
- A price typed for 31 January 2018 was taken for today's when the market had none.
- Undoing a demerger left its new share in the lists. Joining two names of a share lost how it is taxed.
- When a corporate action differs from the record because trades came in later, the page says how to put it right.

## [v3.2.1] - 2026-12-26
A second reading of 3.2, against the exchange's own lists since 2017 and MProfit's report.
### Fixed
- Excel files had lost their number formats, dates and bold totals.
- A bonus, split or dividend whose ex-date was moved could be entered twice, once for each day.
- Two dividends of one day, entered in the record as one sum, were offered again.
- Schedule 112A put purchases made at different costs before February 2018 in one line. The return would have worked out
  another gain from it. Each purchase has its own line.
- Funds sold before 23 July 2024 as long term had no indexation.
- The bonus stripping switch did nothing in the ClearTax and Winman files, and unrealised gains left its loss out.
- A dividend after the yearly limit was already passed bore tax for earlier ones again.
- A few trust distributions with no rupee sign were not read.
### Changed
- Every tax report names the shares whose price of 31 January 2018 is not known.
- Corporate actions names shares listed on the BSE alone, and *By hand* says what is still needed.

## [v3.2.0] - 2026-12-26
Corporate actions, income and tax.
### Added
- **Corporate actions** as a page: dividends, bonuses, splits and trusts' distributions from the exchange's own lists, for
  what each portfolio held the day before. What is in the record already is left alone. Each run is one task, to be undone
  whole. Rights, buybacks, demergers and mergers are listed for a person.
- **By hand, for everyone at once**: a bonus, split, dividend, demerger or merger entered once, applied to every portfolio
  that held the share.
- **Tax deducted on dividends**, by the law's rate and yearly limit or your own, in portfolios that ask for it.
- **Capital gains**: summary by advance-tax period, ITR format, Schedule 112A, unrealised, each by the law of the day of
  sale. The price of 31 January 2018 and bonus stripping are applied. ClearTax and Winman formats.
- **Income**, summary and detailed; historical valuation; profit and loss; stock in trade.
- Gold, silver, debt and overseas funds are taxed by their own rules and reported apart. *Name and symbol* can say which.
- Reports are chosen by kind, and for every past financial year.
### Changed
- The record moves to its third form when first opened. Earlier versions stay in the store.

## [v3.1.2] - 2026-12-26
A fourth reading of 3.0 and 3.1: the arithmetic against an independent calculation, rights, saving, and names.
### Added
- MProfit's names that mean no listed share for certain are told by the prices paid, as brokers' names are. Import
  names those that remain.
- Shares written twice are found by name too, also when they were sold long ago and never given a symbol.
### Fixed
- Bringing back an earlier version also brought back old passwords, and users stopped since. Users, their rights and
  the audit trail now stay as they are.
- Changing a password, or signing out everywhere, left pages already open signed in.
- If the stored record went missing during a save, the app went on with an empty one. It now keeps the record and says so.
- After a consolidation or merger in odd ratios, a trace of a share was left when all were sold.
- Of two shares demerged from one on the same day, only the first came in. From a holding that cost nothing, none did.
- Deleting a portfolio could leave its transfers tied to an entry made later, to be deleted with it.
- Absurdly long numbers are refused.

## [v3.1.1] - 2026-12-26
A second reading of 3.1 and a third of 3.0 and 3.1 together.
### Added
- **Join two names of one share**, from *Name and symbol*, or from Import, which lists shares it finds written twice.
- **Match its columns again**, for a broker's file whose columns were matched wrongly.
- After an import: what came in, with the way to it and to Reconcile. Reconcile leads to a share's transactions.
### Fixed
- A broker's file brought in before MProfit's export made the same share twice under two names, so trades in both
  files could be counted twice. The order no longer matters.
- Files with headings Samhita did not recognise, with semicolons or tabs between cells, or with the time beside the
  date, were refused.
- A holding statement that repeats its shares in a second sheet counted them twice.
- A broker's own list of holdings was refused as opening balances.
- Bonds came in as shares. They are set aside and named, as are sheets whose columns differ.
- Of two overlapping files brought in together, the second could stop the import. It adds the rest.
- Between midnight and 05:30 in India, today's date was refused as in the future.
- The amount did not follow a corrected quantity or price for IPO, rights, opening, reinvested and buyback entries.
- A contract note's warning, once shown, let the next note through unchecked.
- Report dates could reset one another; CSV carried long strings of decimals; a long PDF held up the page.
- An import undone still sent that client's next file to the same portfolio.

## [v3.1.0] - 2026-12-26
Trades come in from the brokers' own files, and what the record holds can be checked against what the broker says.
### Added
- **Brokers' trade files.** Zerodha's tradebook and Trade History Cash are known. For any other, match its columns
  once; the next file like it comes in by itself. A day's trades in a share become one line, as in MProfit, and each
  trade's number is kept, so a longer file adds only the rest.
- **Shares known by their prices.** Where a broker shortens names and gives no ISIN, the share is found by what it
  traded at on those days. What is not certain is asked, once, and remembered.
- **Overlap between files.** A trade that is already here from another file or by hand is left out; one that differs
  in quantity is shown.
- **Tools → Reconcile**: a holding statement beside the record, share by share, with an Excel copy.
- **Seven more reports**: transaction-wise returns, holding period, transactions, stock register, closing balance,
  contract notes and their charges. All eight also as CSV.
- **Portfolio summary as on any date**, at the exchange's closing prices of that day.
- **Contract notes** take the settlement number and each charge by itself. Charges can be moved into the shares' cost
  or out of it, then or later.
- **Delete many** transactions of a portfolio by period and kind.
- A holding's transactions for a chosen period, with the opening and closing quantity; **Show sold out**; Sensex and
  Nifty in the rail.
### Fixed
- STT that was not counted in the cost was not kept either. It now is.
- After a share was renamed, importing the file it came from could make it a second share.

---

## [v3.0.0] - 2026-12-26
Samhita keeps the record itself: transactions in, everything else worked out from them. For stocks and ETFs.
It is switched on by a private store ([how](docs/GUIDE.md#the-ledger)); without one the app runs as before.
### Added
- **Portfolio**, the working screen: holdings with cost, today's change, gains and XIRR, for a family, a group or
  one portfolio. Each holding opens onto its transactions, and has a menu for what can be done to it.
- **Transactions**: contract notes of many lines with charges; IPO allotments, bonuses, splits, dividends,
  demergers, mergers and transfers. Any entry can be corrected or removed.
- **Import** of MProfit's transaction export, and of a list of holdings. It shows what will be added, what is
  set aside and why, and what looks wrong. The same file twice adds nothing, and an import can be undone.
- **Users**: an owner, admins, and people who may only read, write or import, on the portfolios you choose.
- **Reports**: the portfolio summary as Excel and PDF.
- **An audit trail**, and every earlier version of the record, any of which can be brought back.
- **Sales with no purchase** are named on the screen, with a form to enter the purchase.
### Changed
- Dashboard, Analytics and Position follow the portfolio chosen in the rail.
### Fixed
- Detailed Statistics no longer prints "+nan%" as an annualised return for a window under a year.

---

## [v2.2.0] - 2026-12-25
### Changed
- **Turning an iPad leaves no blank.** A row of figures that did not fit left the page empty beside it. It now
  divides evenly and fills its row at any width: five as three and two, never one alone. After a turn the page
  also asks Safari to measure it again, for when Safari keeps the zoom of the way it was held.
- **Message boxes have no coloured bar**: a hairline, a faint tint and the title in its colour, in every kind
  of box.
- **Export Holdings is** on the foot of the table it belongs to, not loose under it.

### Fixed
- A table's column headings have their full row (their top 8px were under the band above), and the chosen
  value in a select box stands in the middle (it was 4px high).
- The palest text, the status chips and the main button in Slate now reach the 4.5:1 that small text needs.
- A loss written with its currency sign, "-₹11,800", takes the proper minus in tables.

---

## [v2.1.0] - 2026-12-25
Built from simulated visits, against the questions set out in `docs/VISION.md`.
### Added
- **Today, first.** The Dashboard opens on what each holding added to or took from the portfolio in the latest
  session, in rupees. Nothing on the page said so before: "Top Movers" ranked return since purchase, and is now
  called Best and Worst Positions.
- **Position**, a page for one holding: its price against your average cost, over any window.
- **An answer before the evidence.** Analytics opens with a sentence: against the index, the deepest fall, what
  cost and what added the most.
- **Prices renew themselves in market hours.** The fetch runs behind the page, which keeps its place and its tab.
- **A refresh keeps your view.** Appearance, window, start date and holding are in the address and a cookie. A
  browser refresh used to return to Paper and 1Y.
- **The holdings table sorts by any column**, shows today's change in rupees, and keeps the symbol in view when
  scrolled. The Excel export now holds the gains, weights and price sources shown on screen.
- **Try again** beside a failed fetch.
### Changed
- **Nothing under a year is annualised**, as the GIPS standards require. A 1-month alpha read +199.57% where the
  month's own figure was +10.03%. CAGR, Calmar, Information Ratio and Treynor show a dash until there is a year;
  Sharpe and Sortino until there are twenty days.
- **Changing window no longer downloads.** One fetch serves every window, and prices are unchanged by it.
- **Phones**: the sidebar starts closed (it covered the figures), figures stand two to a row, and the windows fit
  one line.
- Analytics and Position no longer repeat the Dashboard's headline cards. The start date is offered only on
  Analytics, the one page it acts on.
- "Risk share" is "Concentration share", which is what it measures.
### Fixed
- **Later fetches show the progress card.** Only the first of a visit did; after five minutes the page just dimmed.
- **An outage shows dashes**, not a gain and a day's change of zero.
- The portfolio's value in the top bar is in rupees and lakhs, like the card under it.

---

## [v2.0.40] - 2026-12-25
### Fixed
- **Two visits at once no longer crash the page.** If a second session or rerun started while prices were being
  fetched, the first died with "Can't pickle Quote". The cache now holds plain values.
- **The 1W window states the real benchmark.** It read "NIFTY 50 +0.0%", beta 1.00 and capture 100% beside a
  chart showing the index's true move. What a window is too short to measure is now a dash, and so are ratios
  with nothing to divide by, which used to be stand-in figures.
- **Every window starts from a full book and ends today.** A holding whose first bar Yahoo had dropped lost its
  first day's return, and today's session was never included. YTD starts from the last close of the year before.
- **A one-holding portfolio has Analytics.** The history fetch failed for a single symbol.
- **Up and Down Capture hold over long windows.** Compounded over ten years of up days they drifted far from the
  portfolio's behaviour; they now compare the average day.
- **Today's change leaves out a price from an earlier session**, as its notice already claimed. On a weekend or
  holiday every source now shows the last session's move.
- **LIVE only while the market is open**, else CLOSED with the date of the close. Times read in IST, not the host's
  clock, and are when prices were fetched.
- **A total row, a typed quantity or a stray space no longer takes the page down.** Rows that are not holdings are
  left out and named; a share held in two rows counts in full in Analytics.
- **SME and trade-to-trade shares are found in the NSE file.** Only the EQ series was read.
- **Smaller figures.** The Gini coefficient was short by one part in the number of holdings; the equal-weight line
  was a holding late; the heatmap's year now compounds from its months; the rolling beta includes its last day;
  ₹1.999 read ₹1.00; a negative rupee amount takes the typographic minus.
- **Panels name their own window.** Dashboard charts read "1Y" after a visit to Analytics, and an anchored page
  read "1Y" throughout.
### Added
- **Analytics says what it is and what it lacks**: today's holdings over past prices, the holdings with no history,
  those that join late, and one-day moves over 40%, which may be a demerger or a mis-dated split.
- **Tests for the engine**, in `tests/`.

---

## [v2.0.39] - 2026-12-25
### Fixed
- **The read card's corner lines up at tablet width.** With the rail open on a tablet, the corner (the record
  chip, what to do, and why) wrapped under the signal to the left edge, right-aligned inside its own width:
  the chip sat centred over left-set prose. It now keeps to the right edge, as on a desktop. Desktop and phone
  are unchanged.
- **Aarambh joins the family.** The README's family table lists twelve applications, Aarambh among them: fair
  value for the NIFTY 50 PE, how unusual the gap is, and what that has been worth.

---

## [v2.0.38] - 2026-12-24
### Fixed
- **The shared default hover names a bar lying down.** A horizontal bar with no hover of its own was given the
  shared default, which formats the y value: on a bar lying down that is its name, so the hover printed "—"
  where the holding belonged (Samhita's Risk & Return Contribution read "— · −0.10%", fixed there in its own
  chart). The default now reads the figure from x and names the bar, "GOLDIETF: −0.28", so a chart added later
  without a hover cannot fall into it. Upright bars and hand-written hovers are unchanged.

---

## [v2.0.37] - 2026-12-24
### Fixed
- **A bar lying down hovers as itself.** A chart of horizontal bars took the shared x hover, which is headed
  by the x value: on a bar lying down that is its own length, so a hover read "7.237" over "Agriculture:
  7.2%". Such a chart now hovers one bar, named. A series named beside its hover reads "Read: −20", as every
  other line does, not Plotly's "Read : −20". Both rules sit in the shared chart helpers.
- **Returns Distribution names each bar's range.** Its hover gave one hyphen-signed figure for a range of
  returns, "Return: -0.75%", under the bar's centre to three places; a bar now reads "−0.55% to −0.37%" and
  its number of days. The mean's line is drawn in the quiet guide ink, as the zero line is, not in the gain
  green whatever its sign, and its label carries no sign on a zero. The Risk & Return Contribution bars name
  their holding on hover, "GOLDIETF · return −0.28%", where the hover read "— · −0.10%".

---

## [v2.0.36] - 2026-12-23
### Fixed
- **A chart's hover reads as the family writes.** A date in a hover read as Plotly writes it, "Aug 11, 2026";
  it now reads "11 Aug 2026", "Mar 2026" for a monthly series, with the time for an intraday one, on every
  chart whose axis does not name its own format. A value that rounds to zero no longer carries a sign: "−0.00"
  and "+0.0%" read "0.00" and "0.0%", as in the family's tables. A value in the default hover keeps its
  thousands separator, "13,294.10" as on its axis, not "13294.10". The rules sit in the shared chart helpers,
  so every chart passes through them; they come from Vaaydo 7.5.1's Health chart. The rolling Sharpe, rolling
  beta and drawdown hovers take the same zero rule; the Lorenz curve's 50% and 80% guides are drawn in the
  quiet guide ink, as the beta chart's market line is, not in the gain green and a series cyan.

---

## [v2.0.35] - 2026-12-16
### Fixed
- **A button keeps its words whole.** A button's label broke anywhere once its column was narrower than one of
  its words, so a squeezed row could read "REFRES / H", "POSITI / ONS" or "BANKNI / FTY". A label now breaks only between
  words; a column holding a button may still shrink, but never below that button's longest word, and when a
  word cannot fit, the row wraps instead of squeezing it. The rule sits in the family's shared block, measured
  under every app's theme at 320, 390, 834 and 1024px in Paper and Slate.

---

## [v2.0.34] - 2026-12-16
### Fixed
- **A checkbox's box sits level with its option.** Streamlit sets the box 4px under the top of its label,
  which centres a 16px box on a 24px line; the family's options are 12px type on an 18px line, so the box hung
  3.5px below its text and below the option's (?) mark. It now sits on the centre of the option's first line,
  1px down, worked out from the option's type size, with the option's line height set to match; a toggle's
  track moves the same way, and an option that wraps keeps its box on the first line.

---

## [v2.0.33] - 2026-12-15
### Fixed
- **Legends stay under the chart on a phone.** A legend was placed a fixed distance under the axis, in a 58px
  strip that holds one row. When it wrapped to two or three rows (a phone, and above all a phone turned to
  landscape) Plotly pulled it back inside the figure, over the lowest pane and its dates, and after a turn it
  kept the room it had made at the old width. It now stands on the figure's bottom edge, and Plotly keeps room
  for every row it is drawn with, at every width and after every turn: one row sits where it did, just under
  the dates; more rows take their height from the plot.
- **No room kept for an x title that is not there.** Every chart without an x title was given an empty one,
  and Plotly keeps about 40px under the axis for any title but its own default, an empty one too. That room is
  gone: a chart ends under its dates as its margin says, and a legend sits just under them.

---

## [v2.0.32] - 2026-12-15
### Fixed
- **One input set across the family.** Each app styled only the inputs it used, and any other input fell to
  Streamlit's static dark base: a near-black slab on Paper (a date picker in four apps, a multi-select in
  eight, a number's − and + in eight, a notes box in nine). The inputs an app did style disagreed between
  apps: white or grey fills (Vyāpti's As of was grey under a white Judge against), 34 to 40px tall, values at
  11, 12 or 16px. The shared block now carries one set for every app, used yet or not. A field is one bordered
  box, white on Paper and the recessed well on Slate, 40px tall, its value in the data face at 11px, the
  accent on focus; a number's − and + sit inside its box; a multi-select's values are quiet chips; the
  calendar is painted from tokens; a checkbox or toggle names its option in the reading face, with no square
  behind its (?). The set sits in a cascade layer, so no app's own field rule repaints a field, and Paper's
  white is a new `--well` token in LIGHT_TOKENS. In Samhita the anchor-date toggle names its option at 12px
  (it was 13px), and the date box is 40px (35px).

---

## [v2.0.31] - 2026-12-15
### Fixed
- **The help mark at the label's scale.** Streamlit draws the (?) that a `help=` puts beside a control's label
  at 16px: a 13px ring beside the family's 9-10px uppercase labels, more than twice their capitals and the
  largest thing in a rail of quiet labels (Vyāpti's Judge against and As of showed it). It is drawn at 12px,
  the size of the family's own (?) on a metric card, centred on the label's line.

---

## [v2.0.30] - 2026-12-14
### Fixed
- **An alert reads in the family's type.** Streamlit's alerts (an error, a warning, a note, a success) were
  given the family's type on their box, sans at the small size, but the message inside is Streamlit markdown,
  and its wrapper sets Streamlit's own 16px Source Sans between the box and the text, so every message read in
  Streamlit's type, off the scale. The message now takes the box's type.
- **An alert shows its kind.** The rules that colour an alert by kind keyed on a `kind` attribute Streamlit
  does not set (it marks the kind on an inner element), so none of them matched: every alert wore the same
  neutral edge and fill, and an error read like a success. They key on the inner mark now: an error takes the
  short colour, a warning the caution colour, a note the system colour, a success the long colour.

---

## [v2.0.29] - 2026-12-08
### Fixed
- **A figure that rounds to zero reads as zero.** A table coloured a signed cell by its unrounded value:
  +0.004 printed as 0.00 took the gain colour, and a column of zeros could read as a split between gains and
  losses (Pragyam's Style Attribution showed one). A cell that shows zero now takes no colour and no sign
  ("−0.00" is "0.00", "+0.0%" is "0.0%"), in the shared table and in every column it sign-colours.

---

## [v2.0.28] - 2026-12-04
### Fixed
- **Every signed number carries the typographic minus** (−0.97, not -0.97), as the family writes them. It
  is applied where numbers reach the screen rather than at each f-string that makes one: Streamlit's
  markdown (`ui.theme.typographic_minus`, installed once; HTML-aware: only text and title tooltips change,
  never a style or script, never a hyphen after a digit or letter, so dates and tickers keep theirs),
  the shared table's cell formatter, and the chart panel (hover values, bar and heatmap text, legend names,
  annotations; a hover field Plotly would print with a hyphen is formatted in Python instead).
- **The landing's claim is on the type scale on a phone:** 19px (`--fs-xl`), not 1.25rem (20px).
- **Streamlit's Deploy button and ⋮ menu are gone** (`toolbarMode = "minimal"`), as across the family.
- **The drawdown, rolling Sharpe and rolling Beta hovers carry the value only:** the unified header already
  shows the date, which each line repeated.

---

## [v2.0.27] - 2026-12-01
### Fixed
- **A panel title keeps its words.** A short title beside a long context shrank with it, so on a phone and an
  iPad the title broke mid-phrase (Sanket's *Sell · 3* read *Sell* above *· 3*; here and in Samhita, Swing and
  Arthagati too) while the context took the row. The title keeps its natural width; the context fills the rest of
  the row, or drops under the title when too little room is left. An empty right-hand slot no longer wraps onto a
  row of its own, which added 16px of empty band under the header. The shared fidelity block, in every member.

---

## [v2.0.26] - 2026-11-30
### Fixed
- **A table's header sits on its panel's header band.** The table iframe began with 2px of top padding, a
  guard from before the panel header drew its own rule; it showed the panel's surface as a white strip
  between the grey header band and the grey column-header row of every table (plain on a phone: Vyāpti's
  Daily Breadth). The padding is gone; the band's rule is the one line between them.

---

## [v2.0.25] - 2026-11-25
### Fixed
- **Text keeps its size on an iPhone.** iOS Safari enlarges the text of a block it judges too wide to read
  ("text autosizing"): a table that scrolls sideways with long lines in it was drawn with its prose
  columns, and their headers, at twice the size of the rest (found on Nivesa's Audit Trail). The page and
  every table's own iframe now keep the type scale as written (the shared fidelity block, and the table iframe's stylesheet).

---

## [v2.0.24] - 2026-11-24
### Changed
- **The family's fidelity block, in step.** It gains the rule that makes a help icon's (?) follow its colour:
  Streamlit strokes the ring near-white at 60% whatever colour it is given, which all but hid it on Paper in
  Vyāpti, Pragyam, Arthagati, Nivesa and Anumaan. No widget here shows a help icon today; the block stays
  identical in every member, so the next one reads.

---

## [v2.0.23] - 2026-11-23
### Fixed
- **The chart window keeps its choice across pages.** The window control held the choice in its
  own widget state, which Streamlit deletes on any page that does not draw the control: a window
  picked on Analytics came back as the default after a visit to Dashboard. The choice now lives in
  one session key that each panel's control starts from and writes back, and clicking the chosen
  window cannot clear it. Found in Vyāpti, whose shared component carried the same rule.

## [v2.0.22] - 2026-11-20
### Fixed
- **A tooltip is one box, in the family's note type.** Every `help=` tip, the rail's refresh hint
  among them, drew a box inside a box: the tooltip rule styled the tip and the wrapper Streamlit
  nests in it alike, so it had two borders, two shadows and its padding twice. Its words kept
  Streamlit's own markdown type (Source Sans, 14px), so a two-sentence hint stood 250px tall in a
  narrow column. The wrapper is plain again and the words take the 10px mono note tier the rule
  always asked for: the same hint is one box, about half as tall, with every line inside it.

## [v2.0.21] - 2026-11-19
### Changed
- **The rail holds controls only.** The System readout under the controls is gone (version,
  "4-tier" sources and a "5 min" cache). Every member's rail reads identity, controls, appearance,
  and VAAYDO's never had one; where a readout stood, each app showed a different kind of fact, and
  each pushed the appearance switch further down. Nothing is lost: the version is in the footer.
- **The appearance switch sits at the foot on every screen.** Streamlit ends the rail with 96px of
  padding, so the switch "pinned to the foot" floated well above it on every screen, and on a rail
  taller than the screen it sat below the fold. The rail now ends 16px under the switch (plus a
  phone's home-bar inset), and the switch is pinned: where the rail scrolls, it stays at the foot
  on the rail's own ground and the controls pass behind it. A rail that carries the page list pins
  it on a desktop at least 820px tall; on a smaller screen it is the rail's last item, 16px from
  its end, so a long page list never leaves it half-hidden over the controls.

## [v2.0.20] - 2026-11-19
### Shared with the family
- The fidelity block of `ui/theme.css` carries the landing grids that Tattva, Nishkarsh, Nivesa,
  Pragyam, Sanket and VAAYDO now share with Arthagati (three equal-height system panels; four
  output cards, 4-up, 2-up, 1-up). Nothing on this app's pages changes.

## [v2.0.19] - 2026-11-18
### Changed
- **One console, shared by the family.** `logger_config.py` is now the family console, the same file
  in all nine apps, as the fidelity block of `theme.css` is for the page. Seven consoles had grown
  from one design (five copies of the same module, two more embedded in Samhita and Swing) and
  drifted: rules 60 and 70 wide, phases written three ways, timers rounded to whole seconds
  ("[0s]"), colour codes written into captured logs, a second run id printed under the first.
- **One grammar.** The product's banner once per process; a run's masthead (title, version, one
  run id, its start); its inputs in a labelled block; numbered phases with their time; numbered
  steps that close with what they produced and how long they took; labels in one column, long
  values wrapping under it at 72 columns; ✓ ⚠ ✗ ℹ in their colours; result cards; and a closing
  line, RUN COMPLETE or RUN FAILED, with the run's time and its warning and error counts.
- **Library output joins the run.** yfinance's HTTP errors (`HTTP Error 401: Unauthorized{"finance":
  …}`), its "possibly delisted" notices and Python warnings (a pandas RuntimeWarning with its full
  site-packages path) printed raw into the middle of a run. Each now arrives as one dimmed ⚠ line
  naming its source, once per run, counted as a warning.
- **Colour only on a terminal**, so a captured log is plain text (`NO_COLOR` / `FORCE_COLOR` honoured).
- Market data and analysis history are runs, and the four price tiers timed steps.

### Fixed
- **The Yahoo batch quote tier works again.** It called `yf.YfData`, which yfinance no longer
  exports at the top level, so it failed on every load ("module 'yfinance' has no attribute
  'YfData'") and prices fell through to batch history and the exchange bhavcopy. Prices resolve
  from the live quote in one call again (all 30 holdings in about half a second; it took 2.4s
  across three tiers).
- The NSE bhavcopy was read and logged twice per resolution (the previous-close repair read the
  file again); the two share one read.

## [v2.0.18] - 2026-11-18
### Fixed
- **Numbers written as text read as numbers.** A table column whose numbers arrive already
  formatted ("1,901.70", "+3.4%", "₹25,575", "12.4×", "1,625.48 (−14.5%)") was read by its type,
  text, so it sat left-aligned in the tertiary ink like a column of labels, beside the right-aligned
  numbers of the same table. A column whose every value is a written number (a dash for a missing
  one allowed) is now a numeric column: right-aligned, tabular, in the primary ink, and one the
  table colours by sign takes its colour from the written sign. The label column stays a label,
  whatever it holds. Brought from VAAYDO, where it was built.

## [v2.0.17] - 2026-11-18
### Fixed
- **The appearance switch reaches the rail's foot.** The rail is meant to read identity →
  controls → settings, with the Slate / Paper switch pinned to its foot. It stayed under the last
  control instead in every app whose rail is shorter than the window: the rail's content column
  was only as tall as its content, so there was nothing to push against, and Streamlit 1.52 wraps
  a keyed container in a layout wrapper, so the pin sat on the inner block rather than on the
  column's item. The column now fills the rail and the wrapper takes the pin; a rail taller than
  the window scrolls as before. Found while bringing VAAYDO into the family.

## [v2.0.16] - 2026-11-17
### Fixed
- **Chart tooltips print rounded numbers.** Plotly.js 3.1, which Streamlit bundles, rejects a
  number format that pairs the sign flag with a fixed precision (`%{y:+.2f}`) and prints the raw
  float in its place: a tooltip read "Consensus : 0.2295574715461816 · NEUTRAL". Plain formats
  (`.2f`) were never affected, so the leak sat only in the signed readings. Every chart now passes
  through `fix_hover_formats` on its way to the page, which formats each signed value in Python
  and hands Plotly the finished string; a unified tooltip's header (the axis value) is rounded the
  same way. Measured by sweeping the pointer across every chart on every page.

## [v2.0.15] - 2026-11-16
### Fixed
- **The cursor and typed search text are visible on Paper.** Streamlit's base theme is the dark
  one, and its inputs carried that theme's near-white text colour into two places the theme never
  named: the blinking cursor in every text, number and date field, and the characters typed into
  a dropdown to filter it ("Select transaction", "Select security"). On Paper's white fields both
  measured 1.2:1, all but invisible. Both now take the page's ink: 17.7:1 on Paper, unchanged on
  Slate. A dropdown keeps its hidden cursor; the letters you type are their own feedback.

## [v2.0.14] - 2026-11-14
### Fixed
- **A rail button's label is sized for the button.** Every button in the sidebar is a full-width
  44px action, but its label was 10px, the size of the 30px buttons in the page and the 24px
  theme toggle, so "RUN ANALYSIS" filled 79 of its 195px. The rail's buttons now carry the type
  scale's 12px. Where the rail narrows to 200px (1024px and below) the tracking closes from
  0.08em to 0.04em so the longest label still sits on one line. The theme toggle, the collapse
  arrow and the compact buttons in the page are unchanged.

## [v2.0.13] - 2026-11-14
### Fixed
- **The sidebar stays open while you use a pop-up drawn from it on a phone.** Below 768px
  Streamlit collapses the sidebar on any press outside it, so a tap on the page dismisses the
  rail. A date picker's calendar is drawn in a pop-up layer outside the sidebar, so on a phone the
  first tap on a day or a month arrow counted as "outside" and the whole sidebar closed under the
  finger. Every pop-up now keeps its presses to itself, as dropdown menus always did, and only
  below 768px; a tap on the page beside the sidebar still dismisses it. The script that does this
  rides in a zero-height frame lifted out of the layout, so no block on any page moves.

## [v2.0.12] - 2026-11-14
### Fixed
- **Every label in the system's own faces.** Measured in all eight apps: every button, segmented
  control, tab and expander title rendered its label in Streamlit's Source Sans at 14-16px (the
  control was styled, but Streamlit wraps the label in a container that sets its own font). Labels
  now inherit their control's face; the ticker's separators, slider values and multiselect tags
  take the system's mono; one widget micro-label everywhere; page names at the rail's 12px; titles
  break into balanced lines instead of leaving one word on the last line.
- **One vertical rhythm.** A section's rule sat 24-72px below the block above it depending on what
  that block was; KPI cards sat flush on the panel below them; stacked card rows touched. Now:
  blocks in a section 16px apart, a boundary (section rule, page footer) 40px below the block
  above, a header 24px above its first block, a caption 8px under the block it describes. No
  doubled rule under a tab bar.
- **Rows keep one line and one height.** Cards in a row share the row's height (a row read
  162/132/132/147/147px); a row of buttons no longer drops its last button onto a line of its own
  on a tablet, and its buttons match when one label wraps.
- Section titles in Title Case and descriptions in sentence case throughout.

## [v2.0.11] - 2026-11-14
### Fixed
- **Nothing hidden under a panel's header band.** Streamlit slides the element after a markdown
  header 16px up beneath it; once the header took Pragyam's opaque band, that covered the top of
  charts drawn right under it (subplot titles, the labels of reference lines placed above the
  plot). A chart under a header now starts below the band, with its own 8px of air.
- **Column headings sit on the band's rule.** A table under a header row that also holds the
  window strip started 10px below the band; it now sits directly on the rule, as under every
  other header.
- **Values and names at the plot's edge are drawn whole** (they were cut by Plotly's plot-area
  clip), and **reference-line labels take their tone at full strength** (some reused their line's
  25% tint).

## [v2.0.10] - 2026-11-14
### Changed
- **Pragyam's panel chrome, across the family.** Every chart, table and readout panel's header
  (its context line, meta and chip) sits on a tinted band above a rule, as Pragyam's always did,
  so a panel reads as a labelled object and its content starts below the band; seven apps drew
  the header on the panel's own ground, where it ran into the first table row or the top of the
  plot. A header that shares its row with a window strip tints the whole row.
- **Pragyam's table rhythm.** Tables take 30px rows (were 27px in most apps) with the cell padding
  derived from the row height, so every row is exactly the height its frame is sized for: no
  clipped last row, and no blank strip under it.

## [v2.0.9] - 2026-11-14
### Fixed
- **One button face across the family.** Measured in all eight apps, in Paper and Slate, at rest
  and on hover, the primary (run) button had drifted into several faces: a grey rim on the accent
  fill and a light-grey hover with dark type (Paper's generic button rules outranked the primary's
  own), a dark label on the accent (a Paper rule inking every markdown paragraph reached the
  button's label — Sanket's Run Screener), and Streamlit's own sans at 8px corners (Pragyam). The
  generic rules no longer match the primary at all, and one face is stated once: accent fill and
  rim, white mono label, uppercase, 6px corners, each appearance's own darker accent on hover.
- **One segmented control.** The appearance switch's idle segments are unfilled with tertiary ink
  in every app (one filled them grey, one white, with three different label inks).

## [v2.0.8] - 2026-11-14
### Fixed
- **A panel's opening copy keeps its gap below the header's rule.** The header is markdown, and
  Streamlit's -16px bottom margin pulled the copy up under the rule: its first line sat 2px below
  the line. When text follows a header, the header keeps its full height, so the copy starts 18px
  below the rule, as in Arthagati's one-block panels. Charts and tables, which carry their own
  top inset, are unchanged.
- A toast's icon takes the accent (it kept the native near-white on Paper).
- *Return distribution:* the μ and VaR labels lean apart; centred, they collided whenever the
  two values were close (measured on a tablet).

## [v2.0.7] - 2026-11-14
### Fixed
- **A fidelity pass over every page.** Every page, tab and expander was scanned at 1440, 1024, 834
  and 390px in Paper and Slate for clipped or overlapping text, content past its panel or the
  page, chart-label collisions, native-theme colours on Paper and unreadable contrast; each
  defect was fixed at the rule that caused it.
  - *Panel header rows wrap.* On a phone a header's control (the 3M…ALL window strip) was pushed
    wholly outside its panel, invisible and untappable; it now drops to its own line.
  - *Nothing in the rail is cut with an ellipsis.* Page names on the 200px tablet rail, the
    tagline, and a select's value wrap instead.
  - *The page no longer drags sideways.* A KPI card's hidden tooltip opened to the right of an
    icon in the card's top-right corner and widened the page by 171px; it opens over its card.
  - *No native near-white or near-black on Paper.* The open-rail chevron (the only way to the
    navigation on a phone or tablet), help marks, slider min/max labels, expander rows and
    borders, toasts and unstyled widget labels are painted from tokens.
  - *Fields share one height.* A text input's wrapper kept a transparent 1px border, so every
    text field was 2px taller than the select or number field beside it.
  - *The instrument chip* no longer clips the tops of its capitals.
  - *Charts:* reference-line labels (Max drawdown, Target, Market, 50%, 80%) sit inside the plot
    instead of past its edge; value labels get room on narrow screens; the gain waterfall's names
    are vertical (every other one on a tablet or phone); the monthly heatmap's values hide on a
    phone (tap readout); the contribution chart's subplot titles fit half a phone.

## [v2.0.6] - 2026-11-13
### Fixed
- **Nothing sits on a panel's edge.**
  - *Charts.* The chart box's 8px padding only displaced the figure, because Streamlit fixes that box
    at the figure's height: 8px out of its bottom (onto a footer's rule, or under the panel's
    clipping edge: the x labels, a bottom legend) and, on phones, 16px past the panel's right edge
    (the last x tick read "10(", the legend's end was cut). The top and bottom inset is now padding
    on the chart's container, and the figure fits inside it; the side inset is the figure's own
    margins (`PLOTLY_MARGIN` l/r +8).
  - *A panel's last line.* Streamlit gives every markdown block a -16px bottom margin, so a panel
    that clips at `overflow: hidden` ended 16px before its body did. Body markdown inside a panel
    keeps a zero margin, so a wrapped last line is no longer cut on a phone.
  - *Panel headers.* A long context line (instrument · window · units) wraps at word breaks instead
    of running off the panel on a phone.

## [v2.0.5] - 2026-11-13

### Fixed
- **The chosen day reads as one disc.** The previous fix filled the day's inner box while BaseWeb
  still drew its own selection ring around it (a square inside a circle). The fill now goes on that
  ring (the cell's `::after`) and the inner box stays clear: one accent disc with a white number,
  in both appearances.

## [v2.0.4] - 2026-11-13

### Fixed
- **The date picker's chosen day had no fill.** This BaseWeb build marks the chosen day with
  `aria-label="Selected. …"`, not `aria-selected`, so the calendar block's reinstatement never
  matched and its transparent reset wiped the fill. The chosen day is filled from the accent again,
  in both appearances.

## [v2.0.3] - 2026-11-10

### Fixed
- **Black bands on phones in dark mode.** With both `[theme.light]` and `[theme.dark]` in
  `.streamlit/config.toml`, Streamlit's native widgets followed the viewer's OS while the app
  follows its Paper/Slate toggle: on a dark-mode phone in Paper, the date picker's empty cells
  and the tab strip's overflow fade were painted near-black. The config now has exactly one
  `[theme]` section (a fixed native layer for every viewer, as in Pragyam), the calendar is
  painted from the app's own tokens in both appearances (Pragyam's calendar block), and the
  tab-strip fade uses the page background token.

## [v2.0.2] - 2026-11-10

### Changed
- **Tattva's tab icon.** The browser-tab icon is Tattva's exact mark (its cobalt
  ring-and-line, `#3D6FE8`, in Tattva's own base64 encoding), as in Nishkarsh, Nivesa and Swing,
  so the apps' tabs match. It was the same mark in a lighter blue (`#4C7DF0`).

## [v2.0.1] - 2026-11-10

### Fixed
- **iPad portrait: a blank strip when the sidebar is collapsed.** At 1024px and below the
  narrow-rail floor (200px) also held the collapsed sidebar's slot in the layout; it now applies
  only while the sidebar is open.
- **Rows of columns stopped 16px short** of the panels around them (KPI strips, card rows):
  Streamlit's column basis relies on flex-grow, which the design system turns off; each unwrapped
  row now gets the exact basis for its column count.
- **Tables lost their bottom 8px**: the gap under the panel header was a margin on the table's
  iframe that its container did not account for; it is now container padding the iframe height
  includes.
- **Tables lost their last row**: cell padding rendered ~30px rows against the 27px budget the
  iframe is sized by; padding now derives from the row height.
- Same fixes as Tattva 2.8.1, Nishkarsh 2.5.2–2.5.3 and Nivesa 3.0.1.

## [v1.2.0] - 2026-06-04

### Added
- **Secondary data infrastructure** — a multi-source fallback that resolves prices when Yahoo Finance is unresponsive or returns gaps. yfinance remains the primary source; only the symbols it cannot price are handed off. Per exchange, live-first with an EOD bhavcopy backstop:
  - **NSE**: live via NseKit (`cm_live_equity_full_info`), EOD via jugaad-data bhavcopy
  - **BSE**: live via `bse` (`quote`), EOD via `bse` bhavcopy
- A symbol classifier that honours the existing portfolio convention (no dot → NSE `.NS`; `.BO` → BSE) and adapts it to each source's required naming — the `Summary Report.xlsx` format is unchanged.
- **Curated terminal log** for the data pipeline — colored, sectioned console output (primary attempt, per-exchange routing, per-source resolution, boxed resolution summary) for both the dashboard price fetch and analysis history fetch.
- **Themed progress card** (gold accent, matching the design system) shown during data loads in both Dashboard and Analysis modes; re-armed on "Refresh Prices".

### Changed
- **Renamed the application from SWING to SAMHITA (संहिता).** The entry point is now `samhita.py` (run with `streamlit run samhita.py`); the portfolio data format (`Summary Report.xlsx`) and all behavior are unchanged.
- All native Streamlit cache spinners silenced; fetch diagnostics now route to the terminal log so the UI surface stays cohesive.
- **Unified vertical rhythm** across the layout — a single scale-based system: base 16px, binding tier 28px (header→content, tabs→content), major separation 40px (hero, section→section, KPI→tabs). The base flow gap is pinned to the token scale rather than relying on Streamlit's implicit default.
- Removed the redundant "Portfolio Snapshot" section header so the KPI row sits directly below the masthead.

### Fixed
- Eliminated a stray floating divider under the tab strip (a duplicate of the tab underline drawn by both CSS and baseweb's native track) and closed the empty gap its removal left.
- Collapsed phantom vertical gaps left by emptied progress-card placeholders.
- De-duplicated the terminal resolution summary on Streamlit's first-load double-run.
- Suppressed noisy upstream warnings in the curated log: yfinance `auto_adjust` `FutureWarning` (now explicit on all downloads) and pandas `pct_change` `fill_method` `FutureWarning`.

### Dependencies
- Added `NseKit`, `jugaad-data>=0.33.1`, and `bse` for the secondary data sources.

---

## [v1.1.1] - 2026-04-05

### Changed
- Modernized import organization for better readability and maintainability
- Added comprehensive type hints to all public functions for improved IDE support
- Enhanced function documentation with clear docstrings

### Fixed
- Corrected installation command in README.md (`streamlit run swing.py` instead of `app.py`)
- Removed unused `base64` import from main entry point

### Removed
- Eliminated dead code and unreachable execution paths
- Cleaned up redundant variable assignments and commented-out legacy code

### Security
- Ensured all data fetching functions have proper error handling and fallback values
- Validated production-ready configuration for client deployment

---

## [v1.1.0] - Previous Release

Institutional-grade analytics, benchmark comparison, advanced metrics.

### Added
- Institutional-grade analytics engine with 30+ performance metrics
- NIFTY 50 benchmark comparison with Alpha, Beta, R-Squared, Tracking Error
- Advanced risk metrics: Sharpe, Sortino, Calmar, VaR, CVaR, Information Ratio
- Rolling analytics (Sharpe and Beta with dynamic windows)
- Monthly returns heatmap with YTD column
- Drawdown analysis with underwater equity curve
- Holding attribution analysis

---

## [v1.0.0] - Initial Release

### Added
- Initial release with portfolio tracking and basic analytics
- Real-time price fetching from Yahoo Finance
- Dashboard mode with performance analysis and holdings analytics
- Excel data import and export functionality
