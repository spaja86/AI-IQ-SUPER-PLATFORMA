import { type NextRequest, NextResponse } from 'next/server';
import { verifyUserFromToken } from '@/lib/supabase/server';
import { readBankSession } from '@/lib/bank-prototype';

/** Build the read-only session endpoint with an injectable verifier for route tests. */
export function createBankPrototypeSessionHandler(
  verify: (header: string | null) => Promise<{ id: string } | null>,
) {
  return async function GET(request: NextRequest) {
    const headers = { 'Cache-Control': 'private, no-store', Vary: 'Authorization' };
    try {
      const result = await readBankSession(request.headers.get('authorization'), verify);
      if (result.status === 401) {
        return NextResponse.json({ error: 'Prijava je obavezna.' }, { status: 401, headers });
      }
      return NextResponse.json({ data: result.data }, { headers });
    } catch {
      return NextResponse.json({ error: 'Verifikacija trenutno nije dostupna.' }, { status: 503, headers });
    }
  };
}

export const GET = createBankPrototypeSessionHandler(verifyUserFromToken);
