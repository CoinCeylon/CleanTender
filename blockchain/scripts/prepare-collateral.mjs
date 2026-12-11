// CleanTender MVP: prepare a separate 5 tADA collateral output in the funding wallet.
// Run from blockchain/scripts. Default is preview; --submit sends a testnet self-transfer.
import { MeshTxBuilder } from '@meshsdk/core';
import { ada, provider, walletFrom, waitForConfirmation } from './escrow-common.mjs';

const COLLATERAL = 5_000_000n;
const MIN_SPENDABLE = 14_000_000n; // example 10 ADA tender, reserve and fee margin

async function main() {
  const prov = provider(); // Existing helper requires a preprod Blockfrost key.
  const wallet = walletFrom('wallet.json', prov);
  const address = await wallet.getChangeAddress();
  if (!address.startsWith('addr_test1')) throw new Error('Testnet address required.');
  const utxos = await wallet.getUtxos();
  const value = u => BigInt(u.output.amount.find(a => a.unit === 'lovelace')?.quantity ?? 0);
  const total = utxos.reduce((s, u) => s + value(u), 0n);
  const candidates = utxos.filter(u => u.output.amount.length === 1 && value(u) >= COLLATERAL)
    .sort((a,b) => value(a) < value(b) ? -1 : value(a) > value(b) ? 1 : 0);
  console.log(`Funding address: ${address}\nBalance: ${ada(total)} test ADA; UTxOs: ${utxos.length}`);
  if (candidates.length && total - value(candidates[0]) >= MIN_SPENDABLE) {
    console.log('A separate collateral candidate and enough spendable ADA for the example tender already exist. No transaction sent.');
    return;
  }
  if (total < COLLATERAL + MIN_SPENDABLE + 1_000_000n) throw new Error('Insufficient funds for collateral, fees and the example tender.');
  console.log('Plan: send 5 test ADA to the same funding wallet; return change to the same address. Network fees apply.');
  if (!process.argv.includes('--submit')) {
    console.log('Preview only. Run again with --submit to authorize this testnet transaction.');
    return;
  }
  // This is an ordinary key-witness transaction, so no script collateral is needed.
  const unsigned = await new MeshTxBuilder({ fetcher: prov, submitter: prov })
    .txOut(address, [{ unit: 'lovelace', quantity: COLLATERAL.toString() }])
    .changeAddress(address)
    .selectUtxosFrom(utxos)
    .complete();
  const signed = await wallet.signTx(unsigned);
  console.log('Submitting testnet self-transfer. Do not repeat if submission or confirmation is uncertain.');
  const hash = await wallet.submitTx(signed);
  console.log('Submitted transaction:', hash);
  await waitForConfirmation(hash);
  console.log('Confirmed. Run wallet-status.mjs --check to inspect the updated UTxOs.');
}
main().catch(error => { console.error('Collateral preparation failed:', error); process.exitCode = 1; });
