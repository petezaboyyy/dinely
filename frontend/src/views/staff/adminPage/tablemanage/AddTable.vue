<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { toastError } from '@/services/notify'
import { useRouter } from 'vue-router'
import api from '@/services/api'
import { useCacheStore } from '@/stores/cache'
import { tableQrUrl } from '@/services/qr'

onMounted(() => { document.body.style.overflow = 'hidden' })
onUnmounted(() => { document.body.style.overflow = '' })

const router = useRouter()
const cache = useCacheStore()
const form = ref({
  name: '',
  seats: 1,
  location: '',
})

const errors = ref({})
const loading = ref(false)
const initialLoading = ref(true)
const qrPreview = ref(null)
const allTables = ref([])

const closeModal = () => {
  router.back()
}

const getNextAvailableNumber = (tables) => {
  const existing = new Set(tables.map(t => Number(t.number)))
  let num = 1
  while (existing.has(num)) num++
  return num
}

const fetchExistingTables = async () => {
  try {
    const res = await api.get('/table/all')
    allTables.value = res.data
    form.value.name = getNextAvailableNumber(res.data)
  } catch (err) {
    console.error('Failed to fetch tables:', err)
  } finally {
    initialLoading.value = false
  }
}

onMounted(() => {
  fetchExistingTables()
})

const handleSeatInput = () => {
  errors.value.seats = ''
}

const handleNumberInput = () => {
  errors.value.name = ''
}

const validateForm = () => {
  errors.value = {}
  let isValid = true

  const tableNum = Number(form.value.name)
  if (form.value.name === '' || form.value.name === null || form.value.name === undefined) {
    errors.value.name = 'Please enter table number'
    isValid = false
  } else if (!Number.isInteger(tableNum) || tableNum < 1) {
    errors.value.name = 'Table number must be above 0'
    isValid = false
  } else if (allTables.value.some(t => Number(t.number) === tableNum)) {
    errors.value.name = `Table number ${tableNum} already exists!`
    isValid = false
  }

  const seats = Number(form.value.seats)
  if (form.value.seats === '' || form.value.seats === null || form.value.seats === undefined) {
    errors.value.seats = 'Please enter seats capacity'
    isValid = false
  } else if (!Number.isInteger(seats) || seats < 1) {
    errors.value.seats = 'Seats capacity must be above 0'
    isValid = false
  }

  return isValid
}

