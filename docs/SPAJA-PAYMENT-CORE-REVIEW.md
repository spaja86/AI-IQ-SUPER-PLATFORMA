# SPAJA PAYMENT CORE — review candidate

Base: `f6c2be5b25d5849193c9067b1f3f5aa67480d4ef`.
Scope: legacy Novčanik ledger and an isolated transaction reference model.
This is not a production or regulatory approval. No migrations, financial
operations, external payment provider calls, or live configuration changes.

## Implemented and locally tested

- Ledger arithmetic uses integer units internally, with a checked legacy JS
  number interface (8 decimal places, maximum absolute amount 40,000,000).
  Sub-unit amounts, non-finite values, unsafe balances, overflow and unmatched
  journal pairs are rejected. Larger or higher-precision balances require a
  separate decimal-string API; asset-specific precision is a subsequent task.
  Review all existing exchange consumers before adoption.
- Sandbox model uses SQLite BEGIN IMMEDIATE, a scoped unique request receipt,
  payload binding, conditional debit, paired journal entries and rollback.
  It accepts synthetic same-asset units and synthetic test owners only.
  It is not connected to the existing routes or Supabase.
- Local unit test result: 30/30 ledger tests and 9/9 sandbox tests. The suite
  includes 100 concurrent duplicate requests (one applies, 99 replays) and 20
  distinct concurrent requests against insufficient aggregate funds (one applies).
  Node 24 TS stripping was used with import extensions adjusted on temporary
  execution copies only. Python standard-library test runner used for sandbox.

## Repeatable local test commands

From the full repository with existing dependencies:
```sh
npx tsx src/tests/lib/novcanik-ledger.test.ts
python3 -m unittest discover -s scripts/spaja-payment-core -p 'test_*.py' -v
```

## Next integration acceptance gates (not implemented by this change)

1. Supabase/Postgres test-only migration and RPC: authenticated subject from
   server verification, explicit allowed asset/currency, decimal strings or
   exact minor units, account locks acquired in deterministic order, balance
   constraints, paired journal postings and unique (user, operation, key)
   request receipts with canonical payload binding, all within one transaction.
   Check concurrency, rollback, retries, RLS/execute permissions and migration
   compatibility against an isolated database. Do not use the old parallel
   ledger/balance update as a fallback for a failed RPC.
2. Currency/asset conversion: validated quote ID, expiry, units, fees and
   balancing accounts; no 1:1 assumption for actual currencies.
3. SpajaboxLIVE adapter: use the existing authenticated server identity and
   verified passkey proof with server-side scope/audience, expiry, single-use
   storage and operation digest. A read-only passkey assertion is not a payment
   authorization. Never send a private key or access token through chat.
4. External API: owner-supplied verified sandbox URL, OpenAPI schema, test
   credentials stored in secret manager, signed result/webhook and reconciliation.
   Keep demo and real routes separate. Stripe is not a dependency of this work.
5. Release: reviewed migration, full CI, isolated integration verification,
   operations and independent authorization. Real operations remain disabled
   in SpajaboxLIVE until separately verified and approved.

Internal verification status: LOCAL_TEST_PASS / PRODUCTION_NOT_VERIFIED.
No certificate of live execution or financial licensing is issued.
