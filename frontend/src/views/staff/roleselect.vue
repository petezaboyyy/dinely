<script setup>
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { useStaffStore } from '../../stores/staff.js'

const router = useRouter()
const staffStore = useStaffStore()
const selected = ref(null)
const loading = ref(false)
const error = ref('')
const username = ref('')
const password = ref('')
const showPassword = ref(false)

// Detect if we arrived via Google SSO
const isSSOMode = computed(() => !!localStorage.getItem('sso_session'))
const ssoStoreId = computed(() => localStorage.getItem('store_id'))

const roles = [
  {
    key: 'admin',
    label: 'Admin',
    desc: 'Full system management',
    icon: 'manage_accounts',
    requiresLogin: true,
  },
  {
    key: 'cashier',
    label: 'Cashier',
    desc: 'Manage tables and payments',
    icon: 'point_of_sale',
    requiresLogin: true,
  },
  {
    key: 'kitchen',
    label: 'Kitchen',
    desc: 'View and manage orders',
    icon: 'restaurant',
    requiresLogin: true,
  },
]

async function handleConfirm() {
  if (!selected.value) return

  if (!username.value || !password.value) {
    error.value = 'Please enter username and password'
    return
  }
  loading.value = true
  error.value = ''
  try {
    await staffStore.login(username.value, password.value, ssoStoreId.value, selected.value)
    const roleRedirect = { admin: '/staff/menu', cashier: '/table', kitchen: '/kitchen' }
    router.push(roleRedirect[staffStore.role] || '/staff/menu')
  } catch (err) {
    error.value = err.response?.data?.detail || 'Invalid username or password'
    loading.value = false
  }
}
</script>

<template>
  <div class="staff-page flex items-center justify-center px-4 py-10">
    <div class="staff-modal border border-gray-100 p-6 sm:p-8 w-full max-w-sm">

      <div class="flex flex-col items-center text-center mb-6">
        <div class="w-16 h-16 rounded-full bg-orange-50 flex items-center justify-center mb-4">
          <span class="material-symbols-outlined text-4xl text-staff-primary">{{ isSSOMode ? 'verified_user' : 'badge' }}</span>
        </div>
        <h1 class="staff-title">Select Role</h1>
        <p class="staff-subtitle mt-1">Sign in with your staff credentials</p>
      </div>

      <div class="space-y-3 mb-6">
        <button
          v-for="r in roles"
          :key="r.key"
          @click="selected = r.key"
          :disabled="loading"
          class="w-full flex items-center gap-4 p-4 rounded-2xl bg-white border shadow-sm text-left transition-all active:scale-[0.98] disabled:active:scale-100"
          :class="selected === r.key
            ? 'border-staff-primary ring-2 ring-staff-primary bg-orange-50/40'
            : 'border-gray-100 hover:border-orange-200'"
        >
          <span
            class="w-12 h-12 shrink-0 rounded-full flex items-center justify-center transition-colors"
            :class="selected === r.key ? 'bg-staff-primary text-white' : 'bg-orange-50 text-staff-primary'"
          >
            <span class="material-symbols-outlined text-2xl">{{ r.icon }}</span>
          </span>
          <div class="flex-1 min-w-0">
            <p class="text-base font-bold text-gray-900">{{ r.label }}</p>
            <p class="text-xs text-gray-500">{{ r.desc }}</p>
          </div>
          <span class="material-symbols-outlined text-xl" :class="selected === r.key ? 'text-staff-primary' : 'text-gray-300'">
            {{ selected === r.key ? 'check_circle' : 'lock' }}
          </span>
        </button>
      </div>

      <!-- Credentials (shown when a role is selected) -->
      <div v-if="selected" class="space-y-4 mb-4">
        <div>
          <label class="staff-label block mb-1.5">Username</label>
          <input
            v-model="username"
            type="text"
            placeholder="Enter username"
            class="staff-input"
          />
        </div>
        <div>
          <label class="staff-label block mb-1.5">Password</label>
          <div class="relative">
            <input
              v-model="password"
              :type="showPassword ? 'text' : 'password'"
              placeholder="Enter password"
              @keyup.enter="handleConfirm"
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
      </div>

      <p v-if="error" class="text-xs text-red-500 bg-red-50 rounded-xl px-3 py-2 mb-3">{{ error }}</p>

      <button
        @click="handleConfirm"
        :disabled="!selected || loading"
        class="staff-btn w-full py-3"
      >
        {{ loading ? 'Signing in...' : 'Continue' }}
      </button>

      <button
        @click="staffStore.signOut()"
        :disabled="loading"
        class="w-full mt-3 rounded-xl text-sm text-red-500 hover:text-red-600 hover:bg-red-50 font-semibold py-2.5 transition-all active:scale-95 disabled:opacity-50"
      >
        Sign Out
      </button>

    </div>
  </div>
</template>
