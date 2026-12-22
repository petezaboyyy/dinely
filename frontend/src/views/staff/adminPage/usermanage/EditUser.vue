<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { toastError } from '@/services/notify'
import { useRouter, useRoute } from 'vue-router'
import api from '@/services/api'
import { useCacheStore } from '@/stores/cache'
import SelectMenu from '@/components/SelectMenu.vue'

onMounted(() => { document.body.style.overflow = 'hidden' })
onUnmounted(() => { document.body.style.overflow = '' })

const router = useRouter()
const cache = useCacheStore()
const route = useRoute()
const userId = route.params.id

const form = ref({
  fullName: '',
  username: '',
  role: '',
  password: '',
  is_active: true,
})

const errors = ref({})
const loading = ref(false)
const saving = ref(false)
const isOwner = ref(false)

const roles = ref(['admin', 'kitchen', 'cashier'])

const fetchUser = async () => {
  loading.value = true
  try {
    const res = await api.get(`/staff/${userId}`)
    const data = res.data
    isOwner.value = data.is_owner || false
    form.value = {
      fullName: data.display_name,
      username: data.username,
      role: data.role ? data.role.toLowerCase().trim() : '',
      password: '',
      is_active: data.is_active,
    }
  } catch (err) {
    console.error('Fetch Error:', err)
    toastError('User not found')
    closeModal()
  } finally {
    loading.value = false
  }
}

onMounted(fetchUser)

// Validation
const validateForm = () => {
  errors.value = {}
  let isValid = true

  if (!form.value.fullName.trim()) {
    errors.value.fullName = 'Full Name is required'
    isValid = false
  }

  if (!form.value.username.trim()) {
    errors.value.username = 'Username is Required'
    isValid = false
  }

  if (!form.value.role) {
    errors.value.role = 'Please select a role'
    isValid = false
  }

  if (form.value.password && form.value.password.length < 8) {
    errors.value.password = 'Password must be at least 8 characters'
    isValid = false
  }

  return isValid
}

const saveUser = async () => {
  if (!validateForm()) return

  saving.value = true

  try {
    const payload = {
      username: form.value.username,
      display_name: form.value.fullName,
    }

    if (!isOwner.value) {
      payload.role = form.value.role.toLowerCase()
      payload.is_active = form.value.is_active
    }

    if (form.value.password && form.value.password.length >= 8) {
      payload.password = form.value.password
    }

    await api.patch(`/staff/${userId}`, payload)
    cache.invalidate('users')
    router.push({ name: 'staff-users' })

  } catch (err) {
    console.error('Update Error:', err)
    toastError(err.response?.data?.detail || 'Failed to update user')
  } finally {
    saving.value = false
  }
}

const closeModal = () => {
  router.push({ name: 'staff-users' })
}
</script>

