/** Decorative scene settings only. Never used as tender or blockchain data. */
export const ledgerScene = {
  minWidth: 900,
  maxPixelRatio: 1.5,
  colors: {
    lavender: 0xa99aff,
    violet: 0x6550d8,
    ink: 0x25234e,
    cyan: 0x81f9df,
    white: 0xe8e9ff,
  },
  plates: [
    { z: -1.05, x: -.38, y: -.25, color: 0x5143a2 },
    { z: -.58, x: -.20, y: -.12, color: 0x7665d9 },
    { z: -.10, x: 0, y: 0, color: 0x9992ef },
  ],
  particleCount: 46,
} as const;

/** Keep the entire illustration in view on narrow desktop layouts. */
export function ledgerCameraDistance(aspect: number): number {
  return Math.max(10.8, 10.0 / Math.max(.25, aspect));
}
