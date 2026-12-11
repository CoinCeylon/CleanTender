// Sealed-bid helpers shared by BidForm and RevealForm.
//
// The vendor's SECRET never leaves the browser until the reveal. From it we derive:
//   bidderKey  = sha256("cleantender:key:" + secret)                    (public)
//   commitment = sha256("cleantender:bid:" + secret + ":" + lovelace)   (public)
// The backend recomputes both at reveal (app/services/bid_commitments.py), so the two must match.

export type BidReceipt = {
  version: 2 | 3; // 3 = Midnight mode (sealed for contract v2; payout key is part of the seal)
  payoutKey?: string;
  tenderId: number;
  secret: string;
  bidderKey: string;
  commitment: string;
  amountLovelace: number;
  amountAda: string;
  placedAt: string;
};

const storageKey = (tenderId: number) => {const user=JSON.parse(window.sessionStorage.getItem("cleantender_user")||"null");if(!user||user.role!=="vendor")throw new Error("Vendor sign-in required");return `cleantender:bid-receipt:user:${user.id}:${tenderId}`;};

export function randomSecret(): string {
  const bytes = new Uint8Array(32);
  window.crypto.getRandomValues(bytes);
  return toHex(bytes);
}

function toHex(bytes: Uint8Array): string {
  return Array.from(bytes)
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

export async function sha256Hex(text: string): Promise<string> {
  const hash = await window.crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return toHex(new Uint8Array(hash));
}

export const bidderKeyFor = (secret: string) => sha256Hex(`cleantender:key:${secret.toLowerCase()}`);
export const commitmentFor = (secret: string, lovelace: number) =>
  sha256Hex(`cleantender:bid:${secret.toLowerCase()}:${lovelace}`);

export function adaToLovelace(ada: string): number | null {
  const clean = ada.trim();
  if (!/^\d+(?:\.\d{1,6})?$/.test(clean)) return null;
  const [whole, frac = ""] = clean.split(".");
  const units = BigInt(whole) * BigInt(1000000) + BigInt(frac.padEnd(6, "0"));
  if (units <= BigInt(0) || units > BigInt("45000000000000000") || units > BigInt(Number.MAX_SAFE_INTEGER)) return null;
  return Number(units);
}

export function saveReceipt(receipt: BidReceipt): boolean {
  try {
    window.localStorage.setItem(storageKey(receipt.tenderId), JSON.stringify(receipt));
    return true;
  } catch {
    return false;
  }
}

export function loadReceipt(tenderId: number): BidReceipt | null {
  try {
    const raw = window.localStorage.getItem(storageKey(tenderId));
    if (!raw) return null;
    const r = JSON.parse(raw) as BidReceipt;
    return r && (r.version === 2 || r.version === 3) && r.tenderId === tenderId && r.secret ? r : null;
  } catch {
    return null;
  }
}

export function parseReceipt(text: string, tenderId: number): BidReceipt | null {
  try {
    const r = JSON.parse(text) as BidReceipt;
    if ((r?.version !== 2 && r?.version !== 3) || r.tenderId !== tenderId || !/^[0-9a-f]{64}$/i.test(r.secret)) return null;
    return r;
  } catch {
    return null;
  }
}

export function downloadReceipt(receipt: BidReceipt) {
  const blob = new Blob([JSON.stringify(receipt, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `cleantender-bid-${receipt.tenderId}.json`;
  a.click();
  URL.revokeObjectURL(url);
}

/** API errors look like {"error": {"code", "message"}}. */
export async function postJson<T>(url: string, body: unknown): Promise<T> {
  let token: string | null = null;
  try {
    token = window.sessionStorage.getItem("cleantender_token");
  } catch {
    /* storage blocked */
  }
  let res: Response;
  try {
    res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: JSON.stringify(body), signal: AbortSignal.timeout(30000),
    });
  } catch {
    throw new Error("Request outcome unknown. Refresh the tender and check its status before retrying. Keep your bid receipt.");
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const message = data?.error?.message ?? `Request failed (${res.status})`;
    throw new Error(message);
  }
  return data as T;
}

const BECH32 = "qpzry9x8gf2tvdw0s3jn54khce6mua7l";

/**
 * Payment key hash (56 hex) from a bech32 Cardano address (addr / addr_test).
 * Returns null for script addresses or anything that does not decode.
 */
export function paymentKeyHash(address: string | null | undefined): string | null {
  if (!address) return null;
  const a = address.toLowerCase();
  const sep = a.lastIndexOf("1");
  if (sep < 1 || !a.startsWith("addr")) return null;
  const words: number[] = [];
  for (const ch of a.slice(sep + 1, -6)) {
    const v = BECH32.indexOf(ch);
    if (v < 0) return null;
    words.push(v);
  }
  const bytes: number[] = [];
  let acc = 0;
  let bits = 0;
  for (const w of words) {
    acc = (acc << 5) | w;
    bits += 5;
    while (bits >= 8) {
      bits -= 8;
      bytes.push((acc >> bits) & 0xff);
    }
  }
  if (bytes.length < 29) return null;
  const type = bytes[0] >> 4;
  if (![0, 2, 4, 6].includes(type)) return null; // payment part is a script, not a key
  return toHex(Uint8Array.from(bytes.slice(1, 29)));
}

// ---- Midnight mode (contract v2) ------------------------------------------------------------
// Byte-for-byte what tender.compact checks with persistentHash:
//   bidderKey  = SHA-256(secret)
//   commitment = SHA-256(le8(tenderId) || secret || le8(amount) || payoutKey)
const fromHex = (h: string) => Uint8Array.from((h.match(/../g) ?? []).map((b) => parseInt(b, 16)));

function le8(n: number): Uint8Array {
  const out = new Uint8Array(8);
  let v = BigInt(n);
  for (let i = 0; i < 8; i++) {
    out[i] = Number(v & BigInt(255));
    v = v >> BigInt(8);
  }
  return out;
}

async function sha256Bytes(bytes: Uint8Array): Promise<string> {
  const copy = new ArrayBuffer(bytes.length); // a plain ArrayBuffer satisfies every TS lib version
  new Uint8Array(copy).set(bytes);
  const hash = await window.crypto.subtle.digest("SHA-256", copy);
  return toHex(new Uint8Array(hash));
}

export const midnightBidderKey = (secretHex: string) => sha256Bytes(fromHex(secretHex));

export function midnightCommitment(tenderId: number, secretHex: string, lovelace: number, payoutHex: string) {
  const parts = [le8(tenderId), fromHex(secretHex), le8(lovelace), fromHex(payoutHex)];
  const all = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  let o = 0;
  for (const p of parts) {
    all.set(p, o);
    o += p.length;
  }
  return sha256Bytes(all);
}

export type MidnightStatus = {
  exists: boolean;
  revealed: boolean;
  bid: { state: string; error: string | null };
  reveal: { state: string; error: string | null };
};

export function listReceiptIds(): number[] {
  try {const user=JSON.parse(sessionStorage.getItem("cleantender_user")||"null");if(user?.role!=="vendor")return [];const prefix=`cleantender:bid-receipt:user:${user.id}:`;return Object.keys(localStorage).filter(k=>k.startsWith(prefix)).map(k=>Number(k.slice(prefix.length))).filter(id=>Number.isSafeInteger(id)&&id>0&&!!loadReceipt(id));}catch{return [];}
}

// Verify imported receipts locally; never upload the secret for validation.
export async function importReceipt(text:string):Promise<BidReceipt>{
 const parsed=JSON.parse(text) as BidReceipt;
 if(!Number.isSafeInteger(parsed?.tenderId)||parsed.tenderId<1)throw new Error("Invalid tender number in receipt.");
 const r=parseReceipt(text,parsed.tenderId);
 if(!r||r.version!==3||!r.payoutKey||!/^[0-9a-f]{56}$/i.test(r.payoutKey)||!Number.isSafeInteger(r.amountLovelace)||r.amountLovelace<=0||adaToLovelace(r.amountAda)!==r.amountLovelace)throw new Error("Use an original version 3 receipt with a valid payout and amount.");
 const key=await midnightBidderKey(r.secret);const commitment=await midnightCommitment(r.tenderId,r.secret,r.amountLovelace,r.payoutKey);
 if(key!==r.bidderKey||commitment!==r.commitment)throw new Error("Receipt contents do not match its sealed commitment.");
 const previous=loadReceipt(r.tenderId);if(previous&&previous.commitment!==r.commitment)throw new Error("A different receipt already exists for this tender. Keep both downloaded backups; do not overwrite it.");
 if(!saveReceipt(r))throw new Error("Browser storage unavailable. Keep your downloaded receipt.");
 return r;
}
