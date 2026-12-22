<script setup>
import { ref, onMounted, computed } from 'vue'
import { toastError } from '@/services/notify'
import { useRouter } from 'vue-router'
import { useCustomerStore } from '../../stores/customer.js'
import { useCacheStore } from '../../stores/cache.js'
import api from '../../api.js'

import IconBack from '../../assets/back_button.png'
import IconCart from '../../assets/cart_icon.png'
import NoImage from '../../assets/default_img.png'
import IconAdd from '../../assets/p_w.png'
import IconDelete from '../../assets/n_b.png'

const router = useRouter()
const customerStore = useCustomerStore()
const cache = useCacheStore()

const isLoading = ref(true)
const menu = ref({
  id: 0,
  name: '',
  price: 0,
  description: '',
  image: ''
})

const quantity = ref(1)
const note = ref('')
const cartItemId = ref(null)
const isEditMode = computed(() => !!cartItemId.value)

// Empty Array for Add-on
const availableAddons = ref([])
const selectedAddons = ref([])

const totalCartItems = computed(() => {
  if (!customerStore.cartItems) return 0
  return customerStore.cartItems.reduce((total, item) => total + item.quantity, 0)
})

const totalPrice = computed(() => {
  const addonsPrice = selectedAddons.value.reduce((sum, addon) => sum + addon.price, 0)
  return (menu.value.price + addonsPrice) * quantity.value
})

const increaseQty = () => quantity.value++
const decreaseQty = () => {
  const minQty = isEditMode.value ? 0 : 1
  if (quantity.value > minQty) quantity.value--
}

const isAdding = ref(false)

const submitCart = async () => {
  // No customer means no live session; the home page says so.
  if (!customerStore.customerId) {
    router.replace({ name: 'customer-home' })
    return
  }

  isAdding.value = true
  try {
    const addOnsDict = {}
    selectedAddons.value.forEach(a => {
      addOnsDict[a.name] = String(a.price)
    })

    if (isEditMode.value) {
      if (quantity.value <= 0) {
        // Delete cart item
        await api.delete(`/cart_item/${cartItemId.value}`, { sessionType: 'customer' })
      } else {
        // Update existing cart item
        await api.patch(`/cart_item/${cartItemId.value}`, {
          quantity: quantity.value,
          add_ons: Object.keys(addOnsDict).length > 0 ? addOnsDict : null,
          notes: note.value || null
        }, { sessionType: 'customer' })
      }
    } else {
      // Create new cart item
      await api.post('/cart_item/create', {
        customer_id: customerStore.customerId,
        menu_item_id: menu.value.id,
        quantity: quantity.value,
        add_ons: Object.keys(addOnsDict).length > 0 ? addOnsDict : null,
        notes: note.value || null
      }, { withCredentials: true, sessionType: 'customer' })
    }

    // Refresh cart from backend
    const res = await api.get(`/cart_item/get_customer/${customerStore.customerId}`, {
      withCredentials: true,
      sessionType: 'customer'
    })
    customerStore.cartItems = res.data
    cache.set('customerCartItems', res.data)

    setTimeout(() => {
      router.push({ name: 'customer-home' })
    }, 300)
  } catch (err) {
    console.error('Cart error:', err)
    if (customerStore.isSessionGone(err)) {
      customerStore.endSession()
      router.replace({ name: 'customer-home' })
      return
    }
    toastError(isEditMode.value ? 'Failed to update cart' : 'Failed to add to cart')
    isAdding.value = false
  }
}

// check image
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

// NoImage
const displayImage = computed(() => {
  return isValidImage(menu.value.image) ? menu.value.image : NoImage
})

