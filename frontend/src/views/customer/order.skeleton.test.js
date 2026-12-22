import { describe, it, expect, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { useCustomerStore } from '../../stores/customer.js'

const pending = []

vi.mock('../../api.js', () => ({
  default: {
    get: vi.fn(() => new Promise(r => { pending.push(r) })),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  },
}))

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  useRoute: () => ({ name: 'customer-order', params: {}, query: {}, path: '/customer/order' }),
}))

import Order from './order.vue'

describe('customer order loading skeleton', () => {
  it('shows row placeholders instead of a spinner, at most two rows', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    useCustomerStore().currentOrderId = 3
    const wrapper = mount(Order, { global: { plugins: [pinia] } })
    await flushPromises()

    const status = wrapper.find('[role="status"]')
    expect(status.exists()).toBe(true)
    expect(status.text()).toContain('Loading order')
    expect(wrapper.find('.animate-spin').exists()).toBe(false)

    const list = wrapper.find('[data-skeleton="order"]')
    expect(list.attributes('aria-hidden')).toBe('true')
    const rows = list.findAll('[data-skeleton-item]')
    expect(rows.length).toBeGreaterThan(0)
    expect(rows.length).toBeLessThanOrEqual(2)
    expect(list.find('input, button, label, [tabindex]').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('0.00฿')

    // Answer every request (the order's status, then its items) until none wait.
    for (let i = 0; i < 5 && pending.length; i++) {
      pending.splice(0).forEach(r => r({ data: [{ id: 1, name: 'Ribeye', unit_price: 890, quantity: 1 }] }))
      await flushPromises()
    }
    expect(wrapper.find('[data-skeleton="order"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('Ribeye')
    wrapper.unmount()
  })
})
