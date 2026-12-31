/**
 * A drawn signature: one flat `[x, y, x, y, ...]` list per pen stroke, in whole
 * numbers inside a fixed box. `backend/invoices/signatures.py` holds the same
 * box and refuses anything outside it.
 */
import type { components } from '#lib/api-schema.js';

export const SIGNATURE_WIDTH = 600;
export const SIGNATURE_HEIGHT = 240;
/** The API takes 3000 points; a pen that reaches this many stops drawing. */
const MAX_POINTS = 2900;
/** Closer than this to the last point adds nothing to see. */
const STEP = 3;

export type Strokes = number[][];
export type Signature = components['schemas']['SignatureRequest'];

/** A pointer position as a point in the box, kept inside its edges. */
export function boxPoint(
  e: { clientX: number; clientY: number },
  rect: { left: number; top: number; width: number; height: number }
): [number, number] {
  const clamp = (v: number, max: number) => Math.max(0, Math.min(max, Math.round(v)));
  return [
    clamp(((e.clientX - rect.left) / rect.width) * SIGNATURE_WIDTH, SIGNATURE_WIDTH),
    clamp(((e.clientY - rect.top) / rect.height) * SIGNATURE_HEIGHT, SIGNATURE_HEIGHT)
  ];
}

/** `strokes` with the point added to the last one, or unchanged when it adds nothing. */
export function extend(strokes: Strokes, [x, y]: [number, number]): Strokes {
  const last = strokes.at(-1);
  if (!last) return strokes;
  const [px, py] = last.slice(-2);
  if (Math.hypot(x - px, y - py) < STEP) return strokes;
  if (strokes.reduce((n, s) => n + s.length / 2, 0) >= MAX_POINTS) return strokes;
  return [...strokes.slice(0, -1), [...last, x, y]];
}

/** The strokes long enough to send: a tap leaves a single point. */
export const drawnStrokes = (strokes: Strokes) => strokes.filter((s) => s.length >= 4);

/** The strokes as one SVG path. */
export function strokesPath(strokes: Strokes) {
  return strokes
    .map((s) => {
      const points: string[] = [];
      for (let i = 0; i + 1 < s.length; i += 2) points.push(`${s[i]} ${s[i + 1]}`);
      return `M${points.join('L')}`;
    })
    .join('');
}

/** The form's hidden field as the API's `signature`, or null when it is not one. */
export function readSignature(value: string): Signature | null {
  try {
    const raw = JSON.parse(value) as Partial<Signature> | null;
    if (raw?.kind === 'typed') return { kind: 'typed' };
    if (raw?.kind === 'drawn' && raw.strokes?.length)
      return { kind: 'drawn', strokes: raw.strokes };
  } catch {
    /* Not ours: the caller asks for a signature. */
  }
  return null;
}
