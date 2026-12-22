import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

let resolve
let pending

vi.mock('@/services/api.js', () => ({
  default: {
    get: vi.fn(() => pending),
    patch: vi.fn(),
    delete: vi.fn(),
  },
}))

vi.mock('@/services/notify', () => ({
  confirmDialog: vi.fn(),
  toastError: vi.fn(),
}))

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  useRoute: () => ({ name: 'staff-menu', params: {}, query: {}, path: '/staff/menu' }),
}))

import MenuManager from './menuManager.vue'

describe('menuManager loading skeleton', () => {
  beforeEach(() => {
    pending = new Promise(r => { resolve = r })
    setActivePinia(createPinia())
  })

  it('shows the card and category placeholders instead of a spinner', async () => {
    const wrapper = mount(MenuManager, {
      global: {
        stubs: { SelectMenu: true, RouterView: true, 'router-view': true },
      },
    })
    await flushPromises()

    const status = wrapper.find('[role="status"]')
    expect(status.exists()).toBe(true)
    expect(status.text()).toContain('Loading menu')

    expect(wrapper.find('.animate-spin').exists()).toBe(false)
    expect(wrapper.find('.staff-spinner').exists()).toBe(false)

    const grid = wrapper.find('[data-skeleton="menu-grid"]')
    expect(grid.exists()).toBe(true)
    expect(grid.attributes('aria-hidden')).toBe('true')
    expect(grid.findAll('[data-skeleton-item]')).toHaveLength(5)
    expect(grid.findAll('button, a, input, [tabindex]')).toHaveLength(0)

    const pills = wrapper.find('[data-skeleton="categories"]')
    expect(pills.exists()).toBe(true)
    expect(pills.attributes('aria-hidden')).toBe('true')
    expect(pills.element.children).toHaveLength(3)

    resolve({ data: [] })
    await flushPromises()

    expect(wrapper.find('[data-skeleton="menu-grid"]').exists()).toBe(false)
    expect(wrapper.find('[data-skeleton="categories"]').exists()).toBe(false)
    expect(wrapper.find('[role="status"]').exists()).toBe(false)

    wrapper.unmount()
  })
})
