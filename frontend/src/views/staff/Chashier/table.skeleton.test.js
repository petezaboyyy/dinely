import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

let resolveGet
const pending = () => new Promise((r) => { resolveGet = r })

vi.mock('@/services/api', () => ({
  default: {
    get: vi.fn(() => pending()),
    patch: vi.fn(() => Promise.resolve({ data: {} })),
  },
}))

vi.mock('@/services/notify', () => ({
  confirmDialog: vi.fn(() => Promise.resolve(false)),
  toastError: vi.fn(),
}))

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  useRoute: () => ({ params: {}, query: {}, path: '/table' }),
}))

import api from '@/services/api'
import TablePage from './table.vue'

describe('Cashier table page skeleton', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('shows a skeleton board instead of a spinner on the initial load', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const wrapper = mount(TablePage, { global: { plugins: [pinia] } })
    await flushPromises()

    const status = wrapper.find('[role="status"]')
    expect(status.exists()).toBe(true)
    expect(status.text()).toContain('Loading tables')

    expect(wrapper.find('.staff-spinner').exists()).toBe(false)
    expect(wrapper.find('.animate-spin').exists()).toBe(false)

    const skeleton = wrapper.find('[role="status"] + [aria-hidden="true"]')
    expect(skeleton.exists()).toBe(true)
    const [statGrid, boardGrid] = skeleton.findAll(':scope > div')
    expect(statGrid.findAll(':scope > .staff-card')).toHaveLength(3)
    expect(boardGrid.findAll(':scope > .staff-card')).toHaveLength(4)
    expect(skeleton.findAll('button, a, input, [tabindex]')).toHaveLength(0)

    // Title and filters stay real while loading.
    expect(wrapper.text()).toContain('Table Management')

    resolveGet({ data: [] })
    await flushPromises()
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
    expect(wrapper.find('.skeleton-line').exists()).toBe(false)
    wrapper.unmount()
  })

  it('keeps the real board during the 5 second poll refresh', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
    try {
      const pinia = createPinia()
      setActivePinia(pinia)
      const wrapper = mount(TablePage, { global: { plugins: [pinia] } })
      await flushPromises()
      resolveGet({ data: [{ id: 1, number: 1, number_of_seats: 2, status: 'free' }] })
      await flushPromises()
      expect(wrapper.text()).toContain('Table 01')

      // The poll fires and its request stays pending: no skeleton, board stays.
      const callsBefore = api.get.mock.calls.length
      vi.advanceTimersByTime(5000)
      await flushPromises()
      expect(api.get.mock.calls.length).toBe(callsBefore + 1)
      expect(wrapper.find('[role="status"]').exists()).toBe(false)
      expect(wrapper.find('.skeleton-line').exists()).toBe(false)
      expect(wrapper.text()).toContain('Table 01')

      resolveGet({ data: [] })
      await flushPromises()
      wrapper.unmount()
    } finally {
      vi.useRealTimers()
    }
  })
})
