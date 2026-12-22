<script setup>
// Cashier screens (Tables, Checkout) inside the shared left sidebar, the same
// shell the kitchen uses and modelled on the admin panel.
import { useRouter } from 'vue-router'
import { useStaffStore } from '../../../stores/staff.js'
import StaffShell from '@/components/StaffShell.vue'

const router = useRouter()
const staffStore = useStaffStore()

// Checkout is reached from a table, so it keeps Tables highlighted.
const navItems = [
  { route: 'staff-table', match: ['staff-table', 'checkout'], icon: 'table_restaurant', label: 'Tables' },
]

const logout = () => {
  staffStore.switchRole()
  router.push({ name: 'role-select' })
}
</script>

<template>
  <StaffShell
    title="Cashier Display"
    icon="lunch_dining"
    :items="navItems"
    @logout="logout"
  >
    <RouterView />
  </StaffShell>
</template>
