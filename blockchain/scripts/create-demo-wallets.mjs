// Generate local TESTNET mnemonics with cryptographically secure entropy. Never print them.
// Existing wallet files are NEVER overwritten. Back up new files privately before funding.
import { generateMnemonic } from 'bip39';
import { writeFileSync, existsSync } from 'node:fs';
for (const name of ['wallet.json', 'auditor.json']) {
  if (existsSync(name)) { console.log(`${name}: already exists; left unchanged`); continue; }
  writeFileSync(name, JSON.stringify(generateMnemonic(256).split(' '), null, 2) + '\n', { flag: 'wx', mode: 0o600 });
  console.log(`${name}: created locally. Keep private; never commit or upload.`);
}
console.log('Use wallet-status.mjs to display public funding addresses. Use only Cardano preprod ADA.');
