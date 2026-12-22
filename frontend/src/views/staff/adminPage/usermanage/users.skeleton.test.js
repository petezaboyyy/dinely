import { describe, it, expect, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

let resolve
const pending = new Promise(r => { resolve = r })

vi.mock('@/services/api', () => ({
  default: { get: vi.fn(() => pending), delete: vi.fn() },
}))

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  useRoute: () => ({ name: 'staff-users', params: {}, query: {}, path: '/staff/users' }),
}))

import Users from './users.vue'
import { useCacheStore } from '@/stores/cache'

describe('users loading skeleton', () => {
  it('shows placeholder user cards instead of a spinner while users load', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    useCacheStore().invalidate?.('users')

    const wrapper = mount(Users, {
      global: {
        plugins: [pinia],
        stubs: { 'router-view': true, RouterView: true, SelectMenu: true },
      },
    })
    await flushPromises()

    const status = wrapper.find('[role="status"]')
    expect(status.exists()).toBe(true)
    expect(status.text()).toContain('Loading users')

    expect(wrapper.find('.animate-spin').exists()).toBe(false)
    expect(wrapper.find('.staff-spinner').exists()).toBe(false)

    const skeleton = wrapper.find('[data-skeleton="users"]')
    expect(skeleton.exists()).toBe(true)
    expect(skeleton.attributes('aria-hidden')).toBe('true')
    expect(skeleton.findAll('.staff-card')).toHaveLength(3)
    expect(skeleton.find('button').exists()).toBe(false)

    resolve({ data: [] })
    await flushPromises()
    expect(wrapper.find('[data-skeleton="users"]').exists()).toBe(false)
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
    wrapper.unmount()
  })
})
