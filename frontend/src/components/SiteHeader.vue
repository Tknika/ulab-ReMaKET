<template>
  <header class="site-header">
    <div class="container h-16 flex items-center justify-between">
      <!-- Logo -->
      <RouterLink
        :to="`/${currentLocale}`"
        class="flex items-center gap-2 no-underline"
        aria-label="Remaket"
      >
        <img src="/images/logo_remaket.png" alt="Remaket" class="block h-14 w-auto" />
      </RouterLink>

      <!-- Desktop nav -->
      <nav class="nav items-center">
        <RouterLink
          v-for="link in navLinks"
          :key="link.to"
          :to="link.to"
          class="text-sm font-medium no-underline transition-colors hover:text-[var(--brand)]"
          style="color: var(--muted)"
          active-class="!text-[var(--brand)]"
        >
          {{ t(link.label) }}
        </RouterLink>
      </nav>

      <!-- Right controls -->
      <div class="flex items-center gap-3">
        <LanguageSwitcher />
        <UserMenu v-if="isAuthenticated" />
        <RouterLink
          v-else
          :to="`/${currentLocale}/login`"
          class="button-primary text-sm px-4 py-2 no-underline"
        >
          {{ t('nav.login') }}
        </RouterLink>
        <MobileMenuToggle :open="mobileOpen" @toggle="mobileOpen = !mobileOpen" />
      </div>
    </div>

    <!-- Mobile collapsible -->
    <div class="header-collapsible container" :class="{ 'is-open': mobileOpen }">
      <RouterLink
        v-for="link in navLinks"
        :key="link.to + '_m'"
        :to="link.to"
        class="text-sm font-medium py-2 no-underline"
        style="color: var(--muted)"
        @click="mobileOpen = false"
      >
        {{ t(link.label) }}
      </RouterLink>
    </div>
  </header>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useAuth } from '@/composables/useAuth'
import { useLocale } from '@/composables/useLocale'
import { useNavigation } from '@/composables/useNavigation'
import LanguageSwitcher from './LanguageSwitcher.vue'
import UserMenu from './UserMenu.vue'
import MobileMenuToggle from './MobileMenuToggle.vue'

const { t } = useI18n()
const { isAuthenticated } = useAuth()
const { currentLocale } = useLocale()
const { navLinks } = useNavigation()

const mobileOpen = ref(false)
</script>
