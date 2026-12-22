import { describe, it, expect, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

const pending = {}
const later = (url) => new Promise(r => { pending[url] = r })

vi.mock('../../api.js', () => ({
  default: {
    get: vi.fn((url) => (url === '/customer/me'
      ? Promise.resolve({ data: { customer_id: 1, table_id: 2, table_number: 3, join_code: null } })
      : later(url))),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  },
}))

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  useRoute: () => ({ name: 'customer-home', params: {}, query: {}, path: '/customer/home' }),
}))

import HomePage from './homePage.vue'

describe('customer home loading skeleton', () => {
  it('shows card and chip placeholders instead of a spinner, then the menu', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const wrapper = mount(HomePage, { global: { plugins: [pinia] } })
    await flushPromises()

    const status = wrapper.find('[role="status"]')
    expect(status.exists()).toBe(true)
    expect(status.text()).toContain('Loading menu')
    expect(wrapper.find('.animate-spin').exists()).toBe(false)

    const grid = wrapper.find('[data-skeleton="menu-grid"]')
    expect(grid.attributes('aria-hidden')).toBe('true')
    const cards = grid.findAll('[data-skeleton-item]')
    expect(cards.length).toBeGreaterThan(0)
    expect(cards.length).toBeLessThanOrEqual(12)
    expect(grid.find('input, button, label, [tabindex]').exists()).toBe(false)
    expect(wrapper.find('[data-skeleton="categories"]').exists()).toBe(true)

    pending['/menu_item/all']({ data: [{ id: 1, name: 'Ribeye', price: 890, category_id: 1, image_url: 'https://x/a.jpg' }] })
    pending['/category/all']({ data: [{ id: 1, name: 'Steak' }] })
    pending['/restaurant_setting/all']({ data: [] })
    await flushPromises()

    expect(wrapper.find('[data-skeleton="menu-grid"]').exists()).toBe(false)
    expect(wrapper.find('[data-skeleton="categories"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('Ribeye')
    wrapper.unmount()
  })
})
