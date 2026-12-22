import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'

let resolve
let pending
vi.mock('@/services/api.js', () => ({
  default: {
    get: vi.fn(() => pending),
  },
}))

import History from './history.vue'

describe('history.vue loading skeleton', () => {
  beforeEach(() => {
    pending = new Promise(r => { resolve = r })
  })

  it('shows the order history skeleton instead of a spinner on first load', async () => {
    const wrapper = mount(History)
    await flushPromises()

    const status = wrapper.find('[role="status"]')
    expect(status.exists()).toBe(true)
    expect(status.text()).toContain('Loading order history')
    expect(wrapper.find('.animate-spin').exists()).toBe(false)
    expect(wrapper.find('.staff-spinner').exists()).toBe(false)

    const skeleton = wrapper.find('[data-testid="history-skeleton"]')
    expect(skeleton.attributes('aria-hidden')).toBe('true')
    expect(skeleton.findAll(':scope > .staff-card')).toHaveLength(2)
    expect(skeleton.find('button, input, a').exists()).toBe(false)
    // The search box needs no data, so it stays real during the load
    expect(wrapper.find('input[aria-label="Search order history"]').exists()).toBe(true)

    resolve({ data: [] })
    await flushPromises()
    expect(wrapper.find('[data-testid="history-skeleton"]').exists()).toBe(false)
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
    wrapper.unmount()
  })
})
