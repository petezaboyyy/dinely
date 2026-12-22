<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useStaffStore } from '../../stores/staff.js'
import api from '../../services/api.js'

const router = useRouter()
const staffStore = useStaffStore()

const displayName = ref('')
const username = ref('')
const password = ref('')
const confirmPassword = ref('')
const error = ref('')
const loading = ref(false)
const showPassword = ref(false)

const handleRegister = async () => {
  error.value = ''

  if (!displayName.value || !username.value || !password.value || !confirmPassword.value) {
    error.value = 'Please fill in all fields'
    return
  }
  if (password.value.length < 8) {
    error.value = 'Password must be at least 8 characters'
    return
  }
  if (password.value !== confirmPassword.value) {
    error.value = 'Passwords do not match'
    return
  }

  loading.value = true
  try {
    // Authenticated by the HttpOnly session cookie set during the OAuth
    // callback. The endpoint reads that cookie only and has never looked at an
    // Authorization header, so no token is sent or stored here.
    const res = await api.post('/auth/register', {
      username: username.value,
      password: password.value,
      display_name: displayName.value,
    })

    // Registration successful — auto sign in
    staffStore.setRegistered(res.data.username, res.data.role, res.data.csrf_token)

    // Redirect to restaurant settings page
    router.replace('/staff/settings')
  } catch (err) {
    error.value = err.response?.data?.detail || 'Registration failed'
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
          <span class="material-symbols-outlined text-4xl text-staff-primary">person_add</span>
        </div>
        <h1 class="staff-title">Set Up Your Account</h1>
        <p class="staff-subtitle mt-1">Create your admin credentials</p>
      </div>

      <div class="space-y-4">
        <div>
          <label class="staff-label block mb-1.5">Display Name</label>
          <input
            v-model="displayName"
            type="text"
            placeholder="Your display name"
            class="staff-input"
          />
        </div>

        <div>
          <label class="staff-label block mb-1.5">Username</label>
          <input
            v-model="username"
            type="text"
            placeholder="Choose a username"
            class="staff-input"
          />
        </div>

        <div>
          <label class="staff-label block mb-1.5">Password</label>
          <div class="relative">
            <input
              v-model="password"
              :type="showPassword ? 'text' : 'password'"
              placeholder="Min 8 characters"
              class="staff-input pr-11"
            />
            <button
              type="button"
              @click="showPassword = !showPassword"
              class="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-staff-primary transition-colors"
            >
              <span class="material-symbols-outlined text-lg">
                {{ showPassword ? 'visibility_off' : 'visibility' }}
              </span>
            </button>
          </div>
        </div>

        <div>
          <label class="staff-label block mb-1.5">Confirm Password</label>
          <input
            v-model="confirmPassword"
            type="password"
            placeholder="Re-enter password"
            @keyup.enter="handleRegister"
            class="staff-input"
          />
        </div>

        <p v-if="error" class="text-xs text-red-500 bg-red-50 rounded-xl px-3 py-2">{{ error }}</p>

        <button
          @click="handleRegister"
          :disabled="loading"
          class="staff-btn w-full py-3"
        >
          {{ loading ? 'Creating account...' : 'Complete Setup' }}
        </button>
      </div>
    </div>
  </div>
</template>
