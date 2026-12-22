<script setup>
import { ref, onMounted, onUnmounted, computed } from 'vue'
import { toastError } from '@/services/notify'
import { useRoute, useRouter } from 'vue-router'
import api from '@/services/api'

const route = useRoute()
const router = useRouter()
const tableId = ref(route.params.table_id || '')

const orderData = ref(null)
const tableNumber = ref(null)
const loading = ref(true)
const paymentMethod = ref('cash')
const taxRate = ref(0)
const serviceChargeRate = ref(0)
const restaurantName = ref('')
const staffName = computed(() => user.value.display_name || 'Staff Member')
const currencySymbol = ref('฿')

const showReceipt = ref(false)
const orderNumber = ref(null)
const paidMethod = ref(null)
const methodLabels = { cash: 'Cash', card: 'Card', qr: 'QR' }
const checkingOut = ref(false)
// Feeds the day's total customers in daily_business_stats. The backend
// accepts 1 to 1000.
const guestCount = ref(1)
const MAX_GUESTS = 1000

const setGuestCount = (value) => {
  const n = Math.floor(Number(value))
  guestCount.value = Number.isFinite(n) ? Math.min(MAX_GUESTS, Math.max(1, n)) : 1
}

const user = ref({
  display_name: localStorage.getItem('display_name') || 'Staff',
  role: localStorage.getItem('role') || 'CASHIER',
})

const updateQtyInBackend = async (item) => {
  try {
    await api.patch(`/order_item/${item.id}`, { quantity: item.quantity })
  } catch (err) {
    console.error('Update quantity error:', err)
  }
}

const deleteItemInBackend = async (itemId) => {
  try {
    await api.delete(`/order_item/${itemId}`)
  } catch (err) {
    console.error('Delete item error:', err)
  }
}

const increaseQty = (item) => {
  item.quantity++
  updateQtyInBackend(item)
}

const decreaseQty = (item) => {
  item.quantity--
  if (item.quantity <= 0) {
    const idx = orderData.value.order_items.indexOf(item)
    if (idx !== -1) orderData.value.order_items.splice(idx, 1)
    deleteItemInBackend(item.id)
  } else {
    updateQtyInBackend(item)
  }
}

const removeItem = (index) => {
  const item = orderData.value.order_items[index]
  orderData.value.order_items.splice(index, 1)
  deleteItemInBackend(item.id)
}

const subtotal = computed(() => {
  if (!orderData.value || !orderData.value.order_items) return 0
  return orderData.value.order_items.reduce((sum, item) => {
    const basePrice = Number(item.unit_price)
    let addonTotal = 0
    if (item.add_ons && typeof item.add_ons === 'object') {
      addonTotal = Object.values(item.add_ons).reduce((acc, price) => acc + (Number(price) || 0), 0)
    }
    return sum + ((basePrice + addonTotal) * item.quantity)
  }, 0)
})

const serviceCharge = computed(() => subtotal.value * (serviceChargeRate.value / 100))
const tax = computed(() => (subtotal.value + serviceCharge.value) * (taxRate.value / 100))
const totalAmount = computed(() => subtotal.value + serviceCharge.value + tax.value)

const fetchOrderSummary = async () => {
  try {

    const [ordersRes, settingsRes, menuRes] = await Promise.all([
      api.get(`/order/get_table/${tableId.value}`),
      api.get('/restaurant_setting/all'),
      api.get('/menu_item/all')
    ])

    const orders = ordersRes.data || []
    if (orders.length === 0) {
      toastError('No pending orders found for this table.')
      router.push({ name: 'staff-table' })
      return
    }

    // Build menu item image map
    const menuImageMap = {}
    for (const m of (menuRes.data || [])) {
      menuImageMap[m.id] = m.image_url || null
    }

    // Merge all order items from all pending orders into one view
    const allItems = orders.flatMap(o => o.order_items || [])
    allItems.forEach(item => {
      item.image_url = menuImageMap[item.menu_item_id] || null
    })
    orderData.value = {
      id: orders[0].id,
      table_id: Number(tableId.value),
      order_items: allItems
    }

    // Get table number
    try {
      const tableRes = await api.get(`/table/${tableId.value}`)
      tableNumber.value = tableRes.data.number
    } catch { /* ignore */ }

    // Apply restaurant settings
    if (settingsRes.data && settingsRes.data.length > 0) {
      const s = settingsRes.data[0]
      serviceChargeRate.value = Number(s.service_charge_pct) || 0
      taxRate.value = Number(s.tax_pct) || 0
      currencySymbol.value = s.currency_symbol || '฿'
      restaurantName.value = s.name || ''
    }

  } catch (err) {
    console.error("Fetch Error:", err)
    if (err.response && err.response.status === 404) {
      toastError('No pending orders found for this table.')
    } else {
      toastError('Failed to load order data')
    }
    router.push({ name: 'staff-table' })
  } finally {
    loading.value = false
  }
}

