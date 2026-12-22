<script setup>
import { ref, onMounted, computed, watch } from 'vue'
import { toastError } from '@/services/notify'
import { useRouter } from 'vue-router'
import { useCustomerStore } from '../../stores/customer.js'
import { useCacheStore } from '../../stores/cache.js'
import api from '../../api.js'
import { useSkeletonCount } from '@/composables/useSkeletonCount'

import IconCart from '../../assets/cart_icon.png'
import IconBill from '../../assets/bill_icon.png'
import AddWhite from '../../assets/p_w.png'
import AddGreen from '../../assets/p_g.png'
import IconDelete from '../../assets/n_b.png'
import NoImage from '../../assets/default_img.png'

const router = useRouter()
const customerStore = useCustomerStore()
const cache = useCacheStore()

const categories = ref(['All'])
// Remembered for the tab, so coming back from a dish page keeps the category
// the guest was browsing.
const readSavedCategory = () => {
  try { return sessionStorage.getItem('customer_category') || 'All' } catch { return 'All' }
}
const activeCategory = ref(readSavedCategory())
watch(activeCategory, (cat) => {
  try { sessionStorage.setItem('customer_category', cat) } catch { /* storage off */ }
})

// Scroll to top
const selectCategory = (cat) => {
  activeCategory.value = cat
  
  const menuSection = document.getElementById('menu-section')
  if (menuSection) {

    window.scrollTo({
      top: menuSection.offsetTop, 
      behavior: 'smooth'
    })
  } 
  else {
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }
}

const menus = ref([])
const isLoading = ref(true)
const bgLoading = ref(true)
const bgFailed = ref(false)

let preloadedUrl = ''
const preloadBgImage = (settingsFetched = false) => {
  const url = customerStore.bgImageUrl
  if (!url) {
    if (settingsFetched) bgLoading.value = false
    return
  }
  if (url === preloadedUrl) return
  preloadedUrl = url
  bgLoading.value = true
  bgFailed.value = false
  const img = new Image()
  img.onload = () => {
    bgLoading.value = false
  }
  img.onerror = () => {
    bgFailed.value = true
    bgLoading.value = false
  }
  img.src = url
}

const animatingPlus = ref({})
const animatingMinus = ref({})
const showControls = ref({}) 
const controlTimeouts = ref({}) 

// Temp in cart
const totalCartItems = computed(() => {
  const items = customerStore.cartItems || []
  if (!Array.isArray(items)) return 0
  return items.reduce((total, item) => total + item.quantity, 0)
})

// Get menu id
const getCartQuantity = (menuId) => {
  const items = customerStore.cartItems || []
  if (!Array.isArray(items)) return 0

  return items
    .filter(i => i.menu_item_id === menuId || i.id === menuId)
    .reduce((total, item) => total + item.quantity, 0)
}

const fetchCartItems = async () => {
  try {
    const currentCustomerId = customerStore.customerId
    if (!currentCustomerId) return

    const res = await api.get(`/cart_item/get_customer/${currentCustomerId}`, {
      withCredentials: true,
      sessionType: 'customer'
    })
    customerStore.cartItems = res.data
    cache.set('customerCartItems', res.data)
  } catch (error) {
    if (customerStore.isSessionGone(error)) customerStore.endSession()
    console.error("Failed to fetch cart:", error)
  }
}

const doAddToCart = async (menu) => {
  await api.post('/cart_item/qadd', {
    customer_id: customerStore.customerId,
    menu_item_id: menu.id
  }, { withCredentials: true, sessionType: 'customer' })
  await fetchCartItems()
  showControls.value[menu.id] = true
  if (controlTimeouts.value[menu.id]) clearTimeout(controlTimeouts.value[menu.id])
  controlTimeouts.value[menu.id] = setTimeout(() => {
    showControls.value[menu.id] = false
  }, 3000)
}

