import { describe, it, expect, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

let resolve
const pending = new Promise(r => { resolve = r })

vi.mock('@/services/api.js', () => ({
  default: {
    get: vi.fn(() => pending),
    delete: vi.fn(() => Promise.resolve({ data: {} })),
  },
}))

import Statistics from './statistics.vue'
import { useCacheStore } from '@/stores/cache.js'

describe('statistics page loading skeleton', () => {
  it('shows a skeleton instead of a spinner while stats load', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const cache = useCacheStore()
    cache.set('businessStats', null)
    cache.set('itemPerformance', null)

    const wrapper = mount(Statistics, { global: { plugins: [pinia] } })
    await flushPromises()

    const status = wrapper.find('[role="status"]')
    expect(status.exists()).toBe(true)
    expect(status.text()).toContain('Loading statistics')

    expect(wrapper.find('.staff-spinner').exists()).toBe(false)
    expect(wrapper.find('.animate-spin').exists()).toBe(false)

    const skeleton = wrapper.find('[data-skeleton="statistics"]')
    expect(skeleton.exists()).toBe(true)
    expect(skeleton.attributes('aria-hidden')).toBe('true')
    expect(skeleton.element.contains(status.element)).toBe(false)

    expect(skeleton.findAll('[data-skeleton-item="kpi"]')).toHaveLength(3)
    expect(skeleton.findAll('[data-skeleton-item="daily-row"]')).toHaveLength(3)
    expect(skeleton.findAll('[data-skeleton-item="top-row"]')).toHaveLength(3)
    expect(skeleton.findAll('button, a, input, [tabindex]')).toHaveLength(0)

    // Date chips stay real while loading.
    expect(wrapper.findAll('button.staff-chip')).toHaveLength(4)

    resolve({ data: [] })
    await flushPromises()
    expect(wrapper.find('[data-skeleton="statistics"]').exists()).toBe(false)
    wrapper.unmount()
  })
})
