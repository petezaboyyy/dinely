import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

let resolve
let pending
vi.mock('@/services/api.js', () => ({
  default: {
    get: vi.fn(() => pending),
    patch: vi.fn(() => Promise.resolve({ data: {} })),
  },
}))

import Kitchen from './kitchen.vue'

describe('kitchen.vue loading skeleton', () => {
  beforeEach(() => {
    pending = new Promise(r => { resolve = r })
  })

  it('shows the order ticket skeleton instead of a spinner on first load', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const wrapper = mount(Kitchen, { global: { plugins: [pinia] } })
    await flushPromises()

    const status = wrapper.find('[role="status"]')
    expect(status.exists()).toBe(true)
    expect(status.text()).toContain('Loading active orders')
    expect(wrapper.find('.animate-spin').exists()).toBe(false)
    expect(wrapper.find('.staff-spinner').exists()).toBe(false)

    const skeleton = wrapper.find('[data-testid="kitchen-skeleton"]')
    expect(skeleton.attributes('aria-hidden')).toBe('true')
    expect(skeleton.findAll(':scope > .staff-card')).toHaveLength(2)
    expect(skeleton.find('button').exists()).toBe(false)
    expect(wrapper.find('h1').text()).toBe('Active Orders')

    resolve({ data: [] })
    await flushPromises()
    expect(wrapper.find('[data-testid="kitchen-skeleton"]').exists()).toBe(false)
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
    wrapper.unmount()
  })
})
