<script setup>
import { ref, onMounted, onUnmounted, computed } from 'vue'
import { useRouter } from 'vue-router'
import { useCustomerStore } from '../../stores/customer.js'
import { useCacheStore } from '../../stores/cache.js'
import api from '../../api.js'
import { useSkeletonCount } from '@/composables/useSkeletonCount'

import IconBack from '../../assets/back_button.png'
import IconCart from '../../assets/cart_icon.png'
import IconCashier from '../../assets/cashier.png'

const router = useRouter()
const customerStore = useCustomerStore()
const cache = useCacheStore()

const tableNumber = computed(() => customerStore.tableNumber)

const orderItems = ref([])
const isLoading = ref(true)
// Loading placeholders: as many rows as the order had last time, up to two.
const skeletonCount = useSkeletonCount('customer-order', () => (isLoading.value ? null : orderItems.value.length), { max: 2, fallback: 2 })
const orderPaid = ref(false)
// Kept apart from currentOrderId, which is cleared once the order is paid or
// cancelled, so the number and final status stay on screen.
const orderId = ref(customerStore.currentOrderId || 0)
const orderStatus = ref('')

const processOrderItems = (data) => {
  return data.map(item => ({
    id: item.id,
    name: item.name || 'Unknown Menu',
    price: Number(item.unit_price || 0),
    image: item.image_url || item.image,
    quantity: item.quantity,
    note: item.notes || '',
    addons: item.add_ons || {},
    kitchenStatus: String(item.kitchen_status || '').toLowerCase()
  }))
}

const fetchOrderFromApi = async () => {
  const currentOrderId = customerStore.currentOrderId
  if (!currentOrderId) return false

  // Check if order is still pending
  try {
    const orderRes = await api.get(`/order/${currentOrderId}`, {
      withCredentials: true,
      sessionType: 'customer'
    })
    const status = String(orderRes.data.status).toLowerCase()
    orderId.value = orderRes.data.id
    orderStatus.value = status
    if (status === 'paid' || status === 'cancelled') {
      orderPaid.value = true
      // Remember the final status, so a reload shows it rather than an empty order.
      customerStore.setLastOrder({ id: orderRes.data.id, status })
      customerStore.currentOrderId = null
      localStorage.removeItem('current_order_id')
      cache.invalidate('customerOrderItems')
      return false
    }
  } catch (err) {
    // The session is gone (checkout revokes it): the visit is over.
    if (leaveIfSessionGone(err)) return false
    /* otherwise ignore, continue to fetch items */
  }

  let response
  try {
    response = await api.get(`/order_item/get_order/${currentOrderId}`, {
      withCredentials: true,
      sessionType: 'customer'
    })
  } catch (err) {
    if (leaveIfSessionGone(err)) return false
    throw err
  }

  const processed = processOrderItems(response.data)
  cache.set('customerOrderItems', processed)
  orderItems.value = processed
  customerStore.setLastOrder({ id: currentOrderId })
  return true
}

// Checkout ends the session, so the server can no longer be asked about the
// order. Show the last one this tab saw as paid (or cancelled, when that was
// its last known status).
const showBilledOrder = () => {
  const last = customerStore.lastOrder
  stopPolling()
  orderId.value = last.id
  orderStatus.value = last.status === 'cancelled' ? 'cancelled' : 'paid'
  orderPaid.value = true
  isLoading.value = false
}

const fetchTableOrders = async () => {
  try {
    isLoading.value = true

    const currentOrderId = customerStore.currentOrderId
    if (!currentOrderId) {
      // No open order. A saved one means it was already settled: show it.
      if (customerStore.lastOrder) showBilledOrder()
      isLoading.value = false
      return
    }

    const cached = cache.get('customerOrderItems')

    // Stale-while-revalidate: show cached data immediately
    if (cached) {
      orderItems.value = cached
      isLoading.value = false

      // Revalidate in background. Always, even when the cache is fresh: the
      // order status is never cached, so this is what fills it in.
      fetchOrderFromApi().catch(err => console.error('Background revalidation failed:', err))
      return
    }

    await fetchOrderFromApi()
  } catch (error) {
    console.error('Failed to fetch order history:', error)
  } finally {
    isLoading.value = false
  }
}

