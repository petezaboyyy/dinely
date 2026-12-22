// How many placeholder cards a loading skeleton shows: as many as the page
// had the last time it loaded (remembered per page in localStorage), capped
// at about two rows, and at least one. The first visit, or a browser that
// blocks storage, gets `fallback`.
import { ref, watch } from 'vue'

export function useSkeletonCount(key, loadedCount, { max, fallback }) {
  const storageKey = `skeleton-count:${key}`
  let saved = NaN
  try { saved = parseInt(localStorage.getItem(storageKey), 10) } catch { /* storage blocked */ }

  const start = Number.isFinite(saved) ? saved : fallback
  const count = ref(Math.min(max, Math.max(1, start)))

  // `loadedCount` returns the number of items once loaded, or null while loading.
  watch(loadedCount, (n) => {
    if (typeof n !== 'number' || n < 0) return
    count.value = Math.min(max, Math.max(1, n))
    try { localStorage.setItem(storageKey, String(n)) } catch { /* storage blocked */ }
  })

  return count
}
