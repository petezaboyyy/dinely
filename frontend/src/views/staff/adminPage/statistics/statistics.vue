<script setup>
import { ref, computed, onMounted } from 'vue'
import { toastError } from '@/services/notify'
import api from '@/services/api.js'
import { useCacheStore } from '@/stores/cache.js'

const cache = useCacheStore()
const businessStats = ref([])
const itemPerformance = ref([])
const loading = ref(false)
const activeFilter = ref('today')
const showDeleteConfirm = ref(false)
const deleteFilter = ref('today')
const deleting = ref(false)

const formatDate = (d) => {
  const year = d.getFullYear()
  const month = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

const getFilterRange = (filter) => {
  const now = new Date()
  let start, end
  end = formatDate(now)

  if (filter === 'today') {
    start = end
  } else if (filter === '7days') {
    const d = new Date(now)
    d.setDate(d.getDate() - 6)
    start = formatDate(d)
  } else if (filter === '30days') {
    const d = new Date(now)
    d.setDate(d.getDate() - 29)
    start = formatDate(d)
  } else {
    start = null
    end = null
  }
  return { start, end }
}

const fetchDataFromApi = async () => {
  try {
    const [statsRes, perfRes] = await Promise.all([
      api.get('/daily_business_stats/all'),
      api.get('/daily_item_performance/all')
    ])
    businessStats.value = statsRes.data || []
    itemPerformance.value = perfRes.data || []
    cache.set('businessStats', businessStats.value)
    cache.set('itemPerformance', itemPerformance.value)
  } catch (err) {
    console.error('Failed to fetch statistics:', err)
  }
}

const fetchData = async (force = false) => {
  const cachedStats = cache.get('businessStats')
  const cachedPerf = cache.get('itemPerformance')

  if (!force && cachedStats && cachedPerf) {
    businessStats.value = cachedStats
    itemPerformance.value = cachedPerf
    loading.value = false
    if (!cache.isFresh('businessStats')) fetchDataFromApi()
    return
  }
  loading.value = true
  await fetchDataFromApi()
  loading.value = false
}

const filteredStats = computed(() => {
  if (activeFilter.value === 'all') return businessStats.value

  const { start, end } = getFilterRange(activeFilter.value)
  if (!start || !end) return businessStats.value

  return businessStats.value.filter(s => s.date >= start && s.date <= end)
})

const filteredPerformance = computed(() => {
  if (activeFilter.value === 'all') return itemPerformance.value

  const { start, end } = getFilterRange(activeFilter.value)
  if (!start || !end) return itemPerformance.value

  return itemPerformance.value.filter(p => p.date >= start && p.date <= end)
})

const totalRevenue = computed(() => filteredStats.value.reduce((sum, s) => sum + Number(s.total_revenue || 0), 0))
const totalOrders = computed(() => filteredStats.value.reduce((sum, s) => sum + (s.total_orders || 0), 0))
const totalCustomers = computed(() => filteredStats.value.reduce((sum, s) => sum + (s.total_customers || 0), 0))

const topMenuItems = computed(() => {
  const map = {}
  filteredPerformance.value.forEach(p => {
    const id = p.menu_item_id ?? p.menu_item?.id
    // The name it was sold under, not the menu's current one, so renaming an
    // item does not relabel past sales. The most recent day's name wins.
    const name = p.item_name || p.menu_item?.name || 'Unknown'
    if (!map[id]) {
      map[id] = { id, name, nameDate: p.date, quantity: 0, revenue: 0 }
    } else if (p.date > map[id].nameDate) {
      map[id].name = name
      map[id].nameDate = p.date
    }
    map[id].quantity += p.quantity_sold || 0
    map[id].revenue += Number(p.gross_revenue || 0)
  })
  return Object.values(map).sort((a, b) => b.quantity - a.quantity).slice(0, 10)
})

const handleDelete = async () => {
  let start, end
  if (deleteFilter.value === 'all') {
    start = '2000-01-01'
    end = '2099-12-31'
  } else {
    const range = getFilterRange(deleteFilter.value)
    start = range.start
    end = range.end
  }
  if (!start || !end) return

  deleting.value = true
  try {
    await Promise.all([
      api.delete(`/daily_business_stats/range?start_date=${start}&end_date=${end}`),
      api.delete(`/daily_item_performance/range?start_date=${start}&end_date=${end}`)
    ])
    showDeleteConfirm.value = false
    cache.invalidate('businessStats', 'itemPerformance')
    await fetchData(true)
  } catch (err) {
    console.error('Delete failed:', err)
    toastError('Failed to delete: ' + (err.response?.data?.detail || 'Server error'))
  } finally {
    deleting.value = false
  }
}

onMounted(fetchData)
</script>

<template>
  <main class="staff-page p-4 md:p-8">
    <div class="max-w-7xl mx-auto">
      <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-6">
        <div>
          <h1 class="staff-title">Statistics</h1>
          <p class="staff-subtitle mt-0.5">Manage your overall restaurant performance</p>
        </div>
        <button @click="showDeleteConfirm = true" class="self-start sm:self-auto inline-flex items-center gap-2 px-5 py-2.5 rounded-full bg-white border border-red-100 text-red-500 shadow-sm hover:bg-red-50 text-sm font-bold transition-all active:scale-95">
          <span class="material-symbols-outlined text-lg">delete_sweep</span>
          Delete Data
        </button>
      </div>

      <!-- Filters -->
      <div class="flex gap-2 mb-6 overflow-x-auto no-scrollbar -mx-4 px-4 sm:mx-0 sm:px-0 sm:flex-wrap">
        <button v-for="f in [{key:'today',label:'Today'},{key:'7days',label:'Last 7 Days'},{key:'30days',label:'Last 30 Days'},{key:'all',label:'All Time'}]" :key="f.key"
          @click="activeFilter = f.key"
          :aria-pressed="activeFilter === f.key"
          :class="activeFilter === f.key ? 'staff-chip-active' : 'bg-white/60'"
          class="staff-chip">
          {{ f.label }}
        </button>
      </div>

      <template v-if="loading">
        <p class="sr-only" role="status">Loading statistics…</p>
        <div aria-hidden="true" data-skeleton="statistics">
          <!-- Summary Cards placeholder: same grid and card as the loaded KPI cards -->
          <div class="grid grid-cols-1 xl:grid-cols-3 gap-4 mb-6 sm:mb-8">
            <div v-for="n in 3" :key="n" class="staff-card p-5 flex items-center gap-4" data-skeleton-item="kpi">
              <span class="skeleton-block w-12 h-12 shrink-0 rounded-full"></span>
              <div class="min-w-0 flex-1">
                <div class="h-5 flex items-center"><span class="skeleton-line h-3.5 w-28"></span></div>
                <div class="h-8 xl:h-9 flex items-center"><span class="skeleton-line h-6 xl:h-7 w-32"></span></div>
              </div>
            </div>
          </div>

          <div class="grid grid-cols-1 xl:grid-cols-2 gap-6 items-start">
            <!-- Daily Breakdown placeholder: real header, table rows as lines -->
            <section class="staff-card p-5 sm:p-6">
              <div class="flex items-center gap-3 mb-4">
                <div class="w-10 h-10 shrink-0 rounded-full bg-orange-50 text-staff-primary flex items-center justify-center">
                  <span class="material-symbols-outlined text-[20px]">calendar_month</span>
                </div>
                <h3 class="text-lg font-bold text-gray-900">Daily Breakdown</h3>
              </div>
              <div class="overflow-x-auto -mx-2">
                <table class="w-full text-sm">
                  <thead>
                    <tr class="border-b border-gray-100">
                      <th class="text-left py-3 px-2 text-xs font-semibold text-gray-500">Date</th>
                      <th class="text-right py-3 px-2 text-xs font-semibold text-gray-500">Revenue</th>
                      <th class="text-right py-3 px-2 text-xs font-semibold text-gray-500">Orders</th>
                      <th class="text-right py-3 px-2 text-xs font-semibold text-gray-500">Customers</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="n in 3" :key="n" class="border-b border-gray-50 last:border-0" data-skeleton-item="daily-row">
                      <td class="py-3 px-2"><div class="h-5 flex items-center"><span class="skeleton-line h-3.5 w-20"></span></div></td>
                      <td class="py-3 px-2"><div class="h-5 flex items-center justify-end"><span class="skeleton-line h-3.5 w-16"></span></div></td>
                      <td class="py-3 px-2"><div class="h-5 flex items-center justify-end"><span class="skeleton-line h-3.5 w-8"></span></div></td>
                      <td class="py-3 px-2"><div class="h-5 flex items-center justify-end"><span class="skeleton-line h-3.5 w-8"></span></div></td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </section>

            <!-- Top 10 placeholder: real header, rank rows with the same row box -->
            <section class="staff-card p-5 sm:p-6">
              <div class="flex items-center gap-3 mb-4">
                <div class="w-10 h-10 shrink-0 rounded-full bg-orange-50 text-staff-primary flex items-center justify-center">
                  <span class="material-symbols-outlined text-[20px]">local_fire_department</span>
                </div>
                <h3 class="text-lg font-bold text-gray-900">Top 10 Popular Menu</h3>
              </div>
              <div class="space-y-2">
                <div v-for="n in 3" :key="n" class="flex items-center gap-3 sm:gap-4 p-3 rounded-2xl border border-gray-100 bg-white" data-skeleton-item="top-row">
                  <span class="skeleton-block w-10 h-10 shrink-0 rounded-full"></span>
                  <div class="flex-1 min-w-0">
                    <div class="h-5 flex items-center"><span class="skeleton-line h-3.5 w-2/3"></span></div>
                    <div class="h-4 flex items-center"><span class="skeleton-line h-2.5 w-24"></span></div>
                  </div>
                  <div class="shrink-0 flex flex-col items-end">
                    <div class="h-[1.40625rem] flex items-center"><span class="skeleton-line h-4 w-8"></span></div>
                    <div class="h-[15px] flex items-center"><span class="skeleton-line h-2 w-7"></span></div>
                  </div>
                </div>
              </div>
            </section>
          </div>
        </div>
      </template>

      <template v-else>
        <!-- Summary Cards -->
        <div class="grid grid-cols-1 xl:grid-cols-3 gap-4 mb-6 sm:mb-8">
          <div class="staff-card p-5 flex items-center gap-4">
            <div class="w-12 h-12 shrink-0 rounded-full bg-orange-50 text-staff-primary flex items-center justify-center">
              <span class="material-symbols-outlined text-2xl">payments</span>
            </div>
            <div class="min-w-0">
              <p class="text-sm font-medium text-gray-500">Total Revenue</p>
              <p class="text-2xl xl:text-3xl font-bold text-gray-900 break-words">{{ totalRevenue.toLocaleString('en', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) }}</p>
            </div>
          </div>
          <div class="staff-card p-5 flex items-center gap-4">
            <div class="w-12 h-12 shrink-0 rounded-full bg-orange-50 text-staff-primary flex items-center justify-center">
              <span class="material-symbols-outlined text-2xl">receipt_long</span>
            </div>
            <div class="min-w-0">
              <p class="text-sm font-medium text-gray-500">Total Orders</p>
              <p class="text-2xl xl:text-3xl font-bold text-gray-900 break-words">{{ totalOrders.toLocaleString() }}</p>
            </div>
          </div>
          <div class="staff-card p-5 flex items-center gap-4">
            <div class="w-12 h-12 shrink-0 rounded-full bg-orange-50 text-staff-primary flex items-center justify-center">
              <span class="material-symbols-outlined text-2xl">groups</span>
            </div>
            <div class="min-w-0">
              <p class="text-sm font-medium text-gray-500">Total Customers</p>
              <p class="text-2xl xl:text-3xl font-bold text-gray-900 break-words">{{ totalCustomers.toLocaleString() }}</p>
            </div>
          </div>
        </div>

        <div class="grid grid-cols-1 xl:grid-cols-2 gap-6 items-start">
          <!-- Daily Breakdown Table -->
          <section class="staff-card p-5 sm:p-6">
            <div class="flex items-center gap-3 mb-4">
              <div class="w-10 h-10 shrink-0 rounded-full bg-orange-50 text-staff-primary flex items-center justify-center">
                <span class="material-symbols-outlined text-[20px]">calendar_month</span>
              </div>
              <h3 class="text-lg font-bold text-gray-900">Daily Breakdown</h3>
            </div>
            <div v-if="filteredStats.length === 0" class="flex flex-col items-center gap-2 py-10 text-gray-400 text-sm">
              <span class="material-symbols-outlined text-4xl">bar_chart</span>
              No data available
            </div>
            <div v-else class="overflow-x-auto -mx-2">
              <table class="w-full text-sm">
                <thead>
                  <tr class="border-b border-gray-100">
                    <th class="text-left py-3 px-2 text-xs font-semibold text-gray-500">Date</th>
                    <th class="text-right py-3 px-2 text-xs font-semibold text-gray-500">Revenue</th>
                    <th class="text-right py-3 px-2 text-xs font-semibold text-gray-500">Orders</th>
                    <th class="text-right py-3 px-2 text-xs font-semibold text-gray-500">Customers</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="s in [...filteredStats].sort((a, b) => b.date.localeCompare(a.date))" :key="s.date" class="border-b border-gray-50 last:border-0 hover:bg-orange-50/40 transition-colors">
                    <td class="py-3 px-2 font-semibold text-gray-700 whitespace-nowrap">{{ s.date }}</td>
                    <td class="py-3 px-2 text-right font-bold text-gray-900">{{ Number(s.total_revenue || 0).toLocaleString('en', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) }}</td>
                    <td class="py-3 px-2 text-right text-gray-600">{{ s.total_orders || 0 }}</td>
                    <td class="py-3 px-2 text-right text-gray-600">{{ s.total_customers || 0 }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>

          <!-- Top 10 Menu Items -->
          <section class="staff-card p-5 sm:p-6">
            <div class="flex items-center gap-3 mb-4">
              <div class="w-10 h-10 shrink-0 rounded-full bg-orange-50 text-staff-primary flex items-center justify-center">
                <span class="material-symbols-outlined text-[20px]">local_fire_department</span>
              </div>
              <h3 class="text-lg font-bold text-gray-900">Top 10 Popular Menu</h3>
            </div>
            <div v-if="topMenuItems.length === 0" class="flex flex-col items-center gap-2 py-10 text-gray-400 text-sm">
              <span class="material-symbols-outlined text-4xl">restaurant_menu</span>
              No data available
            </div>
            <div v-else class="space-y-2">
              <div v-for="(item, i) in topMenuItems" :key="item.id" class="flex items-center gap-3 sm:gap-4 p-3 rounded-2xl border border-gray-100 bg-white hover:bg-orange-50/40 transition-colors">
                <div :class="i < 3 ? 'bg-staff-primary text-white shadow-md shadow-staff-primary/30' : 'bg-gray-100 text-gray-600'" class="w-10 h-10 rounded-full flex items-center justify-center font-bold text-sm shrink-0">
                  {{ i + 1 }}
                </div>
                <div class="flex-1 min-w-0">
                  <p class="font-bold text-gray-900 text-sm truncate">{{ item.name }}</p>
                  <p class="text-xs text-gray-500">{{ item.revenue.toLocaleString('en', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) }} revenue</p>
                </div>
                <div class="text-right shrink-0">
                  <p class="font-bold text-staff-primary text-lg leading-tight">{{ item.quantity }}</p>
                  <p class="text-[10px] text-gray-400 font-semibold uppercase">sold</p>
                </div>
              </div>
            </div>
          </section>
        </div>
      </template>

      <!-- Delete Modal -->
      <div v-if="showDeleteConfirm" class="fixed inset-0 z-[100] flex items-center justify-center bg-black/50 backdrop-blur-sm p-4">
        <div class="staff-modal w-full max-w-md p-6 sm:p-8" role="dialog" aria-modal="true" aria-labelledby="delete-stats-title">
          <div class="flex items-center gap-3 mb-5">
            <div class="w-12 h-12 shrink-0 rounded-full bg-red-50 flex items-center justify-center">
              <span class="material-symbols-outlined text-red-500 text-2xl">warning</span>
            </div>
            <div>
              <h3 id="delete-stats-title" class="font-bold text-gray-900 text-lg">Delete Statistics Data</h3>
              <p class="text-xs text-gray-500">This action cannot be undone</p>
            </div>
          </div>

          <div class="space-y-3 mb-6">
            <div class="flex flex-wrap gap-2">
              <button v-for="f in [{key:'today',label:'Today'},{key:'7days',label:'Last 7 Days'},{key:'30days',label:'Last 30 Days'},{key:'all',label:'All Data'}]" :key="f.key"
                @click="deleteFilter = f.key"
                :aria-pressed="deleteFilter === f.key"
                :class="deleteFilter === f.key ? 'bg-red-500 text-white shadow-md shadow-red-500/30' : 'bg-gray-100 text-gray-600 hover:bg-gray-200'"
                class="px-4 py-1.5 rounded-full text-sm font-medium transition-all active:scale-90">
                {{ f.label }}
              </button>
            </div>
            <p v-if="deleteFilter === 'all'" class="text-xs text-red-500 font-bold">This will permanently delete ALL statistics data.</p>
          </div>

          <div class="flex gap-3">
            <button @click="showDeleteConfirm = false" :disabled="deleting" class="staff-btn-ghost flex-1 py-3">Cancel</button>
            <button @click="handleDelete" :disabled="deleting" class="staff-btn-danger flex-1 py-3">
              <span v-if="deleting" class="animate-spin size-4 border-2 border-white/30 border-t-white rounded-full"></span>
              {{ deleting ? 'Deleting...' : 'Delete' }}
            </button>
          </div>
        </div>
      </div>
    </div>
  </main>
</template>
