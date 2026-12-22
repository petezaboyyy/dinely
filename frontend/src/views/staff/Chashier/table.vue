<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useSkeletonCount } from '@/composables/useSkeletonCount'
import { confirmDialog, toastError } from '@/services/notify'
import { useRouter } from 'vue-router'
import api from '@/services/api'
import { tableQrUrl } from '@/services/qr'
import SelectMenu from '@/components/SelectMenu.vue'

const router = useRouter()
const tables = ref([])
const loading = ref(true)
// Loading placeholders: as many cards as last time, up to about two rows.
const skeletonCount = useSkeletonCount('cashier-tables', () => (loading.value ? null : tables.value.length), { max: 8, fallback: 4 })
const refreshing = ref(false)
const showQRModal = ref(false)
const selectedTable = ref(null)

const filterStatus = ref('All')
const filterSeats = ref('All')

const currentTimeStr = ref('')

const filteredTables = computed(() => {
  return tables.value.filter(t => {
    const matchStatus = filterStatus.value === 'All' || t.status === filterStatus.value
    const matchSeats = filterSeats.value === 'All' || t.seats === Number(filterSeats.value)
    return matchStatus && matchSeats
  })
})

const totalTables = computed(() => tables.value.length)
const availableCount = computed(() => tables.value.filter(t => t.status === 'FREE').length)
const activeCount = computed(() => tables.value.filter(t => t.status !== 'FREE').length)

const seatOptions = computed(() => {
  const seats = tables.value.map(t => t.seats)
  return [...new Set(seats)].sort((a, b) => a - b)
})

const fetchTables = async () => {
  loading.value = true
  try {
    const tableRes = await api.get('/table/all')
    const rawTables = tableRes.data || []

    const statusMap = {
      'free': 'FREE',
      'occupied': 'OCCUPIED',
      'pending': 'PENDING',
      'preparing': 'PREPARING',
      'waiting_for_payment': 'WAITING_FOR_PAYMENT'
    }

    tables.value = rawTables.map(t => {
      const cleanStatus = t.status ? String(t.status).trim().toLowerCase() : 'free'

      return {
        id: t.id,
        number: t.number,
        name: `Table ${t.number.toString().padStart(2, '0')}`,
        seats: t.number_of_seats || 1,
        location: t.location || 'General Zone',
        status: statusMap[cleanStatus] || 'FREE'
      }
    }).sort((a, b) => a.number - b.number)

  } catch (err) {
    console.error('Fetch error:', err)
  } finally {
    loading.value = false
    refreshing.value = false
  }
}

const reloadTables = async () => {
  refreshing.value = true
  await fetchTables()
}


const checkoutTable = async (table) => {
  if (table.status === 'WAITING_FOR_PAYMENT') {
    router.push({ name: 'checkout', params: { table_id: table.id } })
  }
}

const closeTable = async (table) => {
  if (!(await confirmDialog({
    title: `Close ${table.name}?`,
    message: 'This will cancel all pending orders and free the table. Order data will NOT be saved to statistics.',
    confirmText: 'Close table',
    danger: true,
  }))) return

  try {
    const ordersRes = await api.get(`/order/get_table/${table.id}`)
    const pendingOrders = ordersRes.data || []

    for (const order of pendingOrders) {
      await api.patch(`/order/cancel/${order.id}`)
    }

    await api.patch(`/table/${table.id}`, { status: 'free' })
    await fetchTables()
  } catch (err) {
    console.error('Close table error:', err)
    toastError('Failed to close table: ' + (err.response?.data?.detail || 'Server error'))
  }
}

const printQR = (table) => {
  selectedTable.value = table
  showQRModal.value = true
  document.body.style.overflow = 'hidden'
}

const closeQRModal = () => {
  showQRModal.value = false
  selectedTable.value = null
  document.body.style.overflow = ''
}

const qrImageUrl = computed(() => {
  if (!selectedTable.value) return ''
  return tableQrUrl(selectedTable.value.id, 300)
})

const downloadQRCode = async () => {
  if (!selectedTable.value) return
  try {
    const response = await fetch(qrImageUrl.value, { credentials: 'include' })
    const blob = await response.blob()
    const url = window.URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `QR_Code_${selectedTable.value.name.replace(/\s+/g, '_')}.png`
    link.click()
  } catch (err) {
    toastError('Failed to download QR Code.')
  }
}

