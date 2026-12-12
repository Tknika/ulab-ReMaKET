<template>
  <!--
    Aviso discreto en una esquina: no bloquea nada ni se recarga solo (se
    perdería lo que se esté escribiendo). Por encima del aviso de suplantación.
  -->
  <div
    v-if="visible"
    class="fixed inset-x-4 z-50 flex items-center gap-3 rounded-xl border border-[var(--line)] bg-[var(--surface-strong)] py-3 pl-4 pr-2 text-sm shadow-lg sm:left-auto sm:max-w-sm"
    :class="isImpersonating ? 'bottom-20' : 'bottom-4'"
    role="status"
    data-testid="new-version-notice"
  >
    <p class="m-0 flex-1 font-medium">{{ t('version_notice.message') }}</p>
    <button type="button" class="button-primary !px-3 !py-1.5 text-sm" @click="reload">
      {{ t('version_notice.reload') }}
    </button>
    <button
      type="button"
      class="btn-icon !h-8 !w-8 !border-0"
      :aria-label="t('version_notice.dismiss')"
      :title="t('version_notice.dismiss')"
      @click="dismiss"
    >
      <span aria-hidden="true" class="text-lg leading-none">×</span>
    </button>
  </div>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { useAuth } from '@/composables/useAuth'
import { useNewVersion } from '@/composables/useNewVersion'

const { t } = useI18n()
const { isImpersonating } = useAuth()
const { visible, reload, dismiss } = useNewVersion()
</script>
