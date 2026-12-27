"""The record's tables. Changes to them are numbered steps, applied in order when a record is opened.

Money and quantities are stored as text, exactly as they were given; never as floating numbers.
"""

from __future__ import annotations

import sqlite3

_STEPS = ["""
CREATE TABLE user (id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE COLLATE NOCASE, name TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL CHECK (role IN ('owner','admin','user')), password TEXT, invite TEXT, invite_until TEXT,
    session_key TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE family (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE);
CREATE TABLE entity (id INTEGER PRIMARY KEY, family_id INTEGER NOT NULL REFERENCES family(id) ON DELETE CASCADE,
    name TEXT NOT NULL COLLATE NOCASE, UNIQUE (family_id, name));
CREATE TABLE broker (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE);
CREATE TABLE portfolio (id INTEGER PRIMARY KEY, family_id INTEGER NOT NULL REFERENCES family(id),
    entity_id INTEGER REFERENCES entity(id) ON DELETE SET NULL, name TEXT NOT NULL COLLATE NOCASE,
    full_name TEXT NOT NULL DEFAULT '', broker_id INTEGER REFERENCES broker(id), trading INTEGER NOT NULL DEFAULT 0,
    aside INTEGER NOT NULL DEFAULT 0, locked INTEGER NOT NULL DEFAULT 0, UNIQUE (family_id, name));
CREATE TABLE grp (id INTEGER PRIMARY KEY, family_id INTEGER NOT NULL REFERENCES family(id) ON DELETE CASCADE,
    name TEXT NOT NULL COLLATE NOCASE, UNIQUE (family_id, name));
CREATE TABLE grp_member (grp_id INTEGER NOT NULL REFERENCES grp(id) ON DELETE CASCADE,
    portfolio_id INTEGER NOT NULL REFERENCES portfolio(id) ON DELETE CASCADE, PRIMARY KEY (grp_id, portfolio_id));
CREATE TABLE access (user_id INTEGER NOT NULL REFERENCES user(id) ON DELETE CASCADE,
    family_id INTEGER REFERENCES family(id) ON DELETE CASCADE, portfolio_id INTEGER REFERENCES portfolio(id) ON DELETE CASCADE,
    can_read INTEGER NOT NULL DEFAULT 0, can_write INTEGER NOT NULL DEFAULT 0, can_import INTEGER NOT NULL DEFAULT 0,
    CHECK ((family_id IS NULL) <> (portfolio_id IS NULL)));
CREATE TABLE import (id INTEGER PRIMARY KEY, portfolio_id INTEGER NOT NULL REFERENCES portfolio(id) ON DELETE CASCADE,
    file TEXT NOT NULL, kind TEXT NOT NULL, rows INTEGER NOT NULL, added INTEGER NOT NULL, aside INTEGER NOT NULL DEFAULT 0,
    at TEXT NOT NULL, user_id INTEGER NOT NULL, undone_at TEXT);
CREATE TABLE asset (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, cls TEXT NOT NULL DEFAULT 'EQ',
    symbol TEXT NOT NULL DEFAULT '', isin TEXT NOT NULL DEFAULT '', import_id INTEGER);
CREATE TABLE txn (id INTEGER PRIMARY KEY, portfolio_id INTEGER NOT NULL REFERENCES portfolio(id) ON DELETE CASCADE,
    asset_id INTEGER NOT NULL REFERENCES asset(id), date TEXT NOT NULL, kind TEXT NOT NULL, qty TEXT NOT NULL DEFAULT '0',
    price TEXT NOT NULL DEFAULT '0', brokerage TEXT NOT NULL DEFAULT '0', charges TEXT NOT NULL DEFAULT '0',
    amount TEXT NOT NULL DEFAULT '0', acquired TEXT, link INTEGER REFERENCES asset(id), ratio TEXT,
    broker_id INTEGER REFERENCES broker(id), contract TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '',
    pair INTEGER, fp TEXT, import_id INTEGER REFERENCES import(id));
CREATE INDEX txn_place ON txn (portfolio_id, date, id);
CREATE UNIQUE INDEX txn_once ON txn (portfolio_id, fp) WHERE fp IS NOT NULL;
CREATE TABLE price (asset_id INTEGER NOT NULL REFERENCES asset(id) ON DELETE CASCADE, date TEXT NOT NULL,
    price TEXT NOT NULL, PRIMARY KEY (asset_id, date));
CREATE TABLE setting (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE audit (id INTEGER PRIMARY KEY, at TEXT NOT NULL, user_id INTEGER, action TEXT NOT NULL,
    what TEXT NOT NULL DEFAULT '', portfolio_id INTEGER, before TEXT, after TEXT);
""", """
ALTER TABLE txn ADD COLUMN exchange TEXT NOT NULL DEFAULT '';
ALTER TABLE txn ADD COLUMN settlement TEXT NOT NULL DEFAULT '';
ALTER TABLE txn ADD COLUMN levies TEXT;
CREATE TABLE trade (portfolio_id INTEGER NOT NULL REFERENCES portfolio(id) ON DELETE CASCADE, mark TEXT NOT NULL,
    txn_id INTEGER NOT NULL REFERENCES txn(id) ON DELETE CASCADE, PRIMARY KEY (portfolio_id, mark)) WITHOUT ROWID;
CREATE INDEX trade_txn ON trade (txn_id);
CREATE TABLE account (source TEXT NOT NULL, code TEXT NOT NULL, portfolio_id INTEGER NOT NULL REFERENCES portfolio(id) ON DELETE CASCADE,
    PRIMARY KEY (source, code));
CREATE TABLE alias (source TEXT NOT NULL, name TEXT NOT NULL COLLATE NOCASE, asset_id INTEGER NOT NULL REFERENCES asset(id) ON DELETE CASCADE,
    PRIMARY KEY (source, name));
CREATE TABLE template (sign TEXT PRIMARY KEY, name TEXT NOT NULL, columns TEXT NOT NULL);
""", """
ALTER TABLE txn ADD COLUMN tds TEXT NOT NULL DEFAULT '0';
ALTER TABLE txn ADD COLUMN task_id INTEGER;
ALTER TABLE portfolio ADD COLUMN tds INTEGER NOT NULL DEFAULT 0;
ALTER TABLE portfolio ADD COLUMN tds_rate TEXT NOT NULL DEFAULT '';
ALTER TABLE portfolio ADD COLUMN tds_floor TEXT NOT NULL DEFAULT '';
ALTER TABLE asset ADD COLUMN tax TEXT NOT NULL DEFAULT '';
CREATE TABLE task (id INTEGER PRIMARY KEY, what TEXT NOT NULL, added INTEGER NOT NULL, at TEXT NOT NULL, user_id INTEGER NOT NULL, undone_at TEXT);
""", """
CREATE TABLE strategy (id INTEGER PRIMARY KEY, family_id INTEGER NOT NULL REFERENCES family(id) ON DELETE CASCADE,
    name TEXT NOT NULL COLLATE NOCASE, goal INTEGER NOT NULL DEFAULT 0, UNIQUE (family_id, name));
CREATE TABLE assignment (strategy_id INTEGER NOT NULL REFERENCES strategy(id) ON DELETE CASCADE,
    txn_id INTEGER NOT NULL REFERENCES txn(id) ON DELETE CASCADE, qty TEXT NOT NULL DEFAULT '', PRIMARY KEY (strategy_id, txn_id)) WITHOUT ROWID;
CREATE INDEX assignment_txn ON assignment (txn_id);
CREATE TABLE adviser (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, email TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '');
CREATE TABLE advised (portfolio_id INTEGER NOT NULL REFERENCES portfolio(id) ON DELETE CASCADE, asset_id INTEGER REFERENCES asset(id) ON DELETE CASCADE,
    adviser_id INTEGER NOT NULL REFERENCES adviser(id) ON DELETE CASCADE);
CREATE UNIQUE INDEX advised_once ON advised (portfolio_id, ifnull(asset_id, 0));
CREATE TABLE blend (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, parts TEXT NOT NULL);
CREATE TABLE benchmark (kind TEXT NOT NULL, place INTEGER NOT NULL, what TEXT NOT NULL, PRIMARY KEY (kind, place)) WITHOUT ROWID;
CREATE TABLE saved (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, report TEXT NOT NULL, name TEXT NOT NULL COLLATE NOCASE, choices TEXT NOT NULL,
    UNIQUE (user_id, report, name));
CREATE TABLE made (id INTEGER PRIMARY KEY, at TEXT NOT NULL, user_id INTEGER NOT NULL, report TEXT NOT NULL, place TEXT NOT NULL, days TEXT NOT NULL,
    choices TEXT NOT NULL);
""", """
DELETE FROM benchmark WHERE (kind='portfolio' AND place NOT IN (SELECT id FROM portfolio)) OR (kind='group' AND place NOT IN (SELECT id FROM grp)) OR (kind='family' AND place NOT IN (SELECT id FROM family));
CREATE TRIGGER benchmark_portfolio AFTER DELETE ON portfolio BEGIN DELETE FROM benchmark WHERE kind='portfolio' AND place=old.id; END;
CREATE TRIGGER benchmark_group AFTER DELETE ON grp BEGIN DELETE FROM benchmark WHERE kind='group' AND place=old.id; END;
CREATE TRIGGER benchmark_family AFTER DELETE ON family BEGIN DELETE FROM benchmark WHERE kind='family' AND place=old.id; END;
INSERT OR IGNORE INTO assignment SELECT a.strategy_id, u.id, a.qty FROM assignment a JOIN strategy s ON s.id=a.strategy_id JOIN txn t ON t.id=a.txn_id
    JOIN txn u ON u.pair=t.pair AND u.id<>t.id JOIN portfolio p ON p.id=u.portfolio_id AND p.family_id=s.family_id
    WHERE t.kind IN ('TRANSFER_IN','TRANSFER_OUT');
""", """
CREATE TABLE looked (portfolio_id INTEGER PRIMARY KEY REFERENCES portfolio(id) ON DELETE CASCADE, day TEXT NOT NULL);
CREATE TABLE let_be (portfolio_id INTEGER NOT NULL REFERENCES portfolio(id) ON DELETE CASCADE, what TEXT NOT NULL, mark TEXT NOT NULL,
    at TEXT NOT NULL, user_id INTEGER NOT NULL, PRIMARY KEY (portfolio_id, what, mark)) WITHOUT ROWID;
CREATE TABLE checked (portfolio_id INTEGER PRIMARY KEY REFERENCES portfolio(id) ON DELETE CASCADE, day TEXT NOT NULL, file TEXT NOT NULL,
    lines TEXT NOT NULL, at TEXT NOT NULL, user_id INTEGER NOT NULL);
""", """
CREATE TABLE client (id INTEGER PRIMARY KEY, portfolio_id INTEGER NOT NULL REFERENCES portfolio(id) ON DELETE CASCADE,
    broker_id INTEGER REFERENCES broker(id), code TEXT NOT NULL DEFAULT '' COLLATE NOCASE, import_id INTEGER);
CREATE UNIQUE INDEX client_once ON client (ifnull(broker_id, 0), code) WHERE code<>'';
UPDATE OR IGNORE alias SET source='Religare trade book' WHERE source='Trade History Cash';
INSERT OR IGNORE INTO broker (name) SELECT 'Zerodha' FROM account WHERE source='Zerodha tradebook';
INSERT OR IGNORE INTO broker (name) SELECT 'Religare' FROM account WHERE source IN ('Religare trade book','Trade History Cash');
INSERT OR IGNORE INTO client (portfolio_id, broker_id, code) SELECT a.portfolio_id, b.id, a.code FROM account a LEFT JOIN broker b
    ON b.name = CASE a.source WHEN 'Zerodha tradebook' THEN 'Zerodha' WHEN 'Religare trade book' THEN 'Religare' WHEN 'Trade History Cash' THEN 'Religare' END
    ORDER BY a.source;
INSERT INTO client (portfolio_id, broker_id) SELECT id, broker_id FROM portfolio p WHERE broker_id IS NOT NULL
    AND NOT EXISTS (SELECT 1 FROM client c WHERE c.portfolio_id=p.id AND c.broker_id=p.broker_id);
UPDATE portfolio SET broker_id=NULL;
DROP TABLE account;
ALTER TABLE template ADD COLUMN broker TEXT NOT NULL DEFAULT '';
ALTER TABLE import ADD COLUMN account TEXT NOT NULL DEFAULT '';
ALTER TABLE import ADD COLUMN upto TEXT NOT NULL DEFAULT '';
"""]


class NewerRecord(Exception):
    """The record was written by a later version of the app than this one."""


def migrate(con: sqlite3.Connection) -> None:
    have = con.execute("PRAGMA user_version").fetchone()[0]
    if have > len(_STEPS):
        raise NewerRecord("The record was saved by a newer version of Samhita. Update the app to open it.")
    for n, step in enumerate(_STEPS[have:], have + 1):
        con.executescript(step)
        con.execute(f"PRAGMA user_version={n}")
