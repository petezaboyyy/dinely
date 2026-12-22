<script setup>
import { ref, computed, watch } from 'vue'
import { useSkeletonCount } from '@/composables/useSkeletonCount'
import { confirmDialog, toastError } from '@/services/notify'
import { useRouter, useRoute } from 'vue-router'
import api from '@/services/api'
import { useCacheStore } from '@/stores/cache'
import SelectMenu from '@/components/SelectMenu.vue'

const router = useRouter()
const route = useRoute()
const cache = useCacheStore()
const search = ref('')
const selectedRole = ref('All')
const loading = ref(true)
const users = ref([])
// Loading placeholders: as many cards as last time, up to about two rows.
const skeletonCount = useSkeletonCount('admin-users', () => (loading.value ? null : users.value.length), { max: 8, fallback: 3 })
const selectedStatus = ref('All')

const fetchUsersFromApi = async () => {
  try {
    const res = await api.get('/staff/all')
    users.value = res.data
    cache.set('users', users.value)
  } catch (error) {
    console.error('Error fetching users:', error)
    if (!users.value.length) toastError('Failed to load users data')
  }
}

const fetchUsers = async (force = false) => {
  const cached = cache.get('users')
  if (!force && cached) {
    users.value = cached
    loading.value = false
    if (!cache.isFresh('users')) fetchUsersFromApi()
    return
  }
  loading.value = true
  await fetchUsersFromApi()
  loading.value = false
}

watch(() => route.name, (name) => {
  if (name === 'staff-users') fetchUsers()
}, { immediate: true })

const goToAddUser = () => {
  router.push({ name: 'staff-user-addUser' })
}

const editUser = (user) => {
  router.push({
    name: 'staff-user-edit',
    params: { id: user.id }
  })
}

const uniqueRoles = computed(() => [
  'All',
  ...new Set(users.value.map(u => u.role))
])

const deleteUser = async (user) => {
  if (!(await confirmDialog({
    title: `Delete ${user.display_name}?`,
    message: 'This staff account will be removed and can no longer sign in.',
    confirmText: 'Delete',
    danger: true,
  }))) return
  
  try {
    await api.delete(`/staff/${user.id}`)
    users.value = users.value.filter(u => u.id !== user.id)
    cache.set('users', users.value)
  } catch (error) {
    toastError('Cannot delete user: ' + (error.response?.data?.detail || 'Server Error'))
  }
}

const roleColor = (role) => {
  const r = String(role).toLowerCase()
  if (r === 'admin') return 'bg-red-100 text-red-700 border border-red-200'
  if (r === 'cashier') return 'bg-emerald-100 text-emerald-700 border border-emerald-200'
  if (r === 'kitchen') return 'bg-blue-100 text-blue-700 border border-blue-200'
  return 'bg-slate-100 text-slate-700 border border-slate-200'
}

const getRoleIcon = (role) => {
  const r = String(role).toLowerCase()
  if (r === 'admin') return 'admin_panel_settings' 
  if (r === 'kitchen') return 'chef_hat'            
  if (r === 'cashier') return 'calculate'         
  return 'person'                                  
}

const filteredUsers = computed(() => {
  if (!users.value) return []

  const result = users.value.filter(user => {
    const roleMatch = selectedRole.value === 'All' || user.role === selectedRole.value
    const statusMatch = selectedStatus.value === 'All' || 
                        (selectedStatus.value === 'Active' ? user.is_active : !user.is_active)
    const searchTerm = search.value.toLowerCase()
    const searchMatch = String(user.display_name || '').toLowerCase().includes(searchTerm) || 
                        String(user.username || '').toLowerCase().includes(searchTerm)
    return roleMatch && statusMatch && searchMatch
  })

  return result.sort((a, b) => {
    const nameA = (a.display_name || '').toLowerCase()
    const nameB = (b.display_name || '').toLowerCase()
    return nameA.localeCompare(nameB)
  })
})
</script>