<template>
  <Teleport to="body">
    <div
      v-if="loading || saving"
      class="fixed inset-0 z-[60] cursor-wait bg-white/20"
    ></div>

    <div class="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
      <div class="absolute inset-0 bg-gray-900/50 backdrop-blur-sm"></div>

      <div class="staff-modal relative w-full max-w-2xl max-h-[90vh] flex flex-col overflow-hidden">

        <div class="flex items-start justify-between gap-4 px-6 sm:px-8 pt-6 pb-4">
          <div>
            <h3 class="text-2xl font-bold text-gray-900">
              Edit User Profile
            </h3>
            <p class="staff-subtitle mt-1">
              Update member information
            </p>
          </div>

          <button
            @click="closeModal"
            aria-label="Close"
            class="w-10 h-10 shrink-0 rounded-full bg-gray-100 text-gray-500 flex items-center justify-center transition active:scale-90 hover:bg-gray-200 hover:text-gray-700"
          >
            <span class="material-symbols-outlined">close</span>
          </button>
        </div>

        <div class="flex-1 space-y-8 overflow-y-auto px-6 sm:px-8 pt-2 pb-8">

          <template v-if="loading && !form.fullName">
            <div
              aria-hidden="true"
              data-skeleton="edit-user"
              class="grid grid-cols-1 gap-5 sm:grid-cols-2"
            >
              <div class="sm:col-span-2">
                <span class="staff-label">Full Name *</span>
                <span data-skeleton-field class="skeleton-block mt-2 h-[46px] rounded-xl"></span>
              </div>
              <div>
                <span class="staff-label">Username *</span>
                <span data-skeleton-field class="skeleton-block mt-2 h-[46px] rounded-xl"></span>
              </div>
              <div>
                <span class="staff-label">New Password (Optional)</span>
                <span data-skeleton-field class="skeleton-block mt-2 h-[46px] rounded-xl"></span>
              </div>
              <div class="sm:col-span-2">
                <span class="staff-label">User Role *</span>
                <span data-skeleton-field class="skeleton-block mt-2 h-[46px] rounded-xl"></span>
              </div>
              <div class="sm:col-span-2 flex items-center gap-3 p-4 bg-gray-50 rounded-2xl">
                <span class="skeleton-block w-11 h-6 shrink-0 rounded-full"></span>
                <span class="skeleton-line h-4 w-28"></span>
              </div>
            </div>
            <p class="sr-only" role="status">Loading user profile…</p>
          </template>

          <div v-else class="grid grid-cols-1 gap-5 sm:grid-cols-2">

            <div class="sm:col-span-2">
              <label for="edit-user-fullname" class="staff-label">
                Full Name *
              </label>

              <input
                id="edit-user-fullname"
                v-model="form.fullName"
                type="text"
                placeholder="Enter full name..."
                class="staff-input mt-2"
                :class="errors.fullName ? 'border-red-400' : ''"
              />

              <p
                v-if="errors.fullName"
                class="mt-1 text-xs text-red-500"
              >
                {{ errors.fullName }}
              </p>
            </div>

            <div>
              <label for="edit-user-username" class="staff-label">
                Username *
              </label>

              <input
                id="edit-user-username"
                v-model="form.username"
                type="text"
                placeholder="Enter username..."
                class="staff-input mt-2"
                :class="errors.username ? 'border-red-400' : ''"
              />

              <p
                v-if="errors.username"
                class="mt-1 text-xs text-red-500"
              >
                {{ errors.username }}
              </p>
            </div>

            <div>
              <label for="edit-user-password" class="staff-label">
                New Password (Optional)
              </label>

              <input
                id="edit-user-password"
                v-model="form.password"
                type="password"
                placeholder="Enter new password..."
                class="staff-input mt-2"
                :class="errors.password ? 'border-red-400' : ''"
              />

              <p
                v-if="errors.password"
                class="mt-1 text-xs text-red-500"
              >
                {{ errors.password }}
              </p>
            </div>

            <div class="sm:col-span-2">
              <label class="staff-label">
                User Role *
              </label>

              <SelectMenu
                v-model="form.role"
                :disabled="isOwner"
                :options="roles.map(role => ({ value: role, label: role.charAt(0).toUpperCase() + role.slice(1) }))"
                placeholder="Select Role"
                class="mt-2"
                button-class="staff-input disabled:bg-gray-100 disabled:text-gray-400"
              />
              <p v-if="isOwner" class="mt-1.5 text-xs text-amber-600">Store owner's role cannot be changed</p>
            </div>

            <div class="sm:col-span-2 flex items-center gap-3 p-4 bg-gray-50 rounded-2xl">
              <label class="relative inline-flex items-center" :class="isOwner ? 'cursor-not-allowed opacity-50' : 'cursor-pointer'">
                <input type="checkbox" v-model="form.is_active" :disabled="isOwner" aria-label="Account active" class="sr-only peer">
                <div class="w-11 h-6 bg-gray-200 peer-focus-visible:ring-2 peer-focus-visible:ring-staff-primary/30 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-staff-primary"></div>
              </label>
              <span class="text-sm font-semibold text-gray-700">
                {{ form.is_active ? 'Account Active' : 'Account Disabled' }}
              </span>
              <span v-if="isOwner" class="text-xs text-amber-600 ml-auto">Owner cannot be deactivated</span>
            </div>

          </div>
        </div>

        <div class="flex justify-end gap-3 border-t border-gray-100 px-6 sm:px-8 py-4">
          <button
            @click="closeModal"
            class="staff-btn-ghost"
          >
            Cancel
          </button>

          <button
            @click="saveUser"
            :disabled="loading || saving"
            class="staff-btn disabled:cursor-not-allowed"
          >
            <svg v-if="saving" class="animate-spin h-4 w-4 text-white" viewBox="0 0 24 24">
              <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4" fill="none"></circle>
              <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
            </svg>
            <span>{{ saving ? 'Saving...' : loading ? 'Loading...' : 'Save Changes' }}</span>
          </button>
        </div>

      </div>
    </div>
  </Teleport>
</template>