onMounted(async () => {
  // This page only works for an item handed over by the menu or the cart.
  // Opened directly, or with a broken item id, there is nothing to show.
  let passedId = 0
  try {
    passedId = Number(JSON.parse(history.state?.menuData || 'null')?.id)
  } catch { /* treated as no id below */ }
  if (!Number.isInteger(passedId) || passedId <= 0) {
    router.replace({ name: 'customer-home' })
    return
  }

  if (history.state && history.state.menuData) {
    // get data
    const passedData = JSON.parse(history.state.menuData)
    menu.value = { ...menu.value, ...passedData }

    console.log('[menu] passedData:', passedData)
    console.log('[menu] menu.value.id:', menu.value.id, 'cartItemId:', passedData.cartItemId)

    // get Description & Add-ons
    try {
      const res = await api.get(`/menu_item/${menu.value.id}`, {
        withCredentials: true,
        sessionType: 'customer'
      })

      console.log('[menu] API response add_ons:', res.data.add_ons)

      // update discription
      if (res.data.description) {
        menu.value.description = res.data.description
      }

      // update Add-ons (dict format: {name: price_string})
      const addOns = res.data.add_ons || res.data.addons
      if (addOns && typeof addOns === 'object' && !Array.isArray(addOns) && Object.keys(addOns).length > 0) {
        availableAddons.value = Object.entries(addOns).map(([name, price]) => ({
          name,
          price: Number(price || 0)
        }))
      }

    } catch (error) {
      console.error('Failed to fetch menu details from backend:', error)
      if (customerStore.isSessionGone(error)) {
        customerStore.endSession()
        router.replace({ name: 'customer-home' })
        return
      }
      // The item id does not exist (or was deleted).
      if (error?.response?.status === 404) {
        router.replace({ name: 'customer-home' })
        return
      }
    }

    // edit mode: restore cart item state
    if (passedData.cartItemId) {
      cartItemId.value = passedData.cartItemId
    }
    if (passedData.note) note.value = passedData.note
    if (passedData.quantity) quantity.value = passedData.quantity
    // restore selected addons - match against availableAddons so checkbox v-model uses same references
    if (passedData.addons && typeof passedData.addons === 'object' && !Array.isArray(passedData.addons) && Object.keys(passedData.addons).length > 0) {
      const addonNames = Object.keys(passedData.addons)
      selectedAddons.value = availableAddons.value.filter(a => addonNames.includes(a.name))
      console.log('[menu] restored selectedAddons:', addonNames, '→ matched:', selectedAddons.value.length)
    } else if (Array.isArray(passedData.addons) && passedData.addons.length > 0) {
      const addonNames = passedData.addons.map(a => a.name)
      selectedAddons.value = availableAddons.value.filter(a => addonNames.includes(a.name))
      console.log('[menu] restored selectedAddons (array):', addonNames, '→ matched:', selectedAddons.value.length)
    }
    console.log('[menu] availableAddons:', availableAddons.value.length, 'selectedAddons:', selectedAddons.value.length)
  }
  isLoading.value = false
})
</script>

