// App-wide replacements for window.alert and window.confirm. The state here
// is rendered once by components/AppNotifications.vue, mounted in App.vue,
// so any page or store can call these without adding markup of its own.
import { reactive } from 'vue'

export const notifyState = reactive({
  toasts: [],
  dialog: null,
})

let nextId = 1

// type: 'error' | 'success' | 'info'
export function toast(message, type = 'info', timeout = 4000) {
  const id = nextId++
  // AppNotifications runs the countdown bar for `timeout` ms and dismisses
  // the toast when it ends, so hovering a toast pauses both together.
  notifyState.toasts.push({ id, message: String(message ?? ''), type, timeout })
  return id
}

export const toastError = (message) => toast(message, 'error', 5000)
export const toastSuccess = (message) => toast(message, 'success')

export function dismissToast(id) {
  const i = notifyState.toasts.findIndex(t => t.id === id)
  if (i >= 0) notifyState.toasts.splice(i, 1)
}

// Resolves true when confirmed, false when cancelled. A dialog opened while
// another is showing cancels the first one.
export function confirmDialog({
  title,
  message = '',
  confirmText = 'OK',
  cancelText = 'Cancel',
  danger = false,
} = {}) {
  if (notifyState.dialog) notifyState.dialog.resolve(false)
  return new Promise(resolve => {
    notifyState.dialog = { title, message, confirmText, cancelText, danger, resolve }
  })
}

export function settleDialog(result) {
  const d = notifyState.dialog
  if (!d) return
  notifyState.dialog = null
  d.resolve(result)
}
