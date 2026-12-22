<script setup>
import { ref, computed, onMounted } from 'vue'
import { toastError } from '@/services/notify'
import { useRouter } from 'vue-router'
import { useCustomerStore } from '../../stores/customer.js'
import { useCacheStore } from '../../stores/cache.js'
import api from '../../api.js'
import { useSkeletonCount } from '@/composables/useSkeletonCount'

import IconBill from '../../assets/bill_icon.png'
import IconBack from '../../assets/back_button.png'
import IconPlace from '../../assets/arrow_button.png'
import AddWhite from '../../assets/p_w.png'

const router = useRouter()
const customerStore = useCustomerStore()
const cache = useCacheStore()

const tableNumber = computed(() => customerStore.tableNumber)
const cartItems = computed(() => customerStore.cartItems || [])
const isLoading = ref(true)
// Loading placeholders: as many rows as the cart had last time, up to two.
const skeletonCount = useSkeletonCount('customer-cart', () => (isLoading.value ? null : cartItems.value.length), { max: 2, fallback: 2 })
const isSubmitting = ref(false)

const getAddonPrice = (addons) => {
  if (!addons || typeof addons !== 'object') return 0
  if (Array.isArray(addons)) return addons.reduce((a, b) => a + Number(b.price || 0), 0)
  return Object.values(addons).reduce((sum, p) => sum + Number(p || 0), 0)
}

// The cashier's checkout revokes the session; send the guest to the home
// page, which then shows the "visit ended" screen.
const leaveIfSessionGone = (err) => {
  if (!customerStore.isSessionGone(err)) return false
  customerStore.endSession()
  router.replace({ name: 'customer-home' })
  return true
}

const totalPrice = computed(() => {
  return cartItems.value.reduce((sum, item) => {
    return sum + ((item.price + getAddonPrice(item.addons)) * item.quantity)
  }, 0)
})

const updateQuantity = async (itemToUpdate, delta) => {
  if (!customerStore.cartItems) return
  const itemIndex = customerStore.cartItems.findIndex(i => i === itemToUpdate)

  if (itemIndex !== -1) {
    const item = customerStore.cartItems[itemIndex]
    const newQty = item.quantity + delta
    if (newQty > 0) {
      item.quantity = newQty
      if (item.id) {
        try {
          await api.patch(`/cart_item/${item.id}`, { quantity: newQty }, { sessionType: 'customer' })
        } catch (err) {
          console.error('Failed to update quantity:', err)
          leaveIfSessionGone(err)
        }
      }
    } else {
      customerStore.cartItems.splice(itemIndex, 1)
      if (item.id) {
        try {
          await api.delete(`/cart_item/${item.id}`, { sessionType: 'customer' })
        } catch (err) {
          console.error('Failed to delete cart item:', err)
          leaveIfSessionGone(err)
        }
      }
    }
  }
}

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

const goToMenu = (item) => {
  console.log('[cart] goToMenu:', { cartId: item.id, menuItemId: item.menu_item_id, addons: item.addons })
  router.push({
    name: 'customer-menu',
    state: { menuData: JSON.stringify({ ...item, id: item.menu_item_id, cartItemId: item.id }) }
  })
}

// Focuses the note box as soon as it opens, so the guest can type straight away.
const vFocus = { mounted: (el) => el.focus() }

const editingItemKey = ref(null) 
const tempNote = ref('') 

const startEditNote = (item) => {
  editingItemKey.value = item
  tempNote.value = item.note || ''
}

const saveNote = async (item) => {
  if (!customerStore.cartItems) return
  const newNote = tempNote.value.trim()
  if (newNote === (item.note || '')) {
    editingItemKey.value = null
    return
  }

  item.note = newNote
  editingItemKey.value = null

  // Sync note to backend cart item
  if (item.id) {
    try {
      await api.patch(`/cart_item/${item.id}`, { notes: newNote }, { sessionType: 'customer' })
    } catch (err) {
      console.error('Failed to save note:', err)
      leaveIfSessionGone(err)
    }
  }
}

