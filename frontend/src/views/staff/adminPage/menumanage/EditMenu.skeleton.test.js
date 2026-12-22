import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

let resolve
let pending

vi.mock('@/services/api.js', () => ({
  default: {
    get: vi.fn(() => pending),
    post: vi.fn(),
    patch: vi.fn(),
  },
}))

vi.mock('@/services/notify', () => ({
  toastError: vi.fn(),
}))

const back = vi.fn()
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back }),
  useRoute: () => ({ name: 'staff-menu-edit', params: { id: '1' }, query: {}, path: '/staff/menu/edit/1' }),
}))

import EditMenu from './EditMenu.vue'

describe('EditMenu loading skeleton', () => {
  beforeEach(() => {
    pending = new Promise(r => { resolve = r })
    setActivePinia(createPinia())
  })

  it('shows form placeholders instead of a spinner while the item loads', async () => {
    const wrapper = mount(EditMenu, {
      global: {
        stubs: { SelectMenu: true, Teleport: true },
      },
    })
    await flushPromises()

    const status = wrapper.find('[role="status"]')
    expect(status.exists()).toBe(true)
    expect(status.text()).toContain('Loading menu item')

    expect(wrapper.find('.staff-spinner').exists()).toBe(false)
    expect(wrapper.find('.animate-spin').exists()).toBe(false)

    const form = wrapper.find('[data-skeleton="edit-form"]')
    expect(form.exists()).toBe(true)
    expect(form.attributes('aria-hidden')).toBe('true')
    expect(form.findAll('[data-skeleton-field]')).toHaveLength(4)
    expect(form.findAll('button, a, input, textarea, [tabindex]')).toHaveLength(0)

    resolve({
      data: [],
    })
    await flushPromises()

    expect(back).not.toHaveBeenCalled()
    expect(wrapper.find('[data-skeleton="edit-form"]').exists()).toBe(false)
    expect(wrapper.find('[role="status"]').exists()).toBe(false)

    wrapper.unmount()
  })
})
