<script setup>
// Renders the toasts and the confirm dialog from services/notify.js.
// Mounted once in App.vue. Customer pages get the green customer accent,
// staff pages the orange staff accent.
import { computed, watch, nextTick, ref, onMounted, onBeforeUnmount } from 'vue'
import { useRoute } from 'vue-router'
import { notifyState, dismissToast, settleDialog } from '@/services/notify'

const route = useRoute()
const isCustomer = computed(() => route.path.startsWith('/customer'))

const toastStyle = {
  error: { icon: 'error', iconClass: 'text-red-500 bg-red-50', bar: 'bg-red-500' },
  success: { icon: 'check_circle', iconClass: 'text-green-600 bg-green-50', bar: 'bg-green-500' },
  info: { icon: 'info', iconClass: 'text-slate-500 bg-slate-100', bar: 'bg-slate-400' },
}

const dialog = computed(() => notifyState.dialog)
const confirmButton = ref(null)
const cancelButton = ref(null)

const confirmClass = computed(() => {
  if (dialog.value?.danger) return 'bg-red-500 hover:bg-red-600'
  return isCustomer.value ? 'bg-customer-primary hover:bg-customer-dark' : 'bg-staff-primary hover:bg-staff-dark'
})
const dialogIcon = computed(() => (dialog.value?.danger
  ? { name: 'warning', cls: 'text-red-500 bg-red-50' }
  : isCustomer.value
    ? { name: 'help', cls: 'text-customer-primary bg-green-50' }
    : { name: 'help', cls: 'text-staff-primary bg-orange-50' }))

// Destructive dialogs focus Cancel, so a stray Enter does not delete.
watch(dialog, async (d) => {
  if (!d) return
  await nextTick()
  ;(d.danger ? cancelButton.value : confirmButton.value)?.focus()
})

function onKeydown(e) {
  if (!dialog.value) return
  if (e.key === 'Escape') {
    e.preventDefault()
    settleDialog(false)
  }
}
onMounted(() => document.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => document.removeEventListener('keydown', onKeydown))
</script>

<template>
  <Teleport to="body">
    <!-- Toasts -->
    <div
      class="pointer-events-none fixed inset-x-4 top-4 z-[2100] flex flex-col items-stretch gap-2 sm:left-auto sm:right-4 sm:w-96"
      aria-live="polite"
    >
      <TransitionGroup
        enter-from-class="opacity-0 -translate-y-2"
        enter-active-class="transition duration-200 ease-out"
        leave-to-class="opacity-0 translate-x-4"
        leave-active-class="transition duration-150 ease-in"
      >
        <div
          v-for="t in notifyState.toasts"
          :key="t.id"
          :role="t.type === 'error' ? 'alert' : 'status'"
          class="toast pointer-events-auto relative flex items-start gap-3 overflow-hidden rounded-xl border border-slate-200 bg-white p-3 pr-2 shadow-lg shadow-slate-900/10"
        >
          <span
            v-if="t.timeout > 0"
            class="toast-countdown absolute bottom-0 left-0 h-1 w-full origin-left"
            :class="toastStyle[t.type].bar"
            :style="{ animationDuration: `${t.timeout}ms` }"
            @animationend="dismissToast(t.id)"
          ></span>
          <span class="absolute inset-y-0 left-0 w-1" :class="toastStyle[t.type].bar"></span>
          <span
            class="material-symbols-outlined ml-1 shrink-0 rounded-lg p-1 text-[20px] leading-none"
            :class="toastStyle[t.type].iconClass"
            aria-hidden="true"
          >{{ toastStyle[t.type].icon }}</span>
          <p class="flex-1 whitespace-pre-line break-words pt-0.5 text-sm font-medium text-slate-700">{{ t.message }}</p>
          <button
            type="button"
            class="shrink-0 rounded-lg p-1 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-600"
            aria-label="Dismiss"
            @click="dismissToast(t.id)"
          >
            <span class="material-symbols-outlined text-[18px] leading-none">close</span>
          </button>
        </div>
      </TransitionGroup>
    </div>

    <!-- Confirm dialog -->
    <Transition
      enter-from-class="opacity-0"
      enter-active-class="transition duration-150"
      leave-to-class="opacity-0"
      leave-active-class="transition duration-100"
    >
      <div
        v-if="dialog"
        class="fixed inset-0 z-[2000] flex items-center justify-center bg-black/50 p-4 backdrop-blur-sm"
        @click.self="settleDialog(false)"
      >
        <div
          role="alertdialog"
          aria-modal="true"
          aria-labelledby="app-dialog-title"
          aria-describedby="app-dialog-message"
          class="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl"
        >
          <div class="mb-4 flex items-start gap-3">
            <div class="shrink-0 rounded-xl p-2" :class="dialogIcon.cls">
              <span class="material-symbols-outlined text-2xl leading-none" aria-hidden="true">{{ dialogIcon.name }}</span>
            </div>
            <div class="min-w-0 pt-0.5">
              <h3 id="app-dialog-title" class="text-lg font-bold text-slate-900">{{ dialog.title }}</h3>
              <p
                v-if="dialog.message"
                id="app-dialog-message"
                class="mt-1 whitespace-pre-line text-sm text-slate-500"
              >{{ dialog.message }}</p>
            </div>
          </div>

          <div class="flex gap-3">
            <button
              ref="cancelButton"
              type="button"
              class="flex-1 rounded-xl border border-slate-200 py-3 text-sm font-bold text-slate-600 transition-colors hover:bg-slate-50"
              @click="settleDialog(false)"
            >{{ dialog.cancelText }}</button>
            <button
              ref="confirmButton"
              type="button"
              class="flex-1 rounded-xl py-3 text-sm font-bold text-white transition-colors"
              :class="confirmClass"
              @click="settleDialog(true)"
            >{{ dialog.confirmText }}</button>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.toast-countdown {
  animation-name: toast-countdown;
  animation-timing-function: linear;
  animation-fill-mode: forwards;
  opacity: 0.6;
}
.toast:hover .toast-countdown {
  animation-play-state: paused;
}
@keyframes toast-countdown {
  from { transform: scaleX(1); }
  to { transform: scaleX(0); }
}
</style>
