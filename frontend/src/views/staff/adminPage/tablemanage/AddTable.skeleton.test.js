import { describe, it, expect, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

let resolve
const pending = new Promise(r => { resolve = r })

vi.mock('@/services/api', () => ({
  default: { get: vi.fn(() => pending), post: vi.fn() },
}))

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  useRoute: () => ({ name: 'staff-tables-addTable', params: {}, query: {}, path: '/' }),
}))

import Page from './AddTable.vue'

describe('AddTable loading skeleton', () => {
  it('shows placeholder form fields instead of a spinner while it loads', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)

    const wrapper = mount(Page, {
      global: {
        plugins: [pinia],
        stubs: { teleport: true },
      },
    })
    await flushPromises()

    const status = wrapper.find('[role="status"]')
    expect(status.exists()).toBe(true)
    expect(status.text()).toContain('Loading tables')

    expect(wrapper.find('.staff-spinner').exists()).toBe(false)
    expect(wrapper.find('.animate-spin').exists()).toBe(false)

    const skeleton = wrapper.find('[data-skeleton="add-table"]')
    expect(skeleton.exists()).toBe(true)
    expect(skeleton.attributes('aria-hidden')).toBe('true')
    expect(skeleton.findAll('[data-skeleton-field]')).toHaveLength(3)
    expect(skeleton.find('input, button, label, textarea, [tabindex]').exists()).toBe(false)

    resolve({ data: [] })
    await flushPromises()
    expect(wrapper.find('[data-skeleton="add-table"]').exists()).toBe(false)
    wrapper.unmount()
  })
})
