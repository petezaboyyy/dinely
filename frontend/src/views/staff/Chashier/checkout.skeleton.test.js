import { describe, it, expect, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia } from 'pinia'

let resolveGet
const pendingGet = new Promise((r) => { resolveGet = r })

vi.mock('@/services/api', () => ({
  default: {
    get: vi.fn(() => pendingGet),
    post: vi.fn(() => Promise.resolve({ data: {} })),
    patch: vi.fn(() => Promise.resolve({ data: {} })),
    delete: vi.fn(() => Promise.resolve({ data: {} })),
  },
}))

vi.mock('@/services/notify', () => ({
  toastError: vi.fn(),
}))

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  useRoute: () => ({ params: { table_id: '1' }, query: {}, path: '/checkout/1' }),
}))

import CheckoutPage from './checkout.vue'

describe('Cashier checkout page skeleton', () => {
  it('shows skeleton item cards and payment card instead of a spinner', async () => {
    const wrapper = mount(CheckoutPage, { global: { plugins: [createPinia()] } })
    await flushPromises()

    const status = wrapper.find('[role="status"]')
    expect(status.exists()).toBe(true)
    expect(status.text()).toContain('Loading order')

    expect(wrapper.find('.staff-spinner').exists()).toBe(false)
    expect(wrapper.find('.animate-spin').exists()).toBe(false)

    const skeleton = wrapper.find('[role="status"] + [aria-hidden="true"]')
    expect(skeleton.exists()).toBe(true)
    expect(skeleton.findAll('.space-y-3 > div')).toHaveLength(2)
    expect(skeleton.findAll('section.staff-card')).toHaveLength(1)
    expect(skeleton.findAll('button, a, input, [tabindex]')).toHaveLength(0)

    resolveGet({ data: [] })
    await flushPromises()
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
    wrapper.unmount()
  })
})
