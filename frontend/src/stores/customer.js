import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import api from '../api.js'
import { useCacheStore } from './cache.js'

export const useCustomerStore = defineStore('customer', () => {
    const token = ref(localStorage.getItem('customer_token') || '')
    const name = ref(localStorage.getItem('customer_name') || '')
    const tableNumber = ref(parseInt(localStorage.getItem('table_number')) || 0)
    const tableId = ref(parseInt(localStorage.getItem('table_id')) || 0)
    const customerId = ref(parseInt(localStorage.getItem('customer_id')) || 0)
    const currentOrderId = ref(parseInt(localStorage.getItem('current_order_id')) || 0)
    const restaurantName = ref(localStorage.getItem('restaurant_name') || '')
    const currency = ref(localStorage.getItem('currency') || '$')
    const bgImageUrl = ref(localStorage.getItem('bg_image_url') || '')
    const qrToken = ref(localStorage.getItem('qr_token') || '')
    // In memory only. A session secret has no business surviving a page close,
    // and /customer/me is the source of truth for it. Purge anything an earlier
    // build persisted.
    const joinCode = ref('')
    localStorage.removeItem('join_code')
    // In memory only. Set once the server has said this visit's session is
    // gone (checkout revokes it), so the pages show "visit ended" instead of
    // the menu. A fresh QR scan resets it.
    const sessionEnded = ref(false)
    // The order this tab last showed: its id and, once known, its final
    // status. Kept through endSession so a guest whose table was just billed
    // sees "Payment Complete" instead of a bare "visit ended". Per tab
    // (sessionStorage), and a fresh QR scan clears it.
    const lastOrder = ref(readLastOrder())

    function readLastOrder() {
        try {
            return JSON.parse(sessionStorage.getItem('last_order') || 'null')
        } catch {
            return null
        }
    }

    function setLastOrder(order) {
        lastOrder.value = order
        try { sessionStorage.setItem('last_order', JSON.stringify(order)) } catch { /* storage off */ }
    }

    function clearLastOrder() {
        lastOrder.value = null
        try { sessionStorage.removeItem('last_order') } catch { /* storage off */ }
    }

    const cart = ref([])
    const cartItems = ref([])
    const orders = ref([])

    const isLoggedIn = computed(() => !!token.value)
    const cartTotal = computed(() => cart.value.reduce((sum, item) => sum + item.total, 0))
    const cartCount = computed(() => cart.value.reduce((sum, item) => sum + item.quantity, 0))

    function setSession(data, qr) {
        token.value = data.customer_token
        name.value = data.customer_name
        tableNumber.value = data.table_number
        tableId.value = data.table_id
        if (data.customer_id) customerId.value = data.customer_id
        if (data.current_order_id) currentOrderId.value = data.current_order_id
        restaurantName.value = data.restaurant_name
        currency.value = data.currency_symbol
        bgImageUrl.value = data.bg_image_url || ''
        if (qr) {
            qrToken.value = qr
        }
        localStorage.setItem('customer_token', data.customer_token)
        localStorage.setItem('customer_name', data.customer_name)
        localStorage.setItem('table_number', data.table_number)
        localStorage.setItem('table_id', data.table_id)
        if (data.customer_id) localStorage.setItem('customer_id', data.customer_id)
        if (data.current_order_id) localStorage.setItem('current_order_id', data.current_order_id)
        localStorage.setItem('restaurant_name', data.restaurant_name)
        localStorage.setItem('currency', data.currency_symbol)
        localStorage.setItem('bg_image_url', data.bg_image_url || '')
        if (qr) {
            localStorage.setItem('qr_token', qr)
        }
    }

    function headers() {
        return { 'X-Customer-Token': token.value }
    }

    async function fetchCart() {
        try {
            const { data } = await api.get('/customer/cart', { headers: headers() })
            cart.value = data
        } catch (e) {
            if (e.response?.status == 403) {
                handleExpired()
            }
            throw e
        }
    }

    async function addToCart(payload) {
        await api.post('/customer/cart', payload, { headers: headers() })
        await fetchCart()
    }

    async function updateCartItem(cartId, payload) {
        await api.put(`/customer/cart/${cartId}`, payload, { headers: headers() })
        await fetchCart()
    }

    async function removeCartItem(cartId) {
        await api.delete(`/customer/cart/${cartId}`, { headers: headers() })
        await fetchCart()
    }

    async function placeOrder() {
        const { data } = await api.post('/customer/place-order', {}, { headers: headers() })
        await fetchCart()
        await fetchOrders()
        return data
    }

    async function fetchOrders() {
        try {
            const { data } = await api.get('/customer/orders', { headers: headers() })
            orders.value = data
        } catch (e) {
            if (e.response?.status == 403) handleExpired()
            throw e
        }
    }

    async function tryRestore() {
        if (!token.value) {
            return false
        }
        try {
            const { data } = await api.post('/customer/restore', {}, { headers: headers() })
            if (data.valid) {
                setSession(data, qrToken.value)
                return true
            }
        } catch (e) { /* ignore */ }
        clear()
        return false
    }

    function handleExpired() {
        clear()
        window.location.href = '/customer/expired'
    }

    // Passing a falsy value clears the code, which is what /customer/me returns
    // once checkout has nulled it server-side.
    function setJoinCode(code) {
        joinCode.value = code || ''
    }

    async function loginViaQR(name, code) {
        if (!qrToken.value) throw new Error('No QR token available')
        // The token goes in the body, never the URL: request logs keep paths.
        const body = { name, qr_token: qrToken.value }
        // Only needed when the table is already occupied. The printed QR code
        // identifies the table; this is what proves you are at it.
        if (code) body.join_code = code
        const res = await api.post('/qr', body, {
            withCredentials: true,
            sessionType: 'customer'
        })
        // A new visit: the previous visit's paid order is no longer this guest's.
        clearLastOrder()
        customerId.value = res.data.customer_id
        tableId.value = res.data.table_id
        tableNumber.value = res.data.table_number
        localStorage.setItem('customer_id', res.data.customer_id)
        localStorage.setItem('table_id', res.data.table_id)
        localStorage.setItem('table_number', res.data.table_number)
        setJoinCode(res.data.join_code)
        if (res.data.csrf_token) {
            localStorage.setItem('csrf_token_customer', res.data.csrf_token)
        }
        return res.data
    }

    function clear() {
        localStorage.removeItem('customer_token')
        localStorage.removeItem('customer_name')
        localStorage.removeItem('table_number')
        localStorage.removeItem('table_id')
        localStorage.removeItem('customer_id')
        localStorage.removeItem('current_order_id')
        localStorage.removeItem('restaurant_name')
        localStorage.removeItem('currency')
        localStorage.removeItem('bg_image_url')
        localStorage.removeItem('qr_token')
        localStorage.removeItem('join_code')
        localStorage.removeItem('csrf_token_customer')
        token.value = ''
        name.value = ''
        tableNumber.value = 0
        tableId.value = 0
        customerId.value = 0
        qrToken.value = ''
        currentOrderId.value = 0
        joinCode.value = ''
        cart.value = []
        cartItems.value = []
        orders.value = []
    }

    // Checkout revokes the customer session server-side, after which customer
    // calls answer 401. Wipe local state, the stored QR token included, so
    // nothing can quietly open a new session on the table with it. lastOrder
    // is left alone: it is what the order page shows as the paid order.
    function endSession() {
        clear()
        useCacheStore().invalidate('customerCartItems', 'customerOrderItems')
        sessionEnded.value = true
    }

    function isSessionGone(err) {
        return err?.response?.status === 401
    }

    return {
        token, name, tableNumber, tableId, customerId, currentOrderId,
        restaurantName, currency, bgImageUrl, qrToken, joinCode, sessionEnded,
        lastOrder, setLastOrder, clearLastOrder,
        cart, cartItems, orders, isLoggedIn, cartTotal, cartCount,
        setSession, fetchCart, addToCart, updateCartItem, removeCartItem,
        placeOrder, fetchOrders, tryRestore, clear, headers, loginViaQR, setJoinCode,
        endSession, isSessionGone,
    }
})
