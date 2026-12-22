<script setup>
import { ref, onMounted } from 'vue'
import { toastError, toastSuccess } from '@/services/notify'
import api from '@/services/api'
import { useCacheStore } from '@/stores/cache'

const cache = useCacheStore()
const loading = ref(true)
const saving = ref(false)
const isEditing = ref(false)
const restaurantId = ref(null)
const imageUploading = ref(false)
const imageTab = ref('file')
const fileInput = ref(null)

const formData = ref({
  name: '',
  currency_symbol: '฿',
  open_time: '',
  close_time: '',
  service_charge_pct: 0,
  tax_pct: 0,
  background_image_url: ''
})

const originalData = ref({})

// Loading placeholder: the four sections of the settings card, with the
// labels of the fields each one shows once loaded.
const skeletonSections = [
  { icon: 'storefront', title: 'General Information', fields: ['Restaurant Name', 'Currency Symbol'], required: 'Restaurant Name' },
  { icon: 'schedule', title: 'Operating Hours', fields: ['Open Time', 'Close Time'], pair: true },
  { icon: 'request_quote', title: 'Financial Setup', fields: ['Service Charge (%)', 'VAT / Tax (%)'], pair: true },
  { icon: 'wallpaper', title: 'Appearance', fields: ['Background Image'], preview: true },
]

const applySettingsData = (data) => {
  restaurantId.value = data.id
  formData.value = { ...data }
  originalData.value = { ...data }
}

const fetchSettingsFromApi = async () => {
  try {
    const res = await api.get('/restaurant_setting/all')
    if (res.data && res.data.length > 0) {
      const data = res.data[0]
      applySettingsData(data)
      cache.set('settings', data)
    }
  } catch (err) {
    console.error("Fetch Error:", err)
    if (err.response?.status !== 404) toastError("Failed to load settings")
  }
}

const fetchSettings = async (force = false) => {
  const cached = cache.get('settings')
  if (!force && cached) {
    applySettingsData(cached)
    loading.value = false
    if (!cache.isFresh('settings')) fetchSettingsFromApi()
    return
  }
  loading.value = true
  await fetchSettingsFromApi()
  loading.value = false
}

const toggleEdit = () => {
  if (isEditing.value) {
    formData.value = { ...originalData.value }
  }
  isEditing.value = !isEditing.value
}

const saveSettings = async () => {
  if (!validateSettings()) return

  try {
    saving.value = true
    const payload = {
      name: formData.value.name.trim(),
      currency_symbol: formData.value.currency_symbol || '฿',
      open_time: formData.value.open_time || null,
      close_time: formData.value.close_time || null,
      service_charge_pct: Number(formData.value.service_charge_pct),
      tax_pct: Number(formData.value.tax_pct),
      background_image_url: formData.value.background_image_url || null
    }

    if (restaurantId.value) {
      await api.patch(`/restaurant_setting/${restaurantId.value}`, payload)
    } else {
      const res = await api.post('/restaurant_setting/create', payload)
      restaurantId.value = res.data.id
    }
    
    toastSuccess("Settings saved successfully!")
    originalData.value = { ...formData.value }
    cache.set('settings', { ...formData.value, id: restaurantId.value })
    cache.invalidate('currencySymbol', 'customerSettings')
    isEditing.value = false
  } catch (err) {
    console.error("Save Error:", err)
    toastError(err.response?.data?.detail || "Failed to save settings")
  } finally {
    saving.value = false
  }
}