// The cashier's checkout revokes the session. With an order on record the
// guest stays here and sees it as paid; otherwise home shows the "visit
// ended" screen. The order routes answer 404 rather than 401 once the order
// is no longer this session's, so that also leaves, and home's /customer/me
// check decides whether the visit is over.
const leaveIfSessionGone = (err) => {
  const gone = customerStore.isSessionGone(err)
  if (!gone && err?.response?.status !== 404) return false
  stopPolling()
  if (gone) {
    customerStore.endSession()
    if (customerStore.lastOrder) {
      showBilledOrder()
      return true
    }
  }
  router.replace({ name: 'customer-home' })
  return true
}

// Refresh the order every 10 seconds while the page is open, so kitchen
// progress and payment show up without a reload. Goes straight to the API:
// the cache's freshness window would swallow most refreshes.
let pollTimer = null
const stopPolling = () => {
  if (pollTimer) clearInterval(pollTimer)
  pollTimer = null
}

onMounted(() => {
  if (customerStore.sessionEnded) {
    if (customerStore.lastOrder) showBilledOrder()
    else router.replace({ name: 'customer-home' })
    return
  }
  fetchTableOrders()
  pollTimer = setInterval(() => {
    // Nothing left to follow once the order is paid or cancelled.
    if (!customerStore.currentOrderId) {
      stopPolling()
      return
    }
    fetchOrderFromApi().catch(err => console.error('Order refresh failed:', err))
  }, 10000)
})

onUnmounted(stopPolling)

// Plain words for the order's progress. Items only move PREPARING -> FINISHED
// in the kitchen; when all of them are done the order is ready to serve.
const statusLabel = computed(() => {
  const status = orderStatus.value
  if (status === 'paid') return 'Paid'
  if (status === 'cancelled') return 'Cancelled'
  const items = orderItems.value.filter(i => i.kitchenStatus !== 'cancelled')
  if (items.length > 0 && items.every(i => ['finished', 'ready', 'served'].includes(i.kitchenStatus))) return 'Ready'
  if (items.some(i => ['preparing', 'finished', 'ready', 'served'].includes(i.kitchenStatus))) return 'Being prepared'
  return status === 'pending' ? 'Pending' : ''
})

const getAddonPrice = (addons) => {
  if (!addons || typeof addons !== 'object') return 0
  if (Array.isArray(addons)) return addons.reduce((a, b) => a + Number(b.price || 0), 0)
  return Object.values(addons).reduce((sum, p) => sum + Number(p || 0), 0)
}

const totalPrice = computed(() => {
  return orderItems.value.reduce((sum, item) => {
    return sum + ((item.price + getAddonPrice(item.addons)) * item.quantity)
  }, 0)
})

const totalCartItems = computed(() => {
  if (!customerStore.cartItems) return 0
  return customerStore.cartItems.reduce((total, item) => total + item.quantity, 0)
})

const isValidImage = (url) => {
  if (!url || typeof url !== 'string') return false
  const checkUrl = decodeURIComponent(url).trim().toLowerCase()
  if (checkUrl === '' || checkUrl === 'null' || checkUrl === 'undefined') return false
  const invalidKeywords = ['no image', 'no-image', 'no_image', 'default', 'placeholder', 'blank', 'empty']
  if (invalidKeywords.some(keyword => checkUrl.includes(keyword))) return false
  if (checkUrl.startsWith('data:image')) return true
  const hasImageExt = checkUrl.match(/\.(jpeg|jpg|gif|png|webp|svg)/) != null
  return hasImageExt
}
</script>

