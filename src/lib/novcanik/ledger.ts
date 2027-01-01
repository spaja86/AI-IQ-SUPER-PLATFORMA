// SpajaUltraOmegaCore -∞Ω+∞ — Ledger (Double-Entry Accounting)
// Kompanija SPAJA — Digitalna Industrija
//
// Pravila double-entry:
//   - Svaka transakcija ima tačno jedan credit i jedan debit (ili N parova).
//   - `balanceAfter` se uvek beleži u trenutku kreiranja unosa.
//   - Nijedan unos se ne briše — sve je append-only.
//   - Idempotency key sprečava duple unose.

import type { LedgerEntry, LedgerEntryType, LedgerDirection } from './types';
import { exactUnits, fromUnits, roundNumber } from './precision';

// ─── Validacija ───────────────────────────────────────────────────────────────

export function validateLedgerAmount(amount: number): { valid: boolean; reason?: string } {
  if (!Number.isFinite(amount)) {
    return { valid: false, reason: 'Iznos mora biti konačan broj.' };
  }
  if (amount <= 0) {
    return { valid: false, reason: 'Iznos mora biti pozitivan.' };
  }
  try { exactUnits(amount); } catch (error) {
    return { valid: false, reason: error instanceof Error ? error.message : 'Neispravan iznos.' };
  }
  return { valid: true };
}

/**
 * Provjera da li bi debit operacija rezultirala negativnim stanjem.
 */
export function canDebit(currentBalance: number, amount: number): boolean {
  try { return currentBalance >= 0 && validateLedgerAmount(amount).valid && exactUnits(currentBalance) >= exactUnits(amount); } catch { return false; }
}

/**
 * Vraca novo stanje posle credit/debit operacije.
 * Baca grešku ako bi debit rezultirao negativnim saldom.
 */
export function applyLedgerEntry(
  currentBalance: number,
  direction: LedgerDirection,
  amount: number,
): number {
  const validation = validateLedgerAmount(amount);
  if (!validation.valid) throw new RangeError(validation.reason);
  if (currentBalance < 0) throw new RangeError('Stanje ne može biti negativno.');
  const balance = exactUnits(currentBalance);
  const delta = exactUnits(amount);
  if (direction === 'credit') return fromUnits(balance + delta);
  if (direction !== 'debit') throw new RangeError('Neispravan smer knjiženja.');
  if (balance < delta) {
    throw new Error(`Nedovoljno sredstava: raspoloživo=${currentBalance}, zahtevano=${amount}`);
  }
  return fromUnits(balance - delta);
}

/** Zaokruži na 8 decimalnih mesta (max precisnosti). */
export function roundLedger(value: number): number {
  return roundNumber(value);
}

// ─── Double-entry provjera ────────────────────────────────────────────────────

export interface DoubleEntryPair {
  debitEntry: Pick<LedgerEntry, 'direction' | 'amount' | 'entryType'>;
  creditEntry: Pick<LedgerEntry, 'direction' | 'amount' | 'entryType'>;
}

/**
 * Provjera konzistentnosti para double-entry unosa.
 * U intra-asset transakcijama iznosi moraju biti jednaki.
 */
export function validateDoubleEntry(pair: DoubleEntryPair): { valid: boolean; reason?: string } {
  if (pair.debitEntry.direction !== 'debit') {
    return { valid: false, reason: 'Prva stavka para mora biti debit.' };
  }
  if (pair.creditEntry.direction !== 'credit') {
    return { valid: false, reason: 'Druga stavka para mora biti credit.' };
  }
  if (!validateLedgerAmount(pair.debitEntry.amount).valid || !validateLedgerAmount(pair.creditEntry.amount).valid) {
    return { valid: false, reason: 'Neispravan iznos knjiženja.' };
  }
  if (exactUnits(pair.debitEntry.amount) !== exactUnits(pair.creditEntry.amount)) {
    return {
      valid: false,
      reason: `Debit=${pair.debitEntry.amount} i credit=${pair.creditEntry.amount} se ne podudaraju.`,
    };
  }
  return { valid: true };
}

// ─── Builder ──────────────────────────────────────────────────────────────────

export interface BuildLedgerEntryInput {
  accountId: string;
  userId: string;
  assetId: string;
  entryType: LedgerEntryType;
  direction: LedgerDirection;
  amount: number;
  currentBalance: number;
  referenceId?: string;
  referenceType?: string;
  idempotencyKey?: string;
  description?: string;
}

/**
 * Gradi LedgerEntry objekat bez ID-a i createdAt (dodaje DB).
 * Validira iznos i stanje pre buildovanja.
 */
export function buildLedgerEntry(input: BuildLedgerEntryInput): Omit<LedgerEntry, 'id' | 'createdAt'> {
  const { valid, reason } = validateLedgerAmount(input.amount);
  if (!valid) throw new Error(`Neispravni iznos: ${reason}`);

  const balanceAfter = applyLedgerEntry(input.currentBalance, input.direction, input.amount);

  return {
    accountId: input.accountId,
    userId: input.userId,
    assetId: input.assetId,
    entryType: input.entryType,
    amount: input.amount,
    direction: input.direction,
    balanceAfter,
    referenceId: input.referenceId,
    referenceType: input.referenceType,
    idempotencyKey: input.idempotencyKey,
    description: input.description,
  };
}

// ─── Provjera bilansa ─────────────────────────────────────────────────────────

/**
 * Provjera da li suma svih ledger unosa odgovara trenutnom stanju računa.
 * Koristi se za reconciliation i audit.
 */
export function reconcileLedger(
  entries: Pick<LedgerEntry, 'direction' | 'amount'>[],
): number {
  const units = entries.reduce((balance, entry) => {
    const validation = validateLedgerAmount(entry.amount);
    if (!validation.valid) throw new RangeError(validation.reason);
    if (entry.direction !== 'credit' && entry.direction !== 'debit') throw new RangeError('Neispravan smer knjiženja.');
    return balance + (entry.direction === 'credit' ? exactUnits(entry.amount) : -exactUnits(entry.amount));
  }, 0n);
  return fromUnits(units);
}
