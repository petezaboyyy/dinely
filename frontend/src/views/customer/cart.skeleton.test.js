import { describe, it, expect, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { useCustomerStore } from '../../stores/customer.js'

let resolve
const pending = new Promise(r => { resolve = r })

vi.mock('../../api.js', () => ({
  default: { get: vi.fn(() => pending), post: vi.fn(), patch: vi.fn(), delete: vi.fn() },
}))

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  useRoute: () => ({ name: 'customer-cart', params: {}, query: {}, path: '/customer/cart' }),
}))

import Cart from './cart.vue'

describe('customer cart loading skeleton', () => {
  it('shows row and total placeholders instead of a spinner, at most two rows', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    useCustomerStore().customerId = 7
    const wrapper = mount(Cart, { global: { plugins: [pinia] } })
    await flushPromises()

    const status = wrapper.find('[role="status"]')
    expect(status.exists()).toBe(true)
    expect(status.text()).toContain('Loading cart')
    expect(wrapper.find('.animate-spin').exists()).toBe(false)

    const list = wrapper.find('[data-skeleton="cart"]')
    expect(list.attributes('aria-hidden')).toBe('true')
    const rows = list.findAll('[data-skeleton-item]')
    expect(rows.length).toBeGreaterThan(0)
    expect(rows.length).toBeLessThanOrEqual(2)
    expect(list.find('input, button, label, [tabindex]').exists()).toBe(false)
    expect(wrapper.find('[data-skeleton="cart-total"]').exists()).toBe(true)

    resolve({ data: [] })
    await flushPromises()
    expect(wrapper.find('[data-skeleton="cart"]').exists()).toBe(false)
    expect(wrapper.find('[data-skeleton="cart-total"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('Your cart is empty')
    wrapper.unmount()
  })
})
