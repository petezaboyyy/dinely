<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useStaffStore } from '../../stores/staff.js'
import api from '../../services/api.js'

const router = useRouter()
const staffStore = useStaffStore()
const error = ref('')

onMounted(async () => {
  // The OAuth callback set an HttpOnly session cookie and deliberately did not
  // pass the token in the URL. Ask the server for the non-secret claims instead
  // of decoding a token here, so the JWT never reaches JavaScript at all.
  try {
    const { data } = await api.get('/session')
    const storeId = data.store_id

    staffStore.setGoogleAuth(storeId)

    if (!data.is_registered) {
      router.replace('/staff/register')
    } else {
      router.replace({ name: 'role-select' })
    }
  } catch (err) {
    error.value = err.response?.status === 401
      ? 'Sign-in did not complete. Please try again.'
      : 'Failed to process login: ' + (err.response?.data?.detail || err.message)
  }
})
</script>

<template>
  <div class="staff-page flex items-center justify-center px-4 py-10">
    <div class="staff-modal border border-gray-100 p-8 w-full max-w-sm text-center">
      <div v-if="error" class="flex flex-col items-center space-y-4">
        <div class="w-16 h-16 rounded-full bg-red-50 flex items-center justify-center">
          <span class="material-symbols-outlined text-4xl text-red-400">error</span>
        </div>
        <p class="text-sm text-red-500">{{ error }}</p>
        <button @click="$router.push('/staff/login')" class="staff-btn w-full py-3">
          Back to login
        </button>
      </div>
      <div v-else class="flex flex-col items-center space-y-4 py-4">
        <div class="animate-spin inline-block w-8 h-8 border-4 border-staff-primary border-t-transparent rounded-full"></div>
        <p class="staff-subtitle">Signing you in...</p>
      </div>
    </div>
  </div>
</template>
