<script setup>
import { ref, computed, watch } from 'vue'
import { useSkeletonCount } from '@/composables/useSkeletonCount'
import { confirmDialog, toastError } from '@/services/notify'
import { useRouter, useRoute } from 'vue-router'
import api from '@/services/api'
import { useCacheStore } from '@/stores/cache'
import SelectMenu from '@/components/SelectMenu.vue'

const router = useRouter()
const route = useRoute()
const cache = useCacheStore()

const search = ref('')
const selectedStatus = ref('All')
const selectedSeats = ref('All')

const loading = ref(true)
const tables = ref([])
// Loading placeholders: as many cards as last time, up to about two rows.
const skeletonCount = useSkeletonCount('admin-tables', () => (loading.value ? null : tables.value.length), { max: 8, fallback: 4 })

const transformTables = (data) => data.map(t => ({
  ...t,
  status: t.status ? String(t.status).toUpperCase() : 'FREE',
  seats: t.number_of_seats || 1,
  location: t.location || 'General Zone'
}))

const fetchFromApi = async () => {
  try {
    const res = await api.get('/table/all')
    const mapped = transformTables(res.data)
    tables.value = mapped
    cache.set('tables', mapped)
  } catch (error) {
    console.error('Error fetching tables:', error)
    if (!tables.value.length) toastError('Failed to load table data')
  }
}

const fetchTables = async (force = false) => {
  const cached = cache.get('tables')
  if (!force && cached) {
    tables.value = cached
    loading.value = false
    if (!cache.isFresh('tables')) fetchFromApi()
    return
  }
  loading.value = true
  await fetchFromApi()
  loading.value = false
}

watch(() => route.name, (name) => {
  if (name === 'staff-tables') fetchTables()
}, { immediate: true })

const filteredTables = computed(() => {
  const result = tables.value.filter(table => {
    const tableName = `Table ${String(table.number).padStart(2, '0')}`
    const matchSearch = tableName.toLowerCase().includes(search.value.toLowerCase())

    const matchStatus = selectedStatus.value === 'All' || 
                        String(table.status).toUpperCase() === selectedStatus.value
    
    const matchSeats = selectedSeats.value === 'All' || 
                       table.seats == selectedSeats.value

    return matchSearch && matchStatus && matchSeats
  })

  return result.sort((a, b) => a.number - b.number)
})
const getStatusBgColor = (status) => {
  return String(status).toUpperCase() === 'FREE' ? 'bg-emerald-500' : 'bg-red-500'
}

const getStatusTextColor = (status) => {
  return String(status).toUpperCase() === 'FREE' ? 'text-emerald-600' : 'text-red-600'
}

const getTableName = (number) => {
  return `Table ${String(number).padStart(2, '0')}`
}

const goToAddTable = () => {
    router.push({ name: 'staff-tables-addTable' })
}

const editTable = (table) => {
    router.push({ name: 'staff-tables-edit', params: { id: table.id } })
}

const seatOptions = computed(() => {
  const seats = tables.value.map(t => t.seats).filter(s => s != null);
  return [...new Set(seats)].sort((a, b) => a - b);
});

const deleteTable = async (id) => {
  const confirmDelete = await confirmDialog({
    title: 'Delete this table?',
    message: 'Its QR code will stop working.',
    confirmText: 'Delete',
    danger: true,
  })
  if (!confirmDelete) return

  try {
    await api.delete(`/table/${id}`)
    tables.value = tables.value.filter(t => t.id !== id)
    cache.set('tables', tables.value)
  } catch (error) {
    console.error('Error deleting table:', error)
    toastError('Failed to delete table. It might be in use.')
  }
}

</script>

