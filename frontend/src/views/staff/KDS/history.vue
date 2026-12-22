<script setup>
import { ref, onMounted, onUnmounted, computed } from 'vue'
import { useSkeletonCount } from '@/composables/useSkeletonCount'
import api from '@/services/api.js'

const historyOrders = ref([])
const loading = ref(true)
// Loading placeholders: as many cards as last time, up to about two rows.
const skeletonCount = useSkeletonCount('kitchen-history', () => (loading.value ? null : historyOrders.value.length), { max: 2, fallback: 2 })
const refreshing = ref(false)
const searchQuery = ref('')
const refreshInterval = ref(null)

const fetchHistory = async (isRefresh = false) => {
  if (isRefresh) {
    refreshing.value = true
  } else {
    loading.value = true
  }
  try {
    const res = await api.get('/order/history')
    historyOrders.value = res.data || []
  } catch (err) {
    console.warn("Failed to fetch order history:", err)
  } finally {
    loading.value = false
    refreshing.value = false
  }
}

const filteredHistory = computed(() => {
  if (!searchQuery.value) return historyOrders.value
  const q = searchQuery.value.toLowerCase()
  return historyOrders.value.filter(order =>
    (order.order_number && order.order_number.toString().includes(q)) ||
    order.id.toString().includes(q) ||
    (order.order_items || []).some(i => i.name.toLowerCase().includes(q))
  )
})

onMounted(() => {
  fetchHistory()
  refreshInterval.value = setInterval(() => fetchHistory(true), 5000)
})

onUnmounted(() => {
  clearInterval(refreshInterval.value)
})
</script>

