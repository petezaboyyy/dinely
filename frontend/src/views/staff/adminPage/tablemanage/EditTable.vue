<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { toastError } from '@/services/notify'
import { useRouter, useRoute } from 'vue-router'
import api from '@/services/api.js'
import { useCacheStore } from '@/stores/cache'
import { tableQrUrl } from '@/services/qr'

onMounted(() => { document.body.style.overflow = 'hidden' })
onUnmounted(() => { document.body.style.overflow = '' })

const router = useRouter()
const cache = useCacheStore()
const route = useRoute()

const form = ref({
  number: '',
  seats: 1,
  location: '',
})

const errors = ref({})
const loading = ref(false)
const saving = ref(false)
const qrPreview = ref(null)
const tableId = route.params.id
const locationOptions = ref([])
const originalNumber = ref(null)
const allTables = ref([])

const closeModal = () => {
  router.back()
}

const generateQRUrl = () => tableQrUrl(tableId, 250)

const fetchTableData = async () => {
  try {
    loading.value = true
    const res = await api.get(`/table/${tableId}`)
    const data = res.data
    
    form.value = {
      number: data.number,
      seats: data.number_of_seats || 1,
      location: data.location
    }
    
    originalNumber.value = data.number

    qrPreview.value = generateQRUrl()
  } catch (err) {
    console.error('Fetch Error:', err)
    toastError('Table not found')
    router.back()
  } finally {
    loading.value = false
  }
}
const fetchLocations = async () => {
  try {
    const res = await api.get('/table/all')
    allTables.value = res.data
    const locations = res.data
      .map(t => t.location)
      .filter(loc => loc && loc.trim() !== '')
    locationOptions.value = [...new Set(locations)]
  } catch (err) {
    console.error('Failed to fetch locations:', err)
  }
}

onMounted(() => {
  fetchTableData()
  fetchLocations()
})

const handleSeatInput = () => {
  if (!form.value.seats || form.value.seats < 1) {
    form.value.seats = 1
  }
  errors.value.seats = ''
}

const handleNumberInput = () => {
  if (form.value.number !== '' && form.value.number < 0) {
    form.value.number = '' 
  }
  errors.value.name = ''
}

const validateForm = () => {
  errors.value = {}
  let isValid = true

  const currentNum = parseInt(form.value.number)

  if (!String(form.value.number).trim()) {
    errors.value.name = 'Please enter table number'
    isValid = false
  } else if (currentNum !== originalNumber.value) {
    const isDuplicate = allTables.value.some(t => t.number === currentNum)
    if (isDuplicate) {
      errors.value.name = `Table number ${currentNum} already exists!`
      isValid = false
    }
  }

  if (!form.value.seats || form.value.seats < 1) {
      errors.value.seats = 'Seats must be at least 1'
      isValid = false
  }

  return isValid
}

