import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'

let resolve
let pending
vi.mock('@/services/api.js', () => ({
  default: {
    get: vi.fn(() => pending),
    patch: vi.fn(() => Promise.resolve({ data: {} })),
  },
}))

import Inventory from './Inventory.vue'

describe('Inventory.vue loading skeleton', () => {
  beforeEach(() => {
    pending = new Promise(r => { resolve = r })
  })

  it('shows the dish card skeleton instead of a spinner on first load', async () => {
    const wrapper = mount(Inventory)
    await flushPromises()

    const status = wrapper.find('[role="status"]')
    expect(status.exists()).toBe(true)
    expect(status.text()).toContain('Loading menu')
    expect(wrapper.find('.animate-spin').exists()).toBe(false)
    expect(wrapper.find('.staff-spinner').exists()).toBe(false)

    const skeleton = wrapper.find('[data-testid="inventory-skeleton"]')
    expect(skeleton.attributes('aria-hidden')).toBe('true')
    expect(skeleton.findAll('[data-testid="inventory-skeleton-card"]')).toHaveLength(3)
    expect(skeleton.findAll('[data-testid="inventory-skeleton-chip"]')).toHaveLength(4)
    expect(skeleton.find('button, input, label, a').exists()).toBe(false)
    expect(wrapper.find('input[aria-label="Search dish name"]').exists()).toBe(true)

    resolve({ data: [] })
    await flushPromises()
    expect(wrapper.find('[data-testid="inventory-skeleton"]').exists()).toBe(false)
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
    wrapper.unmount()
  })
})
