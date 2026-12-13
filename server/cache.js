// Tiny disk-backed cache so repeat views don't burn API quota.
import fs from 'node:fs';
import path from 'node:path';

export function createCache(file) {
  const map = new Map();
  try {
    const raw = JSON.parse(fs.readFileSync(file, 'utf8'));
    for (const [k, v] of Object.entries(raw)) map.set(k, v);
  } catch {
    // no cache yet
  }

  let timer = null;
  function persist() {
    clearTimeout(timer);
    timer = setTimeout(() => {
      const now = Date.now();
      for (const [k, e] of map) if (e.exp && e.exp < now) map.delete(k);
      try {
        fs.mkdirSync(path.dirname(file), { recursive: true });
        fs.writeFileSync(file, JSON.stringify(Object.fromEntries(map)));
      } catch (err) {
        console.warn('Could not write cache:', err.message);
      }
    }, 500);
  }

  return {
    // Returns { v } on a hit, undefined on a miss (so cached nulls still count as hits).
    get(key) {
      const e = map.get(key);
      if (!e) return undefined;
      if (e.exp && e.exp < Date.now()) {
        map.delete(key);
        return undefined;
      }
      return e;
    },
    // ttlSec = Infinity keeps the entry forever (finished matches never change).
    set(key, v, ttlSec) {
      map.set(key, { v, exp: ttlSec === Infinity ? 0 : Date.now() + ttlSec * 1000 });
      persist();
    },
  };
}