const cancelEdit = () => {
  editingItemKey.value = null
}

const fetchCartFromApi = async () => {
  const currentCustomerId = customerStore.customerId
  if (!currentCustomerId) return
  const res = await api.get(`/cart_item/get_customer/${currentCustomerId}`, {
    withCredentials: true,
    sessionType: 'customer'
  })
  customerStore.cartItems = res.data
  cache.set('customerCartItems', res.data)
}

onMounted(async () => {
  if (customerStore.sessionEnded) {
    router.replace({ name: 'customer-home' })
    return
  }
  try {
    const cached = cache.get('customerCartItems')

    // Stale-while-revalidate: show cached data immediately
    if (cached) {
      customerStore.cartItems = cached
      isLoading.value = false

      // If stale, revalidate in background
      if (!cache.isFresh('customerCartItems')) {
        fetchCartFromApi().catch(err => {
          console.error('Background revalidation failed:', err)
          leaveIfSessionGone(err)
        })
      }
      return
    }

    await fetchCartFromApi()
  } catch (err) {
    console.error('Failed to fetch cart:', err)
    leaveIfSessionGone(err)
  } finally {
    isLoading.value = false
  }
})

const placeOrder = async () => {
  if (!customerStore.cartItems || customerStore.cartItems.length === 0) return

  const currentCustomerId = customerStore.customerId
  if (!currentCustomerId) {
    toastError('ไม่พบข้อมูลลูกค้า: กรุณาสแกน QR Code จากโต๊ะเพื่อเข้าสู่ระบบอีกครั้ง')
    return
  }

  isSubmitting.value = true

  try {
    const res = await api.post(`/order/make/${currentCustomerId}`, {}, {
      withCredentials: true,
      sessionType: 'customer'
    })
    customerStore.currentOrderId = res.data.order_id
    localStorage.setItem('current_order_id', res.data.order_id)

    customerStore.cartItems = []
    cache.invalidate('customerCartItems', 'customerOrderItems')

    router.push({ name: 'customer-order' })

  } catch (error) {
    if (leaveIfSessionGone(error)) return
    const errorMessage = error.response?.data?.detail || error.message || 'กรุณาลองใหม่อีกครั้ง'
    console.error('Backend Error Detail:', error.response?.data)
    toastError(`เกิดข้อผิดพลาด: ${errorMessage}`)
  } finally {
    isSubmitting.value = false
  }
}
</script>