<template>
  <!-- Once the order is settled the guest sees only this: no table, order
       number or items. -->
  <div v-if="orderPaid" class="min-h-screen bg-customer-bg font-sans flex flex-col items-center justify-center px-8 text-center text-gray-500">
    <span class="material-symbols-outlined text-6xl text-green-400 mb-3 block">check_circle</span>
    <p class="text-xl font-bold text-gray-700 mb-1">{{ orderStatus === 'cancelled' ? 'Order Cancelled' : 'Payment Complete' }}</p>
    <p class="text-sm text-gray-400">Thank you for dining with us!</p>
  </div>

  <div v-else class="min-h-screen bg-customer-bg font-sans pb-40">
    
    <header class="relative flex items-center justify-between p-5 sticky top-0 bg-customer-bg/80 backdrop-blur-md z-20">
      <button @click="router.push({ name: 'customer-home' })" class="w-11 h-11 bg-white/95 backdrop-blur-md rounded-full flex items-center justify-center text-customer-primary shadow-lg shadow-customer-shadow/30 active:scale-95 transition-transform duration-150 touch-manipulation cursor-pointer z-10">
        <img :src="IconBack" alt="Back" class="w-8 h-8 object-contain" />
      </button>
      
      <h1 class="absolute left-1/2 -translate-x-1/2 text-2xl font-bold text-gray-800 whitespace-nowrap pointer-events-none">
        Table No.{{ tableNumber || '-' }}
      </h1>
      
      <button @click="router.push({ name: 'customer-cart' })" class="relative z-10 w-11 h-11 bg-customer-primary rounded-full flex items-center justify-center text-white shadow-lg shadow-customer-primary/30 active:scale-95 transition-transform duration-150 touch-manipulation cursor-pointer">
        <img :src="IconCart" alt="Cart" class="w-8 h-7 object-contain" style="filter: brightness(0) invert(1);" />
        <span v-if="totalCartItems > 0" class="absolute -top-1 -right-1 bg-red-500 text-white text-[10px] font-bold w-4 h-4 rounded-full flex items-center justify-center border border-white">
          {{ totalCartItems }}
        </span>
      </button>
    </header>

    <main class="px-5">
      <h2 class="text-2xl font-bold mb-5 text-gray-900 mt-2">Total Order</h2>

      <div v-if="orderId" class="bg-white rounded-2xl p-4 mb-5 flex items-center justify-between shadow-sm border border-white">
        <span class="text-lg font-bold text-gray-900">Order #{{ orderId }}</span>
        <span v-if="statusLabel" class="text-sm font-bold text-customer-primary bg-customer-light/40 px-3 py-1 rounded-full">{{ statusLabel }}</span>
      </div>

      <template v-if="isLoading">
        <p class="sr-only" role="status">Loading order…</p>
        <!-- Row placeholders: the same card shell as an ordered item. -->
        <div class="space-y-4" aria-hidden="true" data-skeleton="order">
          <div
            v-for="n in skeletonCount"
            :key="n"
            class="bg-white rounded-[2rem] p-3 sm:p-4 flex gap-4 shadow-sm border border-white items-center"
            data-skeleton-item
          >
            <div class="w-20 h-20 sm:w-24 sm:h-24 rounded-[1.2rem] sm:rounded-[1.5rem] overflow-hidden flex-shrink-0">
              <span class="skeleton-block !rounded-none"></span>
            </div>
            <div class="flex-1 flex flex-col justify-center gap-2.5 min-w-0">
              <span class="skeleton-line h-5 w-3/4"></span>
              <span class="skeleton-line h-4 w-20"></span>
            </div>
            <div class="flex-shrink-0 pl-2">
              <div class="w-10 h-10 sm:w-12 sm:h-12 rounded-full overflow-hidden">
                <span class="skeleton-block !rounded-full"></span>
              </div>
            </div>
          </div>
        </div>
      </template>

      <div v-else-if="orderItems.length === 0" class="text-center py-10 text-gray-400 font-medium">
        No orders placed yet
      </div>

      <div v-else class="space-y-4">
        <div v-for="(item, index) in orderItems" :key="index" class="bg-white rounded-[2rem] p-3 sm:p-4 flex gap-4 shadow-sm border border-white items-center">
          <div v-if="isValidImage(item.image)" class="w-20 h-20 sm:w-24 sm:h-24 rounded-[1.2rem] sm:rounded-[1.5rem] overflow-hidden flex-shrink-0">
            <img :src="item.image" :alt="item.name" class="w-full h-full object-cover" />
          </div>

          <div class="flex-1 flex flex-col justify-center min-w-0">
            <h3 class="text-lg sm:text-xl font-bold text-gray-900 leading-tight truncate">{{ item.name }}</h3>
            
            <p class="text-[15px] sm:text-lg text-gray-500 font-medium mt-0.5">
              {{ (item.price + getAddonPrice(item.addons)).toFixed(2) }}฿
            </p>

            <div v-if="item.addons && typeof item.addons === 'object' && !Array.isArray(item.addons) && Object.keys(item.addons).length > 0" class="mt-1 flex flex-wrap gap-1.5">
              <span v-for="(price, name) in item.addons" :key="name" class="text-[10px] sm:text-[11px] font-bold text-customer-primary bg-customer-light/40 px-2 py-0.5 rounded-md whitespace-nowrap">
                {{ name }}
              </span>
            </div>

            <p v-if="item.note" class="text-gray-400 text-[13px] leading-tight break-words mt-1">{{ item.note }}</p>
          </div>

          <div class="flex-shrink-0 pl-2">
            <div class="w-10 h-10 sm:w-12 sm:h-12 bg-gray-100 rounded-full flex items-center justify-center text-gray-900 font-bold text-lg sm:text-xl">
              {{ item.quantity }}
            </div>
          </div>

        </div>
      </div>

      <div class="mt-8 mb-2">
        <h2 class="text-[18px] font-bold mb-3 text-gray-900">Payment Method</h2>

        <div class="bg-[#FFF4E5] text-[#D97706] p-4 rounded-2xl flex items-start gap-3 mb-3 border border-[#FDE68A] shadow-sm">
          <svg class="mt-0.5 flex-shrink-0" xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/></svg>
          <span class="text-[14px] font-medium leading-tight">Please pay for your meal only after you have finished dining</span>
        </div>

        <div class="bg-white border-2 border-customer-primary p-4 rounded-2xl flex items-center justify-between shadow-sm cursor-default">
          <div class="flex items-center gap-5">
            <div class="text-2xl">
              <img :src="IconCashier" alt="Cashier" class="w-10 h-10 object-contain" />
            </div>
            <span class="font-bold text-gray-800 text-[16px]">Pay at the counter</span>
          </div>
          
          <div class="w-6 h-6 rounded-full border-2 border-customer-primary flex items-center justify-center bg-white">
            <div class="w-3 h-3 bg-customer-primary rounded-full"></div>
          </div>
        </div>
      </div>

    </main>

    <div class="fixed bottom-0 left-0 right-0 bg-white p-6 rounded-t-[3rem] shadow-[0_-10px_40px_rgba(0,0,0,0.08)] z-30">
      <div class="max-w-2xl mx-auto">
        <div class="w-full border-2 border-customer-primary text-customer-primary py-4 rounded-full flex items-center justify-center gap-2 font-bold text-xl tracking-wide bg-white">
          <span>Total Price</span>
          <span v-if="isLoading" class="flex h-7 items-center" aria-hidden="true"><span class="skeleton-line h-5 w-24"></span></span>
          <span v-else>{{ totalPrice.toFixed(2) }}฿</span>
        </div>
      </div>
    </div>

  </div>
</template>
