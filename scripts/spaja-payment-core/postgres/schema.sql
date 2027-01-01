-- Test-only PostgreSQL reference; never install in Supabase production.
-- Run with psql -X -v ON_ERROR_STOP=1 against a fresh spaja_payment_sandbox database.
BEGIN;
DO $guard$
BEGIN
  IF current_database() <> 'spaja_payment_sandbox' THEN
    RAISE EXCEPTION 'Dedicated sandbox database required';
  END IF;
END;
$guard$;

CREATE SCHEMA spaja_payment_sandbox;
REVOKE ALL ON SCHEMA spaja_payment_sandbox FROM PUBLIC;

CREATE TABLE spaja_payment_sandbox.accounts (
  owner_id text NOT NULL CHECK (owner_id ~ '^test-[a-z0-9-]+$'),
  account_id text NOT NULL,
  asset text NOT NULL CHECK (asset IN ('TEST', 'TEST2')),
  units numeric(30,0) NOT NULL CHECK (units >= 0),
  PRIMARY KEY(owner_id, account_id),
  UNIQUE(owner_id, account_id, asset)
);
CREATE TABLE spaja_payment_sandbox.receipts (
  owner_id text NOT NULL,
  request_key text NOT NULL,
  source_id text NOT NULL,
  destination_id text NOT NULL,
  asset text NOT NULL,
  units numeric(30,0) NOT NULL CHECK (units > 0),
  source_after numeric(30,0),
  destination_after numeric(30,0),
  PRIMARY KEY(owner_id, request_key)
);
CREATE TABLE spaja_payment_sandbox.journal (
  owner_id text NOT NULL,
  request_key text NOT NULL,
  account_id text NOT NULL,
  asset text NOT NULL,
  direction smallint NOT NULL CHECK (direction IN (-1,1)),
  units numeric(30,0) NOT NULL CHECK (units > 0),
  PRIMARY KEY(owner_id, request_key, direction),
  FOREIGN KEY(owner_id, request_key) REFERENCES spaja_payment_sandbox.receipts(owner_id, request_key),
  FOREIGN KEY(owner_id, account_id, asset) REFERENCES spaja_payment_sandbox.accounts(owner_id, account_id, asset)
);
ALTER TABLE spaja_payment_sandbox.accounts ENABLE ROW LEVEL SECURITY;
ALTER TABLE spaja_payment_sandbox.receipts ENABLE ROW LEVEL SECURITY;
ALTER TABLE spaja_payment_sandbox.journal ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON ALL TABLES IN SCHEMA spaja_payment_sandbox FROM PUBLIC;

-- No browser/API grants. An administrator runs this isolated reference.
-- The owner argument is synthetic test metadata, not a verified identity.
CREATE FUNCTION spaja_payment_sandbox.transfer(
  p_owner text, p_key text, p_source text, p_destination text,
  p_asset text, p_units text
) RETURNS jsonb
LANGUAGE plpgsql SECURITY INVOKER SET search_path = ''
AS $fn$
DECLARE
  amount numeric(30,0);
  receipt spaja_payment_sandbox.receipts%ROWTYPE;
  source_balance numeric(30,0);
  destination_balance numeric(30,0);
  claimed integer;
  locked integer;
BEGIN
  IF p_owner IS NULL OR p_owner !~ '^test-[a-z0-9-]+$'
    OR p_key IS NULL OR p_key !~ '^[a-zA-Z0-9_.:-]{1,128}$'
    OR p_source IS NULL OR p_source = '' OR p_destination IS NULL OR p_destination = ''
    OR p_source = p_destination OR p_asset IS NULL OR p_asset NOT IN ('TEST','TEST2')
    OR p_units IS NULL OR p_units !~ '^[1-9][0-9]{0,29}$'
  THEN RAISE EXCEPTION USING ERRCODE='22023', MESSAGE='INVALID_SANDBOX_REQUEST'; END IF;
  amount := p_units::numeric;

  -- Reserve request identity in the same transaction as the journal.
  INSERT INTO spaja_payment_sandbox.receipts
    (owner_id,request_key,source_id,destination_id,asset,units)
  VALUES(p_owner,p_key,p_source,p_destination,p_asset,amount)
  ON CONFLICT(owner_id,request_key) DO NOTHING;
  GET DIAGNOSTICS claimed = ROW_COUNT;
  IF claimed = 0 THEN
    SELECT * INTO STRICT receipt FROM spaja_payment_sandbox.receipts
      WHERE owner_id=p_owner AND request_key=p_key;
    IF (receipt.source_id, receipt.destination_id, receipt.asset, receipt.units)
       IS DISTINCT FROM (p_source,p_destination,p_asset,amount) THEN
      RAISE EXCEPTION USING ERRCODE='22023', MESSAGE='IDEMPOTENCY_CONFLICT';
    END IF;
    RETURN jsonb_build_object('status','replay','source_after',receipt.source_after::text,
                              'destination_after',receipt.destination_after::text);
  END IF;

  -- Deterministic row order prevents reverse-direction lock inversions.
  PERFORM account_id FROM spaja_payment_sandbox.accounts
    WHERE owner_id=p_owner AND account_id IN (p_source,p_destination) AND asset=p_asset
    ORDER BY account_id FOR UPDATE;
  GET DIAGNOSTICS locked = ROW_COUNT;
  IF locked <> 2 THEN
    RAISE EXCEPTION USING ERRCODE='22023', MESSAGE='ACCOUNT_OR_ASSET_NOT_FOUND';
  END IF;

  UPDATE spaja_payment_sandbox.accounts SET units=units-amount
    WHERE owner_id=p_owner AND account_id=p_source AND asset=p_asset AND units>=amount
    RETURNING units INTO source_balance;
  IF NOT FOUND THEN
    RAISE EXCEPTION USING ERRCODE='22023', MESSAGE='INSUFFICIENT_UNITS';
  END IF;
  UPDATE spaja_payment_sandbox.accounts SET units=units+amount
    WHERE owner_id=p_owner AND account_id=p_destination AND asset=p_asset
    RETURNING units INTO STRICT destination_balance;
  INSERT INTO spaja_payment_sandbox.journal(owner_id,request_key,account_id,asset,direction,units)
  VALUES(p_owner,p_key,p_source,p_asset,-1,amount),
        (p_owner,p_key,p_destination,p_asset,1,amount);
  UPDATE spaja_payment_sandbox.receipts
    SET source_after=source_balance, destination_after=destination_balance
    WHERE owner_id=p_owner AND request_key=p_key;
  RETURN jsonb_build_object('status','applied','source_after',source_balance::text,
                            'destination_after',destination_balance::text);
END;
$fn$;
REVOKE ALL ON FUNCTION spaja_payment_sandbox.transfer(text,text,text,text,text,text) FROM PUBLIC;
COMMIT;