<template>
  <div class="min-h-screen bg-customer-bg font-sans pb-40">
    <header class="flex items-center justify-between p-5 sticky top-0 bg-customer-bg/80 backdrop-blur-md z-20">
      <button @click="router.push({ name: 'customer-home' })" class="w-11 h-11 bg-white/95 backdrop-blur-md rounded-full flex items-center justify-center text-customer-primary shadow-lg shadow-customer-shadow/30 active:scale-95 transition-transform duration-150 touch-manipulation cursor-pointer">
        <img :src="IconBack" alt="Back" class="w-8 h-8 object-contain" />
      </button>
      
      <h1 class="text-2xl font-bold text-gray-800">Table No.{{ tableNumber || '-' }}</h1>
      
      <button @click="router.push({ name: 'customer-order' })" class="relative z-10 w-11 h-11 bg-customer-primary rounded-full flex items-center justify-center text-white shadow-lg shadow-customer-primary/30 active:scale-95 transition-transform duration-150 touch-manipulation cursor-pointer">
          <img :src="IconBill" alt="Bill" class="w-7 h-7 object-contain" style="filter: brightness(0) invert(1);" />
      </button>
    </header>

    <main class="px-5">
      <h2 class="text-2xl font-bold mb-5 text-gray-900">In Cart items</h2>

      <template v-if="isLoading">
        <p class="sr-only" role="status">Loading cart…</p>
        <!-- Row placeholders: the same card shell as a cart item. -->
        <div class="space-y-4" aria-hidden="true" data-skeleton="cart">
          <div
            v-for="n in skeletonCount"
            :key="n"
            class="bg-white rounded-[2rem] p-3 sm:p-4 flex gap-3 shadow-sm border border-white"
            data-skeleton-item
          >
            <div class="w-20 h-20 sm:w-24 sm:h-24 rounded-[1.2rem] sm:rounded-[1.5rem] overflow-hidden flex-shrink-0">
              <span class="skeleton-block !rounded-none"></span>
            </div>
            <div class="flex-1 flex flex-col justify-center gap-2.5 min-w-0 py-1">
              <span class="skeleton-line h-5 w-3/4"></span>
              <span class="skeleton-line h-4 w-20"></span>
              <span class="skeleton-line h-3 w-16"></span>
            </div>
            <div class="self-center flex-shrink-0 w-[100px] sm:w-[114px] h-9 sm:h-10 rounded-full overflow-hidden">
              <span class="skeleton-block !rounded-full"></span>
            </div>
          </div>
        </div>
      </template>

      <div v-else class="space-y-4">
        <p v-if="cartItems.length === 0" class="text-center py-10 text-gray-400 font-medium">Your cart is empty</p>
        <div v-for="item in cartItems" :key="item.id" class="bg-white rounded-[2rem] p-3 sm:p-4 flex gap-3 shadow-sm border border-white">
          <div class="flex-1 flex gap-3 cursor-pointer min-w-0 active:scale-[0.98] transition-transform duration-150 touch-manipulation" @click="goToMenu(item)">
            <div v-if="isValidImage(item.image)" class="w-20 h-20 sm:w-24 sm:h-24 rounded-[1.2rem] sm:rounded-[1.5rem] overflow-hidden flex-shrink-0 relative">
              <img :src="item.image" :alt="item.name" class="w-full h-full object-cover" />
              <div class="absolute inset-0 bg-black/5"></div>
            </div>

            <div class="flex-1 flex flex-col justify-center min-w-0 py-1">
              <h3 class="text-lg sm:text-xl font-bold text-gray-900 leading-tight truncate">{{ item.name }}</h3>
              
              <p class="text-[15px] sm:text-lg text-gray-500 font-medium mt-0.5">
                {{ (item.price + getAddonPrice(item.addons)).toFixed(2) }}฿
              </p>

              <div v-if="item.addons && typeof item.addons === 'object' && !Array.isArray(item.addons) && Object.keys(item.addons).length > 0" class="mt-1.5 flex flex-wrap gap-1.5">
                <span v-for="(price, name) in item.addons" :key="name" class="text-[10px] sm:text-[11px] font-bold text-customer-primary bg-customer-light/40 px-2 py-0.5 rounded-md whitespace-nowrap">
                  {{ name }}
                </span>
              </div>

              <div class="mt-1.5" @click.stop> 
                <div v-if="editingItemKey !== item">
                  <p v-if="item.note" class="text-gray-400 text-[13px] leading-tight break-words">{{ item.note }}</p>
                  <button @click="startEditNote(item)" class="text-customer-primary text-[11px] sm:text-xs font-bold mt-1 hover:opacity-70 active:scale-95 transition-all">
                    {{ item.note ? 'EDIT NOTE' : '+ ADD NOTE' }}
                  </button>
                </div>

                <div v-else class="mt-2 flex items-center gap-1 pr-1 sm:pr-2">
                  <input v-model="tempNote" v-focus type="text" class="flex-1 min-w-0 bg-gray-50 border border-gray-300 text-gray-700 text-sm rounded-lg focus:outline-none focus:border-customer-primary focus:ring-1 focus:ring-customer-primary block w-full px-2 py-1.5" placeholder="Note..." @keyup.enter="saveNote(item)">
                  <button @click="saveNote(item)" class="bg-customer-primary text-white p-1.5 rounded-lg active:scale-95 transition-transform flex-shrink-0"><svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg></button>
                  <button @click="cancelEdit" class="bg-red-50 text-red-500 p-1.5 rounded-lg active:scale-95 transition-transform flex-shrink-0"><svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg></button>
                </div>
              </div>
            </div>
          </div>

          <div v-if="editingItemKey !== item" class="flex items-center self-center transition-all duration-300 flex-shrink-0">
            <div class="flex items-center bg-gray-50 rounded-full p-1 border border-gray-100">
              <button @click="updateQuantity(item, -1)" class="w-7 h-7 sm:w-8 sm:h-8 flex items-center justify-center text-gray-400 active:scale-90 transition-transform duration-150 touch-manipulation"><svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14"/></svg></button>
              <span class="w-6 sm:w-8 text-center font-bold text-[15px] sm:text-lg text-gray-800">{{ item.quantity }}</span>
              <button @click="updateQuantity(item, 1)" class="w-7 h-7 sm:w-8 sm:h-8 flex items-center justify-center bg-customer-primary text-white rounded-full shadow-md active:scale-90 transition-transform duration-150 touch-manipulation">
                <img :src="AddWhite" alt="Back" class="w-4 h-4 object-contain" />
              </button>
            </div>
          </div>

        </div>
      </div>

      <button v-if="!isLoading" @click="router.push({ name: 'customer-home' })" class="w-full mt-6 py-4 border-2 border-dashed border-gray-300 rounded-2xl flex items-center justify-center gap-2 text-gray-400 font-bold active:bg-gray-50 active:scale-[0.98] transition-all duration-150 touch-manipulation cursor-pointer">
        <div class="w-6 h-6 rounded-full bg-gray-300 flex items-center justify-center">
            <img :src="AddWhite" alt="Add" class="w-3 h-3 object-contain" />
        </div>
        Add more items
      </button>
    </main>

    <!-- The total bar's place while loading, so it does not pop in. -->
    <div v-if="isLoading" class="fixed bottom-0 left-0 right-0 bg-white p-6 rounded-t-[3rem] shadow-[0_-10px_40px_rgba(0,0,0,0.08)] z-30" aria-hidden="true" data-skeleton="cart-total">
      <div class="flex items-center justify-between max-w-2xl mx-auto">
        <div class="flex flex-col gap-2">
          <span class="skeleton-line h-3.5 w-20"></span>
          <span class="skeleton-line h-9 w-36"></span>
        </div>
        <div class="w-[200px] h-[72px] rounded-[1.5rem] overflow-hidden">
          <span class="skeleton-block !rounded-[1.5rem]"></span>
        </div>
      </div>
    </div>

    <div v-if="!isLoading" class="fixed bottom-0 left-0 right-0 bg-white p-6 rounded-t-[3rem] shadow-[0_-10px_40px_rgba(0,0,0,0.08)] z-30">
      <div class="flex items-center justify-between max-w-2xl mx-auto">
        <div>
          <p class="text-gray-400 text-sm font-medium">Total Price</p>
          <p class="text-4xl font-black text-gray-900">{{ totalPrice.toFixed(2) }}฿</p>
        </div>

        <button @click="placeOrder" :disabled="isSubmitting || cartItems.length === 0" class="bg-customer-primary active:scale-95 disabled:opacity-50 disabled:cursor-not-allowed disabled:active:scale-100 transition-transform duration-150 touch-manipulation text-white px-8 py-4 rounded-[1.5rem] flex items-center gap-3 shadow-xl shadow-customer-primary/20">
          <span v-if="!isSubmitting" class="text-xl font-bold">Place Order</span>
          <span v-else class="text-xl font-bold animate-pulse">Sending...</span>
          <img :src="IconPlace" alt="Arrow" class="w-10 h-10 object-contain" />
        </button>
      </div>
    </div>
  </div>
</template>
