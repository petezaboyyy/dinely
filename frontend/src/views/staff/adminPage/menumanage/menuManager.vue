<script setup>
import { ref, computed, watch } from 'vue'
import { useSkeletonCount } from '@/composables/useSkeletonCount'
import { confirmDialog, toastError } from '@/services/notify'
import { useRouter, useRoute } from 'vue-router'
import api from '@/services/api.js'
import { useCacheStore } from '@/stores/cache'
import SelectMenu from '@/components/SelectMenu.vue'

const router = useRouter()
const route = useRoute()
const cache = useCacheStore()

const search = ref('')
const selectedCategory = ref('All')
const selectedStatus = ref('All')
const menuItems = ref([])
const categoriesList = ref([])
const categoriesRaw = ref([])
const currencySymbol = ref('฿')
const loading = ref(false)
// Loading placeholders: as many cards as last time, up to about two rows.
const skeletonCount = useSkeletonCount('admin-menu', () => (loading.value ? null : menuItems.value.length), { max: 10, fallback: 5 })

const fetchMenusFromApi = async () => {
  try {
    const [menuRes, catRes] = await Promise.all([
      api.get('/menu_item/all'),
      api.get('/category/all')
    ])

    try {
      const settingsRes = await api.get('/restaurant_setting/all')
      if (settingsRes.data && settingsRes.data.length > 0) {
        currencySymbol.value = settingsRes.data[0].currency_symbol || '฿'
        cache.set('currencySymbol', currencySymbol.value)
      }
    } catch (settingErr) {
      console.warn('Settings not found, using default currency')
    }

    const catMap = {}
    catRes.data.forEach(c => { catMap[c.id] = c.name })

    categoriesRaw.value = catRes.data
    categoriesList.value = catRes.data.map(c => c.name)

    menuItems.value = menuRes.data.map(item => ({
      ...item,
      id: item.id,
      name: item.name,
      category: catMap[item.category_id] || 'Uncategorized',
      category_id: item.category_id,
      price: item.price,
      quantity: item.stock_enabled ? item.stock_quantity : null,
      inStock: item.available ?? true,
      isRecommended: item.is_recommended ?? false,
      image: item.image_url || ''
    }))

    cache.set('menuItems', menuItems.value)
    cache.set('categories', categoriesList.value)
    cache.set('categoriesRaw', categoriesRaw.value)
  } catch (err) {
    console.error('Failed to fetch menu items', err)
  }
}

const fetchMenus = async (force = false) => {
  const cachedMenus = cache.get('menuItems')
  const cachedCats = cache.get('categories')
  const cachedCatsRaw = cache.get('categoriesRaw')

  if (!force && cachedMenus && cachedCats && cachedCatsRaw) {
    menuItems.value = cachedMenus
    categoriesList.value = cachedCats
    categoriesRaw.value = cachedCatsRaw
    if (cache.get('currencySymbol')) currencySymbol.value = cache.get('currencySymbol')
    loading.value = false
    if (!cache.isFresh('menuItems')) fetchMenusFromApi()
    return
  }
  loading.value = true
  await fetchMenusFromApi()
  loading.value = false
}

const uniqueCategories = computed(() => {
  return ['All', ...categoriesList.value]
})

const filteredItems = computed(() => {
  const filtered = menuItems.value.filter(item => {
    const matchesSearch = item.name.toLowerCase().includes(search.value.toLowerCase())

    const matchesCategory =
      selectedCategory.value === 'All' ||
      (selectedCategory.value === 'Recommend' 
        ? item.isRecommended 
        : item.category === selectedCategory.value)

    const matchesStatus =
      selectedStatus.value === 'All' ||
      (selectedStatus.value === 'In Stock' && (item.quantity !== null ? item.quantity > 0 : item.inStock)) ||
      (selectedStatus.value === 'Out of Stock' && (item.quantity !== null ? item.quantity === 0 : !item.inStock))

    return matchesSearch && matchesCategory && matchesStatus
  })

  // เรียงตามชื่อ ก-ฮ, A-Z
  return filtered.sort((a, b) => a.name.localeCompare(b.name))
})

// ฟังก์ชันส่งข้อมูลกลับไป Backend (Helper)
const patchMenuItem = async (item) => {
  const myToken = localStorage.getItem('csrf_token')
  const payload = {
    name: item.name,
    price: item.price,
    category_id: item.category_id,
    available: item.inStock,
    is_recommended: item.isRecommended,
    description: item.description || "",
    image_url: item.image_url,
    stock_enabled: item.stock_enabled,
    stock_quantity: item.stock_quantity,
    add_ons: item.add_ons || {}
  }
  return api.patch(`/menu_item/${item.id}`, payload, {
    headers: { 'X-CSRF-Token': myToken }
  })
}

