<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { toastError } from '@/services/notify'
import { useRouter } from 'vue-router'
import api from '@/services/api.js'
import { useCacheStore } from '@/stores/cache'
import SelectMenu from '@/components/SelectMenu.vue'

onMounted(() => { document.body.style.overflow = 'hidden' })
onUnmounted(() => { document.body.style.overflow = '' })

const router = useRouter()
const cache = useCacheStore()

const form = ref({
  name: '',
  category: '',
  price: 0,
  inStock: true,
  quantity: 1,
  description: '',
  image: '',
  add_ons: {}
})

const errors = ref({})
const loading = ref(false)
const imageUploading = ref(false)

/* CATEGORY */
const categoryObjects = ref([])
const categories = computed(() => categoryObjects.value.map(c => c.name).filter(n => n !== 'Recommend'))
const newCategory = ref('')
const showNewCategoryInput = ref(false)

const newAddon = ref({ name: '', price: 0 })
const showAddonInput = ref(false)
const initialLoading = ref(true)

const fetchCategories = async () => {
  try {
    const res = await api.get('/category/all')
    categoryObjects.value = res.data
  } catch (err) {
    console.error('Failed to fetch categories', err)
  } finally {
    initialLoading.value = false
  }
}

onMounted(() => {
  fetchCategories()
})

const addCategory = async () => {
  const value = newCategory.value.trim()
  if (!value) return

  if (value.toLowerCase() === 'recommend') {
    errors.value.category = '"Recommend" is a reserved category name'
    return
  }

  const exists = categoryObjects.value.some(
    c => c.name.toLowerCase() === value.toLowerCase()
  )

  if (exists) {
    form.value.category = value
    newCategory.value = ''
    showNewCategoryInput.value = false
    return
  }

  try {
    const res = await api.post('/category/create', { name: value })
    categoryObjects.value.push(res.data)
    form.value.category = value
    newCategory.value = ''
    showNewCategoryInput.value = false
    errors.value.category = ''
  } catch (err) {
    errors.value.category = err.response?.data?.detail || 'Failed to create category'
  }
}

/* IMAGE UPLOAD */
const fileInput = ref(null)
const imageTab = ref('file')
const imageUrlInput = ref('')

const switchImageTab = (tab) => {
  if (tab === imageTab.value) return
  form.value.image = ''
  imageUrlInput.value = ''
  errors.value.image = ''
  imageTab.value = tab
}

const applyImageUrl = () => {
  const url = imageUrlInput.value.trim()
  if (!url) { errors.value.image = 'Please enter an image URL'; return }
  errors.value.image = ''
  form.value.image = url
  imageUrlInput.value = ''
}

const handleImageUpload = async (e) => {
  const file = e.target.files[0]
  if (!file) return

  if (!file.type.startsWith('image/')) {
    errors.value.image = 'Please upload image files only'
    return
  }

  // The backend takes up to 5MB, but a Vercel function refuses request bodies
  // over 4.5MB, so 4MB is what reliably uploads in production.
  if (file.size > 4 * 1024 * 1024) {
    errors.value.image = 'Image size must not exceed 4MB'
    return
  }

  errors.value.image = ''
  form.value.image = URL.createObjectURL(file)
  imageUploading.value = true

  try {
    const formData = new FormData()
    formData.append('file', file)
    const res = await api.post('/menu_item/upload_image', formData)

    form.value.image = res.data.image_url
    
  } catch (err) {
    errors.value.image = 'Failed to upload image'
    form.value.image = ''
  } finally {
    imageUploading.value = false
  }
}

/* TEMP ADDON */
const addTempAddon = () => {
  const name = newAddon.value.name.trim()
  if (!name) return

  form.value.add_ons = {
    ...form.value.add_ons,
    [name]: String(newAddon.value.price)
  }

  newAddon.value = { name: '', price: 0 }
}

const removeTempAddon = (name) => {
  const temp = { ...form.value.add_ons }
  delete temp[name]
  form.value.add_ons = temp
}

