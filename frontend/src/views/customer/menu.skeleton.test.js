import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

let resolve
const pending = new Promise(r => { resolve = r })

vi.mock('../../api.js', () => ({
  default: { get: vi.fn(() => pending), post: vi.fn(), patch: vi.fn() },
}))

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  useRoute: () => ({ name: 'customer-menu', params: {}, query: {}, path: '/customer/menu' }),
}))

import Menu from './menu.vue'

describe('customer menu item loading skeleton', () => {
  beforeEach(() => {
    history.replaceState({ menuData: JSON.stringify({ id: 5, name: 'Ribeye Steak', price: 890 }) }, '')
  })

  it('shows the passed name and price with placeholders for the rest, no spinner', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const wrapper = mount(Menu, { global: { plugins: [pinia] } })
    await flushPromises()

    const status = wrapper.find('[role="status"]')
    expect(status.exists()).toBe(true)
    expect(status.text()).toContain('Loading menu item')
    expect(wrapper.find('.animate-spin').exists()).toBe(false)

    expect(wrapper.find('h1').text()).toBe('Ribeye Steak')

    const skeleton = wrapper.find('[data-skeleton="menu-item"]')
    expect(skeleton.attributes('aria-hidden')).toBe('true')
    expect(skeleton.findAll('.skeleton-line, .skeleton-block').length).toBeGreaterThan(0)
    expect(skeleton.find('input, button, label, [tabindex]').exists()).toBe(false)

    resolve({ data: { description: 'Grilled.', add_ons: {} } })
    await flushPromises()
    expect(wrapper.find('[data-skeleton="menu-item"]').exists()).toBe(false)
    wrapper.unmount()
  })
})