const quickAddToCart = async (menu, event) => {
  if (event) event.currentTarget.blur()
  if (animatingPlus.value[menu.id]) return
  animatingPlus.value[menu.id] = true
  try {
    if (!customerStore.customerId) {
      // Only a QR scan on this page load may open a session. A token kept
      // from an earlier visit must not quietly re-seat the table.
      if (!scannedQrToken) {
        customerStore.endSession()
        return
      }
      const guestName = 'Guest' + Math.floor(1000 + Math.random() * 9000)
      await customerStore.loginViaQR(guestName)
    }
    await doAddToCart(menu)
  } catch (error) {
    console.error("Failed to quick add:", error)
    if (customerStore.isSessionGone(error)) {
      customerStore.endSession()
      return
    }
    toastError("เกิดข้อผิดพลาด ไม่สามารถเพิ่มลงตะกร้าได้")
  } finally {
    animatingPlus.value[menu.id] = false
  }
}

const doMinusCartItem = async (menu) => {
  await api.post('/cart_item/qminus', {
    customer_id: customerStore.customerId,
    menu_item_id: menu.id
  }, { withCredentials: true, sessionType: 'customer' })
  await fetchCartItems()
  showControls.value[menu.id] = true
  if (controlTimeouts.value[menu.id]) clearTimeout(controlTimeouts.value[menu.id])
  controlTimeouts.value[menu.id] = setTimeout(() => {
    showControls.value[menu.id] = false
  }, 3000)
}

// Updated function to handle the minus button click
const updateCartQuantity = async (menu, delta, event) => {
  if (event) event.currentTarget.blur()

  if (delta === -1) {
    if (animatingMinus.value[menu.id]) return
    animatingMinus.value[menu.id] = true
    try {
      await doMinusCartItem(menu)

      if (getCartQuantity(menu.id) === 0) {
        showControls.value[menu.id] = false
      } else {
        showControls.value[menu.id] = true
        if (controlTimeouts.value[menu.id]) clearTimeout(controlTimeouts.value[menu.id])
        controlTimeouts.value[menu.id] = setTimeout(() => {
          showControls.value[menu.id] = false
        }, 3000)
      }
    } catch (error) {
      console.error("Failed to reduce quantity:", error)
      if (customerStore.isSessionGone(error)) {
        customerStore.endSession()
        return
      }
      toastError("เกิดข้อผิดพลาด ไม่สามารถลบสินค้าได้")
    } finally {
      animatingMinus.value[menu.id] = false
    }
  }
}

// ฟังก์ชันสำหรับลบ รอเชื่อม API ฝั่งลบทีหลัง
// const updateCartQuantity = (menu, delta, event) => {
//   if (event) event.currentTarget.blur()

//   if (!showControls.value[menu.id]) {
//     animatingMenus.value[menu.id] = true
//     setTimeout(() => {
//       applyCartUpdate(menu, delta)
//       animatingMenus.value[menu.id] = false 
//     }, 150) 
//   } 
//   else {
//     applyCartUpdate(menu, delta)
//   }
// }

// const applyCartUpdate = (menu, delta) => {
//   let items = customerStore.cartItems || []
//   if (!Array.isArray(items)) items = []

//   const existingItem = items.find(i => 
//     i.id === menu.id && 
//     (!i.note || i.note === '') &&
//     (!i.addons || i.addons.length === 0)
//   )

//   if (existingItem) {
//     existingItem.quantity += delta
//     if (existingItem.quantity <= 0) {
//       items = items.filter(i => 
//         !(i.id === menu.id && (!i.note || i.note === '') && (!i.addons || i.addons.length === 0))
//       )
//       customerStore.cartItems = [...items] 
//       customerStore.cartItems = [...items] 

//       if (getCartQuantity(menu.id) === 0) {
//         showControls.value[menu.id] = false 
//       }
//       return 
//     }
//   } 
//   else if (delta > 0) {
//     items.push({
//       ...menu,
//       quantity: 1,
//       note: '',
//       addons: []
//     })
//   }

//   customerStore.cartItems = [...items] 

//   showControls.value[menu.id] = true

//   if (controlTimeouts.value[menu.id]) clearTimeout(controlTimeouts.value[menu.id])
//   controlTimeouts.value[menu.id] = setTimeout(() => {
//     showControls.value[menu.id] = false
//   }, 3000)
// }

const goToMenu = (menuItem) => {
  router.push({
    name: 'customer-menu', 
    state: { menuData: JSON.stringify(menuItem) }
  })
}

// A remembered category that the menu no longer has falls back to All.
const keepCategoryIfStillListed = () => {
  if (!categories.value.includes(activeCategory.value)) activeCategory.value = 'All'
}

