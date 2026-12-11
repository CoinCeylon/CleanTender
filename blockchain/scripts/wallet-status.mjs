// Read-only testnet funding/collateral diagnostic. Never prints seeds or mnemonic words.
import { ada, keyHashOf, provider, walletFrom, escrowScript } from './escrow-common.mjs';
const prov=provider();
const buyer=walletFrom('wallet.json',prov);
const auditor=walletFrom('auditor.json',prov);
const buyerKey=await keyHashOf(buyer), auditorKey=await keyHashOf(auditor);
if(buyerKey===auditorKey) throw new Error('Buyer and auditor keys must be different.');
const utxos=await buyer.getUtxos();
const values=utxos.map(u=>({amount:BigInt(u.output.amount.find(a=>a.unit==='lovelace')?.quantity??0),pure:u.output.amount.length===1}));
console.log('Funding address:',await buyer.getChangeAddress());
console.log('Auditor address:',await auditor.getChangeAddress());
console.log('Spendable ADA total:',ada(values.reduce((a,u)=>a+u.amount,0n)));
console.log('UTxOs:',values.length,'pure ADA collateral candidates (5+ ADA):',values.filter(u=>u.pure&&u.amount>=5_000_000n).length);

// Optional strict check used before a demo tender. Does not submit any transaction.
if(process.argv.includes('--check')) {
  const legacy=escrowScript(1), v2=escrowScript(2);
  if(legacy.address===v2.address) throw new Error('Escrow v2 must have a different address.');
  const collateral=values.filter(u=>u.pure&&u.amount>=5_000_000n).sort((a,b)=>a.amount<b.amount?-1:a.amount>b.amount?1:0)[0];
  const total=values.reduce((sum,u)=>sum+u.amount,0n);
  if(!collateral || total-collateral.amount<14_000_000n) throw new Error('For the example 10 ADA tender, fund the platform wallet with at least 14 ADA spendable plus a separate 5+ ADA pure collateral UTxO. More may be needed for network fees.');
  console.log('Example funding and blueprint checks passed (not a guarantee of transaction acceptance).');
}
