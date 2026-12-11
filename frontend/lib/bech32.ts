/**
 * Zero-dependency Bech32 encoder for Cardano addresses (CIP-19).
 * Converts raw hex from CIP-30 wallet getChangeAddress() to addr_test1... / addr1...
 */

const CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l";

function polymod(values: number[]): number {
  let chk = 1;
  for (const value of values) {
    const top = chk >> 25;
    chk = ((chk & 0x1ffffff) << 5) ^ value;
    if (top & 1) chk ^= 0x3b6a57b2;
    if (top & 2) chk ^= 0x26508e6d;
    if (top & 4) chk ^= 0x1ea119fa;
    if (top & 8) chk ^= 0x3d4233dd;
    if (top & 16) chk ^= 0x2a1462b3;
  }
  return chk;
}

function hrpExpand(hrp: string): number[] {
  const ret: number[] = [];
  for (let i = 0; i < hrp.length; i++) {
    ret.push(hrp.charCodeAt(i) >> 5);
  }
  ret.push(0);
  for (let i = 0; i < hrp.length; i++) {
    ret.push(hrp.charCodeAt(i) & 31);
  }
  return ret;
}

function convertBits(data: Uint8Array, fromBits: number, toBits: number, pad: boolean): number[] | null {
  let acc = 0;
  let bits = 0;
  const ret: number[] = [];
  const maxv = (1 << toBits) - 1;
  for (let p = 0; p < data.length; ++p) {
    const value = data[p];
    if (value < 0 || value >> fromBits !== 0) return null;
    acc = (acc << fromBits) | value;
    bits += fromBits;
    while (bits >= toBits) {
      bits -= toBits;
      ret.push((acc >> bits) & maxv);
    }
  }
  if (pad) {
    if (bits > 0) {
      ret.push((acc << (toBits - bits)) & maxv);
    }
  } else if (bits >= fromBits || ((acc << (fromBits - bits)) & maxv)) {
    return null;
  }
  return ret;
}

export function encodeBech32(hrp: string, data: Uint8Array): string {
  const words = convertBits(data, 8, 5, true);
  if (!words) throw new Error("Could not convert bits to 5-bit words");
  const mod = polymod(hrpExpand(hrp).concat(words).concat([0, 0, 0, 0, 0, 0])) ^ 1;
  const checksum: number[] = [];
  for (let p = 0; p < 6; ++p) {
    checksum.push((mod >> (5 * (5 - p))) & 31);
  }
  let combined = hrp + "1";
  for (const b of words.concat(checksum)) {
    combined += CHARSET.charAt(b);
  }
  return combined;
}

export function hexToBytes(hex: string): Uint8Array {
  const clean = hex.replace(/^0x/, "").trim();
  const bytes = new Uint8Array(clean.length / 2);
  for (let i = 0; i < clean.length; i += 2) {
    bytes[i / 2] = parseInt(clean.substring(i, i + 2), 16);
  }
  return bytes;
}

/**
 * Converts a hex Cardano address to Bech32 (addr_test1... or addr1...).
 */
export function formatCardanoAddress(hexAddr: string): string {
  if (!hexAddr || hexAddr.startsWith("addr")) return hexAddr;
  try {
    const bytes = hexToBytes(hexAddr);
    if (bytes.length === 0) return hexAddr;
    const header = bytes[0];
    const isTestnet = (header & 0x0f) === 0x00;
    const hrp = isTestnet ? "addr_test" : "addr";
    return encodeBech32(hrp, bytes);
  } catch {
    return `${hexAddr.slice(0, 10)}…${hexAddr.slice(-6)}`;
  }
}