const filteredMenus = computed(() => {
  if (activeCategory.value === 'All') return menus.value
  if (activeCategory.value === 'Recommend') return menus.value.filter(menu => menu.isRecommended)
  return menus.value.filter(menu => menu.category === activeCategory.value)
})

const isValidImage = (url) => {
  if (!url || typeof url !== 'string') return false
  const checkUrl = decodeURIComponent(url).trim().toLowerCase()
  if (checkUrl === '' || checkUrl === 'null' || checkUrl === 'undefined') return false
  
  const invalidKeywords = ['no image', 'no-image', 'no_image', 'default', 'placeholder', 'blank', 'empty']
  if (invalidKeywords.some(keyword => checkUrl.includes(keyword))) return false
  
  if (checkUrl.startsWith('data:image')) return true
  const hasImageExt = checkUrl.match(/\.(jpeg|jpg|gif|png|webp|svg)/) != null
  return hasImageExt
}

const menusWithImages = computed(() => {
  return filteredMenus.value.filter(menu => isValidImage(menu.image))
})

const menusWithoutImages = computed(() => {
  return filteredMenus.value.filter(menu => !isValidImage(menu.image))
})

// Loading placeholders: as many photo cards as last time, up to about two rows.
const skeletonCount = useSkeletonCount('customer-menu', () => (isLoading.value ? null : menusWithImages.value.length), { max: 12, fallback: 6 })

const applySettings = (settingsData) => {
  if (settingsData?.name) {
    customerStore.restaurantName = settingsData.name
    localStorage.setItem('restaurant_name', settingsData.name)
  }
  if (settingsData?.background_image_url) {
    customerStore.bgImageUrl = settingsData.background_image_url
  }
  preloadBgImage(true)
}

const fetchFromApi = async () => {
  const [menuRes, catRes, settingsRes] = await Promise.all([
    api.get('/menu_item/all', { withCredentials: true, sessionType: 'customer' }),
    api.get('/category/all', { withCredentials: true, sessionType: 'customer' }),
    api.get('/restaurant_setting/all', { withCredentials: true, sessionType: 'customer' })
  ])

  // Categories, and the items inside them, follow the admin's sort order;
  // unordered ones go last, then by name.
  const bySortOrder = (a, b) =>
    (a.sort_order ?? Infinity) - (b.sort_order ?? Infinity) || a.name.localeCompare(b.name)
  const sortedCats = [...catRes.data].sort(bySortOrder)
  const catMap = {}
  const catRank = {}
  sortedCats.forEach((c, i) => { catMap[c.id] = c.name; catRank[c.id] = i })

  const catNames = sortedCats.map(c => c.name)
  const others = catNames.filter(n => n !== 'Recommend')
  const hasRecommend = catNames.includes('Recommend')
  const processedCategories = ['All', ...(hasRecommend ? ['Recommend'] : []), ...others]

  const processedMenus = menuRes.data
    .filter(item => item.available !== false)
    .sort((a, b) => (catRank[a.category_id] ?? Infinity) - (catRank[b.category_id] ?? Infinity) || bySortOrder(a, b))
    .map(item => ({
      id: item.id,
      name: item.name,
      price: Number(item.price),
      category: catMap[item.category_id] || 'Other',
      isRecommended: item.is_recommended ?? false,
      image: item.image_url || ''
    }))

  let settingsData = null
  if (settingsRes.data && settingsRes.data.length > 0) {
    settingsData = settingsRes.data[0]
  }

  cache.set('customerMenus', processedMenus)
  cache.set('customerCategories', processedCategories)
  cache.set('customerSettings', settingsData)

  menus.value = processedMenus
  categories.value = processedCategories
  keepCategoryIfStillListed()
  applySettings(settingsData)
}

const fetchRestaurantData = async (forceRefresh = false) => {
  const cachedMenus = cache.get('customerMenus')
  const cachedCategories = cache.get('customerCategories')
  const cachedSettings = cache.get('customerSettings')

  // Stale-while-revalidate: show cached data immediately
  if (!forceRefresh && cachedMenus && cachedCategories) {
    menus.value = cachedMenus
    categories.value = cachedCategories
    keepCategoryIfStillListed()
    applySettings(cachedSettings)
    isLoading.value = false

    // If stale, revalidate in background
    if (!cache.isFresh('customerMenus') || !cache.isFresh('customerCategories') || !cache.isFresh('customerSettings')) {
      fetchFromApi().catch(err => console.error('Background revalidation failed:', err))
    }
    return
  }

  try {
    await fetchFromApi()
  } catch (err) {
    console.error('Failed to fetch menu data', err)
    categories.value = ['All']
    menus.value = []
  } finally {
    isLoading.value = false
  }
}

