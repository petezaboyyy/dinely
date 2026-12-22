import { describe, it, expect, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { useCustomerStore } from '../../stores/customer.js'

vi.mock('../../api.js', () => ({
  default: {
    get: vi.fn(() => Promise.resolve({ data: [
      { id: 1, menu_item_id: 5, name: 'Espresso', price: 70, quantity: 1, note: '', addons: {} },
    ] })),
    post: vi.fn(),
    patch: vi.fn(() => Promise.resolve({ data: {} })),
    delete: vi.fn(),
  },
}))

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  useRoute: () => ({ name: 'customer-cart', params: {}, query: {}, path: '/customer/cart' }),
}))

import Cart from './cart.vue'

describe('customer cart', () => {
  it('focuses the note box when it opens and shows the baht sign after prices', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    useCustomerStore().customerId = 7
    const wrapper = mount(Cart, { global: { plugins: [pinia] }, attachTo: document.body })
    await flushPromises()

    expect(wrapper.text()).toContain('70.00฿')
    expect(wrapper.text()).not.toContain('฿70.00')

    const addNote = wrapper.findAll('button').find(b => b.text().includes('ADD NOTE'))
    await addNote.trigger('click')
    const input = wrapper.find('input[placeholder="Note..."]')
    expect(input.exists()).toBe(true)
    expect(document.activeElement).toBe(input.element)
    wrapper.unmount()
  })
})
