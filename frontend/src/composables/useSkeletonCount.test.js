import { describe, it, expect, beforeEach } from 'vitest'
import { ref, nextTick } from 'vue'
import { useSkeletonCount } from './useSkeletonCount'

describe('useSkeletonCount', () => {
  beforeEach(() => localStorage.clear())

  it('uses the fallback on the first visit', () => {
    const count = useSkeletonCount('t', () => null, { max: 10, fallback: 5 })
    expect(count.value).toBe(5)
  })

  it('remembers the loaded count and caps it at max', async () => {
    const items = ref(null)
    const count = useSkeletonCount('t', () => items.value, { max: 8, fallback: 4 })
    items.value = 3
    await nextTick()
    expect(count.value).toBe(3)
    expect(useSkeletonCount('t', () => null, { max: 8, fallback: 4 }).value).toBe(3)

    items.value = 32
    await nextTick()
    expect(count.value).toBe(8)
    expect(useSkeletonCount('t', () => null, { max: 8, fallback: 4 }).value).toBe(8)
  })

  it('shows at least one card when the page was empty', () => {
    localStorage.setItem('skeleton-count:t', '0')
    expect(useSkeletonCount('t', () => null, { max: 8, fallback: 4 }).value).toBe(1)
  })
})
