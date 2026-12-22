import { describe, it, expect, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

let resolve
const pending = new Promise(r => { resolve = r })

vi.mock('@/services/api', () => ({
  default: { get: vi.fn(() => pending), patch: vi.fn() },
}))

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  useRoute: () => ({ name: 'staff-user-edit', params: { id: '3' }, query: {}, path: '/staff/users/edit/3' }),
}))

import EditUser from './EditUser.vue'

describe('EditUser loading skeleton', () => {
  it('shows placeholder form fields instead of a spinner while the user loads', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)

    const wrapper = mount(EditUser, {
      global: {
        plugins: [pinia],
        stubs: { teleport: true, SelectMenu: true },
      },
    })
    await flushPromises()

    const status = wrapper.find('[role="status"]')
    expect(status.exists()).toBe(true)
    expect(status.text()).toContain('Loading user profile')

    expect(wrapper.find('.staff-spinner').exists()).toBe(false)
    expect(wrapper.find('.animate-spin').exists()).toBe(false)

    const skeleton = wrapper.find('[data-skeleton="edit-user"]')
    expect(skeleton.exists()).toBe(true)
    expect(skeleton.attributes('aria-hidden')).toBe('true')
    expect(skeleton.findAll('[data-skeleton-field]')).toHaveLength(4)
    expect(skeleton.find('input, button, label').exists()).toBe(false)

    resolve({
      data: { display_name: 'Ann', username: 'ann', role: 'cashier', is_active: true, is_owner: false },
    })
    await flushPromises()
    expect(wrapper.find('[data-skeleton="edit-user"]').exists()).toBe(false)
    expect(wrapper.find('#edit-user-fullname').exists()).toBe(true)
    wrapper.unmount()
  })
})
