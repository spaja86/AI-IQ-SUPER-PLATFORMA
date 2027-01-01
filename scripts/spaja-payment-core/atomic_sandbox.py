"""Sandbox-only reference implementation. No network, real accounts, or payment execution."""
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts(
  owner TEXT NOT NULL, account TEXT NOT NULL, units INTEGER NOT NULL CHECK(units >= 0),
  PRIMARY KEY(owner, account));
CREATE TABLE IF NOT EXISTS receipts(
  owner TEXT NOT NULL, request_key TEXT NOT NULL, src TEXT NOT NULL, dst TEXT NOT NULL,
  units INTEGER NOT NULL CHECK(units > 0), PRIMARY KEY(owner, request_key));
CREATE TABLE IF NOT EXISTS journal(
  owner TEXT NOT NULL, request_key TEXT NOT NULL, account TEXT NOT NULL,
  direction INTEGER NOT NULL CHECK(direction IN (-1,1)), units INTEGER NOT NULL CHECK(units > 0),
  PRIMARY KEY(owner, request_key, direction),
  FOREIGN KEY(owner, request_key) REFERENCES receipts(owner, request_key),
  FOREIGN KEY(owner, account) REFERENCES accounts(owner, account));
"""

def connect(path: Path):
    db = sqlite3.connect(path, timeout=30, isolation_level=None)
    db.execute("PRAGMA foreign_keys = ON")
    return db

def setup(path: Path):
    with connect(path) as db:
        db.executescript(SCHEMA)

def transfer(path: Path, *, owner: str, key: str, src: str, dst: str, units: int, fault=False):
    """Transfer synthetic same-asset units; caller identity is supplied by tests only."""
    if not owner.startswith("test-") or type(units) is not int or not (0 < units <= 10**12):
        raise ValueError("invalid sandbox owner or amount")
    if not key or len(key) > 255 or src == dst:
        raise ValueError("invalid request")
    db = connect(path)
    try:
        db.execute("BEGIN IMMEDIATE")
        prior = db.execute("SELECT src,dst,units FROM receipts WHERE owner=? AND request_key=?", (owner,key)).fetchone()
        if prior is not None:
            if prior != (src,dst,units):
                raise ValueError("idempotency conflict")
            db.execute("COMMIT")
            return "replay"
        if db.execute("UPDATE accounts SET units=units-? WHERE owner=? AND account=? AND units>=?", (units,owner,src,units)).rowcount != 1:
            raise ValueError("insufficient funds or missing account")
        if fault:
            raise RuntimeError("injected failure after debit")
        if db.execute("UPDATE accounts SET units=units+? WHERE owner=? AND account=?", (units,owner,dst)).rowcount != 1:
            raise ValueError("missing destination")
        db.execute("INSERT INTO receipts VALUES(?,?,?,?,?)", (owner,key,src,dst,units))
        db.executemany("INSERT INTO journal VALUES(?,?,?,?,?)", [(owner,key,src,-1,units),(owner,key,dst,1,units)])
        db.execute("COMMIT")
        return "applied"
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise
    finally:
        db.close()
