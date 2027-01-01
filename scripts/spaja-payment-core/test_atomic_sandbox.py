import concurrent.futures
import tempfile
import unittest
from pathlib import Path
from atomic_sandbox import connect, setup, transfer

class AtomicSandboxTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "sandbox.sqlite"
        setup(self.path)
        with connect(self.path) as db:
            db.executemany("INSERT INTO accounts VALUES(?,?,?)",
                [('test-a','src',100),('test-a','dst',0),('test-b','src',100),('test-b','dst',0)])
    def send(self, key='k1', units=40, owner='test-a', **kwargs):
        return transfer(self.path,owner=owner,key=key,src='src',dst=kwargs.pop('dst','dst'),units=units,**kwargs)
    def state(self, owner='test-a'):
        with connect(self.path) as db:
            return (db.execute("SELECT account,units FROM accounts WHERE owner=? ORDER BY account",(owner,)).fetchall(),
                db.execute("SELECT count(*),coalesce(sum(direction*units),0) FROM journal WHERE owner=?",(owner,)).fetchone())
    def test_balanced(self):
        self.assertEqual(self.send(),'applied')
        self.assertEqual(self.state(),([('dst',40),('src',60)],(2,0)))
    def test_rollback(self):
        before=self.state()
        with self.assertRaises(RuntimeError): self.send(fault=True)
        self.assertEqual(self.state(),before)
        self.assertEqual(self.send(),'applied')
    def test_missing_destination(self):
        before=self.state()
        with self.assertRaises(ValueError): self.send(dst='missing')
        self.assertEqual(self.state(),before)
    def test_duplicates(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
            results=list(pool.map(lambda _: self.send(),range(100)))
        self.assertEqual(results.count('applied'),1)
        self.assertEqual(results.count('replay'),99)
        self.assertEqual(self.state(),([('dst',40),('src',60)],(2,0)))
    def test_distinct_keys_cannot_overspend(self):
        def attempt(i):
            try: return self.send(key=f"k{i}",units=60)
            except ValueError: return 'rejected'
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(attempt,range(20)))
        self.assertEqual(results.count('applied'),1)
        self.assertEqual(results.count('rejected'),19)
        self.assertEqual(self.state(),([('dst',60),('src',40)],(2,0)))
    def test_conflicting_payload(self):
        self.send()
        before=self.state()
        with self.assertRaises(ValueError): self.send(units=41)
        self.assertEqual(self.state(),before)
    def test_scope(self):
        self.send()
        self.assertEqual(self.send(owner='test-b'),'applied')
        self.assertEqual(self.state('test-b'),([('dst',40),('src',60)],(2,0)))
    def test_restart(self):
        self.send()
        # Every invocation uses a fresh connection to the same durable file.
        self.assertEqual(self.send(),'replay')
        self.assertEqual(self.state(),([('dst',40),('src',60)],(2,0)))
    def test_invalid_inputs(self):
        before=self.state()
        for amount in [0,-1,1.5,True,10**12+1]:
            with self.assertRaises(ValueError): self.send(units=amount)
        with self.assertRaises(ValueError): self.send(owner='production')
        self.assertEqual(self.state(),before)

if __name__ == '__main__':
    unittest.main()