const confirmPayment = async () => {
  checkingOut.value = true
  try {
    const res = await api.post(`/order/checkout/${tableId.value}`, null, {
      params: { num_of_customer: guestCount.value, payment_method: paymentMethod.value }
    })
    orderNumber.value = res.data.order_number || null
    paidMethod.value = res.data.payment_method || null
    showReceipt.value = true
  } catch (err) {
    console.error('Checkout error:', err)
    toastError('Checkout failed: ' + (err.response?.data?.detail || 'Server error'))
  } finally {
    checkingOut.value = false
  }
}

const confirmAndExit = () => {
  showReceipt.value = false
  router.push({ name: 'staff-table' })
}

const printReceipt = () => {
  window.print()
}

let refreshInterval

onMounted(() => {
  fetchOrderSummary()
  refreshInterval = setInterval(() => {
    if (!showReceipt.value && !checkingOut.value) fetchOrderSummary()
  }, 5000)
})

onUnmounted(() => {
  clearInterval(refreshInterval)
})
</script>

<template>
  <!-- Fills the screen inside the cashier sidebar layout; on phones the layout's menu bar takes 3.75rem. -->
  <div class="h-[calc(100dvh-3.75rem)] md:h-[100dvh] bg-staff-surface text-gray-900 antialiased flex flex-col overflow-hidden">

    <header class="bg-staff-surface/80 backdrop-blur-md flex items-center justify-between gap-3 px-4 sm:px-6 py-3 sm:py-4 shrink-0 z-10">
      <div class="flex items-center gap-3 min-w-0">
        <button @click="router.back()" aria-label="Back" class="staff-icon-btn">
          <span class="material-symbols-outlined text-xl">arrow_back</span>
        </button>
        <div class="min-w-0">
          <h2 class="text-xl sm:text-2xl font-bold text-gray-900 leading-tight truncate">Table {{ tableNumber || '...' }}</h2>
          <span class="inline-block mt-0.5 px-2.5 py-0.5 rounded-full bg-amber-50 ring-1 ring-amber-100 text-amber-700 text-[10px] sm:text-[11px] font-bold whitespace-nowrap">Waiting for Payment</span>
        </div>
      </div>
      <div class="shrink-0 rounded-full bg-white shadow-sm border border-gray-100 px-4 py-1.5 text-right">
        <p class="text-[9px] sm:text-[10px] text-gray-400 font-bold uppercase tracking-widest leading-none">Order</p>
        <p class="text-xs sm:text-sm font-bold text-gray-900">#{{ orderData?.id }}</p>
      </div>
    </header>

    <!-- Shown for the first fetch only: the 5 second poll never sets loading again. -->
    <template v-if="loading">
      <p class="sr-only" role="status">Loading order…</p>
      <div aria-hidden="true" class="flex-1 flex flex-col lg:flex-row gap-3 lg:gap-5 overflow-hidden min-h-0 px-3 sm:px-6 pb-3 sm:pb-6">

        <section class="flex-1 flex flex-col overflow-hidden min-h-0">
          <div class="flex items-baseline justify-between px-1 pb-3 shrink-0">
            <h3 class="text-lg sm:text-2xl font-bold text-gray-900">Order Details</h3>
            <span class="skeleton-line w-14 self-center"></span>
          </div>

          <div class="flex-1 overflow-hidden min-h-0 pr-1">
            <div class="space-y-3">
              <div v-for="n in 2" :key="n"
                class="bg-white rounded-[2rem] p-3 sm:p-4 flex gap-3 shadow-sm border border-gray-100">
                <div class="h-16 w-16 sm:h-20 sm:w-20 rounded-[1.2rem] shrink-0 overflow-hidden">
                  <span class="skeleton-block"></span>
                </div>
                <div class="flex-1 flex flex-col justify-center min-w-0">
                  <div class="flex items-start justify-between gap-2">
                    <span class="skeleton-line !h-4 sm:!h-5 w-1/2"></span>
                    <span class="skeleton-line !h-4 w-14 shrink-0"></span>
                  </div>
                  <div class="h-4 mt-1 flex items-center">
                    <span class="skeleton-line w-24"></span>
                  </div>
                  <div class="flex items-center justify-between mt-2">
                    <div class="w-[94px] h-[38px] sm:w-[106px] sm:h-[42px]">
                      <span class="skeleton-block !rounded-full"></span>
                    </div>
                    <div class="w-8 h-8 sm:w-9 sm:h-9">
                      <span class="skeleton-block !rounded-full"></span>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section class="w-full lg:w-[400px] staff-card rounded-[2rem] flex flex-col shrink-0 h-auto max-h-[55vh] lg:max-h-none lg:h-full overflow-hidden">
          <div class="flex-1 p-4 sm:p-6 flex flex-col overflow-hidden min-h-0">
            <h3 class="text-lg sm:text-xl font-bold text-gray-900 mb-4">Payment Summary</h3>

            <div class="rounded-2xl bg-gray-50 p-4 space-y-2 sm:space-y-3 mb-5 text-sm">
              <div v-for="n in 3" :key="n" class="flex justify-between items-center h-5">
                <span class="skeleton-line w-24"></span>
                <span class="skeleton-line w-14"></span>
              </div>
              <div class="h-px bg-gray-200 !my-3"></div>
              <div class="flex justify-between items-end gap-2">
                <span class="skeleton-line w-24"></span>
                <span class="skeleton-line !h-[30px] sm:!h-9 w-32"></span>
              </div>
            </div>

            <div class="mb-5">
              <h4 class="staff-label mb-2">Guests</h4>
              <div class="flex items-center gap-3">
                <div class="w-10 h-10"><span class="skeleton-block !rounded-full"></span></div>
                <div class="w-20 h-10"><span class="skeleton-block !rounded-full"></span></div>
                <div class="w-10 h-10"><span class="skeleton-block !rounded-full"></span></div>
              </div>
            </div>

            <div class="mb-2">
              <h4 class="staff-label mb-2">Payment Method</h4>
              <div class="grid grid-cols-3 gap-2">
                <div v-for="n in 3" :key="n" class="h-16 sm:h-20">
                  <span class="skeleton-block !rounded-2xl"></span>
                </div>
              </div>
            </div>
          </div>

          <div class="p-4 sm:p-5 border-t border-gray-100 shrink-0">
            <div class="h-14 sm:h-[60px]">
              <span class="skeleton-block !rounded-[1.5rem]"></span>
            </div>
          </div>
        </section>
      </div>
    </template>

    <div v-else class="flex-1 flex flex-col lg:flex-row gap-3 lg:gap-5 overflow-hidden min-h-0 px-3 sm:px-6 pb-3 sm:pb-6">

      <section class="flex-1 flex flex-col overflow-hidden min-h-0">
        <div class="flex items-baseline justify-between px-1 pb-3 shrink-0">
          <h3 class="text-lg sm:text-2xl font-bold text-gray-900">Order Details</h3>
          <span class="text-xs sm:text-sm font-semibold text-gray-500">{{ orderData?.order_items?.length || 0 }} Items</span>
        </div>

        <div class="flex-1 overflow-y-auto custom-scrollbar min-h-0 pr-1">
          <div class="space-y-3">
            <div v-for="(item, index) in orderData?.order_items" :key="item.id"
              class="bg-white rounded-[2rem] p-3 sm:p-4 flex gap-3 shadow-sm border border-gray-100">
              <div class="h-16 w-16 sm:h-20 sm:w-20 rounded-[1.2rem] bg-gray-100 flex items-center justify-center shrink-0 overflow-hidden">
                <img v-if="item.image_url" :src="item.image_url" :alt="item.name" class="h-full w-full object-cover" />
                <span v-else class="material-symbols-outlined text-gray-300 text-2xl">restaurant</span>
              </div>
              <div class="flex-1 flex flex-col justify-center min-w-0">
                <div class="flex items-start justify-between gap-2">
                  <h4 class="font-bold text-gray-900 text-sm sm:text-lg leading-tight truncate">{{ item.name }}</h4>
                  <p class="font-black text-gray-900 text-sm sm:text-base whitespace-nowrap">
                      {{ ((Number(item.unit_price) + (item.add_ons ? Object.values(item.add_ons).reduce((a, b) => a + Number(b), 0) : 0)) * item.quantity).toFixed(2) }}{{ currencySymbol }}
                  </p>
                </div>
                <div v-if="item.add_ons && Object.keys(item.add_ons).length" class="flex flex-wrap gap-1.5 mt-1.5">
                  <span v-for="(price, name) in item.add_ons" :key="name" class="text-[10px] sm:text-[11px] font-bold text-staff-dark bg-orange-50 px-2 py-0.5 rounded-md whitespace-nowrap">
                    + {{ name }}
                  </span>
                </div>
                <p class="text-gray-400 text-[11px] sm:text-xs mt-1 truncate">{{ item.notes || 'No notes' }}</p>
                <div class="flex items-center justify-between mt-2">
                  <div class="flex items-center bg-gray-50 rounded-full p-1 border border-gray-100">
                    <button @click="decreaseQty(item)" aria-label="Decrease quantity" class="w-7 h-7 sm:w-8 sm:h-8 rounded-full flex items-center justify-center text-gray-500 hover:bg-white active:scale-90 transition-all">
                      <span class="material-symbols-outlined text-base">remove</span>
                    </button>
                    <span class="font-bold text-gray-900 text-sm sm:text-base w-7 sm:w-8 text-center">{{ item.quantity }}</span>
                    <button @click="increaseQty(item)" aria-label="Increase quantity" class="w-7 h-7 sm:w-8 sm:h-8 rounded-full bg-staff-primary text-white shadow-md shadow-staff-primary/30 flex items-center justify-center active:scale-90 transition-all">
                      <span class="material-symbols-outlined text-base">add</span>
                    </button>
                  </div>
                  <button @click="removeItem(index)" aria-label="Remove item" class="w-8 h-8 sm:w-9 sm:h-9 rounded-full bg-red-50 flex items-center justify-center hover:bg-red-100 active:scale-90 transition-all">
                    <span class="material-symbols-outlined text-base text-red-500">delete</span>
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section class="w-full lg:w-[400px] staff-card rounded-[2rem] flex flex-col shrink-0 h-auto max-h-[55vh] lg:max-h-none lg:h-full overflow-hidden">
        <div class="flex-1 p-4 sm:p-6 flex flex-col overflow-y-auto custom-scrollbar min-h-0">
          <h3 class="text-lg sm:text-xl font-bold text-gray-900 mb-4">Payment Summary</h3>

          <div class="rounded-2xl bg-gray-50 p-4 space-y-2 sm:space-y-3 mb-5 text-sm">
            <div class="flex justify-between items-center text-gray-500">
              <span>Subtotal</span>
              <span class="font-semibold text-gray-800">{{ subtotal.toFixed(2) }}{{ currencySymbol }}</span>
            </div>
            <div class="flex justify-between items-center text-gray-500">
              <span>Service Charge ({{ serviceChargeRate }}%)</span>
              <span class="font-semibold text-gray-800">{{ serviceCharge.toFixed(2) }}{{ currencySymbol }}</span>
            </div>
            <div class="flex justify-between items-center text-gray-500">
              <span>Tax ({{ taxRate }}%)</span>
              <span class="font-semibold text-gray-800">{{ tax.toFixed(2) }}{{ currencySymbol }}</span>
            </div>
            <div class="h-px bg-gray-200 !my-3"></div>
            <div class="flex justify-between items-end gap-2">
              <span class="text-sm font-medium text-gray-500">Total Amount</span>
              <span class="text-3xl sm:text-4xl font-black text-gray-900 leading-none">{{ totalAmount.toFixed(2) }}{{ currencySymbol }}</span>
            </div>
          </div>

          <div class="mb-5">
            <h4 class="staff-label mb-2">Guests</h4>
            <div class="flex items-center gap-3">
              <button @click="setGuestCount(guestCount - 1)" :disabled="guestCount <= 1" aria-label="Fewer guests"
                class="w-10 h-10 rounded-full bg-white border border-gray-100 shadow-md text-gray-600 flex items-center justify-center hover:bg-gray-50 active:scale-90 transition-all disabled:opacity-40 disabled:active:scale-100">
                <span class="material-symbols-outlined text-lg">remove</span>
              </button>
              <input type="number" min="1" :max="MAX_GUESTS" :value="guestCount" aria-label="Number of guests"
                @change="setGuestCount($event.target.value); $event.target.value = guestCount"
                class="w-20 h-10 rounded-full bg-gray-50 border border-gray-200 text-center font-bold text-gray-900 text-base outline-none focus:border-staff-primary focus:ring-2 focus:ring-staff-primary/20" />
              <button @click="setGuestCount(guestCount + 1)" :disabled="guestCount >= MAX_GUESTS" aria-label="More guests"
                class="w-10 h-10 rounded-full bg-staff-primary text-white shadow-md shadow-staff-primary/30 flex items-center justify-center hover:bg-staff-dark active:scale-90 transition-all disabled:opacity-40 disabled:active:scale-100">
                <span class="material-symbols-outlined text-lg">add</span>
              </button>
            </div>
          </div>

          <div class="mb-2">
            <h4 class="staff-label mb-2">Payment Method</h4>
            <div class="grid grid-cols-3 gap-2">
              <button v-for="m in ['cash', 'card', 'qr']" :key="m" @click="paymentMethod = m"
                :aria-pressed="paymentMethod === m"
                :class="paymentMethod === m ? 'border-staff-primary bg-orange-50 text-staff-primary shadow-md shadow-staff-primary/20' : 'border-gray-100 bg-gray-50 text-gray-500 hover:bg-white'"
                class="relative flex flex-col items-center justify-center gap-1 p-2 rounded-2xl border-2 transition-all h-16 sm:h-20 active:scale-95">
                <span v-if="paymentMethod === m" class="absolute top-1.5 right-1.5 size-4 bg-staff-primary rounded-full flex items-center justify-center text-white">
                  <span class="material-symbols-outlined text-[11px] font-bold">check</span>
                </span>
                <span class="material-symbols-outlined text-2xl">
                    {{ m === 'cash' ? 'payments' : m === 'card' ? 'credit_card' : 'qr_code_scanner' }}
                </span>
                <span class="font-bold text-[11px] sm:text-xs uppercase">{{ m }}</span>
              </button>
            </div>
          </div>
        </div>

        <div class="p-4 sm:p-5 border-t border-gray-100 shrink-0">
          <button @click="confirmPayment" :disabled="checkingOut"
            class="staff-btn w-full text-sm sm:text-base py-3.5 sm:py-4 rounded-[1.5rem] shadow-xl gap-3">
            <span v-if="checkingOut" class="animate-spin size-5 border-2 border-white/30 border-t-white rounded-full"></span>
            <span>{{ checkingOut ? 'Processing...' : 'COMPLETE' }}</span>
            <div class="bg-white/20 px-2.5 py-0.5 rounded-full text-[11px] sm:text-xs font-bold tracking-tight">
              {{ totalAmount.toFixed(2) }}{{ currencySymbol }}
            </div>
            <span class="material-symbols-outlined text-lg">arrow_forward</span>
          </button>
        </div>
      </section>
    </div>

    <div v-if="showReceipt" class="fixed inset-0 z-[100] flex items-center justify-center bg-black/50 backdrop-blur-sm p-4 print:p-0 overflow-y-auto">
      <div class="staff-modal w-full max-w-sm overflow-hidden animate-in fade-in zoom-in duration-300 print:shadow-none print:rounded-none">

        <div id="receipt-content" class="p-8 font-mono text-gray-800">
          <div class="text-center mb-6">
            <h2 class="font-['Inter',sans-serif] font-black text-2xl uppercase tracking-tight mb-1 text-gray-900">{{ restaurantName }}</h2>
            <p class="text-[9px] text-gray-500 font-black uppercase tracking-[0.2em]">Staff: {{ staffName }}</p>
          </div>

          <div class="border-b border-dashed border-gray-200 pb-4 mb-4 text-[11px]">
            <div class="flex justify-between font-bold"><span>Receipt No.:</span><span>{{ orderNumber }}</span></div>
            <div class="flex justify-between font-bold"><span>Table:</span><span>{{ tableNumber }}</span></div>
            <div class="flex justify-between"><span>Date:</span><span>{{ new Date().toLocaleString() }}</span></div>
            <div class="flex justify-between"><span>Method:</span><span>{{ methodLabels[paidMethod] || paidMethod || '-' }}</span></div>
          </div>

          <div class="space-y-3 mb-6">
            <div v-for="item in orderData?.order_items" :key="item.id">
              <div class="flex justify-between text-xs font-bold">
                <span class="flex-1">{{ item.quantity }}x {{ item.name }}</span>
                <span>{{ (Number(item.unit_price) * item.quantity).toFixed(2) }}{{ currencySymbol }}</span>
              </div>
              <div v-for="(p, n) in item.add_ons" :key="n" class="flex justify-between text-[10px] text-gray-500 pl-4 italic">
                <span>+ {{ n }}</span>
                <span>{{ (Number(p) * item.quantity).toFixed(2) }}{{ currencySymbol }}</span>
              </div>
            </div>
          </div>

          <div class="border-t border-dashed border-gray-200 pt-4 space-y-2 text-xs">
            <div class="flex justify-between"><span>Subtotal:</span><span>{{ subtotal.toFixed(2) }}{{ currencySymbol }}</span></div>
            <div class="flex justify-between text-gray-500"><span>Svc Chg ({{ serviceChargeRate }}%):</span><span>{{ serviceCharge.toFixed(2) }}{{ currencySymbol }}</span></div>
            <div class="flex justify-between text-gray-500"><span>Vat ({{ taxRate }}%):</span><span>{{ tax.toFixed(2) }}{{ currencySymbol }}</span></div>
            <div class="flex justify-between font-black text-lg border-t border-double border-gray-300 pt-2 mt-2">
              <span>TOTAL:</span>
              <span>{{ totalAmount.toFixed(2) }}{{ currencySymbol }}</span>
            </div>
          </div>

          <div class="text-center mt-8 pt-4 border-t border-gray-100">
            <p class="text-[9px] font-bold text-gray-400 uppercase tracking-widest italic font-['Inter',sans-serif]">Thank you for your visit</p>
          </div>
        </div>

        <div class="p-5 sm:p-6 bg-gray-50 flex gap-3 print:hidden">
          <button @click="printReceipt" class="flex-1 py-3 bg-white border border-gray-200 text-gray-700 rounded-2xl font-bold uppercase text-[11px] tracking-widest flex items-center justify-center gap-2 shadow-sm hover:bg-gray-100 active:scale-95 transition-all">
            <span class="material-symbols-outlined text-sm">print</span> Print
          </button>
          <button @click="confirmAndExit" class="staff-btn flex-1 py-3 rounded-2xl uppercase text-[11px] tracking-widest">Done</button>
        </div>

      </div>
    </div>

  </div>
</template>
