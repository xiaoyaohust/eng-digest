import { createHash } from "node:crypto";

export function cardFingerprint(payload) {
  return createHash("sha256").update(JSON.stringify(payload)).digest("hex");
}

export function planCardWork(cards, manifest, existing) {
  const desired = new Set(cards.map((card) => card.relative));
  const stale = [];
  const fresh = [];
  for (const card of cards) {
    if (manifest[card.relative] === card.fingerprint && existing.has(card.relative)) fresh.push(card);
    else stale.push(card);
  }
  return {
    stale,
    fresh,
    orphans: [...existing].filter((file) => !desired.has(file)),
    nextManifest: Object.fromEntries(cards.map((card) => [card.relative, card.fingerprint])),
  };
}