const updateTime = () => {
  const now = new Date()
  currentTimeStr.value = now.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' })
}

let timeInterval
let refreshInterval

onMounted(() => {
  updateTime()
  fetchTables()
  timeInterval = setInterval(updateTime, 60000)
  refreshInterval = setInterval(reloadTables, 5000)

})

onUnmounted(() => {
  clearInterval(timeInterval)
  clearInterval(refreshInterval)
})
</script>

<template>
  <div class="staff-page text-gray-900 antialiased flex flex-col">


    <main class="flex-1 px-4 sm:px-8 pt-4 md:pt-8 pb-10">
      <div class="flex flex-col md:flex-row md:items-center justify-between mb-5 gap-4">
        <div>
          <h2 class="staff-title leading-tight">Table Management</h2>
          <p class="staff-subtitle mt-0.5">Updates automatically every few seconds</p>
        </div>

        <div class="flex flex-wrap items-center gap-2">
          <SelectMenu
            v-model="filterStatus"
            :options="[
              { value: 'All', label: 'All Status' },
              { value: 'FREE', label: 'Available' },
              { value: 'PENDING', label: 'Pending' },
              { value: 'PREPARING', label: 'Preparing' },
              { value: 'WAITING_FOR_PAYMENT', label: 'Waiting for Payment' },
            ]"
            button-class="bg-white border border-gray-100 shadow-sm text-gray-700 text-sm font-semibold px-5 py-2 rounded-full outline-none focus:ring-2 focus:ring-staff-primary/20 transition active:scale-95"
          />

          <SelectMenu
            v-model="filterSeats"
            :options="[
              { value: 'All', label: 'All Seats' },
              ...seatOptions.map(seat => ({ value: seat, label: `${seat} ${Number(seat) === 1 ? 'Seat' : 'Seats'}` })),
            ]"
            button-class="bg-white border border-gray-100 shadow-sm text-gray-700 text-sm font-semibold px-5 py-2 rounded-full outline-none focus:ring-2 focus:ring-staff-primary/20 transition active:scale-95"
          />
        </div>
      </div>

      <!-- Initial load only: the 5 second poll sets refreshing, so it keeps the real board. -->
      <template v-if="loading && !refreshing">
        <p class="sr-only" role="status">Loading tables…</p>
        <div aria-hidden="true">
          <div class="grid grid-cols-3 gap-3 sm:gap-5 mb-6">
            <div v-for="n in 3" :key="n" class="staff-card p-4 sm:p-5 flex items-center justify-between gap-2">
              <div class="min-w-0 flex-1">
                <div class="h-4 sm:h-5 flex items-center">
                  <span class="skeleton-line w-full max-w-[6rem]"></span>
                </div>
                <div class="h-8 sm:h-9 mt-0.5 flex items-center">
                  <span class="skeleton-line !h-6 sm:!h-7 w-10"></span>
                </div>
              </div>
              <div class="hidden sm:block h-12 w-12 shrink-0">
                <span class="skeleton-block !rounded-full"></span>
              </div>
            </div>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5 gap-4 sm:gap-5">
            <div v-for="n in skeletonCount" :key="n" class="staff-card p-5 flex flex-col min-h-[230px] relative overflow-hidden">
              <div class="flex justify-between items-start gap-2 mb-4">
                <div class="min-w-0 flex-1">
                  <span class="skeleton-line !h-6 w-32 max-w-full"></span>
                  <div class="flex flex-col gap-1 mt-2.5">
                    <div class="h-4 flex items-center"><span class="skeleton-line w-16"></span></div>
                    <div class="h-4 flex items-center"><span class="skeleton-line w-24"></span></div>
                  </div>
                </div>
                <span class="skeleton-line !h-6 w-20 shrink-0"></span>
              </div>
              <div class="mt-auto h-11">
                <span class="skeleton-block"></span>
              </div>
            </div>
          </div>
        </div>
      </template>

      <template v-else>
      <div class="grid grid-cols-3 gap-3 sm:gap-5 mb-6">
        <div class="staff-card p-4 sm:p-5 flex items-center justify-between gap-2">
          <div class="min-w-0">
            <p class="text-gray-500 text-[11px] sm:text-sm font-medium">Total Tables</p>
            <p class="text-2xl sm:text-3xl font-black text-gray-900 mt-0.5">{{ totalTables }}</p>
          </div>
          <div class="hidden sm:flex h-12 w-12 shrink-0 rounded-full bg-gray-100 items-center justify-center text-gray-500">
            <span class="material-symbols-outlined text-2xl">deck</span>
          </div>
        </div>
        <div class="staff-card p-4 sm:p-5 flex items-center justify-between gap-2">
          <div class="min-w-0">
            <p class="text-gray-500 text-[11px] sm:text-sm font-medium">Available</p>
            <p class="text-2xl sm:text-3xl font-black text-green-600 mt-0.5">{{ availableCount }}</p>
          </div>
          <div class="hidden sm:flex h-12 w-12 shrink-0 rounded-full bg-green-50 items-center justify-center text-green-600">
            <span class="material-symbols-outlined text-2xl">check_circle</span>
          </div>
        </div>
        <div class="staff-card p-4 sm:p-5 flex items-center justify-between gap-2">
          <div class="min-w-0">
            <p class="text-gray-500 text-[11px] sm:text-sm font-medium">Active</p>
            <p class="text-2xl sm:text-3xl font-black text-staff-primary mt-0.5">{{ activeCount }}</p>
          </div>
          <div class="hidden sm:flex h-12 w-12 shrink-0 rounded-full bg-orange-50 items-center justify-center text-staff-primary">
            <span class="material-symbols-outlined text-2xl">group</span>
          </div>
        </div>
      </div>

      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5 gap-4 sm:gap-5">
        <div
          v-for="table in filteredTables" :key="table.id"
          class="staff-card p-5 flex flex-col min-h-[230px] hover:shadow-md transition-shadow relative overflow-hidden group"
        >
          <div class="flex justify-between items-start gap-2 mb-4">
            <div class="min-w-0">
              <h3 class="text-2xl font-black text-gray-900 leading-none tracking-tight truncate">{{ table.name }}</h3>
              <div class="flex flex-col gap-1 mt-2.5">
                <div class="flex items-center gap-1.5 text-gray-500 text-xs font-medium">
                  <span class="material-symbols-outlined text-[16px]">chair</span>
                  <span>{{ table.seats }} {{ Number(table.seats) === 1 ? 'Seat' : 'Seats' }}</span>
                </div>
                <div class="flex items-center gap-1.5 text-gray-400 text-[11px] font-medium min-w-0">
                  <span class="material-symbols-outlined text-[14px]">location_on</span>
                  <span class="truncate">{{ table.location }}</span>
                </div>
              </div>
            </div>
            <span :class="{
              'bg-green-50 text-green-700 ring-green-100': table.status === 'FREE',
              'bg-blue-50 text-blue-700 ring-blue-100': table.status === 'PENDING',
              'bg-orange-50 text-staff-dark ring-orange-100': table.status === 'PREPARING' || table.status === 'OCCUPIED',
              'bg-amber-50 text-amber-700 ring-amber-100': table.status === 'WAITING_FOR_PAYMENT'
            }" class="px-3 py-1 rounded-full ring-1 text-[11px] font-bold whitespace-nowrap shrink-0">
              {{ { FREE: 'Available', PENDING: 'Pending', PREPARING: 'Preparing', WAITING_FOR_PAYMENT: 'Waiting', OCCUPIED: 'Occupied' }[table.status] || table.status }}
            </span>
          </div>

          <!-- Status indicator -->
          <div v-if="table.status === 'PENDING'" class="mb-4 rounded-xl bg-blue-50/60 px-3 py-2">
            <p class="text-[10px] text-gray-400 uppercase tracking-wider font-semibold">Status</p>
            <div class="flex items-center gap-1.5 mt-0.5">
              <span class="relative flex h-2 w-2">
                <span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-blue-400 opacity-75"></span>
                <span class="relative inline-flex rounded-full h-2 w-2 bg-blue-500"></span>
              </span>
              <p class="text-sm font-bold text-blue-600">Customer Joined</p>
            </div>
          </div>

          <div v-else-if="table.status === 'PREPARING' || table.status === 'OCCUPIED'" class="mb-4 rounded-xl bg-orange-50/70 px-3 py-2">
            <p class="text-[10px] text-gray-400 uppercase tracking-wider font-semibold">Status</p>
            <div class="flex items-center gap-1.5 mt-0.5">
              <span class="relative flex h-2 w-2">
                <span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-orange-400 opacity-75"></span>
                <span class="relative inline-flex rounded-full h-2 w-2 bg-staff-primary"></span>
              </span>
              <p class="text-sm font-bold text-staff-dark">Preparing</p>
            </div>
          </div>

          <div v-else-if="table.status === 'WAITING_FOR_PAYMENT'" class="mb-4 rounded-xl bg-amber-50/70 px-3 py-2">
            <p class="text-[10px] text-gray-400 uppercase tracking-wider font-semibold">Status</p>
            <div class="flex items-center gap-1.5 mt-0.5">
              <span class="material-symbols-outlined text-emerald-500 text-[16px]">check_circle</span>
              <p class="text-sm font-bold text-amber-600">Waiting for Payment</p>
            </div>
          </div>

          <div v-else class="mb-4 flex-1 flex items-center opacity-0 group-hover:opacity-100 transition-opacity">
            <p class="text-xs text-gray-400">Table Ready</p>
          </div>

          <!-- Action buttons -->
          <div class="mt-auto flex gap-2" :class="table.status === 'FREE' ? 'justify-center' : ''">
            <template v-if="table.status === 'WAITING_FOR_PAYMENT'">
              <button @click="checkoutTable(table)" class="staff-btn flex-[2] px-3">
                <span class="material-symbols-outlined text-[18px]">receipt_long</span> Checkout
              </button>
              <button @click="closeTable(table)" :aria-label="`Close ${table.name}`" title="Close table" class="flex-1 flex items-center justify-center py-2.5 rounded-xl bg-red-50 text-red-500 hover:bg-red-100 active:scale-95 transition-all">
                <span class="material-symbols-outlined text-[20px]">cancel</span>
              </button>
            </template>
            <template v-else-if="table.status !== 'FREE'">
              <button @click="closeTable(table)" class="flex-[3] flex items-center justify-center gap-1 py-2.5 rounded-xl bg-red-50 text-red-500 hover:bg-red-100 active:scale-95 transition-all text-sm font-bold">
                <span class="material-symbols-outlined text-[20px]">cancel</span> Close
              </button>
            </template>
            <button
              @click="printQR(table)"
              :aria-label="`Show QR code for ${table.name}`"
              title="QR code"
              :class="table.status === 'FREE' ? 'w-full gap-2 text-sm font-bold' : 'flex-1'"
              class="flex items-center justify-center py-2.5 rounded-xl bg-gray-100 text-gray-500 hover:text-staff-primary hover:bg-orange-50 active:scale-95 transition-all"
            >
              <span class="material-symbols-outlined text-[20px]">qr_code</span>
              <span v-if="table.status === 'FREE'">QR Code</span>
            </button>
          </div>
        </div>

        <div v-if="filteredTables.length === 0" class="col-span-full staff-card py-14 text-center text-gray-400">
          <span class="material-symbols-outlined text-4xl mb-2">search_off</span>
          <p class="font-medium">No tables found matching your filters.</p>
        </div>
      </div>
      </template>
    </main>

    <div v-if="showQRModal" class="fixed inset-0 z-[100] flex items-center justify-center bg-black/50 backdrop-blur-sm p-4">
      <div class="staff-modal p-6 sm:p-8 max-w-sm w-full text-center" role="dialog" aria-modal="true" :aria-label="`QR code for ${selectedTable?.name || 'table'}`">
        <h3 class="text-2xl font-black text-gray-900 mb-1">{{ selectedTable?.name }}</h3>
        <p class="staff-subtitle mb-6">Scan to view menu &amp; order</p>

        <div class="bg-white p-4 rounded-[1.5rem] mb-6 inline-block shadow-md border border-gray-100">
          <img
            v-if="selectedTable"
            :src="qrImageUrl"
            alt="QR Code"
            class="w-48 h-48 mx-auto"
          />
          <div v-else class="w-48 h-48 flex items-center justify-center text-gray-400 bg-gray-50 rounded-xl">
            <p class="text-xs">No QR Token</p>
          </div>
        </div>

        <div class="flex flex-col gap-3">
          <button @click="downloadQRCode" class="staff-btn w-full py-3 rounded-2xl text-base">
            <span class="material-symbols-outlined text-xl">download</span>
            Download QR Code
          </button>
          <button @click="closeQRModal" class="w-full py-3 bg-gray-100 text-gray-600 rounded-2xl font-bold hover:bg-gray-200 active:scale-95 transition-all">Close</button>
        </div>
      </div>
    </div>
  </div>
</template>
