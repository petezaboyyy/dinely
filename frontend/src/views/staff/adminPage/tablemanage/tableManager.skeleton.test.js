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
  useRoute: () => ({ name: 'staff-tables', params: {}, query: {}, path: '/staff/tables' }),
}))

import TableManager from './tableManager.vue'
import { useCacheStore } from '@/stores/cache'

describe('tableManager loading skeleton', () => {
  it('shows placeholder table cards instead of a spinner while tables load', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    useCacheStore().invalidate?.('tables')

    const wrapper = mount(TableManager, {
      global: {
        plugins: [pinia],
        stubs: { 'router-view': true, RouterView: true, SelectMenu: true },
      },
    })
    await flushPromises()

    const status = wrapper.find('[role="status"]')
    expect(status.exists()).toBe(true)
    expect(status.text()).toContain('Loading tables')

    expect(wrapper.find('.animate-spin').exists()).toBe(false)
    expect(wrapper.find('.staff-spinner').exists()).toBe(false)

    const skeleton = wrapper.find('[data-skeleton="tables"]')
    expect(skeleton.exists()).toBe(true)
    expect(skeleton.attributes('aria-hidden')).toBe('true')
    expect(skeleton.findAll('.staff-card')).toHaveLength(4)
    expect(skeleton.find('button').exists()).toBe(false)

    resolve({ data: [] })
    await flushPromises()
    expect(wrapper.find('[data-skeleton="tables"]').exists()).toBe(false)
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
    wrapper.unmount()
  })
})