<template>
  <div class="min-h-screen bg-customer-bg font-sans pb-48">
    
    <div class="relative h-[40vh] bg-gray-200">
      
      <div 
        class="absolute inset-0 bg-cover bg-center transition-all duration-300"
        :style="{ backgroundImage: `url('${displayImage}')` }"
      ></div>

      <div class="absolute inset-0 bg-black/10"></div>

      <button @click="router.back()" class="absolute top-5 left-5 w-11 h-11 bg-white/95 backdrop-blur-md rounded-full flex items-center justify-center text-customer-primary shadow-lg shadow-customer-shadow/30 active:scale-95 transition-transform duration-150 touch-manipulation z-10 cursor-pointer">
        <img :src="IconBack" alt="Back" class="w-8 h-8 object-contain" />
      </button>

      <button @click="router.push({ name: 'customer-cart' })" class="absolute top-5 right-5 w-11 h-11 bg-white/95 backdrop-blur-md rounded-full flex items-center justify-center text-customer-primary shadow-lg shadow-customer-shadow/30 active:scale-95 transition-transform duration-150 touch-manipulation z-10 cursor-pointer">
          <img :src="IconCart" alt="Cart" class="w-7 h-7 object-contain" />
          <span v-if="totalCartItems > 0" class="absolute -top-1.5 -right-1.5 bg-red-500 text-white text-[11px] font-bold w-5 h-5 rounded-full flex items-center justify-center border-2 border-white shadow-sm">
            {{ totalCartItems }}
          </span>
      </button>
    </div>

    <div class="relative bg-customer-bg rounded-t-[2rem] -mt-6 pt-6 px-6 z-20">
      <div class="w-12 h-1.5 bg-gray-300 rounded-full mx-auto mb-6"></div>

      <template v-if="isLoading">
      <!-- Name and price come with the page, so they show for real; the
           description and add-ons wait on the request and get placeholders. -->
      <div v-if="menu.name" class="flex justify-between items-start mb-2">
        <h1 class="text-[28px] font-black text-black leading-tight max-w-[70%]">{{ menu.name }}</h1>
        <p class="text-[28px] font-black text-customer-primary">{{ Number(menu.price).toFixed(2) }}฿</p>
      </div>
      <div aria-hidden="true" data-skeleton="menu-item">
        <div v-if="!menu.name" class="flex justify-between items-start gap-4 mb-2">
          <div class="h-[35px] flex items-center w-[60%]"><span class="skeleton-line h-7 w-full"></span></div>
          <div class="h-[35px] flex items-center"><span class="skeleton-line h-7 w-24"></span></div>
        </div>
        <div class="mb-6 space-y-2 py-1">
          <span class="skeleton-line h-3.5 w-full"></span>
          <span class="skeleton-line h-3.5 w-2/3"></span>
        </div>
        <h3 class="text-lg font-black text-black mb-3">Additional Request</h3>
        <div class="h-[50px] rounded-xl overflow-hidden"><span class="skeleton-block"></span></div>
      </div>
      <p class="sr-only" role="status">Loading menu item…</p>
      </template>

      <template v-else>
      <div class="flex justify-between items-start mb-2">
        <h1 class="text-[28px] font-black text-black leading-tight max-w-[70%]">{{ menu.name }}</h1>
        <p class="text-[28px] font-black text-customer-primary">{{ Number(menu.price).toFixed(2) }}฿</p>
      </div>

      <p class="text-gray-500 text-[15px] font-medium leading-relaxed mb-6">
        {{ menu.description || 'No description available.' }}
      </p>

      <div v-if="availableAddons.length > 0">
        <h3 class="text-lg font-black text-black mb-3">Add-on</h3>
        <div class="space-y-3 mb-6">
          <label v-for="addon in availableAddons" :key="addon.name" class="flex items-center justify-between cursor-pointer group">
            <div class="flex items-center gap-3">
              <input type="checkbox" :value="addon" v-model="selectedAddons" class="hidden" />

              <div :class="[
                'w-6 h-6 rounded flex items-center justify-center transition-colors border-2',
                selectedAddons.find(a => a.name === addon.name) ? 'bg-customer-primary border-customer-primary text-white' : 'border-gray-300 text-transparent'
              ]">
                <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg>
              </div>
              
              <span class="text-[16px] font-medium text-black">{{ addon.name }}</span>
            </div>
            <span v-if="addon.price > 0" class="text-[16px] font-medium text-black">+{{ Number(addon.price).toFixed(2) }}฿</span>
          </label>
        </div>
      </div>

      <h3 class="text-lg font-black text-black mb-3">Additional Request</h3>
      <input 
        type="text" 
        v-model="note"
        placeholder="Write your request here" 
        class="w-full bg-transparent border border-gray-400 rounded-xl px-4 py-3 text-gray-700 placeholder-gray-500 focus:outline-none focus:border-customer-primary focus:ring-1 focus:ring-customer-primary transition-all"
      >
      </template>
    </div>

    <!-- The cart bar's place while loading, so it does not pop in. -->
    <div v-if="isLoading" class="fixed bottom-0 left-0 right-0 p-5 bg-customer-bg z-30 pb-8" aria-hidden="true">
      <div class="h-[64px] rounded-[1.5rem] overflow-hidden"><span class="skeleton-block !rounded-[1.5rem]"></span></div>
    </div>

    <div v-if="!isLoading" class="fixed bottom-0 left-0 right-0 p-5 bg-customer-bg z-30 pb-8">
      <div class="bg-white/50 backdrop-blur-xl p-2 rounded-[1.5rem] flex items-center justify-between gap-4 shadow-[0_-5px_20px_rgba(0,0,0,0.05)] border border-white">
        
        <div class="flex items-center gap-3 px-2">
          
          <button @click="decreaseQty" class="w-8 h-8 flex items-center justify-center text-black bg-gray-100 rounded-full active:scale-90 transition-transform duration-150 touch-manipulation cursor-pointer">
            <img :src="IconDelete" alt="minus" class="w-4 h-4 object-contain" />
          </button>
          
          <span class="text-lg font-bold w-4 text-center text-black">{{ quantity }}</span>
          
          <button @click="increaseQty" class="w-8 h-8 flex items-center justify-center text-white bg-customer-primary rounded-full active:scale-90 transition-transform duration-150 touch-manipulation cursor-pointer">
            <img :src="IconAdd" alt="plus" class="w-4 h-4 object-contain" />
          </button>
          
        </div>

        <button @click="submitCart" :disabled="isAdding" :class="[
          'flex-1 active:scale-95 transition-transform duration-150 text-white rounded-[1.2rem] py-3 px-4 flex items-center justify-between shadow-lg cursor-pointer disabled:opacity-50 touch-manipulation',
          isEditMode && quantity <= 0 ? 'bg-red-500 shadow-red-500/30' : 'bg-customer-primary shadow-customer-primary/30'
        ]">
          <div class="flex items-center gap-2 font-bold text-[15px]">
            <img v-if="!isAdding" :src="IconCart" alt="Cart" class="w-6 h-6 object-contain" style="filter: brightness(0) invert(1);" >
            <span v-if="isAdding" class="animate-pulse">{{ isEditMode ? 'UPDATING...' : 'ADDING...' }}</span>
            <span v-else-if="isEditMode && quantity <= 0">REMOVE FROM CART</span>
            <span v-else>{{ isEditMode ? 'UPDATE CART' : 'ADD TO CART' }}</span>
          </div>
          <span v-if="!(isEditMode && quantity <= 0)" class="font-bold text-[15px]">{{ Number(totalPrice).toFixed(2) }}฿</span>
        </button>
        
      </div>
    </div>

  </div>
</template>