// The table is already occupied, so the printed QR code is not enough on its
// own. Ask for the join code that the people already at the table were shown.
const joinCodeRequired = ref(false)
const joinCodeInput = ref('')
const joinCodeError = ref('')
const joinCodeSubmitting = ref(false)
const pendingGuestName = ref('')

const submitJoinCode = async () => {
  const code = joinCodeInput.value.trim()
  if (!code) {
    joinCodeError.value = 'Enter the join code.'
    return
  }
  joinCodeSubmitting.value = true
  joinCodeError.value = ''
  try {
    await customerStore.loginViaQR(pendingGuestName.value, code)
    joinCodeRequired.value = false
    joinCodeInput.value = ''
    fetchCartItems()
  } catch (err) {
    joinCodeError.value = err?.response?.data?.detail || 'Could not join this table.'
  } finally {
    joinCodeSubmitting.value = false
  }
}

// The token from a QR scan on this page load, if any.
let scannedQrToken = ''

// Once the visit is over, a guest who ordered sees "Payment Complete" on the
// order page; only a guest who never ordered gets the "visit ended" screen.
watch(() => customerStore.sessionEnded, (ended) => {
  if (ended && customerStore.lastOrder) router.replace({ name: 'customer-order' })
}, { immediate: true })

onMounted(async() => {
  // Start preloading bg image immediately from localStorage/store
  preloadBgImage()

  // QR codes carry the token in the fragment (#token=), which the browser never
  // sends to the server, so it stays out of the host's request log. The old
  // query form (?token=) is not honoured: every token printed that way was
  // replaced by migration 0018, and accepting it would invite links that leak.
  const token = new URLSearchParams(window.location.hash.slice(1)).get('token')
  const staleQueryToken = new URLSearchParams(window.location.search).has('token')
  if (token || staleQueryToken) {
    // One scan, one seat: take the token out of the address bar so a reload,
    // Back or a restored tab cannot seat the table again after checkout. A
    // stale ?token= goes too, so it does not linger in history.
    // Through the router, not history.replaceState: the router keeps its own
    // copy of the entry's URL and writes it back on the next navigation.
    const { path, query, hash } = router.currentRoute.value
    const { token: _dropped, ...rest } = query
    await router.replace({ path, query: rest, hash: token ? '' : hash })
  }
  if (token) {
    scannedQrToken = token
    customerStore.sessionEnded = false
    try {
      customerStore.qrToken = token
      localStorage.setItem('qr_token', token)
      pendingGuestName.value = 'Guest' + Math.floor(1000 + Math.random() * 9000)
      await customerStore.loginViaQR(pendingGuestName.value)
    } catch (err) {
      if (err?.response?.status === 403) {
        joinCodeRequired.value = true
      } else {
        console.error('QR login failed', err)
      }
    }
  }
  else {
    // Reconcile with the server on every load without a QR token. This is what
    // restores the session from the JWT cookie, and it is the only source of
    // truth for the join code, which must vanish once checkout has cleared it.
    // Gating this on a falsy customerId would skip it on exactly the devices
    // that hold a code, since loginViaQR persists customer_id to localStorage.
    try {
      const res = await api.get('/customer/me', { withCredentials: true, sessionType: 'customer' })
      customerStore.customerId = res.data.customer_id
      customerStore.tableId = res.data.table_id
      customerStore.tableNumber = res.data.table_number
      customerStore.setJoinCode(res.data.join_code)
    } catch (err) {
      // Only a definite answer from the server clears local state. A network
      // blip must not wipe a live session's code or customer id.
      // 404 counts: /customer/me raises it when the row is gone, which is as
      // definite an answer as a 401 or 403.
      // It also means this visit is over: endSession clears the join code,
      // the customer id and the stored QR token in one go.
      if ([401, 403, 404].includes(err?.response?.status)) {
        customerStore.endSession()
      }
      console.error('Could not restore customer session', err)
    }
  }

  if (customerStore.sessionEnded) return

  // load data
  fetchRestaurantData()
  fetchCartItems()
})
</script>