const saveTable = async () => {
  if (!validateForm()) return

  loading.value = true

  try {
    const payload = {
      number: parseInt(form.value.name),
      number_of_seats: parseInt(form.value.seats),
      location: form.value.location || 'unknown'
    }

    const res = await api.post('/table/create', payload)

    qrPreview.value = tableQrUrl(res.data.id, 200)

    cache.invalidate('tables')
    router.push({ name: 'staff-tables' })

  } catch (err) {
    console.error(err)
    toastError(err.response?.data?.detail || 'An error occurred while creating table')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <div v-if="loading" class="fixed inset-0 z-[60] cursor-wait"></div>

    <div class="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-6" role="dialog" aria-modal="true">

      <Transition name="fade" appear>
        <div class="absolute inset-0 bg-gray-900/50 backdrop-blur-sm transition-opacity" @click="!loading && closeModal()"></div>
      </Transition>

      <Transition name="zoom" appear>
        <div class="staff-modal relative w-full max-w-[560px]
            h-[95dvh] sm:h-auto sm:max-h-[90vh]
            flex flex-col overflow-hidden">

          <div class="flex items-start justify-between gap-4 px-6 pt-6 pb-4">
            <div>
              <h3 class="text-2xl font-bold text-gray-900">Add New Table</h3>
              <p class="staff-subtitle mt-1">Create a new table and setup capacity</p>
            </div>
            <button
              @click="closeModal"
              :disabled="loading"
              aria-label="Close"
              class="w-10 h-10 shrink-0 rounded-full bg-gray-100 text-gray-500 flex items-center justify-center transition active:scale-90 hover:bg-gray-200 hover:text-gray-700 disabled:opacity-50"
            >
              <span class="material-symbols-outlined">close</span>
            </button>
          </div>

          <div class="px-6 pt-2 pb-6 overflow-y-auto space-y-6 flex-1 custom-scrollbar">
            <template v-if="initialLoading">
            <!-- Form placeholders: same grid, spacing and QR panel as the loaded form, labels kept as text. -->
            <div class="space-y-6" aria-hidden="true" data-skeleton="add-table">
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-5">
                <div class="sm:col-span-2" data-skeleton-field>
                  <p class="staff-label">Table Number <span class="text-red-500">*</span></p>
                  <div class="mt-1.5 h-[46px] rounded-xl overflow-hidden"><span class="skeleton-block"></span></div>
                </div>
                <div data-skeleton-field>
                  <p class="staff-label">Seats Capacity <span class="text-red-500">*</span></p>
                  <div class="mt-1.5 h-[46px] rounded-xl overflow-hidden"><span class="skeleton-block"></span></div>
                </div>
                <div data-skeleton-field>
                  <p class="staff-label">Location / Zone</p>
                  <div class="mt-1.5 h-[46px] rounded-xl overflow-hidden"><span class="skeleton-block"></span></div>
                </div>
              </div>

              <div class="rounded-2xl bg-gray-50 p-5 space-y-4">
                <h3 class="text-sm font-bold text-gray-900">QR Preview</h3>
                <div class="flex justify-center h-5 items-center">
                  <span class="skeleton-line h-3.5 w-64 max-w-full"></span>
                </div>
              </div>
            </div>
            <!-- After the placeholder: sr-only is absolute, so the parent's space-y gap stays as it was. -->
            <p class="sr-only" role="status">Loading tables…</p>
            </template>

            <template v-else>
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-5">
              <div class="sm:col-span-2">
                <label for="add-table-number" class="staff-label">Table Number <span class="text-red-500">*</span></label>
                <div class="relative mt-1.5">
                  <span class="material-symbols-outlined absolute left-4 top-1/2 -translate-y-1/2 text-gray-400 text-[20px] pointer-events-none">table_restaurant</span>
                  <input
                    id="add-table-number"
                    v-model="form.name"
                    type="number"
                    placeholder="Enter table number"
                    class="staff-input pl-11 font-medium"
                    :class="errors.name ? 'border-red-300 focus:border-red-500 focus:ring-red-500/20' : ''"
                    @keydown="e => ['-', 'e', 'E', '+', '.'].includes(e.key) && e.preventDefault()"
                    @input="handleNumberInput"
                  />
                </div>
                <p v-if="errors.name" class="text-xs text-red-500 mt-1.5">{{ errors.name }}</p>
              </div>

              <div>
                <label for="add-table-seats" class="staff-label">Seats Capacity <span class="text-red-500">*</span></label>
                <div class="relative mt-1.5">
                  <span class="material-symbols-outlined absolute left-4 top-1/2 -translate-y-1/2 text-gray-400 text-[20px] pointer-events-none">group</span>
                  <input
                    id="add-table-seats"
                    v-model="form.seats"
                    type="number"
                    min="1"
                    step="1"
                    placeholder="Enter seats capacity"
                    class="staff-input pl-11 font-medium"
                    :class="errors.seats ? 'border-red-300 focus:border-red-500 focus:ring-red-500/20' : ''"
                    @keydown="e => ['-', 'e', 'E', '+', '.'].includes(e.key) && e.preventDefault()"
                    @input="handleSeatInput" />
                </div>
                <p v-if="errors.seats" class="text-xs text-red-500 mt-1.5">{{ errors.seats }}</p>
              </div>

              <div>
                <label for="add-table-location" class="staff-label">Location / Zone</label>
                <div class="relative mt-1.5">
                  <span class="material-symbols-outlined absolute left-4 top-1/2 -translate-y-1/2 text-gray-400 text-[20px] pointer-events-none">map</span>
                  <input id="add-table-location" v-model="form.location" placeholder="Enter table location" class="staff-input pl-11 font-medium" />
                </div>
              </div>
            </div>

            <div class="rounded-2xl bg-gray-50 p-5 space-y-4">
              <h3 class="text-sm font-bold text-gray-900">QR Preview</h3>

              <div class="flex justify-center">
                <img
                  v-if="qrPreview"
                  :src="qrPreview"
                  alt="Table QR code"
                  class="w-40 h-40 rounded-xl bg-white shadow-sm"
                />
                <div v-else class="text-sm text-gray-400">
                  QR will generate after clicking Create
                </div>
              </div>
            </div>
            </template>
          </div>

          <div class="flex justify-end gap-3 border-t border-gray-100 px-6 py-4">
            <button
              @click="closeModal"
              :disabled="loading"
              class="staff-btn-ghost"
            >
              Cancel
            </button>

            <button
              @click="saveTable"
              :disabled="loading"
              class="staff-btn disabled:cursor-not-allowed"
            >
              <svg v-if="loading" class="animate-spin h-4 w-4 text-white" viewBox="0 0 24 24">
                <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
                <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
              </svg>
              <span v-else class="material-symbols-outlined text-[18px]">add</span>
              <span>{{ loading ? 'Saving...' : 'Create Table' }}</span>
            </button>
          </div>

        </div>
      </Transition>
    </div>
  </Teleport>
</template>