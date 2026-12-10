<template>
  <button
    ref="buttonRef"
    type="button"
    class="btn-icon"
    :title="label"
    :aria-label="label"
    aria-haspopup="menu"
    :aria-expanded="open"
    @click="toggle"
  >
    <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
      <path d="M3 10a1.5 1.5 0 113 0 1.5 1.5 0 01-3 0zm5.5 0a1.5 1.5 0 113 0 1.5 1.5 0 01-3 0zM14 10a1.5 1.5 0 113 0 1.5 1.5 0 01-3 0z" />
    </svg>
  </button>
  <!-- Fuera de la tabla: su contenedor tiene scroll y recortaría el menú. -->
  <Teleport to="body">
    <div
      v-if="open"
      ref="menuRef"
      role="menu"
      class="fixed w-60 rounded-2xl shadow-xl py-1 z-50"
      :style="{ top: `${position.top}px`, right: `${position.right}px`, background: 'var(--surface-strong)', border: '1px solid var(--line)' }"
      @keydown="onKeydown"
    >
      <template v-for="(item, i) in items" :key="item.label">
        <hr v-if="item.danger && i > 0" style="border-color: var(--line)" class="my-1" />
        <button
          type="button"
          role="menuitem"
          class="block w-full text-left px-4 py-2 text-sm hover:bg-[var(--surface)] focus:bg-[var(--surface)] focus:outline-none transition-colors"
          :style="{ color: item.danger ? '#dc2626' : 'var(--ink)' }"
          @click="choose(item)"
        >
          {{ item.label }}
        </button>
      </template>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref } from 'vue'

export interface RowMenuItem {
  label: string
  danger?: boolean
  action: () => void
}

defineProps<{ label: string; items: RowMenuItem[] }>()

const open = ref(false)
const buttonRef = ref<HTMLButtonElement | null>(null)
const menuRef = ref<HTMLDivElement | null>(null)
const position = ref({ top: 0, right: 0 })

function menuItems(): HTMLButtonElement[] {
  return [...(menuRef.value?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]') ?? [])]
}

async function show() {
  const rect = buttonRef.value!.getBoundingClientRect()
  position.value = { top: rect.bottom + 4, right: window.innerWidth - rect.right }
  open.value = true
  document.addEventListener('mousedown', onOutside)
  window.addEventListener('scroll', close, true)
  window.addEventListener('resize', close)
  await nextTick()
  menuItems()[0]?.focus()
}

function close() {
  if (!open.value) return
  open.value = false
  document.removeEventListener('mousedown', onOutside)
  window.removeEventListener('scroll', close, true)
  window.removeEventListener('resize', close)
}

function toggle() {
  if (open.value) close()
  else void show()
}

function choose(item: RowMenuItem) {
  close()
  item.action()
}

function onOutside(event: MouseEvent) {
  const target = event.target as Node
  if (!menuRef.value?.contains(target) && !buttonRef.value?.contains(target)) close()
}

function onKeydown(event: KeyboardEvent) {
  const items = menuItems()
  const current = items.indexOf(document.activeElement as HTMLButtonElement)
  if (event.key === 'Escape') {
    close()
    buttonRef.value?.focus()
  } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault()
    const step = event.key === 'ArrowDown' ? 1 : -1
    items[(current + step + items.length) % items.length]?.focus()
  } else if (event.key === 'Tab') {
    close()
  }
}

onBeforeUnmount(close)
</script>
