// Fixed-point arithmetic for the legacy eight-decimal number interface.
// A conservative bound keeps every 1e-8 unit distinguishable in IEEE-754.
// Higher-precision or larger assets require a decimal-string API migration.
export const LEDGER_SCALE = 100_000_000;
const MAX_UNITS = 4_000_000_000_000_000n;
export const MAX_LEDGER_AMOUNT = Number(MAX_UNITS) / LEDGER_SCALE;

function scaled(value: number, round: boolean): bigint {
  if (!Number.isFinite(value)) throw new RangeError('Iznos mora biti konačan broj.');
  if (Math.abs(value) > MAX_LEDGER_AMOUNT) throw new RangeError('Iznos premašuje bezbednu granicu.');
  const [mantissa, exp = '0'] = Math.abs(value).toString().split('e');
  const [whole, fraction = ''] = mantissa.split('.');
  let units = BigInt(whole + fraction);
  const shift = 8 + Number(exp) - fraction.length;
  if (shift >= 0) {
    units *= 10n ** BigInt(shift);
  } else {
    const divisor = 10n ** BigInt(-shift);
    const remainder = units % divisor;
    units /= divisor;
    if (remainder && !round) throw new RangeError('Iznos ima više od 8 decimalnih mesta.');
    // Preserve the previous Math.round convention: ties toward +infinity.
    if (round && (remainder * 2n > divisor || (remainder * 2n === divisor && value >= 0))) units++;
  }
  if (units > MAX_UNITS) throw new RangeError('Iznos premašuje bezbednu granicu.');
  return value < 0 ? -units : units;
}

export function exactUnits(value: number): bigint { return scaled(value, false); }

export function fromUnits(units: bigint): number {
  if (units > MAX_UNITS || units < -MAX_UNITS) throw new RangeError('Stanje premašuje bezbednu granicu.');
  const value = Number(units) / LEDGER_SCALE;
  if (exactUnits(value) !== units) throw new RangeError('Stanje nije precizno predstavljivo.');
  return value;
}

export function roundNumber(value: number): number { return fromUnits(scaled(value, true)); }
