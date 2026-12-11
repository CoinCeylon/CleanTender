import { CompiledContract } from '@midnight-ntwrk/midnight-js-protocol/v9/compact-js';
import path from 'node:path';
import {
  Contract,
  ledger,
  type Witnesses,
} from './managed/tender/contract/index.js';

export { ledger };

// Each vendor keeps their own secret key on their own device.
export type TenderPrivateState = { readonly secretKey: Uint8Array };

const witnesses: Witnesses<TenderPrivateState> = {
  localSecretKey: ({ privateState }) => [privateState, privateState.secretKey],
};

const currentDir = path.resolve(new URL(import.meta.url).pathname, '..');
export const tenderZkConfigPath = path.resolve(currentDir, 'managed', 'tender');

export const CompiledTenderContract = CompiledContract.make(
  'TenderContract',
  Contract,
).pipe(
  CompiledContract.withWitnesses(witnesses),
  CompiledContract.withCompiledFileAssets(tenderZkConfigPath),
);
