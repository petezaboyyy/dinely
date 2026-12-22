import { describe, it, expect, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createRouter, createWebHistory } from 'vue-router'
import { defineComponent, h } from 'vue'
import { RouterView } from 'vue-router'
import { useCustomerStore } from '../../stores/customer.js'

vi.mock('../../api.js', () => ({
  default: {
    get: vi.fn(() => Promise.resolve({ data: [] })),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  },
}))

import HomePage from './homePage.vue'
import api from '../../api.js'

const Cart = defineComponent({ render: () => h('div', 'cart') })

const popped = () => new Promise(r => window.addEventListener('popstate', () => setTimeout(r, 0), { once: true }))

describe('customer home QR scan', () => {
  it('seats once and leaves no token in history, even after moving on and going back', async () => {
    history.replaceState(null, '', '/customer#token=sticker-token')
    const router = createRouter({
      history: createWebHistory(),
      routes: [
        { path: '/customer', name: 'customer-home', component: HomePage },
        { path: '/customer/cart', name: 'customer-cart', component: Cart },
        { path: '/customer/order', name: 'customer-order', component: Cart },
      ],
    })
    router.push('/customer#token=sticker-token')
    await router.isReady()

    const pinia = createPinia()
    setActivePinia(pinia)
    const store = useCustomerStore()
    const seen = []
    store.loginViaQR = vi.fn(async () => { seen.push(store.qrToken) })

    const App = defineComponent({ render: () => h(RouterView) })
    const wrapper = mount(App, { global: { plugins: [pinia, router] } })
    await flushPromises()

    expect(store.loginViaQR).toHaveBeenCalledTimes(1)
    expect(seen[0]).toBe('sticker-token')
    expect(window.location.hash).not.toContain('token')

    // The router used to write the scanned URL back onto this entry here.
    await router.push('/customer/cart')
    await flushPromises()
    const back = popped()
    history.back()
    await back
    await flushPromises()

    expect(window.location.pathname).toBe('/customer')
    expect(window.location.hash).not.toContain('token')
    expect(store.loginViaQR).toHaveBeenCalledTimes(1)
    wrapper.unmount()
  })

  it('does not seat from a stale ?token= link and drops it from the address bar', async () => {
    history.replaceState(null, '', '/customer?token=old-sticker-token')
    const router = createRouter({
      history: createWebHistory(),
      routes: [{ path: '/customer', name: 'customer-home', component: HomePage }],
    })
    router.push('/customer?token=old-sticker-token')
    await router.isReady()

    const pinia = createPinia()
    setActivePinia(pinia)
    const store = useCustomerStore()
    store.loginViaQR = vi.fn()

    const App = defineComponent({ render: () => h(RouterView) })
    const wrapper = mount(App, { global: { plugins: [pinia, router] } })
    await flushPromises()

    expect(store.loginViaQR).not.toHaveBeenCalled()
    expect(store.qrToken).not.toBe('old-sticker-token')
    expect(window.location.search).not.toContain('token')
    wrapper.unmount()
  })
})

describe('customer QR join request', () => {
  it('sends the token in the body, never in the URL', async () => {
    setActivePinia(createPinia())
    const store = useCustomerStore()
    store.qrToken = 'printed-token'
    api.post.mockResolvedValueOnce({ data: { customer_id: 1, table_id: 2, table_number: 3 } })

    await store.loginViaQR('Diner')

    const [url, body] = api.post.mock.calls.at(-1)
    expect(url).toBe('/qr')
    expect(url).not.toContain('printed-token')
    expect(body).toEqual({ name: 'Diner', qr_token: 'printed-token' })
  })
})
