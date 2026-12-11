// Public bid list for the backend's bids_index table (WS1 item 5).
// PUBLIC chain data only: the anonymous bidder key, the commitment and, once revealed, the amount.
// Nothing secret is read or written here (the vendor's secret key and salt never leave the vendor).
//
// Use it from read-winner.ts after the ledger state is read:
//   import { collectBids } from './bids.js';
//   ...
//   const out = { ...yourExistingWinnerFields, bids: collectBids(state) };
//
// The ledger does not store when a bid was placed or revealed, so those two fields are null.
// The backend then records the time it first saw each bid.

export type BidRow = {
  bidderKey: string; // 64 hex, anonymous key derived on the vendor's device
  commitment: string; // 64 hex
  revealedAmount: string | null; // decimal string, null until the vendor reveals
  placedAt: string | null;
  revealedAt: string | null;
};

type LedgerBids = {
  bidCommitments: Iterable<[Uint8Array, Uint8Array]>;
  revealedBids: Iterable<[Uint8Array, bigint]>;
};

const hex = (bytes: Uint8Array): string => Buffer.from(bytes).toString('hex');

export function collectBids(state: LedgerBids): BidRow[] {
  const revealed = new Map<string, bigint>();
  for (const [key, amount] of state.revealedBids) revealed.set(hex(key), amount);

  const rows: BidRow[] = [];
  for (const [key, commitment] of state.bidCommitments) {
    const bidderKey = hex(key);
    const amount = revealed.get(bidderKey);
    rows.push({
      bidderKey,
      commitment: hex(commitment),
      revealedAmount: amount === undefined ? null : amount.toString(),
      placedAt: null,
      revealedAt: null,
    });
  }
  // Stable order so two reads of the same state give the same file.
  return rows.sort((a, b) => (a.bidderKey < b.bidderKey ? -1 : a.bidderKey > b.bidderKey ? 1 : 0));
}
