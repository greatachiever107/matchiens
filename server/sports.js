// Sport registry (shared with the Python engine via shared/sports.json).
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const file = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', 'shared', 'sports.json');
const registry = JSON.parse(fs.readFileSync(file, 'utf8'));

export const SPORTS = registry.sports;
export const getSport = (id) => SPORTS.find((s) => s.id === id) ?? null;

// A sport can only produce predictions when a provider is connected AND a model exists.
export function canPredict(sportId) {
  const s = getSport(sportId);
  return !!s && s.dataStatus === 'active' && s.modelStatus !== 'none';
}