<template>
<div class="staff-page p-4 md:p-8">

  <div class="mb-6 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
    <div>
      <h2 class="staff-title">
        User Management
      </h2>
      <p class="staff-subtitle mt-1">
        Manage system users and permissions
      </p>
    </div>

    <div class="flex flex-col sm:flex-row gap-3 w-full md:w-auto">
      <div class="relative w-full sm:w-72">
        <span class="material-symbols-outlined absolute inset-y-0 left-4 flex items-center text-[20px] text-gray-400 pointer-events-none">
          search
        </span>
        <input
          v-model="search"
          type="text"
          placeholder="Search by name or username..."
          aria-label="Search users"
          class="w-full pl-11 pr-4 py-2.5 bg-white rounded-full border border-gray-100 shadow-sm text-sm text-gray-900 placeholder:text-gray-400 focus:outline-none focus:border-staff-primary focus:ring-2 focus:ring-staff-primary/20 transition"
        />
      </div>

      <button
        @click="goToAddUser"
        class="staff-btn hidden md:inline-flex whitespace-nowrap"
      >
        <span class="material-symbols-outlined text-[18px] leading-none">add</span>
        Create User
      </button>
    </div>
  </div>

  <!-- Filters -->
  <div class="mb-6 flex flex-wrap items-center gap-2">
    <SelectMenu
      v-model="selectedRole"
      :options="[
        { value: 'All', label: 'All Roles' },
        ...uniqueRoles.filter(r => r !== 'All').map(role => ({ value: role, label: role.charAt(0).toUpperCase() + role.slice(1) })),
      ]"
      class="shrink-0"
      button-class="rounded-full bg-white border border-gray-100 shadow-sm pl-5 pr-3 py-2 text-sm font-medium text-gray-700 hover:bg-orange-50 focus:outline-none focus:ring-2 focus:ring-staff-primary/20 transition active:scale-95"
    />

    <SelectMenu
      v-model="selectedStatus"
      :options="[
        { value: 'All', label: 'All Status' },
        { value: 'Active', label: 'Active' },
        { value: 'Inactive', label: 'Inactive' },
      ]"
      class="min-w-[140px] shrink-0"
      button-class="rounded-full bg-white border border-gray-100 shadow-sm pl-5 pr-3 py-2 text-sm font-medium text-gray-700 hover:bg-orange-50 focus:outline-none focus:ring-2 focus:ring-staff-primary/20 transition active:scale-95"
    />

    <div class="text-sm text-gray-500 ml-auto flex items-center whitespace-nowrap">
      Showing
      <span class="font-bold text-gray-900 mx-1">
        {{ filteredUsers.length }}
      </span>
      users
    </div>
  </div>

  <template v-if="loading">
    <div
      aria-hidden="true"
      data-skeleton="users"
      class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4 sm:gap-5"
    >
      <div
        v-for="n in skeletonCount"
        :key="n"
        class="staff-card p-5 flex flex-col gap-4"
      >
        <div class="flex items-center gap-3 min-w-0">
          <span class="skeleton-block w-14 h-14 shrink-0 rounded-full"></span>
          <div class="min-w-0 flex-1">
            <div class="h-6 flex items-center">
              <span class="skeleton-line h-4 w-3/4"></span>
            </div>
            <div class="h-5 flex items-center">
              <span class="skeleton-line h-3 w-1/2"></span>
            </div>
          </div>
        </div>

        <div class="flex flex-wrap items-center gap-2">
          <span class="skeleton-block w-20 h-[26px] rounded-full"></span>
          <span class="skeleton-block w-14 h-6 rounded-full"></span>
        </div>

        <div class="mt-auto flex items-center justify-end gap-2 border-t border-gray-100 pt-3">
          <span class="skeleton-block w-10 h-10 shrink-0 rounded-full"></span>
          <span class="skeleton-block w-10 h-10 shrink-0 rounded-full"></span>
        </div>
      </div>
    </div>
    <p class="sr-only" role="status">Loading users…</p>
  </template>

  <template v-else>
  <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4 sm:gap-5">

    <div
      v-if="filteredUsers.length === 0"
      class="staff-card col-span-full py-10 text-center text-sm text-gray-400"
    >
      No users found
    </div>

    <div
      v-for="user in filteredUsers"
      :key="user.id"
      class="staff-card p-5 flex flex-col gap-4 transition-all duration-200 hover:shadow-md"
    >
      <div class="flex items-center gap-3 min-w-0">
        <div class="relative shrink-0">
          <div
            :class="[
              'w-14 h-14 rounded-full bg-orange-100 text-staff-dark flex items-center justify-center text-xl font-bold uppercase',
              user.is_owner ? 'ring-2 ring-amber-300 ring-offset-2' : ''
            ]"
            aria-hidden="true"
          >
            {{ String(user.display_name || user.username || '?').charAt(0) }}
          </div>
          <span
            :class="[
              'absolute bottom-0 right-0 size-3.5 rounded-full border-2 border-white shadow-sm',
              user.is_active ? 'bg-emerald-500' : 'bg-gray-400'
            ]"
            :title="user.is_active ? 'Active' : 'Inactive'"
          ></span>
        </div>

        <div class="min-w-0 flex-1">
          <div class="flex items-center gap-1.5 min-w-0">
            <p class="font-bold text-gray-900 truncate">
              {{ user.display_name }}
            </p>
            <span
              v-if="user.is_owner"
              class="material-symbols-outlined shrink-0 text-[18px] text-amber-500"
              title="Store owner"
              aria-label="Store owner"
            >workspace_premium</span>
          </div>
          <p class="text-sm text-gray-500 truncate">
            {{ user.username }}
          </p>
        </div>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <span
          :class="[
            'inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold',
            roleColor(user.role)
          ]"
        >
          <span class="material-symbols-outlined text-[14px] leading-none">{{ getRoleIcon(user.role) }}</span>
          {{ user.role.charAt(0).toUpperCase() + user.role.slice(1) }}
        </span>

        <span
          v-if="user.is_owner"
          class="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-700"
        >
          Owner
        </span>

        <span
          :class="[
            'rounded-full px-2.5 py-1 text-xs font-semibold',
            user.is_active ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-500'
          ]"
        >
          {{ user.is_active ? 'Active' : 'Disabled' }}
        </span>
      </div>

      <div class="mt-auto flex items-center justify-end gap-2 border-t border-gray-100 pt-3">
        <button
          @click="editUser(user)"
          :disabled="!user.can_edit"
          aria-label="Edit user"
          title="Edit user"
          class="w-10 h-10 shrink-0 rounded-full bg-gray-50 text-gray-500 flex items-center justify-center transition active:scale-90 hover:bg-orange-50 hover:text-staff-primary
                 disabled:opacity-30 disabled:cursor-not-allowed disabled:active:scale-100 disabled:hover:bg-gray-50 disabled:hover:text-gray-500"
        >
          <span class="material-symbols-outlined text-[20px]">
            edit
          </span>
        </button>
        <button
          @click="deleteUser(user)"
          :disabled="user.is_owner || !user.can_edit"
          aria-label="Delete user"
          title="Delete user"
          class="w-10 h-10 shrink-0 rounded-full bg-gray-50 text-gray-500 flex items-center justify-center transition active:scale-90 hover:bg-red-50 hover:text-red-500
                 disabled:opacity-30 disabled:cursor-not-allowed disabled:active:scale-100 disabled:hover:bg-gray-50 disabled:hover:text-gray-500"
        >
          <span class="material-symbols-outlined text-[20px]">
            delete
          </span>
        </button>
      </div>
    </div>
  </div>

  <button
    @click="goToAddUser"
    aria-label="Create user"
    class="md:hidden fixed bottom-6 right-6 bg-staff-primary text-white h-14 w-14 rounded-full shadow-xl shadow-staff-primary/30 flex items-center justify-center transition active:scale-90"
  >
    <span class="material-symbols-outlined text-2xl">
      add
    </span>
  </button>
  </template>

  <router-view />
</div>
</template>