const toggleRecommend = async (item) => {
  const old = item.isRecommended
  item.isRecommended = !old
  try {
    await patchMenuItem(item)
    cache.set('menuItems', menuItems.value)
    cache.invalidate('customerMenus')
  } catch (err) {
    item.isRecommended = old
    console.error('Failed to toggle recommend', err)
  }
}

const updateAvailability = async (item) => {
  const old = item.inStock
  try {
    await patchMenuItem(item)
    cache.set('menuItems', menuItems.value)
    cache.invalidate('customerMenus')
  } catch (err) {
    console.error('Failed to update availability', err)
    item.inStock = old
  }
}

const deleteCategory = async (cat) => {
  if (!(await confirmDialog({
    title: `Delete category "${cat.name}"?`,
    message: 'Only a category with no active menu items can be deleted. Move or delete its items first.',
    confirmText: 'Delete',
    danger: true,
  }))) return
  try {
    await api.delete(`/category/${cat.id}`)
    categoriesRaw.value = categoriesRaw.value.filter(c => c.id !== cat.id)
    categoriesList.value = categoriesList.value.filter(n => n !== cat.name)
    menuItems.value.forEach(item => {
      if (item.category_id === cat.id) {
        item.category = 'Uncategorized'
        item.category_id = null
      }
    })
    if (selectedCategory.value === cat.name) selectedCategory.value = 'All'
    cache.set('menuItems', menuItems.value)
    cache.set('categories', categoriesList.value)
    cache.set('categoriesRaw', categoriesRaw.value)
    cache.invalidate('customerMenus', 'customerCategories')
  } catch (err) {
    toastError(err.response?.data?.detail || 'Failed to delete category')
  }
}

const deleteItem = async (item) => {
  if (!(await confirmDialog({
    title: `Delete ${item.name}?`,
    message: 'The item is removed from the menu. Past orders and statistics keep it.',
    confirmText: 'Delete',
    danger: true,
  }))) return
  try {
    await api.delete(`/menu_item/${item.id}`)
    menuItems.value = menuItems.value.filter(i => i.id !== item.id)
    cache.set('menuItems', menuItems.value)
    cache.invalidate('customerMenus')
  } catch (err) {
    console.error('Failed to delete item', err)
    toastError('Failed to delete item')
  }
}

const goToAddMenu = () => router.push({ name: 'staff-menu-addMenu' })
const editItem = (item) => router.push({ name: 'staff-menu-edit', params: { id: item.id } })

watch(() => route.name, (name) => {
  if (name === 'staff-menu') fetchMenus()
}, { immediate: true })

watch(
  menuItems,
  (items) => {
    items.forEach(item => {
      if (item.quantity !== null) {
        item.inStock = item.quantity > 0
      }
    })
  },
  { deep: true }
)
</script>

