<script setup>
import { ref, computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useStaffStore } from '../../stores/staff.js'

const route = useRoute()
const router = useRouter()
const staffStore = useStaffStore()

const isOpen = ref(false)

const navigationBars = [
  { route: 'staff-menu', icon: 'menu_book', label: 'Menu', roles: ['admin'] },
  { route: 'staff-tables', icon: 'table_restaurant', label: 'Tables', roles: ['admin'] },
  { route: 'staff-users', icon: 'group', label: 'Users', roles: ['admin'] },
  { route: 'staff-statistics', icon: 'analytics', label: 'Statistics', roles: ['admin'] },
  { route: 'staff-settings', icon: 'settings', label: 'Settings', roles: ['admin'] },
]

const visibleTabs = computed(() => {
  return navigationBars.filter(tab =>
    tab.roles.includes(staffStore.role)
  )
})

const isActive = (routeName) => {
  return route.name === routeName
}

const goTo = (name) => {
  router.push({ name })
  isOpen.value = false
}

const logout = () => {
  staffStore.switchRole()
  router.push({ name: 'role-select' })
}

watch(isOpen, (open) => {
  document.body.style.overflow = open ? 'hidden' : ''
})
</script>

<template>
  <div class="flex min-h-screen bg-staff-surface">

    <!-- (Mobile) -->
    <div
      v-if="isOpen"
      @click="isOpen = false"
      class="fixed inset-0 bg-black/40 backdrop-blur-sm z-40 md:hidden"
    ></div>

    <aside
      :class="[
        'fixed inset-y-0 left-0 md:inset-auto md:sticky md:top-3 z-50 bg-white w-64 shrink-0 h-[100dvh] md:h-[calc(100dvh-1.5rem)] md:m-3 rounded-r-[2rem] md:rounded-[2rem] shadow-2xl md:shadow-sm md:border md:border-gray-100 transition-transform duration-300 flex flex-col overflow-hidden',
        isOpen ? 'translate-x-0' : '-translate-x-full md:translate-x-0'
      ]"
    >
      <!-- Header -->
      <div class="px-5 pt-6 pb-4 flex items-center justify-between gap-3">
        <div class="flex items-center gap-3 min-w-0">
          <div class="w-10 h-10 shrink-0 rounded-full bg-staff-primary text-white flex items-center justify-center shadow-md shadow-staff-primary/30">
            <span class="material-symbols-outlined text-xl">storefront</span>
          </div>
          <h1 class="text-lg font-bold text-gray-900 truncate">
            Admin Panel
          </h1>
        </div>

        <button
          class="md:hidden w-9 h-9 shrink-0 rounded-full bg-gray-100 text-gray-600 flex items-center justify-center transition-transform active:scale-90 hover:bg-gray-200"
          aria-label="Close menu"
          @click="isOpen = false"
        >
          <span class="material-symbols-outlined text-xl">close</span>
        </button>
      </div>

      <!-- Nav Menu -->
      <nav class="flex-1 overflow-y-auto px-3 py-2 space-y-1.5">
        <button
          v-for="item in visibleTabs"
          :key="item.route"
          @click="goTo(item.route)"
          :aria-current="isActive(item.route) ? 'page' : undefined"
          :class="[
            'group flex items-center gap-3 w-full pl-2 pr-4 py-2 rounded-full transition-all duration-200 text-left active:scale-95',
            isActive(item.route)
              ? 'bg-staff-primary text-white shadow-md shadow-staff-primary/30'
              : 'text-gray-500 hover:bg-orange-50 hover:text-staff-primary'
          ]"
        >
          <span
            :class="[
              'material-symbols-outlined text-xl w-9 h-9 shrink-0 rounded-full flex items-center justify-center transition-colors',
              isActive(item.route)
                ? 'bg-white/20 text-white'
                : 'bg-gray-100 text-gray-500 group-hover:bg-white group-hover:text-staff-primary'
            ]"
          >
            {{ item.icon }}
          </span>

          <span class="font-semibold text-sm">
            {{ item.label }}
          </span>
        </button>
      </nav>

      <!-- footer -->
      <div class="p-3 border-t border-gray-100">
        <button
          @click="logout"
          class="group flex items-center gap-3 w-full pl-2 pr-4 py-2 rounded-full text-red-500 hover:bg-red-50 transition-all active:scale-95"
        >
          <span class="material-symbols-outlined text-xl w-9 h-9 shrink-0 rounded-full bg-red-50 flex items-center justify-center group-hover:bg-white transition-colors">
            logout
          </span>
          <span class="font-semibold text-sm">Logout</span>
        </button>
      </div>

    </aside>


    <div class="flex-1 min-w-0 flex flex-col bg-staff-surface">

      <!-- (Mobile) -->
      <header class="md:hidden px-4 pt-4 pb-1 flex items-center gap-3">
        <button class="staff-icon-btn" aria-label="Open menu" @click="isOpen = true">
          <span class="material-symbols-outlined">menu</span>
        </button>
        <span class="text-base font-bold text-gray-900">Admin Panel</span>
      </header>
      <main class="flex-1 min-w-0 bg-staff-surface">
        <router-view />
      </main>

    </div>

  </div>
</template>
