<template>
  <div class="user-menu" ref="menuRef">
    <button
      class="flex items-center gap-2 px-3 py-2 rounded-xl transition-all duration-150 hover:bg-[var(--surface)] font-medium"
      style="color: var(--ink)"
      @click="open = !open"
    >
      <span class="w-8 h-8 rounded-full flex items-center justify-center text-white text-sm font-bold"
        style="background: var(--brand)">
        {{ initials }}
      </span>
      <span class="text-sm">{{ user?.first_name }}</span>
      <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
      </svg>
    </button>

    <div
      v-if="open"
      class="absolute right-0 mt-2 w-48 rounded-2xl shadow-xl py-1 z-50"
      style="background: var(--surface-strong); border: 1px solid var(--line)"
    >
      <RouterLink
        :to="`/${currentLocale}/profile`"
        class="block px-4 py-2 text-sm hover:bg-[var(--surface)] transition-colors no-underline"
        style="color: var(--ink)"
        @click="open = false"
      >
        {{ t('nav.profile') }}
      </RouterLink>
      <hr style="border-color: var(--line)" class="my-1" />
      <button
        class="block w-full text-left px-4 py-2 text-sm hover:bg-[var(--surface)] transition-colors"
        style="color: #dc2626"
        @click="handleLogout"
      >
        {{ t('nav.logout') }}
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import { useAuth } from '@/composables/useAuth'
import { useLocale } from '@/composables/useLocale'

const { t } = useI18n()
const router = useRouter()
const { user, logout } = useAuth()
const { currentLocale } = useLocale()

const open = ref(false)
const menuRef = ref<HTMLElement | null>(null)

const initials = computed(() => {
  if (!user.value) return '?'
  return (user.value.first_name[0] ?? '') + (user.value.last_name[0] ?? '')
})

function handleLogout() {
  logout()
  open.value = false
  router.push(`/${currentLocale.value}`)
}

function handleClickOutside(e: MouseEvent) {
  if (menuRef.value && !menuRef.value.contains(e.target as Node)) {
    open.value = false
  }
}

onMounted(() => document.addEventListener('click', handleClickOutside))
onUnmounted(() => document.removeEventListener('click', handleClickOutside))
</script>
