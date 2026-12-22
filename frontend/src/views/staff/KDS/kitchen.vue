<script setup>
import { ref, watch, onMounted, onUnmounted } from 'vue'
import { useSkeletonCount } from '@/composables/useSkeletonCount'
import api from '@/services/api.js'
import { useStaffStore } from '@/stores/staff.js'

const staffStore = useStaffStore()
const orders = ref([])

// The nav count follows the cards on this page, so it changes the moment a card does
watch(() => orders.value.length, (count) => { staffStore.activeOrdersCount = count })
const forceUpdate = ref(0)
const timerInterval = ref(null)
const orderInterval = ref(null)
const fetchError = ref('')
const refreshing = ref(false)
const isLoading = ref(true)
// Loading placeholders: as many cards as last time, up to about two rows.
const skeletonCount = useSkeletonCount('kitchen-orders', () => (isLoading.value ? null : orders.value.length), { max: 4, fallback: 2 })

// Track checked items per table card (local frontend state)
const checkedItems = ref({})
const completingOrder = ref({})

const fetchActiveOrders = async () => {
  refreshing.value = true
  try {
    const res = await api.get('/order_item/kitchen_order')
    const allItems = res.data
    fetchError.value = ''

    // Group by table (or order_id as fallback if no table)
    const grouped = allItems.reduce((acc, item) => {
      const key = item.table_id ? `table_${item.table_id}` : `order_${item.order_id}`
      if (!acc[key]) {
        acc[key] = {
          key,
          table_id: item.table_id,
          source: item.table_number ? `TABLE ${String(item.table_number).padStart(2, '0')}` : `ORDER #${item.order_id}`,
          created_at: item.created_at,
          order_items: []
        }
      }
      acc[key].order_items.push(item)
      // Use earliest created_at for timer
      if (item.created_at && (!acc[key].created_at || item.created_at < acc[key].created_at)) {
        acc[key].created_at = item.created_at
      }
      return acc
    }, {})

    const newOrders = Object.values(grouped)

    // Init checked state for new cards, preserve existing
    for (const order of newOrders) {
      if (!checkedItems.value[order.key]) {
        checkedItems.value[order.key] = {}
      }
    }

    // Clean up checked items for cards no longer present
    const activeKeys = new Set(newOrders.map(o => o.key))
    for (const key of Object.keys(checkedItems.value)) {
      if (!activeKeys.has(key)) {
        delete checkedItems.value[key]
      }
    }

    orders.value = newOrders
    staffStore.activeOrdersCount = newOrders.length
  } catch (err) {
    console.error(err)
    fetchError.value = `${err.response?.status || 'Network'}: ${err.response?.data?.detail || err.message}`
  } finally {
    refreshing.value = false
    isLoading.value = false
  }
}

const toggleItem = (orderKey, itemId) => {
  if (!checkedItems.value[orderKey]) {
    checkedItems.value[orderKey] = {}
  }
  checkedItems.value[orderKey][itemId] = !checkedItems.value[orderKey][itemId]
}

const isChecked = (orderKey, itemId) => {
  return !!checkedItems.value[orderKey]?.[itemId]
}

const hasChecked = (order) => {
  return order.order_items.some(item => isChecked(order.key, item.id))
}

const completeOrder = async (index) => {
  const order = orders.value[index]
  const checked = checkedItems.value[order.key] || {}
  const checkedIds = order.order_items.filter(item => checked[item.id]).map(item => item.id)

  if (checkedIds.length === 0) return

  completingOrder.value[order.key] = true
  try {
    await api.patch('/order_item/kitchen_done', { item_ids: checkedIds })

    // Remove finished items from local card
    const remaining = order.order_items.filter(item => !checked[item.id])
    if (remaining.length === 0) {
      orders.value.splice(index, 1)
      delete checkedItems.value[order.key]
    } else {
      order.order_items = remaining
      for (const id of checkedIds) {
        delete checkedItems.value[order.key][id]
      }
    }
  } catch (err) {
    console.error(err)
  } finally {
    delete completingOrder.value[order.key]
  }
}

const getElapsedSeconds = (time) => {
  if (!time) return 0
  return Math.floor((Date.now() - new Date(time).getTime()) / 1000)
}

const formatTimer = (s) => `${String(Math.floor(s/60)).padStart(2,'0')}:${String(s%60).padStart(2,'0')}`

onMounted(() => {
  fetchActiveOrders()
  timerInterval.value = setInterval(() => { forceUpdate.value++ }, 1000)
  orderInterval.value = setInterval(fetchActiveOrders, 5000)
})

onUnmounted(() => {
  clearInterval(timerInterval.value)
  clearInterval(orderInterval.value)
})
</script>

