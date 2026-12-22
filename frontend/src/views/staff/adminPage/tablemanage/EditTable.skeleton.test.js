import { describe, it, expect, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

let resolve
const pending = new Promise(r => { resolve = r })

vi.mock('@/services/api.js', () => ({
  default: { get: vi.fn(() => pending), patch: vi.fn() },
}))

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  useRoute: () => ({ name: 'staff-tables-edit', params: { id: '7' }, query: {}, path: '/staff/tables/edit/7' }),
}))

import EditTable from './EditTable.vue'

describe('EditTable loading skeleton', () => {
  it('shows placeholder form fields instead of a spinner while the table loads', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)

    const wrapper = mount(EditTable, {
      global: {
        plugins: [pinia],
        stubs: { teleport: true },
      },
    })
    await flushPromises()

    const status = wrapper.find('[role="status"]')
    expect(status.exists()).toBe(true)
    expect(status.text()).toContain('Loading table details')

    expect(wrapper.find('.staff-spinner').exists()).toBe(false)
    expect(wrapper.find('.animate-spin').exists()).toBe(false)

    const skeleton = wrapper.find('[data-skeleton="edit-table"]')
    expect(skeleton.exists()).toBe(true)
    expect(skeleton.attributes('aria-hidden')).toBe('true')
    expect(skeleton.findAll('[data-skeleton-field]')).toHaveLength(3)
    expect(skeleton.find('input, button, label').exists()).toBe(false)

    resolve({ data: [] })
    await flushPromises()
    expect(wrapper.find('[data-skeleton="edit-table"]').exists()).toBe(false)
    wrapper.unmount()
  })
})