const updateTable = async () => {
  if (!validateForm()) return
  saving.value = true

  try {
    const payload = {
      number: parseInt(form.value.number),
      number_of_seats: parseInt(form.value.seats),
      location: form.value.location
    }
    await api.patch(`/table/${tableId}`, payload)
    cache.invalidate('tables')
    router.push({ name: 'staff-tables' })
  } catch (err) {
    console.error(err)
   toastError(err.response?.data?.detail || 'CSRF Token missing - Please login via HTTPS')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <div v-if="loading || saving" class="fixed inset-0 z-[60] cursor-wait"></div>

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
              <h3 class="text-2xl font-bold text-gray-900">Edit Table Details</h3>
              <p class="staff-subtitle mt-1">Modify table information and seating capacity</p>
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

            <template v-if="loading">
            <div aria-hidden="true" data-skeleton="edit-table" class="space-y-6">
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-5">
                <div class="sm:col-span-2">
                  <span class="staff-label">Table Number <span class="text-red-500">*</span></span>
                  <span data-skeleton-field class="skeleton-block mt-1.5 h-[46px] rounded-xl"></span>
                </div>
                <div>
                  <span class="staff-label">Seats Capacity <span class="text-red-500">*</span></span>
                  <span data-skeleton-field class="skeleton-block mt-1.5 h-[46px] rounded-xl"></span>
                </div>
                <div>
                  <span class="staff-label">Location / Zone</span>
                  <span data-skeleton-field class="skeleton-block mt-1.5 h-[46px] rounded-xl"></span>
                </div>
              </div>

              <div class="space-y-3">
                <h3 class="text-sm font-bold text-gray-900">Active QR Code</h3>
                <div class="bg-gray-50 rounded-2xl p-5 flex items-center justify-center text-center">
                  <div class="flex flex-col items-center gap-3 py-2">
                    <span class="skeleton-block w-40 h-40 rounded-xl"></span>
                    <div class="h-4 mt-1 flex items-center">
                      <span class="skeleton-line h-3 w-56"></span>
                    </div>
                  </div>
                </div>
              </div>
            </div>
            <p class="sr-only" role="status">Loading table details…</p>
            </template>

            <template v-else>
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-5">

              <div class="sm:col-span-2">
                <label for="edit-table-number" class="staff-label">Table Number <span class="text-red-500">*</span></label>
                <div class="relative mt-1.5">
                  <span class="material-symbols-outlined absolute left-4 top-1/2 -translate-y-1/2 text-gray-400 text-[20px] pointer-events-none">table_restaurant</span>
                  <input
                    id="edit-table-number"
                    v-model="form.number"
                    type="number"
                    class="staff-input pl-11 font-medium"
                    :class="errors.name ? 'border-red-300 focus:border-red-500 focus:ring-red-500/20' : ''"
                    @input="handleNumberInput"
                    @keydown="e => ['-', 'e', 'E', '+', '.'].includes(e.key) && e.preventDefault()"
                  />
                </div>
                <p v-if="errors.name" class="text-xs text-red-500 mt-1.5">{{ errors.name }}</p>
              </div>

              <div>
                <label for="edit-table-seats" class="staff-label">
                  Seats Capacity <span class="text-red-500">*</span>
                </label>
                <div class="relative mt-1.5">
                  <span class="material-symbols-outlined absolute left-4 top-1/2 -translate-y-1/2 text-gray-400 text-[20px] pointer-events-none">group</span>
                  <input
                    id="edit-table-seats"
                    v-model.number="form.seats"
                    type="number"
                    min="1"
                    class="staff-input pl-11 font-medium"
                    :class="errors.seats ? 'border-red-300 focus:border-red-500 focus:ring-red-500/20' : ''"
                    @input="handleSeatInput"
                  />
                </div>
                <p v-if="errors.seats" class="text-xs text-red-500 mt-1.5">{{ errors.seats }}</p>
              </div>

              <div>
                <label for="edit-table-location" class="staff-label">Location / Zone</label>
                <div class="relative mt-1.5">
                  <span class="material-symbols-outlined absolute left-4 top-1/2 -translate-y-1/2 text-gray-400 text-[20px] pointer-events-none">map</span>
                  <input
                    id="edit-table-location"
                    v-model="form.location"
                    list="locationList"
                    class="staff-input pl-11 font-medium"
                  />
                  <datalist id="locationList">
                    <option v-for="loc in locationOptions" :key="loc" :value="loc" />
                  </datalist>
                </div>
              </div>

            </div>

            <div class="space-y-3">
              <div class="flex justify-between items-center">
                <h3 class="text-sm font-bold text-gray-900">
                  Active QR Code
                </h3>
              </div>

              <div class="bg-gray-50 rounded-2xl p-5 flex items-center justify-center text-center">
                <div class="flex flex-col items-center gap-3 py-2">
                    <div v-if="qrPreview" class="w-40 h-40 bg-white rounded-xl shadow-sm flex items-center justify-center overflow-hidden">
                      <img :src="qrPreview" alt="QR Code" class="w-full h-full object-contain" />
                    </div>
                    <div>
                      <p class="text-xs text-gray-500 mt-1">This QR is linked to this specific table.</p>
                    </div>
                </div>
              </div>
            </div>
            </template>

          </div>

          <div class="flex justify-end gap-3 border-t border-gray-100 px-6 py-4 z-10">
            <button
              @click="closeModal"
              :disabled="loading"
              class="staff-btn-ghost"
            >
              Cancel
            </button>

            <button
              @click="updateTable"
              :disabled="loading || saving"
              class="staff-btn disabled:cursor-not-allowed"
            >
              <svg v-if="saving" class="animate-spin h-4 w-4 text-white" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
                <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
              </svg>
              <span v-else class="material-symbols-outlined text-[18px]">save</span>
              <span>{{ saving ? 'Saving...' : loading ? 'Loading...' : 'Save Changes' }}</span>
            </button>
          </div>

        </div>
      </Transition>
    </div>
  </Teleport>
</template>