<template>
  <main class="staff-page p-4 md:p-8">

    <div class="mb-6 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
      <div>
        <h2 class="staff-title">
          Table Management
        </h2>
        <p class="staff-subtitle mt-1">
          Manage your tables and availability
        </p>
      </div>

      <div class="flex flex-col sm:flex-row gap-3 w-full md:w-auto sm:items-stretch">
        <div class="relative w-full sm:w-64">
          <span class="material-symbols-outlined absolute inset-y-0 left-4 flex items-center text-[20px] text-gray-400 pointer-events-none">
            search
          </span>
          <input
            v-model="search"
            type="text"
            placeholder="Search tables..."
            aria-label="Search tables"
            class="w-full h-full pl-11 pr-4 py-2.5 bg-white rounded-full border border-gray-100 shadow-sm text-sm text-gray-900 placeholder:text-gray-400 focus:outline-none focus:border-staff-primary focus:ring-2 focus:ring-staff-primary/20 transition"
          />
        </div>

        <button
          @click="goToAddTable"
          class="staff-btn hidden md:inline-flex whitespace-nowrap"
        >
          <span class="material-symbols-outlined text-[18px] leading-none">add</span>
          <span class="leading-none">Add Table</span>
        </button>
      </div>
    </div>

    <div class="mb-6 flex flex-wrap items-center gap-2">
      <SelectMenu
        v-model="selectedStatus"
        :options="[
          { value: 'All', label: 'All Status' },
          { value: 'FREE', label: 'Available' },
          { value: 'OCCUPIED', label: 'Occupied' },
        ]"
        class="shrink-0"
        button-class="rounded-full bg-white border border-gray-100 shadow-sm pl-5 pr-3 py-2 text-sm font-medium text-gray-700 hover:bg-orange-50 focus:outline-none focus:ring-2 focus:ring-staff-primary/20 transition active:scale-95"
      />

      <SelectMenu
        v-model="selectedSeats"
        :options="[
          { value: 'All', label: 'All Seats' },
          ...seatOptions.map(seat => ({ value: seat, label: `${seat} ${Number(seat) === 1 ? 'Seat' : 'Seats'}` })),
        ]"
        class="shrink-0"
        button-class="rounded-full bg-white border border-gray-100 shadow-sm pl-5 pr-3 py-2 text-sm font-medium text-gray-700 hover:bg-orange-50 focus:outline-none focus:ring-2 focus:ring-staff-primary/20 transition active:scale-95"
      />

      <div class="text-sm text-gray-500 flex items-center whitespace-nowrap ml-auto">
        Showing
        <span class="font-bold text-gray-900 mx-1">
          {{ filteredTables.length }}
        </span>
        tables
      </div>
    </div>

    <template v-if="loading">
      <div
        aria-hidden="true"
        data-skeleton="tables"
        class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4 sm:gap-5"
      >
        <div
          v-for="n in skeletonCount"
          :key="n"
          class="staff-card p-5 flex flex-col gap-4"
        >
          <div class="flex items-start justify-between gap-3">
            <div class="flex items-center gap-3 min-w-0 flex-1">
              <span class="skeleton-block w-12 h-12 shrink-0 rounded-2xl"></span>
              <span class="skeleton-line h-5 w-24"></span>
            </div>
            <span class="skeleton-block w-20 h-6 shrink-0 rounded-full"></span>
          </div>

          <div class="space-y-1.5">
            <div class="flex items-center gap-2 h-5">
              <span class="skeleton-line h-3 w-20"></span>
            </div>
            <div class="flex items-center gap-2 h-5">
              <span class="skeleton-line h-3 w-32"></span>
            </div>
          </div>

          <div class="mt-auto flex items-center justify-end gap-2 border-t border-gray-100 pt-3">
            <span class="skeleton-block w-10 h-10 shrink-0 rounded-full"></span>
            <span class="skeleton-block w-10 h-10 shrink-0 rounded-full"></span>
          </div>
        </div>
      </div>
      <p class="sr-only" role="status">Loading tables…</p>
    </template>

    <div v-else class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4 sm:gap-5">

      <div
        v-if="filteredTables.length === 0"
        class="staff-card col-span-full py-10 text-center text-sm text-gray-400"
      >
        No tables found
      </div>

      <div
        v-for="table in filteredTables"
        :key="table.id"
        class="staff-card p-5 flex flex-col gap-4 transition-all duration-200 hover:shadow-md"
      >
        <div class="flex items-start justify-between gap-3">
          <div class="flex items-center gap-3 min-w-0">
            <div
              :class="[
                'w-12 h-12 shrink-0 rounded-2xl flex items-center justify-center',
                String(table.status).toUpperCase() === 'FREE' ? 'bg-emerald-50 text-emerald-600' : 'bg-orange-50 text-staff-primary'
              ]"
            >
              <span class="material-symbols-outlined text-2xl">table_restaurant</span>
            </div>
            <h3 class="text-xl font-bold text-gray-900 truncate">
              {{ getTableName(table.number) }}
            </h3>
          </div>

          <span
            :class="[
              'shrink-0 rounded-full px-3 py-1 text-xs font-bold',
              String(table.status).toUpperCase() === 'FREE' ? 'bg-emerald-50 text-emerald-700' : 'bg-orange-50 text-staff-dark'
            ]"
          >
            {{ String(table.status).toUpperCase() === 'FREE' ? 'Available' : 'Occupied' }}
          </span>
        </div>

        <div class="space-y-1.5 text-sm text-gray-500">
          <div class="flex items-center gap-2">
            <span class="material-symbols-outlined text-[18px] text-gray-400">group</span>
            <span>Seats: <span class="font-semibold text-gray-700">{{ table.seats ?? '-' }}</span></span>
          </div>
          <div class="flex items-center gap-2 min-w-0">
            <span class="material-symbols-outlined text-[18px] text-gray-400">map</span>
            <span class="truncate">Location: <span class="font-semibold text-gray-700">{{ table.location ?? 'General Area' }}</span></span>
          </div>
        </div>

        <div class="mt-auto flex items-center justify-end gap-2 border-t border-gray-100 pt-3">
          <span
            v-if="String(table.status).toUpperCase() !== 'FREE'"
            class="mr-auto text-xs text-gray-400"
          >
            In use, cannot edit
          </span>
          <button
            @click="editTable(table)"
            :disabled="String(table.status).toUpperCase() !== 'FREE'"
            aria-label="Edit table"
            title="Edit table"
            class="w-10 h-10 shrink-0 rounded-full bg-gray-50 text-gray-500 flex items-center justify-center transition active:scale-90 hover:bg-orange-50 hover:text-staff-primary
                   disabled:opacity-40 disabled:cursor-not-allowed disabled:active:scale-100 disabled:hover:bg-gray-50 disabled:hover:text-gray-500"
          >
            <span class="material-symbols-outlined text-[20px]">edit</span>
          </button>
          <button
            @click="deleteTable(table.id)"
            :disabled="String(table.status).toUpperCase() !== 'FREE'"
            aria-label="Delete table"
            title="Delete table"
            class="w-10 h-10 shrink-0 rounded-full bg-gray-50 text-gray-500 flex items-center justify-center transition active:scale-90 hover:bg-red-50 hover:text-red-500
                   disabled:opacity-40 disabled:cursor-not-allowed disabled:active:scale-100 disabled:hover:bg-gray-50 disabled:hover:text-gray-500"
          >
            <span class="material-symbols-outlined text-[20px]">delete</span>
          </button>
        </div>
      </div>

      <button
        type="button"
        @click="goToAddTable"
        class="rounded-2xl border-2 border-dashed border-gray-200 bg-white/60 hover:border-staff-primary hover:bg-orange-50/60 transition-all duration-200 active:scale-[0.98] flex flex-col items-center justify-center p-6 min-h-[190px] cursor-pointer group"
      >
        <span class="w-12 h-12 rounded-full bg-white flex items-center justify-center text-gray-400 mb-3 shadow-md group-hover:text-staff-primary transition-colors">
          <span class="material-symbols-outlined text-2xl">add</span>
        </span>
        <span class="block text-sm font-bold text-gray-700 group-hover:text-staff-primary transition-colors">
          Add Table
        </span>
        <span class="block text-xs text-gray-400">New arrangement</span>
      </button>

    </div>
  </main>

  <router-view/>
</template>