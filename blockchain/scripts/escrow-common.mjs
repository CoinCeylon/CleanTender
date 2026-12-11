// Shared helpers for the Cardano escrow scripts (lock, relay, release, open-tender).
//
// The escrow validator (../escrow/validators/escrow.ak) only accepts a SetWinner or Release
// transaction when the new datum keeps every other field EXACTLY as it was. So nothing here
// hard-codes milestone amounts: lock.mjs takes them from the tender, and relay/release read
// them back from the escrow's current on-chain datum.
import "./env.mjs";
import {
  MeshWallet, BlockfrostProvider, serializePlutusScript, deserializeAddress,
  deserializeDatum, mConStr0, mConStr1, pubKeyAddress, serializeAddressObj,
} from "@meshsdk/core";
import { applyParamsToScript } from "@meshsdk/core-csl";
import { existsSync, readFileSync } from "fs";

export const HEX56 = /^[0-9a-f]{56}$/i;
export const HEX64 = /^[0-9a-f]{64}$/i;
export const API_URL = (process.env.API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export function provider() {
  const key = process.env.BLOCKFROST_KEY;
  if (!key || !key.startsWith("preprod") || key.includes("XXXX")) throw new Error("Set a valid Cardano preprod Blockfrost project ID in backend/.env. Mainnet is not supported.");
  return new BlockfrostProvider(key);
}

/** A wallet from a JSON file holding the mnemonic word list (wallet.json, auditor.json…). */
export function walletFrom(file, prov) {
  if (process.env.WALLET_DIR) file = `${process.env.WALLET_DIR}/${file}`;
  else if (process.env.CT_PROFILE === "production") throw new Error("Separate WALLET_DIR required for production.");
  if (!existsSync(file)) throw new Error(`${file} not found in ${process.cwd()}.`);
  return new MeshWallet({
    networkId: 0,
    fetcher: prov,
    submitter: prov,
    key: { type: "mnemonic", words: JSON.parse(readFileSync(file, "utf8")) },
  });
}

export async function keyHashOf(wallet) {
  return deserializeAddress(await wallet.getChangeAddress()).pubKeyHash;
}

export function escrowScript(version = 2) {
  if (![1, 2].includes(version)) throw new Error("Unknown escrow version");
  const path = new URL(version === 2 ? "../escrow-v2/plutus.json" : "../escrow/plutus.json", import.meta.url);
  if (!existsSync(path)) throw new Error("Escrow v2 is not compiled. Run aiken check and aiken build in blockchain/escrow-v2 before funding a tender.");
  const blueprint = JSON.parse(readFileSync(path, "utf8"));
  const action = Object.values(blueprint.definitions ?? {}).find(d => d.title === "Action");
  const winner = action?.anyOf?.find(d => d.title === "SetWinner");
  if (winner?.fields?.length !== version) throw new Error(`Compiled blueprint does not match escrow version ${version}; rebuild the correct source.`);
  const validator =
    blueprint.validators.find((v) => v.title.endsWith(".spend")) ?? blueprint.validators[0];
  const script = { code: applyParamsToScript(validator.compiledCode, []), version: "V3" };
  return { script, address: serializePlutusScript(script, undefined, 0).address };
}

// Resolve the original unspent script address; never spend a legacy escrow with v2 rules.
export async function findVersionedEscrow(prov, txHash) {
  const versions = existsSync(new URL("../escrow-v2/plutus.json", import.meta.url)) ? [2, 1] : [1];
  for (const version of versions) {
    const info = escrowScript(version);
    const matches = (await prov.fetchAddressUTxOs(info.address)).filter(u => u.input.txHash === txHash && u.output.plutusData);
    if (matches.length > 1) throw new Error("Multiple escrow outputs in one transaction; operator reconciliation required.");
    if (matches.length === 1) return { ...info, version, ...await findEscrow(prov, info.address, txHash) };
  }
  throw new Error("Escrow output not found at either supported script address; check the latest transaction and compilation.");
}

/** Datum { buyer, auditor, vendor: Option, milestones: List<Int>, paid: Int } as Mesh data. */
export function buildDatum({ buyer, auditor, vendor, milestones, paid }) {
  return mConStr0([
    buyer,
    auditor,
    vendor ? mConStr0([vendor]) : mConStr1([]),
    milestones.map((m) => BigInt(m)),
    BigInt(paid),
  ]);
}

const asInt = (f) => BigInt(f.int);

/** Read the datum fields back from an output's inline datum (CBOR hex). */
export function parseDatum(cborHex) {
  const d = deserializeDatum(cborHex);
  const [buyer, auditor, vendor, milestones, paid] = d.fields ?? [];
  if (!buyer?.bytes || !auditor?.bytes || !vendor || !milestones?.list || paid?.int === undefined) {
    throw new Error("The escrow output's datum does not have the expected shape.");
  }
  const vendorSet = Number(vendor.constructor) === 0;
  return {
    buyer: buyer.bytes,
    auditor: auditor.bytes,
    vendor: vendorSet ? vendor.fields[0].bytes : null,
    milestones: milestones.list.map(asInt),
    paid: Number(asInt(paid)),
  };
}

/** The escrow output created by txHash, with its decoded datum. */
export async function findEscrow(prov, scriptAddress, txHash) {
  const utxo = (await prov.fetchAddressUTxOs(scriptAddress)).find(
    (u) => u.input.txHash === txHash && u.output.plutusData,
  );
  if (!utxo) {
    throw new Error(
      `No escrow output from ${txHash.slice(0, 12)}… at the script address. ` +
        "Wait a minute for it to confirm, or check that this is the LATEST escrow transaction.",
    );
  }
  const lovelace = BigInt(utxo.output.amount.find((a) => a.unit === "lovelace")?.quantity ?? 0);
  return { utxo, lovelace, datum: parseDatum(utxo.output.plutusData) };
}

/** Enterprise (payment-key-only) address for a key hash. The validator checks only the key. */
export function addressForKeyHash(keyHash) {
  return serializeAddressObj(pubKeyAddress(keyHash), 0);
}

/** Collateral for script spends: the wallet's set collateral, or a pure-ADA UTxO of 5+ ADA. */
export async function collateralOf(wallet, utxos) {
  const c =
    (await wallet.getCollateral())[0] ??
    utxos.find((u) => u.output.amount.length === 1 && Number(u.output.amount[0].quantity) >= 5_000_000);
  if (!c) throw new Error("The wallet needs collateral: one UTxO holding only 5+ ADA.");
  return c;
}

export async function fetchTender(id, api = API_URL) {
  // Drafts are private. The server-side escrow scripts authenticate with the
  // same configured service credential used to publish tenders.
  const base = api.replace(/\/$/, "");
  const key = process.env.ADMIN_API_KEY;
  if (!key) throw new Error("Set ADMIN_API_KEY in backend/.env before loading a draft tender.");
  // Do not forward the service credential to an arbitrary CLI URL or redirect.
  if (new URL(base).origin !== new URL(API_URL).origin) {
    throw new Error("Tender API must match the configured API_URL origin.");
  }
  const res = await fetch(`${base}/tenders/${id}`, {
    headers: { "X-API-Key": key },
    redirect: "error",
    signal: AbortSignal.timeout(15000),
  });
  if (res.status === 401 || res.status === 403) {
    throw new Error("Tender API denied access. Check that the backend and Cardano scripts use the same ADMIN_API_KEY, then restart the backend and worker.");
  }
  if (!res.ok) throw new Error(`Could not load tender ${id} from ${base} (HTTP ${res.status}).`);
  return res.json();
}

export const ada = (lovelace) => (Number(lovelace) / 1_000_000).toLocaleString("en-US", { maximumFractionDigits: 6 });

/** Wait for Blockfrost indexing and reject failed Plutus execution. A timeout is ambiguous. */
export async function waitForConfirmation(hash, timeoutMs = 120_000) {
  if (!HEX64.test(hash ?? "")) throw new Error("Invalid submitted transaction hash.");
  const url = (process.env.BLOCKFROST_BASE_URL || "https://cardano-preprod.blockfrost.io/api/v0").replace(/\/$/, "");
  const end = Date.now() + timeoutMs;
  while (Date.now() < end) {
    let res;
    try {
      res = await fetch(`${url}/txs/${hash}`, {
        headers: { project_id: process.env.BLOCKFROST_KEY }, signal: AbortSignal.timeout(10_000),
      });
    } catch { /* retry transient transport errors */ }
    if (res?.ok) {
      const tx = await res.json();
      if (tx.valid_contract === false) throw new Error(`Cardano transaction ${hash} failed script validation.`);
      if (tx.hash === hash && tx.block) return tx;
    } else if (res && ![404, 429, 500, 502, 503, 504].includes(res.status)) {
      throw new Error(`Could not verify submitted transaction ${hash}: Blockfrost HTTP ${res.status}`);
    }
    await new Promise(resolve => setTimeout(resolve, 4000));
  }
  throw new Error(`Submitted transaction ${hash} is not confirmed yet. Check Cardano before retrying.`);
}
