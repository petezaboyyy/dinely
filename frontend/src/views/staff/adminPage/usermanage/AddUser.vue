<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { toastError } from '@/services/notify'
import { useRouter } from 'vue-router'
import api from '@/services/api'
import { useCacheStore } from '@/stores/cache'
import SelectMenu from '@/components/SelectMenu.vue'

onMounted(() => { document.body.style.overflow = 'hidden' })
onUnmounted(() => { document.body.style.overflow = '' })

const router = useRouter()
const cache = useCacheStore()

const form = ref({
  id: null,
  fullName: '',
  username: '',
  role: '',
  password: '',
})

const errors = ref({})
const loading = ref(false)

const roles = ref(['admin', 'kitchen', 'cashier'])

const closeModal = () => {
  router.back()
}

const validateForm = () => {
  errors.value = {}
  let isValid = true

  if (!form.value.fullName.trim()) {
    errors.value.fullName = 'Full Name is required'
    isValid = false
  }

  if (!form.value.username.trim()) {
    errors.value.username = 'Username is required'
    isValid = false
  }

  if (!form.value.role) {
    errors.value.role = 'Please select a role'
    isValid = false
  }

  if (form.value.password.length < 6) {
    errors.value.password = 'Password must be at least 6 characters'
    isValid = false
  }

  return isValid
}

const saveUser = async () => {
  if (!validateForm()) return

  loading.value = true

  try {
    await new Promise(resolve => setTimeout(resolve, 800))

    const storedUsers = JSON.parse(localStorage.getItem('appUsers')) || []

    const payload = {
      username: form.value.username,      
      display_name: form.value.fullName,
      password: form.value.password,
      role: form.value.role.toLowerCase(), 
      is_active: true     
    }

    await api.post('/staff/create', payload)
    cache.invalidate('users')
    router.push({ name: 'staff-users' })

  } catch (err) {
    console.error(err)
    toastError('An error occurred while creating user')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <div
      v-if="loading"
      class="fixed inset-0 z-[60] cursor-wait bg-white/20"
    ></div>

    <div class="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
      <div class="absolute inset-0 bg-gray-900/50 backdrop-blur-sm"></div>

      <div class="staff-modal relative w-full max-w-2xl max-h-[90vh] flex flex-col overflow-hidden">

        <div class="flex items-start justify-between gap-4 px-6 sm:px-8 pt-6 pb-4">
          <div>
            <h3 class="text-2xl font-bold text-gray-900">
              Create New User
            </h3>
            <p class="staff-subtitle mt-1">
              Add a new member to your organization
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

        <div class="flex-1 overflow-y-auto px-6 sm:px-8 pt-2 pb-8">
          <div class="grid grid-cols-1 gap-5 sm:grid-cols-2">

            <div class="sm:col-span-2">
              <label for="add-user-fullname" class="staff-label">
                Full Name *
              </label>

              <input
                id="add-user-fullname"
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
              <label for="add-user-username" class="staff-label">
                Username *
              </label>

              <input
                id="add-user-username"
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
              <label for="add-user-password" class="staff-label">
                Password *
              </label>

              <input
                id="add-user-password"
                v-model="form.password"
                type="password"
                placeholder="Minimum 8 characters"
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
                :options="roles.map(role => ({ value: role, label: role.charAt(0).toUpperCase() + role.slice(1) }))"
                placeholder="Select Role"
                class="mt-2"
                button-class="staff-input"
              />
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
            class="staff-btn"
          >
            {{ loading ? 'Creating...' : 'Create User' }}
          </button>
        </div>

      </div>
    </div>
  </Teleport>
</template>