const validateSettings = () => {
  if (!formData.value.name || !formData.value.name.trim()) {
    toastError("Restaurant Name is required")
    return false
  }

  if (formData.value.open_time && formData.value.close_time) {
    const [openH, openM] = formData.value.open_time.split(':').map(Number)
    const [closeH, closeM] = formData.value.close_time.split(':').map(Number)
    
    const openTotalMinutes = openH * 60 + openM
    const closeTotalMinutes = closeH * 60 + closeM

    if (closeTotalMinutes <= openTotalMinutes) {
      toastError("Close Time must be later than Open Time")
      return false
    }
  }

  const sc = Number(formData.value.service_charge_pct)
  if (isNaN(sc) || sc < 0 || sc > 100) {
    toastError("Service Charge must be between 0 and 100%")
    return false
  }

  const tax = Number(formData.value.tax_pct)
  if (isNaN(tax) || tax < 0 || tax > 100) {
    toastError("Tax must be between 0 and 100%")
    return false
  }

  return true 
}

const switchImageTab = (tab) => {
  if (tab === imageTab.value) return
  formData.value.background_image_url = ''
  imageTab.value = tab
}

const handleImageUpload = async (e) => {
  const file = e.target.files[0]
  if (!file) return

  if (!file.type.startsWith('image/')) {
    toastError('Please upload image files only')
    return
  }

  // The backend takes up to 5MB, but a Vercel function refuses request bodies
  // over 4.5MB, so 4MB is what reliably uploads in production.
  if (file.size > 4 * 1024 * 1024) {
    toastError('Image size must not exceed 4MB')
    return
  }

  formData.value.background_image_url = URL.createObjectURL(file)
  imageUploading.value = true

  try {
    const fd = new FormData()
    fd.append('file', file)
    const res = await api.post('/menu_item/upload_image', fd)
    formData.value.background_image_url = res.data.image_url
  } catch (err) {
    toastError('Failed to upload image')
    formData.value.background_image_url = originalData.value.background_image_url || ''
  } finally {
    imageUploading.value = false
    if (fileInput.value) fileInput.value.value = ''
  }
}

onMounted(fetchSettings)
</script>

