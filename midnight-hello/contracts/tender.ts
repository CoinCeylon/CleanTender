import { CompiledContract } from '@midnight-ntwrk/midnight-js-protocol/v9/compact-js';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  Contract,
  ledger,
  type Witnesses,
} from './managed/tender/contract/index.js';

export { ledger };

// Contract v2 has no witnesses: bids are sealed in the vendor's browser and arrive as public
// values (anonymous key + commitment), so the platform never holds a vendor's secret before the
// reveal. The private state type is kept so the scripts and providers stay unchanged.
export type TenderPrivateState = { readonly secretKey: Uint8Array };

const witnesses: Witnesses<TenderPrivateState> = {};

const currentDir = path.dirname(fileURLToPath(import.meta.url));
export const tenderZkConfigPath = path.resolve(currentDir, 'managed', 'tender');

export const CompiledTenderContract = CompiledContract.make(
  'TenderContract',
  Contract,
).pipe(
  CompiledContract.withWitnesses(witnesses),
  CompiledContract.withCompiledFileAssets(tenderZkConfigPath),
);
