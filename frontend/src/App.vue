<script setup>
import { onMounted } from 'vue'
import AppNotifications from '@/components/AppNotifications.vue'

onMounted(() => {
  document.addEventListener('touchstart', function(){}, { passive: true })
})
</script>

<template>
    <router-view />
    <AppNotifications />
</template>