const closeModal = () => {
  router.back()
}

/* VALIDATE */
const validateForm = () => {
  errors.value = {}
  let isValid = true

  if (!form.value.name.trim()) {
    errors.value.name = 'Please enter item name'
    isValid = false
  }

  if (!form.value.category) {
    errors.value.category = 'Please select a category'
    isValid = false
  }

  if (form.value.price < 0) {
    errors.value.price = 'Price cannot be negative'
    isValid = false
  }

  if (form.value.inStock && form.value.quantity < 0) {
    errors.value.quantity = 'Quantity cannot be negative'
    isValid = false
  }

  return isValid
}

/* SAVE NEW */
const saveChanges = async () => {
  if (!validateForm()) return

  loading.value = true

  try {
    const catObj = categoryObjects.value.find(
      c => c.name === form.value.category
    )

    const cleanAddons = {}
    for (const key in form.value.add_ons) {
      cleanAddons[key] = String(form.value.add_ons[key])
    }

    const payload = {
      name: form.value.name,
      description: form.value.description,
      price: form.value.price,
      category_id: catObj?.id,
      image_url: form.value.image || null,
      add_ons: cleanAddons,
      available: true,
      stock_enabled: form.value.inStock,
      stock_quantity: form.value.quantity
    }
    // console.log("clean_addons", cleanAddons)
    // console.log("category", catObj)
    // console.log("addons", form.value.add_ons)
    // console.log("payload", payload)
    // console.log("FINAL PAYLOAD GOING TO BACKEND:", JSON.stringify(payload, null, 2));
    const res = await api.post('/menu_item/create', payload)
    console.log("SUCCESS", res.data)
    cache.invalidate('menuItems', 'categories', 'categoriesRaw', 'customerMenus', 'customerCategories')
    router.push({ name: 'staff-menu' })

  } catch (err) {
    console.error(err)
    console.log("FULL ERROR", err)
    console.log("SERVER", err.response)
    console.log("DETAIL", err.response?.data)
    toastError(err.response?.data?.detail || 'An error occurred while saving data')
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
        <div class="absolute inset-0 bg-gray-900/60 backdrop-blur-sm transition-opacity" @click="!loading && closeModal()"></div>
      </Transition>

      <Transition name="zoom" appear>
        <div class="staff-modal relative w-full max-w-2xl overflow-hidden flex flex-col max-h-full">

          <div class="flex items-center justify-between border-b border-gray-100 px-6 py-5 bg-white z-10">
            <h3 class="text-xl font-bold text-gray-900">Add New Menu Item</h3>
            <button
              @click="closeModal"
              :disabled="loading"
              aria-label="Close"
              class="w-10 h-10 rounded-full bg-gray-100 flex items-center justify-center text-gray-500 hover:bg-gray-200 hover:text-gray-700 transition active:scale-90 disabled:opacity-50"
            >
              <span class="material-symbols-outlined">close</span>
            </button>
          </div>

          <div class="px-6 py-6 overflow-y-auto space-y-6 flex-1 custom-scrollbar">

            <template v-if="initialLoading">
            <!-- Form placeholders: same sections and spacing as the loaded form, labels kept as text. -->
            <div class="space-y-6" aria-hidden="true" data-skeleton="add-form">
              <div>
                <p class="staff-label">Item Image</p>
                <div class="flex items-center gap-5 mt-2">
                  <div class="h-24 w-24 shrink-0 overflow-hidden rounded-2xl">
                    <span class="skeleton-block"></span>
                  </div>
                  <div class="flex-1 min-w-0 space-y-2">
                    <span class="skeleton-line h-8 w-full"></span>
                    <span class="skeleton-line h-9 w-40"></span>
                    <span class="skeleton-line w-48 max-w-full"></span>
                  </div>
                </div>
              </div>

              <div class="grid grid-cols-1 sm:grid-cols-2 gap-6">
                <div class="sm:col-span-2" data-skeleton-field>
                  <p class="staff-label">Item Name</p>
                  <div class="mt-1.5 h-[46px] rounded-xl overflow-hidden"><span class="skeleton-block"></span></div>
                </div>
                <div data-skeleton-field>
                  <p class="staff-label">Category</p>
                  <div class="mt-1.5 h-[46px] rounded-xl overflow-hidden"><span class="skeleton-block"></span></div>
                  <span class="skeleton-line mt-2 w-28"></span>
                </div>
                <div data-skeleton-field>
                  <p class="staff-label">Price</p>
                  <div class="mt-1.5 h-[46px] rounded-xl overflow-hidden"><span class="skeleton-block"></span></div>
                </div>
              </div>

              <div class="rounded-2xl border border-gray-100 bg-gray-50 p-5 space-y-4">
                <div class="flex items-center justify-between gap-3">
                  <div>
                    <p class="text-sm font-bold text-gray-900">Add-ons</p>
                    <p class="text-xs text-gray-500 mt-0.5">Manage existing or add new options</p>
                  </div>
                  <span class="skeleton-line h-7 w-28 shrink-0"></span>
                </div>
              </div>

              <div class="rounded-2xl border border-gray-100 bg-gray-50 p-5 space-y-4">
                <div class="flex items-center justify-between gap-3">
                  <div>
                    <p class="text-sm font-bold text-gray-900">Inventory Tracking</p>
                    <p class="text-xs text-gray-500 mt-0.5">Manage stock availability for this item</p>
                  </div>
                  <span class="block h-6 w-11 shrink-0 rounded-full overflow-hidden"><span class="skeleton-block"></span></span>
                </div>
              </div>

              <div data-skeleton-field>
                <p class="staff-label">Description</p>
                <div class="mt-1.5 h-[86px] rounded-xl overflow-hidden"><span class="skeleton-block"></span></div>
              </div>
            </div>
            <!-- After the placeholder: sr-only is absolute, so the parent's space-y gap stays as it was. -->
            <p class="sr-only" role="status">Loading categories…</p>
            </template>

            <template v-else>

            <div>
              <label class="staff-label">Item Image</label>
              <div class="flex items-center gap-5 mt-2">
                <div class="h-24 w-24 shrink-0 overflow-hidden rounded-2xl border border-gray-100 bg-gray-100 shadow-sm relative group">
                  <img :src="form.image || 'https://placehold.co/150'" class="h-full w-full object-cover" alt="Item Preview" />
                  <div class="absolute inset-0 bg-black/40 opacity-0 group-hover:opacity-100 flex items-center justify-center transition-opacity cursor-pointer" @click="fileInput.click()">
                    <span class="material-symbols-outlined text-white">edit</span>
                  </div>
                </div>

              <div class="flex-1 min-w-0 space-y-2">
                <!-- Tab bar -->
                <div class="flex gap-1 rounded-full bg-gray-100 p-1 text-xs font-semibold">
                  <button v-for="tab in [{ key: 'file', label: 'Upload', icon: 'upload' }, { key: 'url', label: 'URL', icon: 'link' }]"
                    :key="tab.key" type="button" @click="switchImageTab(tab.key)"
                    :class="imageTab === tab.key ? 'bg-staff-primary text-white shadow-md shadow-staff-primary/30' : 'text-gray-500 hover:text-gray-700'"
                    class="flex flex-1 items-center justify-center gap-1 rounded-full px-3 py-1.5 transition-all active:scale-95">
                    <span class="material-symbols-outlined" style="font-size:14px">{{ tab.icon }}</span>
                    {{ tab.label }}
                  </button>
                </div>

                <!-- Tab: File -->
                <div v-if="imageTab === 'file'">
                  <input type="file" class="hidden" ref="fileInput" accept="image/png,image/jpeg,image/webp,image/gif" @change="handleImageUpload" />
                  <button type="button" @click="fileInput.click()" class="staff-btn-ghost">
                    Upload New Image
                  </button>
                  <p class="text-xs text-gray-500 mt-2">JPG, PNG, WEBP or GIF. Max size of 4MB.</p>
                </div>

                <!-- Tab: URL -->
                <div v-if="imageTab === 'url'" class="space-y-2">
                  <input v-model="imageUrlInput" type="url" placeholder="https://example.com/image.jpg"
                    @keyup.enter="applyImageUrl"
                    class="staff-input py-2 text-xs" />
                  <button type="button" @click="applyImageUrl"
                    class="staff-btn px-4 py-2 text-xs">
                    Apply
                  </button>
                </div>

              </div>
              </div>
            </div>

            <div class="grid grid-cols-1 sm:grid-cols-2 gap-6">
              <div class="sm:col-span-2">
                <label class="staff-label">Item Name <span class="text-red-500">*</span></label>
                <input v-model="form.name" type="text" placeholder="e.g. Classic Cheeseburger"
                  class="staff-input mt-1.5"
                  :class="errors.name ? 'border-red-300 focus:border-red-500 focus:ring-red-500/20' : ''"
                  @input="errors.name = ''" />
                <p v-if="errors.name" class="text-xs text-red-500 mt-1.5">{{ errors.name }}</p>
              </div>

              <div>
                <label class="staff-label">Category <span class="text-red-500">*</span></label>
                <SelectMenu
                  v-model="form.category"
                  :options="categories.map(cat => ({ value: cat, label: cat }))"
                  placeholder="Select Category"
                  class="mt-1.5"
                  :button-class="['staff-input',
                    errors.category ? 'border-red-300 focus:border-red-500 focus:ring-red-500/20' : '']"
                  @change="errors.category = ''"
                />
                <p v-if="errors.category" class="text-xs text-red-500 mt-1.5">{{ errors.category }}</p>

                <button type="button" @click="showNewCategoryInput = !showNewCategoryInput" class="text-xs font-semibold text-staff-primary hover:text-staff-dark mt-2 transition-colors">
                  + Add New Category
                </button>

                <Transition name="fade">
                  <div v-if="showNewCategoryInput" class="flex gap-2 mt-2 bg-gray-50 p-2 rounded-2xl border border-gray-100">
                    <input v-model="newCategory" @keyup.enter="addCategory" type="text" placeholder="New category name" class="staff-input flex-1 min-w-0 py-2" />
                    <button type="button" @click="addCategory" class="staff-btn px-4 py-2">Add</button>
                  </div>
                </Transition>
              </div>

              <div>
                <label class="staff-label">Price<span class="text-red-500">*</span></label>
                <input
                    v-model.number="form.price"
                    type="number"
                    min="0"
                    step="1"
                    @input="form.price = Math.max(0, form.price)"
                    class="staff-input mt-1.5"
                    :class="errors.price
                      ? 'border-red-300 focus:border-red-500 focus:ring-red-500/20'
                      : ''"
                  />
                <p v-if="errors.price" class="text-xs text-red-500 mt-1.5">{{ errors.price }}</p>
              </div>
            </div>

            <div class="rounded-2xl border border-gray-100 bg-gray-50 p-5 space-y-4">
                <!-- Header -->
                <div class="flex items-center justify-between gap-3">
                  <div>
                    <h4 class="text-sm font-bold text-gray-900">Add-ons</h4>
                    <p class="text-xs text-gray-500 mt-0.5">
                      Select available options for this item
                    </p>
                  </div>

                  <button
                    type="button"
                    @click="showAddonInput = !showAddonInput"
                    class="shrink-0 text-xs font-bold text-staff-primary bg-orange-100 hover:bg-orange-200 px-4 py-1.5 rounded-full transition active:scale-95"
                  >
                    {{ showAddonInput ? 'Cancel' : '+ New Add-on' }}
                  </button>
                </div>

                <!-- Add form -->
                <div
                  v-if="showAddonInput"
                  class="grid grid-cols-3 gap-2 bg-white p-3 rounded-2xl border border-dashed border-gray-200"
                >
                  <input
                    v-model="newAddon.name"
                    type="text"
                    placeholder="Addon Name"
                    class="staff-input px-3 py-2"
                  />

                  <input
                    v-model.number="newAddon.price"
                    type="number"
                    min="0"
                    @input="newAddon.price = Math.max(0, newAddon.price)"
                    placeholder="Price"
                    class="staff-input px-3 py-2"
                  />

                  <button
                    @click="addTempAddon"
                    type="button"
                    class="staff-btn px-3 py-2"
                  >
                    Add
                  </button>
                </div>

                <!-- Temp addons -->
                <div v-if="Object.keys(form.add_ons).length > 0" class="flex flex-wrap gap-2 mt-4">
                  <div
                    v-for="(price, name) in form.add_ons"
                    :key="name"
                    class="inline-flex items-center gap-1.5 bg-white border border-orange-100 shadow-sm rounded-full pl-4 pr-1.5 py-1.5 text-sm"
                  >
                    <span class="font-medium text-gray-700">
                      {{ name }} <span class="text-staff-primary font-semibold ml-1">(+{{ price }}฿)</span>
                    </span>

                    <button
                      type="button"
                      @click="removeTempAddon(name)"
                      title="Delete"
                      :aria-label="`Delete add-on ${name}`"
                      class="w-6 h-6 rounded-full flex items-center justify-center text-gray-400 hover:bg-red-50 hover:text-red-500 transition active:scale-90"
                    >
                      <span class="material-symbols-outlined text-[16px] leading-none">close</span>
                    </button>
                  </div>
                </div>
              </div>

            <div class="rounded-2xl border border-gray-100 bg-gray-50 p-5 space-y-4">
              <div class="flex items-center justify-between gap-3">
                <div>
                  <h4 class="text-sm font-bold text-gray-900">Inventory Tracking</h4>
                  <p class="text-xs text-gray-500 mt-0.5">Manage stock availability for this item</p>
                </div>

                <label class="relative inline-flex items-center cursor-pointer shrink-0">
                  <input type="checkbox" v-model="form.inStock" class="peer sr-only" aria-label="Inventory tracking" />
                  <div class="h-6 w-11 rounded-full bg-gray-300 after:absolute after:left-[2px] after:top-[2px] after:h-5 after:w-5 after:rounded-full after:bg-white after:shadow-sm after:transition-all peer-checked:bg-staff-primary peer-checked:after:translate-x-full hover:bg-gray-400 peer-checked:hover:bg-staff-dark peer-focus-visible:ring-2 peer-focus-visible:ring-staff-primary/40 transition-colors"></div>
                </label>
              </div>

              <Transition name="fade">
                <div v-if="form.inStock">
                  <label class="staff-label">
                    Available Quantity
                  </label>
                  <input
                    v-model.number="form.quantity"
                    type="number"
                    min="1"
                    @input="form.quantity = Math.max(1, form.quantity)"
                    class="staff-input sm:w-1/2 mt-1.5"
                  />
                </div>
              </Transition>
            </div>

            <div>
              <label class="staff-label">Description</label>
              <textarea v-model="form.description" rows="3" placeholder="Write a short description about this item..."
                class="staff-input mt-1.5 resize-y"></textarea>
            </div>

            </template>

          </div>

          <div class="flex justify-end gap-3 border-t border-gray-100 px-6 py-4 bg-gray-50">
            <button @click="closeModal" :disabled="loading" class="staff-btn-ghost">
              Cancel
            </button>

            <button @click="saveChanges" :disabled="loading || imageUploading" class="staff-btn px-6 disabled:cursor-not-allowed">
              <svg v-if="loading" class="animate-spin h-4 w-4 text-white" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
                <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
              </svg>
              <span>{{ loading ? 'Saving...' : (imageUploading ? 'Uploading Image...' : 'Create Menu') }}</span>
            </button>
          </div>

        </div>
      </Transition>
    </div>
  </Teleport>
</template>
