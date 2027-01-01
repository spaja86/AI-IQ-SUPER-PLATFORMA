"""Test a fresh local PostgreSQL service only; all data are synthetic."""
import concurrent.futures
import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = "spaja_payment_sandbox"
# Never accept user-configured DSNs, PGHOST, or production credentials.
# The runner must supply a disposable postgres:17 service on loopback:55432.
ENV = {k:v for k,v in os.environ.items() if not k.startswith("PG")}
ENV.update(PGPASSWORD="sandbox-only", PGCONNECT_TIMEOUT="3", PGOPTIONS="-c statement_timeout=15000 -c lock_timeout=10000", PGPASSFILE="/dev/null")

def sql(statement, *, check=True):
    if not shutil.which("psql"):
        raise RuntimeError("psql is not installed; no PostgreSQL tests executed")
    p=subprocess.run(["psql","-X","-qAt","-v","ON_ERROR_STOP=1","-h","127.0.0.1","-p","55432","-U","postgres","-d",DB,"-c",statement],
                     env=ENV,capture_output=True,text=True,timeout=25)
    if check and p.returncode:
        raise AssertionError(p.stderr)
    return p

def transfer(owner="test-a",key="k",source="a",destination="b",asset="TEST",units="40",check=True):
    # Test inputs are hardcoded synthetic literals, not user-controlled.
    args=[owner,key,source,destination,asset,units]
    literals=",".join("'" + arg.replace("'","''") + "'" for arg in args)
    r=sql("SELECT spaja_payment_sandbox.transfer("+literals+");", check=check)
    return json.loads(r.stdout) if check else r

def balances(owner="test-a"):
    return sql("SELECT account_id||':'||units FROM spaja_payment_sandbox.accounts WHERE owner_id='"+owner+"' ORDER BY account_id").stdout.strip().splitlines()

class TestPostgres(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("SPAJA_PG_DISPOSABLE") != "YES":
            raise RuntimeError("Refuse execution: confirm a newly created disposable local database")
        # Schema must be absent; never drop or replace a pre-existing schema.
        sql((ROOT/"schema.sql").read_text())

    def setUp(self):
        # Only our test schema, created by this run, is reset.
        sql("TRUNCATE spaja_payment_sandbox.journal,spaja_payment_sandbox.receipts,spaja_payment_sandbox.accounts;"
            "INSERT INTO spaja_payment_sandbox.accounts VALUES "
            "('test-a','a','TEST',100),('test-a','b','TEST',0),('test-b','a','TEST',100),('test-b','b','TEST',0),('test-a','c','TEST2',0);")

    def test_balanced(self):
        self.assertEqual(transfer()["status"],"applied")
        self.assertEqual(balances(),["a:60","b:40","c:0"])
        self.assertEqual(sql("SELECT count(*)||':'||sum(direction*units) FROM spaja_payment_sandbox.journal").stdout.strip(),"2:0")

    def test_replay_concurrent(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
            outcomes=list(pool.map(lambda _: transfer()["status"],range(100)))
        self.assertEqual(outcomes.count("applied"),1)
        self.assertEqual(outcomes.count("replay"),99)
        self.assertEqual(balances(),["a:60","b:40","c:0"])

    def test_concurrent_overspend(self):
        def attempt(i):
            r=transfer(key="k"+str(i),units="60",check=False)
            return "applied" if r.returncode==0 else r.stderr
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
            outcomes=list(pool.map(attempt,range(20)))
        self.assertEqual(outcomes.count("applied"),1)
        self.assertEqual(sum("INSUFFICIENT_UNITS" in x for x in outcomes),19)
        self.assertEqual(balances(),["a:40","b:60","c:0"])

    def test_payload_conflict(self):
        transfer()
        self.assertIn("IDEMPOTENCY_CONFLICT",transfer(units="41",check=False).stderr)
        self.assertEqual(balances(),["a:60","b:40","c:0"])

    def test_owner_scope(self):
        transfer()
        self.assertEqual(transfer(owner="test-b")["status"],"applied")
        self.assertEqual(balances("test-b"),["a:60","b:40"])

    def test_missing_or_cross_asset(self):
        self.assertIn("ACCOUNT_OR_ASSET_NOT_FOUND",transfer(destination="c",check=False).stderr)
        self.assertEqual(balances(),["a:100","b:0","c:0"])

    def test_rollback_after_debit(self):
        # Destination overflows numeric(30,0) after debit. Both changes and the
        # receipt must roll back; no debug backdoor is needed in the function.
        sql("UPDATE spaja_payment_sandbox.accounts SET units=999999999999999999999999999999 WHERE owner_id='test-a' AND account_id='b'")
        before=balances()
        self.assertNotEqual(transfer(check=False).returncode,0)
        self.assertEqual(balances(),before)
        self.assertEqual(sql("SELECT count(*) FROM spaja_payment_sandbox.receipts").stdout.strip(),"0")
        self.assertEqual(sql("SELECT count(*) FROM spaja_payment_sandbox.journal").stdout.strip(),"0")

    def test_exact_large_amount(self):
        sql("UPDATE spaja_payment_sandbox.accounts SET units=900000000000000000000000000000 WHERE owner_id='test-a' AND account_id='a'")
        self.assertEqual(transfer(units="1")["source_after"],"899999999999999999999999999999")
        self.assertEqual(balances()[1],"b:1")

    def test_invalid_amounts(self):
        for value in ("0","-1","1.5","1e3","01","NaN","1000000000000000000000000000000"):
            self.assertIn("INVALID_SANDBOX_REQUEST",transfer(units=value,check=False).stderr)
        self.assertEqual(balances(),["a:100","b:0","c:0"])

    def test_unprivileged_role(self):
        # PUBLIC cannot use the schema/function, even after granting DB CONNECT.
        result=sql("BEGIN; CREATE ROLE spaja_sandbox_guest NOLOGIN; SET LOCAL ROLE spaja_sandbox_guest; SELECT spaja_payment_sandbox.transfer('test-a','k','a','b','TEST','1'); ROLLBACK;",check=False)
        self.assertNotEqual(result.returncode,0)
        self.assertIn("permission denied",result.stderr.lower())
        self.assertEqual(balances(),["a:100","b:0","c:0"])

if __name__ == "__main__":
    unittest.main(verbosity=2)