<template>
  <div class="w-full max-w-7xl mx-auto flex-1 flex flex-col px-4 sm:px-6 py-6 md:py-8 text-gray-900 antialiased">

    <div class="flex flex-col lg:flex-row justify-between items-start lg:items-center gap-4 mb-6 md:mb-8">
      <div class="text-left">
        <h1 class="staff-title">Order History</h1>
        <p class="staff-subtitle mt-1">Last 10 finished orders</p>
      </div>

      <div class="relative w-full lg:w-96 group">
        <span class="material-symbols-outlined absolute left-4 top-1/2 -translate-y-1/2 text-gray-400 group-focus-within:text-staff-primary transition-colors pointer-events-none">search</span>
        <input v-model="searchQuery" type="text" placeholder="Search Order #, Receipt No. or Menu..." aria-label="Search order history" class="staff-input pl-12 rounded-full shadow-sm border-gray-100" />
      </div>
    </div>

    <!-- First load only: polling refreshes keep the list on screen -->
    <template v-if="loading && !refreshing">
      <p class="sr-only" role="status">Loading order history…</p>
      <div class="space-y-4" aria-hidden="true" data-testid="history-skeleton">
        <div v-for="n in skeletonCount" :key="n" class="staff-card p-4 sm:p-5">
          <div class="flex flex-wrap items-center justify-between gap-3 pb-4 mb-4 border-b border-gray-100">
            <div class="flex items-center gap-3 min-w-0">
              <div class="size-11 shrink-0 rounded-full overflow-hidden"><span class="skeleton-block"></span></div>
              <div class="min-w-0 space-y-1.5">
                <span class="skeleton-line h-3 w-16"></span>
                <span class="skeleton-line h-5 w-28"></span>
              </div>
            </div>
            <div class="flex flex-wrap items-center gap-2">
              <span class="w-20 h-6 rounded-full overflow-hidden"><span class="skeleton-block"></span></span>
              <span class="w-20 h-6 rounded-full overflow-hidden"><span class="skeleton-block"></span></span>
              <span class="w-14 h-6 rounded-full overflow-hidden"><span class="skeleton-block"></span></span>
            </div>
          </div>
          <div class="grid grid-cols-1 lg:grid-cols-2 gap-x-10 gap-y-4">
            <div v-for="row in 2" :key="row" class="flex items-start gap-3">
              <div class="w-9 h-9 rounded-full overflow-hidden shrink-0"><span class="skeleton-block"></span></div>
              <div class="flex-1 min-w-0 pt-1">
                <span class="skeleton-line h-5" :class="row === 1 ? 'w-2/3' : 'w-1/2'"></span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </template>
    <template v-else>

    <div class="space-y-4">
      <div v-for="order in filteredHistory" :key="order.id" class="staff-card p-4 sm:p-5">

        <div class="flex flex-wrap items-center justify-between gap-3 pb-4 mb-4 border-b border-gray-100">
          <div class="flex items-center gap-3 min-w-0">
            <div class="size-11 shrink-0 rounded-full bg-orange-50 text-staff-primary flex items-center justify-center">
              <span class="material-symbols-outlined">receipt_long</span>
            </div>
            <div class="min-w-0">
              <p class="text-xs font-medium text-gray-500">{{ order.status === 'paid' && order.order_number ? 'Receipt No.' : 'Order' }}</p>
              <p class="text-lg font-bold text-gray-900 leading-tight truncate">
                {{ order.status === 'paid' && order.order_number ? order.order_number : `#${order.id}` }}
              </p>
            </div>
          </div>
          <div class="flex flex-wrap items-center gap-2">
            <span class="inline-flex items-center gap-1 px-3 py-1 rounded-full bg-gray-100 text-gray-600 text-xs font-semibold">
              <span class="material-symbols-outlined text-[14px]">schedule</span>
              {{ new Date(order.updated_at || order.created_at).toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'}) }}
            </span>
            <span class="inline-flex items-center gap-1 px-3 py-1 rounded-full bg-gray-100 text-gray-600 text-xs font-semibold">
              <span class="material-symbols-outlined text-[14px]">calendar_today</span>
              {{ new Date(order.updated_at || order.created_at).toLocaleDateString([], {day: '2-digit', month:'short'}) }}
            </span>
            <span :class="order.status === 'paid' ? 'bg-emerald-100 text-emerald-700' : 'bg-amber-100 text-amber-700'"
              class="px-3 py-1 rounded-full text-xs font-bold">{{ order.status === 'paid' ? 'Paid' : 'Unpaid' }}</span>
          </div>
        </div>

        <div class="grid grid-cols-1 lg:grid-cols-2 gap-x-10 gap-y-4">
          <div v-for="item in order.order_items" :key="item.id" class="flex items-start gap-3">
            <div class="min-w-[2.25rem] h-9 px-1.5 rounded-full bg-orange-50 text-staff-primary flex items-center justify-center text-sm font-bold shrink-0">
              {{ item.quantity }}x
            </div>

            <div class="flex-1 min-w-0 pt-1">
              <p class="text-sm md:text-base font-bold text-gray-900 leading-snug break-words">
                {{ item.name }}
              </p>

              <div v-if="item.add_ons && Object.keys(item.add_ons).length" class="flex flex-wrap gap-1 mt-1.5">
                <span v-for="(val, key) in item.add_ons" :key="key"
                  class="text-[11px] font-semibold bg-orange-50 text-orange-600 px-2 py-0.5 rounded-full border border-orange-100">
                  + {{ key }}
                </span>
              </div>

              <p v-if="item.notes" class="mt-1.5 inline-flex items-start gap-1 text-xs font-semibold text-amber-700 bg-amber-50 border border-amber-100 rounded-xl px-2.5 py-1.5">
                <span class="material-symbols-outlined text-sm leading-none">sticky_note_2</span>
                <span class="break-words">"{{ item.notes }}"</span>
              </p>
            </div>
          </div>
        </div>
      </div>

      <div v-if="filteredHistory.length === 0 && !loading" class="py-20 flex flex-col items-center text-gray-400 gap-3">
        <div class="size-20 rounded-full bg-white shadow-sm flex items-center justify-center">
          <span class="material-symbols-outlined text-5xl text-staff-primary/60">history_toggle_off</span>
        </div>
        <p class="font-semibold text-gray-500">No order history found</p>
      </div>

    </div>
    </template>
  </div>
</template>