<template>
  <div class="staff-page p-4 md:p-8">
    <div class="mb-6 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
      <div>
        <h2 class="staff-title">Menu Management</h2>
        <p class="staff-subtitle mt-1">Manage your menu items and availability</p>
      </div>

      <div class="flex flex-col sm:flex-row gap-3 w-full md:w-auto sm:items-stretch">
        <div class="relative w-full sm:w-64"> <input
            v-model="search"
            type="text"
            placeholder="Search menu items..."
            aria-label="Search menu items"
            class="w-full h-full px-5 py-2.5 pr-12 bg-white rounded-full text-sm text-gray-900 placeholder:text-gray-400 shadow-sm border border-gray-100 focus:border-staff-primary focus:ring-2 focus:ring-staff-primary/20 outline-none transition"
          />
          <span class="material-symbols-outlined absolute inset-y-0 right-4 flex items-center text-gray-400 pointer-events-none">
            search
          </span>
        </div>

        <button
          @click="goToAddMenu"
          class="staff-btn hidden md:inline-flex whitespace-nowrap"
        >
          <span class="leading-none">+ Add Menu</span>
        </button>
      </div>
    </div>

    <div class="staff-card p-4 mb-6">
      <div class="flex items-center gap-3 overflow-x-auto">
        <SelectMenu
          v-model="selectedCategory"
          :options="uniqueCategories.map(cat => ({ value: cat, label: cat === 'All' ? 'All Categories' : cat }))"
          class="w-full md:w-auto shrink-0"
          button-class="px-4 py-2 text-sm font-medium text-gray-700 bg-gray-100 hover:bg-gray-200 rounded-full transition active:scale-95"
        />

        <SelectMenu
          v-model="selectedStatus"
          :options="[
            { value: 'All', label: 'All Items' },
            { value: 'In Stock', label: 'In Stock' },
            { value: 'Out of Stock', label: 'Out of Stock' },
          ]"
          class="w-full md:w-auto shrink-0"
          button-class="px-4 py-2 text-sm font-medium text-gray-700 bg-gray-100 hover:bg-gray-200 rounded-full transition active:scale-95"
        />

        <div class="text-sm text-gray-500 md:ml-auto flex items-center whitespace-nowrap">
          Showing <span class="font-bold text-gray-900 mx-1">{{ filteredItems.length }}</span> items
        </div>
      </div>
    </div>

    <div class="mb-6 flex items-center gap-3">
      <span class="shrink-0 text-xs font-semibold uppercase tracking-wide text-gray-500">Categories</span>
      <!-- Fixed height, so the label does not jump when the pills load in. -->
      <div class="flex h-12 min-w-0 flex-1 items-center gap-2 overflow-x-auto no-scrollbar">
      <!-- Pill placeholders: same padding, border and delete circle as a real pill. -->
      <div v-if="loading" class="flex shrink-0 items-center gap-2" aria-hidden="true" data-skeleton="categories">
        <span
          v-for="w in ['w-16', 'w-20', 'w-12']"
          :key="w"
          class="inline-flex shrink-0 items-center gap-1 bg-white pl-4 pr-1.5 py-1.5 rounded-full shadow-sm border border-gray-100"
        >
          <span class="skeleton-line h-3" :class="w"></span>
          <span class="block w-6 h-6 rounded-full overflow-hidden"><span class="skeleton-block"></span></span>
        </span>
      </div>
      <template v-else>
      <template v-for="cat in categoriesRaw" :key="cat.id">
        <span
          v-if="cat.name !== 'Recommend'"
          class="inline-flex shrink-0 items-center gap-1 whitespace-nowrap bg-white text-gray-700 text-sm font-medium pl-4 pr-1.5 py-1.5 rounded-full shadow-sm border border-gray-100"
        >
          {{ cat.name }}
          <button
            @click="deleteCategory(cat)"
            class="w-6 h-6 rounded-full flex items-center justify-center text-gray-400 hover:bg-red-50 hover:text-red-500 transition active:scale-90"
            title="Delete category"
            :aria-label="`Delete category ${cat.name}`"
          >
            <span class="material-symbols-outlined text-[16px] leading-none">close</span>
          </button>
        </span>
      </template>
      </template>
      </div>
    </div>

    <template v-if="loading">
      <p class="sr-only" role="status">Loading menu…</p>
      <!-- Card placeholders: the same grid and card shell as the loaded items. -->
      <div class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-4 sm:gap-6" aria-hidden="true" data-skeleton="menu-grid">
        <div
          v-for="n in skeletonCount"
          :key="n"
          class="flex flex-col bg-white p-3 rounded-2xl shadow-sm border border-gray-100"
          data-skeleton-item
        >
          <div class="relative aspect-square rounded-xl overflow-hidden mb-3">
            <span class="skeleton-block"></span>
          </div>

          <div class="flex flex-col flex-1 px-1">
            <div class="flex h-[19px] sm:h-[22px] items-center">
              <span class="skeleton-line h-3.5 sm:h-4 w-3/4"></span>
            </div>

            <div class="mt-1.5">
              <span class="skeleton-line h-5 w-16"></span>
            </div>

            <div class="mt-2 flex h-6 items-center justify-between gap-x-2">
              <span class="skeleton-line h-4 w-14"></span>
              <span class="skeleton-line w-10"></span>
            </div>

            <div class="mt-auto pt-3">
              <div class="flex items-center gap-2 pt-3 border-t border-gray-100">
                <span class="block w-10 h-6 shrink-0 rounded-full overflow-hidden"><span class="skeleton-block"></span></span>
                <span class="skeleton-line w-14"></span>
                <span class="ml-auto block w-8 h-8 shrink-0 rounded-full overflow-hidden"><span class="skeleton-block"></span></span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </template>

    <template v-else>
      <div v-if="filteredItems.length === 0" class="staff-card py-16 px-6 flex flex-col items-center justify-center text-center">
        <span class="material-symbols-outlined text-5xl text-gray-300">restaurant_menu</span>
        <p class="mt-3 text-sm font-medium text-gray-400">No menu items found</p>
      </div>

      <div v-else class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-4 sm:gap-6">
        <div
          v-for="item in filteredItems"
          :key="item.id"
          class="flex flex-col bg-white p-3 rounded-2xl shadow-sm border border-gray-100 transition-all duration-300 hover:shadow-md"
        >
          <div class="relative aspect-square rounded-xl overflow-hidden bg-gray-100 mb-3">
            <img
              v-if="item.image"
              :src="item.image"
              :alt="item.name"
              class="w-full h-full object-cover transition"
              :class="item.inStock ? '' : 'grayscale opacity-60'"
            />
            <div v-else class="w-full h-full flex items-center justify-center text-gray-300">
              <span class="material-symbols-outlined text-5xl">restaurant</span>
            </div>

            <button
              @click="toggleRecommend(item)"
              class="absolute top-2 left-2 w-7 h-7 sm:w-8 sm:h-8 rounded-full bg-white/95 backdrop-blur-sm shadow-md flex items-center justify-center transition active:scale-90"
              :class="item.isRecommended ? 'text-yellow-400 hover:text-yellow-500' : 'text-gray-400 hover:text-yellow-400'"
              :title="item.isRecommended ? 'Remove from recommended' : 'Mark as recommended'"
              :aria-label="item.isRecommended ? `Remove ${item.name} from recommended` : `Mark ${item.name} as recommended`"
              :aria-pressed="item.isRecommended"
            >
              <span class="material-symbols-outlined text-lg leading-none">{{ item.isRecommended ? 'star' : 'star_border' }}</span>
            </button>

            <div class="absolute top-2 right-2 flex gap-1 sm:gap-1.5">
              <button
                @click="deleteItem(item)"
                class="w-7 h-7 sm:w-8 sm:h-8 rounded-full bg-white/95 backdrop-blur-sm shadow-md flex items-center justify-center text-gray-500 hover:text-red-500 transition active:scale-90"
                title="Delete"
                :aria-label="`Delete ${item.name}`"
              >
                <span class="material-symbols-outlined text-lg leading-none">delete</span>
              </button>
            </div>
          </div>

          <div class="flex flex-col flex-1 px-1">
            <p class="font-semibold text-gray-900 text-sm sm:text-base leading-snug line-clamp-2 break-words">{{ item.name }}</p>

            <div class="mt-1.5">
              <span class="inline-block max-w-full truncate align-middle px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-orange-50 text-staff-dark">
                {{ item.category }}
              </span>
            </div>

            <div class="mt-2 flex flex-wrap items-baseline justify-between gap-x-2 gap-y-0.5">
              <span class="font-bold text-gray-900">{{ Number(item.price).toFixed(2) }}{{ currencySymbol }}</span>
              <span v-if="item.quantity !== null" class="text-xs font-medium text-gray-500">
                Qty: {{ item.quantity }}
              </span>
              <span v-else class="text-xs font-semibold text-gray-400">Not Tracked</span>
            </div>

            <div class="mt-auto pt-3">
              <div class="flex items-center gap-2 pt-3 border-t border-gray-100">
                <label class="relative inline-flex items-center cursor-pointer shrink-0">
                  <input
                    type="checkbox"
                    class="sr-only peer"
                    v-model="item.inStock"
                    :disabled="item.quantity !== null"
                    :aria-label="`${item.name} available`"
                    @change="updateAvailability(item)"
                  />
                  <div class="w-10 h-6 bg-gray-300 rounded-full peer-checked:bg-green-500 peer-disabled:opacity-60 peer-disabled:cursor-not-allowed peer-focus-visible:ring-2 peer-focus-visible:ring-staff-primary/40 after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:rounded-full after:h-5 after:w-5 after:shadow-sm after:transition-all peer-checked:after:translate-x-4 transition-colors"></div>
                </label>
                <span class="text-xs font-semibold" :class="item.inStock ? 'text-green-600' : 'text-red-500'">
                  {{ item.inStock ? 'In Stock' : 'Out of Stock' }}
                </span>
                <button
                  @click="editItem(item)"
                  class="ml-auto w-8 h-8 shrink-0 rounded-full bg-gray-100 flex items-center justify-center text-gray-500 hover:bg-orange-50 hover:text-staff-primary transition active:scale-90"
                  title="Edit"
                  :aria-label="`Edit ${item.name}`"
                >
                  <span class="material-symbols-outlined text-lg leading-none">edit</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>

      <button
        @click="goToAddMenu"
        class="fixed bottom-[40px] right-5 z-40 md:hidden w-14 h-14 rounded-full bg-staff-primary text-white flex items-center justify-center shadow-lg shadow-staff-primary/40 hover:bg-staff-dark active:scale-90 transition"
        aria-label="Add menu item"
      >
        <span class="material-symbols-outlined text-2xl">add</span>
      </button>
    </template>

    <router-view />
  </div>
</template>