<template>
  <div v-if="customerStore.sessionEnded" class="min-h-screen bg-customer-bg font-sans flex flex-col items-center justify-center px-8 text-center">
    <h1 class="text-2xl font-bold text-black">This visit has ended.</h1>
    <p class="mt-3 text-base text-gray-500">Please scan the table QR code to start a new order.</p>
  </div>

  <div v-else class="min-h-screen bg-customer-bg font-sans pb-10">

    <div v-if="joinCodeRequired" class="fixed inset-0 z-50 flex items-center justify-center bg-black/50 px-6">
      <div class="w-full max-w-sm bg-white rounded-2xl shadow-xl p-6">
        <h2 class="text-lg font-bold text-black">This table is already in use</h2>
        <p class="mt-2 text-sm text-gray-500">Ask someone at the table for the join code shown on their screen.</p>

        <input
          v-model="joinCodeInput"
          type="text"
          inputmode="latin"
          autocapitalize="characters"
          maxlength="16"
          placeholder="Join code"
          class="mt-4 w-full rounded-xl border border-gray-200 px-4 py-3 text-center text-lg font-bold uppercase tracking-widest text-black focus:border-customer-primary focus:outline-none"
          @keyup.enter="submitJoinCode"
        />

        <p v-if="joinCodeError" class="mt-2 text-sm text-red-500">{{ joinCodeError }}</p>

        <button
          @click="submitJoinCode"
          :disabled="joinCodeSubmitting"
          class="mt-4 w-full rounded-xl bg-customer-primary py-3 font-bold text-white shadow-md active:scale-95 transition-transform disabled:opacity-50"
        >
          {{ joinCodeSubmitting ? 'Joining...' : 'Join table' }}
        </button>
      </div>
    </div>

    <div
      class="relative h-64 bg-cover bg-center"
      :class="bgLoading ? 'bg-gray-300' : (!customerStore.bgImageUrl || bgFailed) ? 'bg-default' : ''"
      :style="(!bgLoading && customerStore.bgImageUrl && !bgFailed) ? { backgroundImage: `url('${customerStore.bgImageUrl}')` } : {}"
    >
      <div v-if="bgLoading" class="absolute inset-0 z-10" aria-hidden="true" data-skeleton="hero">
        <span class="skeleton-block !rounded-none"></span>
      </div>
      <div class="absolute inset-0 bg-black/30"></div>

      <div class="absolute top-4 right-4 flex gap-3 z-20">
        <button @click="router.push({ name: 'customer-cart' })" class="w-10 h-10 bg-white rounded-full flex items-center justify-center text-customer-primary shadow-lg active:scale-90 transition-transform relative cursor-pointer">
          <img :src="IconCart" alt="Cart" class="w-7 h-7 object-contain" />
          <span v-if="totalCartItems > 0" class="absolute -top-1.5 -right-1.5 bg-red-500 text-white text-xs font-bold w-5 h-5 rounded-full flex items-center justify-center border-2 border-white shadow-sm">
            {{ totalCartItems }}
          </span>
        </button>

        <button @click="router.push({ name: 'customer-order' })" class="w-10 h-10 bg-white rounded-full flex items-center justify-center text-customer-primary shadow-lg active:scale-90 transition-transform cursor-pointer">
          <img :src="IconBill" alt="Bill" class="w-7 h-7 object-contain" />
        </button>
      </div>

      <div v-if="!bgLoading" class="absolute inset-0 flex flex-col items-center justify-center text-white mt-6 pointer-events-none">
        <h1 class="text-[34px] font-bold mb-1 drop-shadow-md">{{ customerStore.restaurantName }}</h1>
        <p class="text-xl font-medium drop-shadow-md">Table No.{{ customerStore.tableNumber || '-' }}</p>
        <p v-if="customerStore.joinCode" class="mt-1 text-sm font-medium tracking-widest drop-shadow-md">
          Join code {{ customerStore.joinCode }}
        </p>
      </div>
    </div>

    <div class="relative bg-customer-bg rounded-t-[1.5rem] -mt-5 px-4 z-10 min-h-screen">
      
      <div class="sticky top-0 z-30 bg-customer-bg pt-6 pb-3 -mx-4 px-4 rounded-t-[1.5rem] shadow-[0_4px_10px_-4px_rgba(0,0,0,0.05)]">
        <!-- Chip placeholders: same height as a real chip, so the bar does not grow. -->
        <div v-if="isLoading" class="flex gap-4 overflow-hidden" aria-hidden="true" data-skeleton="categories">
          <span
            v-for="w in ['w-10', 'w-16', 'w-20', 'w-14']"
            :key="w"
            class="flex h-[34px] shrink-0 items-center px-5"
          ><span class="skeleton-line h-3.5" :class="w"></span></span>
        </div>
        <div v-else class="flex gap-4 overflow-x-auto no-scrollbar">
          <button
            v-for="cat in categories" :key="cat"
            @click="activeCategory = cat"
            :class="[
              'px-5 py-1.5 rounded-full whitespace-nowrap text-sm font-medium transition-all duration-200 border border-transparent active:scale-90',
              activeCategory === cat ? 'bg-customer-primary text-white' : 'text-gray-600 bg-transparent active:bg-gray-100'
            ]"
          >
            {{ cat }}
          </button>
        </div>
      </div>

      <h2 class="text-2xl font-medium mt-3 mb-4 text-black">Menu</h2>

      <template v-if="isLoading">
        <p class="sr-only" role="status">Loading menu…</p>
        <!-- Card placeholders: the same grid and card shell as the loaded items. -->
        <div class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6 gap-4 sm:gap-6 mb-6" aria-hidden="true" data-skeleton="menu-grid">
          <div
            v-for="n in skeletonCount"
            :key="n"
            class="flex flex-col bg-white p-3 rounded-2xl shadow-sm border border-gray-100"
            data-skeleton-item
          >
            <div class="relative aspect-square rounded-xl overflow-hidden mb-2">
              <span class="skeleton-block"></span>
            </div>
            <div class="px-1">
              <div class="flex h-[19px] items-center mt-1"><span class="skeleton-line h-3.5 w-3/4"></span></div>
              <div class="flex h-[23px] items-center mt-0.5"><span class="skeleton-line h-4 w-16"></span></div>
            </div>
          </div>
        </div>
      </template>

      <div v-else-if="menusWithImages.length > 0" class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6 gap-4 sm:gap-6 mb-6">
        <div v-for="menu in menusWithImages" :key="menu.id" @click="goToMenu(menu)" class="flex flex-col bg-white p-3 rounded-2xl shadow-sm active:scale-[0.98] transition-all duration-300 cursor-pointer border border-gray-100">
          <div class="menu-card !mb-2 !shadow-none"> 
            <div 
              class="menu-image rounded-xl !transform-none"
              :style="{ backgroundImage: `url('${menu.image}')` }">
            </div>
            
            <div @click.stop class="absolute bottom-2 right-2 flex items-center bg-white/95 backdrop-blur-md rounded-full shadow-sm border border-gray-100 px-1 py-1 gap-1 transition-all duration-300 origin-right"
                 :class="getCartQuantity(menu.id) > 0 ? 'opacity-100 scale-100 z-10' : 'opacity-0 scale-50 pointer-events-none z-0'">

              <button @click.stop="updateCartQuantity(menu, -1, $event)" :disabled="animatingMinus[menu.id]" class="w-6 h-6 flex items-center justify-center bg-gray-50 rounded-full active:bg-gray-200 transition-colors active:scale-90 disabled:opacity-50">
                <div v-if="animatingMinus[menu.id]" class="animate-spin rounded-full h-3 w-3 border-2 border-gray-400 border-t-transparent"></div>
                <img v-else :src="IconDelete" alt="minus" class="w-3 h-3 object-contain" />
              </button>

              <span class="text-sm font-bold w-4 text-center text-gray-800">{{ getCartQuantity(menu.id) }}</span>

              <button @click.stop="quickAddToCart(menu, $event)" :disabled="animatingPlus[menu.id]" class="w-6 h-6 flex items-center justify-center bg-customer-primary rounded-full transition-transform active:scale-90 disabled:opacity-50">
                <div v-if="animatingPlus[menu.id]" class="animate-spin rounded-full h-3 w-3 border-2 border-white border-t-transparent"></div>
                <img v-else :src="AddWhite" alt="plus" class="w-3 h-3 object-contain" />
              </button>
            </div>
            
            <button @click.stop="quickAddToCart(menu, $event)"
                    class="absolute bottom-2 right-2 w-8 h-8 bg-white/95 backdrop-blur-sm rounded-full flex items-center justify-center text-customer-primary shadow-sm transition-all duration-300 origin-center"
                    :class="getCartQuantity(menu.id) > 0 ? 'opacity-0 scale-50 pointer-events-none z-0' : 'opacity-100 scale-100 active:scale-90 z-10'">
              <div v-if="animatingPlus[menu.id]" class="animate-spin rounded-full h-4 w-4 border-2 border-customer-primary border-t-transparent"></div>
              <img v-else :src="AddGreen" alt="add" class="w-4 h-4 object-contain" />
            </button>
          </div>

          <div class="px-1">
            <h3 class="text-with-shadow text-[15px] leading-tight mt-1 font-medium text-gray-900">{{ menu.name }}</h3>
            <p class="text-with-shadow text-[15px] mt-0.5 font-bold text-gray-900">{{ Number(menu.price).toFixed(2) }}฿</p>
          </div>
        </div>
      </div>

      <div v-if="!isLoading && menusWithoutImages.length > 0" class="flex flex-col gap-3">
        <div v-for="menu in menusWithoutImages" :key="menu.id" @click="goToMenu(menu)" class="flex items-center justify-between bg-white p-4 rounded-2xl shadow-sm border border-gray-100 active:scale-[0.98] transition-all duration-300 cursor-pointer">
          <div class="flex flex-col">
            <h3 class="text-lg font-medium text-black">{{ menu.name }}</h3>
            <p class="font-bold text-black">{{ Number(menu.price).toFixed(2) }}฿</p>
          </div>
          
          <div class="relative flex items-center justify-end w-28 h-10">
            <div @click.stop class="absolute right-0 flex items-center bg-gray-50 rounded-full p-1 border border-gray-100 gap-2 transition-all duration-300 origin-right"
                 :class="getCartQuantity(menu.id) > 0 ? 'opacity-100 scale-100 z-10' : 'opacity-0 scale-50 pointer-events-none z-0'">

              <button @click.stop="updateCartQuantity(menu, -1, $event)" :disabled="animatingMinus[menu.id]" class="w-8 h-8 flex items-center justify-center text-gray-400 active:bg-gray-200 transition-colors bg-white rounded-full shadow-sm active:scale-90 disabled:opacity-50">
                <div v-if="animatingMinus[menu.id]" class="animate-spin rounded-full h-4 w-4 border-2 border-gray-400 border-t-transparent"></div>
                <img v-else :src="IconDelete" alt="minus" class="w-4 h-4 object-contain" />
              </button>

              <span class="w-4 text-center font-bold text-lg text-gray-800">{{ getCartQuantity(menu.id) }}</span>

              <button @click.stop="quickAddToCart(menu, $event)" :disabled="animatingPlus[menu.id]" class="w-8 h-8 bg-customer-primary text-white rounded-full flex items-center justify-center shadow-md active:scale-90 transition-transform disabled:opacity-50">
                <div v-if="animatingPlus[menu.id]" class="animate-spin rounded-full h-4 w-4 border-2 border-white border-t-transparent"></div>
                <img v-else :src="AddWhite" alt="plus" class="w-4 h-4 object-contain" />
              </button>
            </div>

            <button @click.stop="quickAddToCart(menu, $event)"
                    class="absolute right-0 w-10 h-10 bg-customer-primary text-white rounded-full flex items-center justify-center shadow-lg transition-all duration-300 origin-center"
                    :class="getCartQuantity(menu.id) > 0 ? 'opacity-0 scale-50 pointer-events-none z-0' : 'opacity-100 scale-100 active:scale-90 z-10'">
              <div v-if="animatingPlus[menu.id]" class="animate-spin rounded-full h-5 w-5 border-2 border-white border-t-transparent"></div>
              <img v-else :src="AddWhite" alt="add" class="w-5 h-5 object-contain" />
            </button>
          </div>
        </div>
      </div>

    </div>
  </div>
</template>
