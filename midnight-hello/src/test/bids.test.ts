import { describe, expect, it } from 'vitest';
import { collectBids } from '../../scripts/bids.js';

const bytes = (b: number) => new Uint8Array(32).fill(b);
const hex32 = (b: number) => Buffer.from(bytes(b)).toString('hex');

describe('collectBids', () => {
  it('lists every bid, with the amount only for revealed ones', () => {
    const state = {
      bidCommitments: new Map([
        [bytes(2), bytes(0xc2)],
        [bytes(1), bytes(0xc1)],
      ]),
      revealedBids: new Map([[bytes(1), 700n]]),
    };
    expect(collectBids(state)).toEqual([
      { bidderKey: hex32(1), commitment: hex32(0xc1), revealedAmount: '700', placedAt: null, revealedAt: null },
      { bidderKey: hex32(2), commitment: hex32(0xc2), revealedAmount: null, placedAt: null, revealedAt: null },
    ]);
  });

  it('works with no bids', () => {
    expect(collectBids({ bidCommitments: new Map(), revealedBids: new Map() })).toEqual([]);
  });

  it('writes only 64-hex keys and commitments (the backend rejects anything else)', () => {
    const [row] = collectBids({
      bidCommitments: new Map([[bytes(9), bytes(8)]]),
      revealedBids: new Map(),
    });
    expect(row.bidderKey).toMatch(/^[0-9a-f]{64}$/);
    expect(row.commitment).toMatch(/^[0-9a-f]{64}$/);
  });
});
