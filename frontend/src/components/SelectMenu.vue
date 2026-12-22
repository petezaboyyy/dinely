<script setup>
// A themed stand-in for <select>. The open list of a native select is drawn
// by the browser and cannot be styled, so staff pages use this instead.
// The button keeps whatever look the page gives it through buttonClass;
// the list is teleported to <body> so filter bars with overflow-x-auto
// cannot clip it.
import { ref, computed, nextTick, onBeforeUnmount, useId } from 'vue'

const props = defineProps({
  modelValue: { type: [String, Number, null], default: null },
  // [{ value, label }]
  options: { type: Array, required: true },
  placeholder: { type: String, default: 'Select' },
  disabled: { type: Boolean, default: false },
  buttonClass: { type: [String, Array, Object], default: '' },
})
const emit = defineEmits(['update:modelValue', 'change'])

const id = useId()
const open = ref(false)
const active = ref(-1)
const button = ref(null)
const panel = ref(null)
const panelStyle = ref({})

const selectedIndex = computed(() => props.options.findIndex(o => o.value === props.modelValue))
const selectedLabel = computed(() =>
  selectedIndex.value >= 0 ? props.options[selectedIndex.value].label : props.placeholder
)

function place() {
  if (!button.value) return
  const r = button.value.getBoundingClientRect()
  const below = window.innerHeight - r.bottom
  const maxHeight = 256
  const style = { left: `${r.left}px`, minWidth: `${r.width}px` }
  if (below < Math.min(maxHeight, props.options.length * 40 + 16) && r.top > below) {
    style.bottom = `${window.innerHeight - r.top + 4}px`
  } else {
    style.top = `${r.bottom + 4}px`
  }
  panelStyle.value = style
}

function onOutside(e) {
  if (button.value?.contains(e.target) || panel.value?.contains(e.target)) return
  close()
}

function show() {
  if (props.disabled || open.value) return
  place()
  open.value = true
  active.value = selectedIndex.value >= 0 ? selectedIndex.value : 0
  document.addEventListener('pointerdown', onOutside, true)
  window.addEventListener('resize', place)
  window.addEventListener('scroll', onScroll, true)
  nextTick(scrollActiveIntoView)
}

function close() {
  if (!open.value) return
  open.value = false
  document.removeEventListener('pointerdown', onOutside, true)
  window.removeEventListener('resize', place)
  window.removeEventListener('scroll', onScroll, true)
}

// Scrolling the list itself must not move it; scrolling the page does.
function onScroll(e) {
  if (panel.value?.contains(e.target)) return
  place()
}

function choose(i) {
  const opt = props.options[i]
  if (!opt) return
  close()
  button.value?.focus()
  if (opt.value === props.modelValue) return
  emit('update:modelValue', opt.value)
  emit('change', opt.value)
}

function scrollActiveIntoView() {
  panel.value?.querySelector(`[data-index="${active.value}"]`)?.scrollIntoView({ block: 'nearest' })
}

function move(step) {
  const n = props.options.length
  if (!n) return
  active.value = (active.value + step + n) % n
  nextTick(scrollActiveIntoView)
}

function onKeydown(e) {
  if (props.disabled) return
  if (!open.value) {
    if (['ArrowDown', 'ArrowUp', 'Enter', ' '].includes(e.key)) {
      e.preventDefault()
      show()
    }
    return
  }
  switch (e.key) {
    case 'ArrowDown': e.preventDefault(); move(1); break
    case 'ArrowUp': e.preventDefault(); move(-1); break
    case 'Home': e.preventDefault(); active.value = 0; nextTick(scrollActiveIntoView); break
    case 'End': e.preventDefault(); active.value = props.options.length - 1; nextTick(scrollActiveIntoView); break
    case 'Enter':
    case ' ': e.preventDefault(); choose(active.value); break
    case 'Escape': e.preventDefault(); close(); break
    case 'Tab': close(); break
  }
}

onBeforeUnmount(close)
</script>

<template>
  <div class="relative">
    <button
      ref="button"
      type="button"
      :id="`${id}-button`"
      :disabled="disabled"
      aria-haspopup="listbox"
      :aria-expanded="open"
      :aria-controls="`${id}-list`"
      :aria-activedescendant="open && active >= 0 ? `${id}-opt-${active}` : undefined"
      class="w-full flex items-center justify-between gap-2 text-left cursor-pointer disabled:cursor-not-allowed"
      :class="buttonClass"
      @click="open ? close() : show()"
      @keydown="onKeydown"
    >
      <span class="truncate" :class="selectedIndex < 0 ? 'text-slate-400' : ''">{{ selectedLabel }}</span>
      <span
        class="material-symbols-outlined text-[18px] leading-none text-slate-400 transition-transform shrink-0"
        :class="open ? 'rotate-180' : ''"
        aria-hidden="true"
      >expand_more</span>
    </button>

    <Teleport to="body">
      <ul
        v-if="open"
        ref="panel"
        :id="`${id}-list`"
        role="listbox"
        :aria-labelledby="`${id}-button`"
        class="fixed z-[1000] max-h-64 w-max overflow-auto rounded-xl border border-slate-200 bg-white py-1 shadow-lg shadow-slate-900/10"
        :style="panelStyle"
      >
        <li
          v-for="(opt, i) in options"
          :key="opt.value"
          :id="`${id}-opt-${i}`"
          :data-index="i"
          role="option"
          :aria-selected="i === selectedIndex"
          class="mx-1 flex cursor-pointer items-center justify-between gap-4 rounded-lg px-3 py-2 text-sm"
          :class="[
            i === active ? 'bg-orange-50 text-orange-600' : 'text-slate-700',
            i === selectedIndex ? 'font-semibold text-orange-600' : '',
          ]"
          @mouseenter="active = i"
          @click="choose(i)"
        >
          <span>{{ opt.label }}</span>
          <span
            v-if="i === selectedIndex"
            class="material-symbols-outlined text-[18px] leading-none text-orange-500"
            aria-hidden="true"
          >check</span>
        </li>
      </ul>
    </Teleport>
  </div>
</template>
