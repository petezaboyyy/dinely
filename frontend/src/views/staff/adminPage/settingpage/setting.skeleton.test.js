import { describe, it, expect, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

let resolve
const pending = new Promise(r => { resolve = r })

vi.mock('@/services/api', () => ({
  default: {
    get: vi.fn(() => pending),
    patch: vi.fn(() => Promise.resolve({ data: {} })),
    post: vi.fn(() => Promise.resolve({ data: {} })),
  },
}))

import Setting from './setting.vue'
import { useCacheStore } from '@/stores/cache'

describe('settings page loading skeleton', () => {
  it('shows a skeleton instead of a spinner while settings load', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const cache = useCacheStore()
    cache.set('settings', null)

    const wrapper = mount(Setting, { global: { plugins: [pinia] } })
    await flushPromises()

    const status = wrapper.find('[role="status"]')
    expect(status.exists()).toBe(true)
    expect(status.text()).toContain('Loading settings')

    expect(wrapper.find('.staff-spinner').exists()).toBe(false)
    expect(wrapper.find('.animate-spin').exists()).toBe(false)

    const skeleton = wrapper.find('[data-skeleton="settings"]')
    expect(skeleton.exists()).toBe(true)
    expect(skeleton.attributes('aria-hidden')).toBe('true')
    expect(skeleton.element.contains(status.element)).toBe(false)

    const sections = skeleton.findAll('[data-skeleton-item="section"]')
    expect(sections).toHaveLength(4)
    expect(sections.map(s => s.find('h3').text())).toEqual([
      'General Information', 'Operating Hours', 'Financial Setup', 'Appearance',
    ])
    expect(skeleton.findAll('[data-skeleton-item="input"]')).toHaveLength(7)
    expect(skeleton.findAll('[data-skeleton-item="preview"]')).toHaveLength(1)
    expect(skeleton.findAll('button, a, input, [tabindex]')).toHaveLength(0)

    resolve({ data: [] })
    await flushPromises()
    expect(wrapper.find('[data-skeleton="settings"]').exists()).toBe(false)
    wrapper.unmount()
  })
})
