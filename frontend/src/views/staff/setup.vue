<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import api from '../../api.js'

const router = useRouter()
const username = ref('')
const password = ref('')
const confirmPassword = ref('')
const displayName = ref('')
const showPassword = ref(false)
const error = ref('')
const loading = ref(false)

onMounted(async () => {
  const res = await api.get('/staff/has_admin')
  if (res.data.has_admin) router.push({ name: 'login' })
  // router.push('/staff/login')
})

const handleSetup = async () => {
  if (!username.value || !password.value || !displayName.value) {
    error.value = 'Please fill in all fields'
    return
  }
  if (password.value !== confirmPassword.value) {
    error.value = 'Passwords do not match'
    return
  }
  loading.value = true
  error.value = ''
  try {
    await api.post('/staff/setup', {
      username: username.value,
      password: password.value,
      display_name: displayName.value,
      role: 'admin',
      is_active: true
    })
    router.push({ name: 'login' })
    // router.push('/staff/login')
  } catch (err) {
    error.value = err.response?.data?.detail || 'Failed to create admin'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="staff-page flex items-center justify-center px-4 py-10">
    <div class="staff-modal border border-gray-100 p-6 sm:p-8 w-full max-w-sm">
      <div class="flex flex-col items-center text-center mb-8">
        <div class="w-16 h-16 rounded-full bg-orange-50 flex items-center justify-center mb-4">
          <span class="material-symbols-outlined text-4xl text-staff-primary">admin_panel_settings</span>
        </div>
        <h1 class="staff-title">Setup Admin</h1>
        <p class="staff-subtitle mt-1">Create your first admin account</p>
      </div>

      <div class="space-y-4">
        <div>
          <label class="staff-label block mb-1.5">Display Name</label>
          <input v-model="displayName" type="text" placeholder="Enter display name"
            class="staff-input" />
        </div>

        <div>
          <label class="staff-label block mb-1.5">Username</label>
          <input v-model="username" type="text" placeholder="Enter username"
            class="staff-input" />
        </div>

        <div>
          <label class="staff-label block mb-1.5">Password</label>
          <div class="relative">
            <input v-model="password" :type="showPassword ? 'text' : 'password'" placeholder="Enter password"
              class="staff-input pr-11" />
            <button type="button" @click="showPassword = !showPassword"
              class="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-staff-primary transition-colors">
              <span class="material-symbols-outlined text-lg">{{ showPassword ? 'visibility_off' : 'visibility' }}</span>
            </button>
          </div>
        </div>

        <div>
          <label class="staff-label block mb-1.5">Confirm Password</label>
          <input v-model="confirmPassword" :type="showPassword ? 'text' : 'password'" placeholder="Confirm password"
            class="staff-input" />
        </div>

        <p v-if="error" class="text-xs text-red-500 bg-red-50 rounded-xl px-3 py-2">{{ error }}</p>

        <button @click="handleSetup" :disabled="loading"
          class="staff-btn w-full py-3">
          {{ loading ? 'Creating...' : 'Create Admin' }}
        </button>
      </div>
    </div>
  </div>
</template>
