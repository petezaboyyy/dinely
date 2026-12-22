<script setup>
import { ref, onMounted, onUnmounted, computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useStaffStore } from '../../../stores/staff.js'
import api from '@/services/api.js'
import StaffShell from '@/components/StaffShell.vue'

const router = useRouter()
const route = useRoute()
const staffStore = useStaffStore()

const currentTimeStr = ref('')
const timerInterval = ref(null)
const orderCountInterval = ref(null)

const activeOrdersCount = computed(() => staffStore.activeOrdersCount)
const user = ref({
  display_name: localStorage.getItem('display_name') || 'Chef Member',
  role: localStorage.getItem('role') || 'KITCHEN',
  name: localStorage.getItem('name') || ''
})

const fetchActiveCount = async () => {
  // The Active Orders page polls the same data and reports its own count
  if (route.name === 'staff-kitchen') return
  try {
    const res = await api.get('/order_item/kitchen_order')

    // Backend now only returns PREPARING items; group the way the Active Orders page does
    const uniqueCards = new Set(res.data.map(item => item.table_id ? `table_${item.table_id}` : `order_${item.order_id}`))
    staffStore.activeOrdersCount = uniqueCards.size

  } catch (err) {
    // Keep the last known count rather than claiming there are no orders
    console.error("Layout Fetch Error:", err)
  }
}

const updateTime = () => {
  const now = new Date()
  currentTimeStr.value = now.toLocaleTimeString('th-TH', {
    hour: '2-digit', minute: '2-digit', second: '2-digit'
  })
}

const logout = () => {
  staffStore.switchRole()
  router.push({ name: 'role-select' })
}

const navItems = computed(() => [
  { route: 'staff-kitchen', icon: 'receipt_long', label: 'Active Orders', badge: activeOrdersCount.value },
  { route: 'staff-kitchen-history', icon: 'history', label: 'History' },
  { route: 'staff-kitchen-inventory', icon: 'inventory_2', label: 'Inventory' },
])

onMounted(() => {
  updateTime()
  fetchActiveCount()

  timerInterval.value = setInterval(updateTime, 1000)
  orderCountInterval.value = setInterval(fetchActiveCount, 5000)
})

onUnmounted(() => {
  clearInterval(timerInterval.value)
  clearInterval(orderCountInterval.value)
})
</script>

<template>
  <StaffShell
    title="Kitchen Display"
    icon="restaurant"
    :items="navItems"
    @logout="logout"
  >
    <template #sidebar-extra>
      <div class="mx-3 mb-3 rounded-2xl bg-gray-50 px-4 py-3">
        <p class="text-[10px] font-semibold text-gray-400 uppercase tracking-widest leading-none mb-1.5">Kitchen Time</p>
        <p class="text-xl font-bold text-gray-900 leading-none tabular-nums">{{ currentTimeStr }}</p>
      </div>
    </template>

    <RouterView />
  </StaffShell>
</template>
