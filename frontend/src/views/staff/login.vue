<script setup>
import { ref } from 'vue'
import { useRouter, useRoute } from 'vue-router'

const router = useRouter()
const route = useRoute()

const error = ref('')
if (route.query.error) {
  error.value = 'Sign-in failed. Please try again.'
}

const clearPreviousSession = () => {
  localStorage.removeItem('staff_token')
  localStorage.removeItem('role')
  localStorage.removeItem('display_name')
  localStorage.removeItem('store_id')
  localStorage.removeItem('sso_session')
  localStorage.removeItem('csrf_token')
}

const handleGoogleSSO = () => {
  clearPreviousSession()
  window.location.href = window.location.origin + '/api/login'
}

const handleLineSSO = () => {
  clearPreviousSession()
  window.location.href = window.location.origin + '/api/login/line'
}
</script>

<template>
  <div class="staff-page flex items-center justify-center px-4 py-10">
    <div class="staff-modal border border-gray-100 p-8 w-full max-w-sm">
      <div class="flex flex-col items-center text-center mb-8">
        <div class="w-16 h-16 rounded-full bg-orange-50 flex items-center justify-center mb-4">
          <span class="material-symbols-outlined text-4xl text-staff-primary">storefront</span>
        </div>
        <h1 class="staff-title">Mobile Order</h1>
        <p class="staff-subtitle mt-1">Sign in to manage your store</p>
      </div>

      <div class="space-y-3">
        <!-- Google SSO Button -->
        <button
          @click="handleGoogleSSO"
          class="w-full flex items-center justify-center gap-3 bg-white border border-gray-200 shadow-sm hover:bg-gray-50 text-gray-800 text-sm font-bold py-3 rounded-xl transition-all active:scale-95"
        >
          <svg class="w-5 h-5" viewBox="0 0 24 24">
            <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92a5.06 5.06 0 0 1-2.2 3.32v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.1z"/>
            <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
            <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"/>
            <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"/>
          </svg>
          Sign in with Google
        </button>

        <!-- LINE SSO Button -->
        <button
          @click="handleLineSSO"
          disabled
          class="w-full flex items-center justify-center gap-3 bg-gray-200 border border-gray-200 text-gray-400 text-sm font-bold py-3 rounded-xl"
        >
          <svg class="w-5 h-5 grayscale opacity-50" viewBox="0 0 24 24">
            <circle cx="12" cy="12" r="12" fill="#06C755"/>
            <path d="M12 4.8c-4.14 0-7.5 2.72-7.5 6.07 0 3 2.66 5.52 6.26 6 .24.05.58.16.66.37.08.19.05.48.02.67l-.1.64c-.04.19-.15.74.65.4.8-.34 4.33-2.55 5.9-4.36C19.94 13.08 19.5 11.56 19.5 10.87 19.5 7.52 16.14 4.8 12 4.8z" fill="white"/>
          </svg>
          Sign in with LINE
        </button>

        <p v-if="error" class="text-xs text-red-500 bg-red-50 rounded-xl px-3 py-2">{{ error }}</p>

      </div>
    </div>
  </div>
</template>