<template>
  <main class="staff-page p-4 md:p-8">

    <div class="mb-6 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
      <div>
        <h2 class="staff-title">Store Settings</h2>
        <p class="staff-subtitle mt-1">Manage your restaurant's details and configurations</p>
      </div>

      <div class="flex flex-wrap gap-3">
        <button
          @click="toggleEdit"
          :disabled="saving"
          class="staff-btn-ghost"
          :class="isEditing ? 'text-gray-600' : 'text-staff-primary'"
        >
          <span class="material-symbols-outlined text-[20px]">{{ isEditing ? 'close' : 'edit' }}</span>
          {{ isEditing ? 'Cancel' : 'Edit Settings' }}
        </button>

        <button
          v-if="isEditing"
          @click="saveSettings"
          :disabled="saving || imageUploading"
          class="staff-btn"
        >
          <span v-if="saving" class="material-symbols-outlined animate-spin text-[18px]">progress_activity</span>
          <span v-else class="material-symbols-outlined text-[20px]">save</span>
          {{ saving ? 'Saving...' : 'Save Changes' }}
        </button>
      </div>
    </div>

    <template v-if="loading">
      <p class="sr-only" role="status">Loading settings…</p>
      <!-- Same merged card and section grid as the loaded form: headings stay
           real, each input becomes a bar of the input's height (46px). -->
      <div aria-hidden="true" data-skeleton="settings" class="staff-card divide-y divide-gray-100 transition-opacity" :class="{'opacity-80': !isEditing}">
        <section v-for="sec in skeletonSections" :key="sec.title" class="p-5 sm:p-6 grid grid-cols-1 lg:grid-cols-[240px_1fr] gap-4 lg:gap-8" data-skeleton-item="section">
          <div class="flex items-center gap-3 self-start">
            <div class="w-10 h-10 shrink-0 rounded-full bg-orange-50 text-staff-primary flex items-center justify-center">
              <span class="material-symbols-outlined text-[20px]">{{ sec.icon }}</span>
            </div>
            <h3 class="text-lg font-bold text-gray-900">{{ sec.title }}</h3>
          </div>
          <div :class="sec.pair ? 'grid grid-cols-1 sm:grid-cols-2 gap-4' : 'space-y-4'">
            <div v-for="label in sec.fields" :key="label">
              <span class="staff-label block mb-1.5">{{ label }} <span v-if="label === sec.required" class="text-red-500">*</span></span>
              <span class="skeleton-block h-[46px] rounded-xl" data-skeleton-item="input"></span>
            </div>
            <span v-if="sec.preview" class="skeleton-block h-44 w-full rounded-2xl" data-skeleton-item="preview"></span>
          </div>
        </section>
      </div>
    </template>

    <div v-else class="staff-card divide-y divide-gray-100 transition-opacity" :class="{'opacity-80': !isEditing}">

      <section class="p-5 sm:p-6 grid grid-cols-1 lg:grid-cols-[240px_1fr] gap-4 lg:gap-8">
        <div class="flex items-center gap-3 self-start">
          <div class="w-10 h-10 shrink-0 rounded-full bg-orange-50 text-staff-primary flex items-center justify-center">
            <span class="material-symbols-outlined text-[20px]">storefront</span>
          </div>
          <h3 class="text-lg font-bold text-gray-900">General Information</h3>
        </div>
        <div class="space-y-4">
          <div>
            <label for="setting-name" class="staff-label block mb-1.5">Restaurant Name <span class="text-red-500">*</span></label>
            <input id="setting-name" type="text" v-model="formData.name" :disabled="!isEditing"
              class="staff-input disabled:bg-gray-50 disabled:border-transparent disabled:text-gray-500 disabled:cursor-not-allowed" />
          </div>
          <div>
            <label for="setting-currency" class="staff-label block mb-1.5">Currency Symbol</label>
            <input id="setting-currency" type="text" v-model="formData.currency_symbol" :disabled="!isEditing"
              class="staff-input disabled:bg-gray-50 disabled:border-transparent disabled:text-gray-500 disabled:cursor-not-allowed" />
          </div>
        </div>
      </section>

      <section class="p-5 sm:p-6 grid grid-cols-1 lg:grid-cols-[240px_1fr] gap-4 lg:gap-8">
        <div class="flex items-center gap-3 self-start">
          <div class="w-10 h-10 shrink-0 rounded-full bg-orange-50 text-staff-primary flex items-center justify-center">
            <span class="material-symbols-outlined text-[20px]">schedule</span>
          </div>
          <h3 class="text-lg font-bold text-gray-900">Operating Hours</h3>
        </div>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label for="setting-open" class="staff-label block mb-1.5">Open Time</label>
            <input id="setting-open" type="time" v-model="formData.open_time" :disabled="!isEditing"
              class="staff-input disabled:bg-gray-50 disabled:border-transparent disabled:text-gray-500 disabled:cursor-not-allowed" />
          </div>
          <div>
            <label for="setting-close" class="staff-label block mb-1.5">Close Time</label>
            <input id="setting-close" type="time" v-model="formData.close_time" :disabled="!isEditing"
              class="staff-input disabled:bg-gray-50 disabled:border-transparent disabled:text-gray-500 disabled:cursor-not-allowed" />
          </div>
        </div>
      </section>

      <section class="p-5 sm:p-6 grid grid-cols-1 lg:grid-cols-[240px_1fr] gap-4 lg:gap-8">
        <div class="flex items-center gap-3 self-start">
          <div class="w-10 h-10 shrink-0 rounded-full bg-orange-50 text-staff-primary flex items-center justify-center">
            <span class="material-symbols-outlined text-[20px]">request_quote</span>
          </div>
          <h3 class="text-lg font-bold text-gray-900">Financial Setup</h3>
        </div>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label for="setting-service" class="staff-label block mb-1.5">Service Charge (%)</label>
            <div class="relative">
              <input id="setting-service" type="number" v-model="formData.service_charge_pct" :disabled="!isEditing"
                class="staff-input pr-10 disabled:bg-gray-50 disabled:border-transparent disabled:text-gray-500 disabled:cursor-not-allowed" />
              <span class="absolute right-4 top-1/2 -translate-y-1/2 text-gray-400 font-semibold text-xs">%</span>
            </div>
          </div>
          <div>
            <label for="setting-tax" class="staff-label block mb-1.5">VAT / Tax (%)</label>
            <div class="relative">
              <input id="setting-tax" type="number" v-model="formData.tax_pct" :disabled="!isEditing"
                class="staff-input pr-10 disabled:bg-gray-50 disabled:border-transparent disabled:text-gray-500 disabled:cursor-not-allowed" />
              <span class="absolute right-4 top-1/2 -translate-y-1/2 text-gray-400 font-semibold text-xs">%</span>
            </div>
          </div>
        </div>
      </section>

      <section class="p-5 sm:p-6 grid grid-cols-1 lg:grid-cols-[240px_1fr] gap-4 lg:gap-8">
        <div class="flex items-center gap-3 self-start">
          <div class="w-10 h-10 shrink-0 rounded-full bg-orange-50 text-staff-primary flex items-center justify-center">
            <span class="material-symbols-outlined text-[20px]">wallpaper</span>
          </div>
          <h3 class="text-lg font-bold text-gray-900">Appearance</h3>
        </div>
        <div class="space-y-4">
          <div>
            <span class="staff-label block mb-1.5">Background Image</span>

            <div v-if="isEditing" class="space-y-3">
              <div class="flex gap-1 rounded-full bg-gray-100 p-1 text-sm font-medium">
                <button v-for="tab in [{ key: 'file', label: 'Upload', icon: 'upload' }, { key: 'url', label: 'URL', icon: 'link' }]"
                  :key="tab.key" type="button" @click="switchImageTab(tab.key)"
                  :class="imageTab === tab.key ? 'bg-staff-primary text-white shadow-md shadow-staff-primary/30' : 'text-gray-500 hover:text-gray-700 hover:bg-white'"
                  class="flex flex-1 items-center justify-center gap-1.5 rounded-full px-3 py-1.5 transition-all active:scale-95">
                  <span class="material-symbols-outlined" style="font-size:16px">{{ tab.icon }}</span>
                  {{ tab.label }}
                </button>
              </div>

              <div v-if="imageTab === 'file'">
                <input type="file" class="hidden" ref="fileInput" accept="image/png,image/jpeg,image/webp,image/gif" @change="handleImageUpload" />
                <button type="button" @click="fileInput.click()" :disabled="imageUploading"
                  class="staff-btn-ghost">
                  <span v-if="imageUploading" class="animate-spin size-4 border-2 border-staff-primary border-t-transparent rounded-full"></span>
                  <span v-else class="material-symbols-outlined text-[18px] text-staff-primary">add_photo_alternate</span>
                  {{ imageUploading ? 'Uploading...' : 'Upload New Image' }}
                </button>
                <p class="text-xs text-gray-500 mt-2">JPG, PNG, WEBP or GIF. Max size of 4MB.</p>
              </div>

              <div v-if="imageTab === 'url'">
                <input type="text" v-model="formData.background_image_url" placeholder="https://example.com/image.jpg"
                  aria-label="Background image URL"
                  class="staff-input" />
              </div>
            </div>

            <div v-else>
              <input type="text" :value="formData.background_image_url" disabled
                aria-label="Background image URL"
                class="staff-input disabled:bg-gray-50 disabled:border-transparent disabled:text-gray-500 disabled:cursor-not-allowed" />
            </div>
          </div>

          <div class="h-44 w-full rounded-2xl bg-gray-100 border border-gray-100 overflow-hidden relative flex items-center justify-center">
            <img v-if="formData.background_image_url" :src="formData.background_image_url" alt="Background image preview" class="w-full h-full object-cover">
            <div v-else class="flex flex-col items-center gap-1 text-gray-400">
              <span class="material-symbols-outlined text-4xl">image</span>
              <span class="text-xs">No Image Preview</span>
            </div>
          </div>
        </div>
      </section>

    </div>
  </main>
</template>
