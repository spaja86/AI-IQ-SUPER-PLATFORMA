import assert from 'node:assert/strict';
import { NextRequest } from 'next/server';
import { GET as bank } from '../../app/api/banka/route';
import { GET as accounts } from '../../app/api/erste-banka-racuni/route';
import { GET as transfers } from '../../app/api/banka-transfer-dugovi/route';
import { createBankPrototypeSessionHandler } from '../../app/api/bank-prototype/session/route';

function assertPrivateResponse(response: Response) {
  assert.equal(response.headers.get('cache-control'), 'private, no-store');
  assert.equal(response.headers.get('vary'), 'Authorization');
}

async function main() {
  for (const handler of [bank, accounts, transfers]) {
    const response = await handler();
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.environment, 'simulation');
    assert.equal(body.paymentsEnabled, false);
    assert.equal(body.settlementVerified, false);
    const text = JSON.stringify(body);
    for (const forbidden of ['jmbg', 'registarskiBrojLicneKarte', 'brojRacuna', 'izvrseno']) {
      assert(!text.includes(forbidden));
    }
  }

  const unauthorizedHandler = createBankPrototypeSessionHandler(async () => {
    throw new Error('Verifier must not be called without a bearer token');
  });
  const unauthorized = await unauthorizedHandler(
    new NextRequest('https://example.test/api/bank-prototype/session?userId=attacker'),
  );
  assert.equal(unauthorized.status, 401);
  assertPrivateResponse(unauthorized);
  const unauthorizedBody = await unauthorized.json();
  assert.equal(unauthorizedBody.data, undefined);

  const authorizedHandler = createBankPrototypeSessionHandler(async (authorization) => {
    assert.equal(authorization, 'Bearer valid-test-token');
    return { id: 'verified-server-user' };
  });
  const authorized = await authorizedHandler(new NextRequest(
    'https://example.test/api/bank-prototype/session?userId=attacker',
    { headers: { Authorization: 'Bearer valid-test-token' } },
  ));
  assert.equal(authorized.status, 200);
  assertPrivateResponse(authorized);
  const authorizedBody = await authorized.json();
  assert.equal(authorizedBody.data.userId, 'verified-server-user');
  assert.equal(authorizedBody.data.environment, 'simulation');
  assert.equal(authorizedBody.data.paymentsEnabled, false);
  assert.equal(authorizedBody.data.settlementVerified, false);
  assert.equal(authorizedBody.data.accountIssuanceEnabled, false);
  assert.equal(authorizedBody.data.cardIssuanceEnabled, false);
  assert.equal(authorizedBody.data.invoiceBalance, null);
  assert.deepEqual(Object.keys(authorizedBody.data).sort(), [
    'name', 'environment', 'paymentsEnabled', 'settlementVerified',
    'accountIssuanceEnabled', 'cardIssuanceEnabled', 'invoiceBalance', 'notice', 'userId',
  ].sort());
  assert.equal(authorizedBody.data.userId, 'verified-server-user');
  assert(!JSON.stringify(authorizedBody).includes('attacker'));

  const unavailableHandler = createBankPrototypeSessionHandler(async () => {
    throw new Error('Verifier unavailable');
  });
  const unavailable = await unavailableHandler(new NextRequest(
    'https://example.test/api/bank-prototype/session',
    { headers: { Authorization: 'Bearer valid-test-token' } },
  ));
  assert.equal(unavailable.status, 503);
  assertPrivateResponse(unavailable);
  const unavailableBody = await unavailable.json();
  assert.equal(unavailableBody.data, undefined);
  assert.equal(unavailableBody.error, 'Verifikacija trenutno nije dostupna.');

  console.log('PASS: public route redaction, verified server identity, read-only session, private caching and verifier outage handling');
}
main().catch(error => { console.error(error); process.exitCode = 1; });