<template>
  <div class="flex-1 flex flex-col p-4 sm:p-6">
    <div class="mb-5 sm:mb-6">
      <h1 class="staff-title">Active Orders</h1>
      <p class="staff-subtitle mt-1">Tap the dishes that are ready, then press Done.</p>
    </div>

    <!-- First load only: polling refreshes keep the cards on screen -->
    <template v-if="isLoading">
      <p class="sr-only" role="status">Loading active orders…</p>
      <div class="flex flex-wrap gap-4 sm:gap-6" aria-hidden="true" data-testid="kitchen-skeleton">
        <div v-for="n in skeletonCount" :key="n" class="staff-card flex flex-col w-full md:w-[340px] overflow-hidden shrink-0 h-fit">
          <div class="px-5 pt-5 pb-3 flex justify-between items-center gap-3">
            <span class="skeleton-line h-6 w-28"></span>
            <span class="shrink-0 w-20 h-7 rounded-full overflow-hidden"><span class="skeleton-block"></span></span>
          </div>
          <div class="px-3 pb-3 flex-1 space-y-1.5">
            <div v-for="row in 3" :key="row" class="rounded-2xl px-2 py-2.5">
              <div class="flex items-start gap-3">
                <div class="flex items-center gap-2 shrink-0">
                  <span class="size-6 rounded-full overflow-hidden shrink-0"><span class="skeleton-block"></span></span>
                  <span class="w-9 h-9 rounded-full overflow-hidden"><span class="skeleton-block"></span></span>
                </div>
                <div class="flex-1 min-w-0 pt-1">
                  <span class="skeleton-line h-5" :class="['w-3/4', 'w-1/2', 'w-2/3'][(row + n) % 3]"></span>
                </div>
              </div>
            </div>
          </div>
          <div class="p-4 border-t border-gray-100">
            <div class="h-14 rounded-xl overflow-hidden"><span class="skeleton-block"></span></div>
          </div>
        </div>
      </div>
    </template>
    <template v-else>
    <div class="flex flex-wrap gap-4 sm:gap-6">
      <div v-for="(order, index) in orders" :key="order.key"
           class="staff-card flex flex-col w-full md:w-[340px] overflow-hidden shrink-0 h-fit max-h-[85vh] transition-shadow duration-500"
           :class="getElapsedSeconds(order.created_at) > 600 ? 'ring-2 ring-red-400 shadow-md shadow-red-500/10' : ''">

        <div class="px-5 pt-5 pb-3 flex justify-between items-center gap-3">
          <span class="text-xl font-bold text-gray-900 tracking-tight truncate">{{ order.source }}</span>
          <div class="shrink-0 inline-flex items-center gap-1 px-3 py-1 rounded-full font-mono text-sm font-bold transition-colors duration-500"
               :class="getElapsedSeconds(order.created_at) > 600 ? 'bg-red-500 text-white shadow-md shadow-red-500/30' : 'bg-orange-50 text-staff-primary'">
            <span class="material-symbols-outlined text-base">timer</span>
            <span :key="forceUpdate">{{ formatTimer(getElapsedSeconds(order.created_at)) }}</span>
          </div>
        </div>

        <div class="px-3 pb-3 flex-1 space-y-1.5 overflow-y-auto">
          <div v-for="item in order.order_items" :key="item.id"
               class="rounded-2xl px-2 py-2.5 cursor-pointer select-none transition-all active:scale-[0.98]"
               :class="isChecked(order.key, item.id) ? 'bg-green-50/70 opacity-60' : 'hover:bg-gray-50'"
               @click="toggleItem(order.key, item.id)">
            <div class="flex items-start gap-3">
              <div class="flex items-center gap-2 shrink-0">
                <div class="size-6 rounded-full border-2 flex items-center justify-center shrink-0 transition-colors"
                     :class="isChecked(order.key, item.id) ? 'bg-green-500 border-green-500' : 'border-gray-300 bg-white'">
                  <span v-if="isChecked(order.key, item.id)" class="material-symbols-outlined text-white text-sm">check</span>
                </div>
                <span class="min-w-[2.25rem] h-9 px-1.5 rounded-full bg-orange-50 text-staff-primary font-bold flex items-center justify-center text-base">{{ item.quantity }}x</span>
              </div>
              <div class="flex-1 min-w-0 pt-1">
                <p class="text-base font-bold text-gray-900 leading-snug break-words" :class="isChecked(order.key, item.id) ? 'line-through text-gray-400' : ''">{{ item.name }}</p>
                <div v-if="item.add_ons && typeof item.add_ons === 'object' && Object.keys(item.add_ons).length > 0" class="flex flex-wrap gap-1 mt-1.5">
                  <span v-for="(price, name) in item.add_ons" :key="name" class="text-[11px] font-semibold bg-orange-50 text-orange-600 px-2 py-0.5 rounded-full border border-orange-100">
                    + {{ name }}
                  </span>
                </div>
                <p v-if="item.notes" class="mt-1.5 inline-flex items-start gap-1 text-xs font-semibold text-amber-700 bg-amber-50 border border-amber-100 rounded-xl px-2.5 py-1.5">
                  <span class="material-symbols-outlined text-sm leading-none">sticky_note_2</span>
                  <span class="break-words">{{ item.notes }}</span>
                </p>
              </div>
            </div>
          </div>
        </div>

        <div class="p-4 border-t border-gray-100">
          <button @click="completeOrder(index)"
                  :disabled="!hasChecked(order) || completingOrder[order.key]"
                  class="staff-btn w-full py-3.5 text-base disabled:bg-gray-200 disabled:text-gray-400 disabled:shadow-none disabled:opacity-100 disabled:cursor-not-allowed">
            <span v-if="completingOrder[order.key]" class="animate-spin size-4 border-2 border-gray-300 border-t-gray-500 rounded-full"></span>
            <span v-else class="material-symbols-outlined text-xl">done_all</span>
            {{ completingOrder[order.key] ? 'Processing...' : 'Done' }}
          </button>
        </div>
      </div>
    </div>
    <div v-if="orders.length === 0" class="flex-1 flex flex-col items-center justify-center text-gray-400 gap-3 py-16">
      <div class="size-20 rounded-full bg-white shadow-sm flex items-center justify-center">
        <span class="material-symbols-outlined text-5xl text-staff-primary/60">restaurant</span>
      </div>
      <p class="font-semibold text-gray-500">No active orders at the moment.</p>
      <p v-if="fetchError" class="text-red-500 text-sm font-mono bg-red-50 rounded-xl px-3 py-1.5">{{ fetchError }}</p>
    </div>
    </template>
  </div>
</template>
