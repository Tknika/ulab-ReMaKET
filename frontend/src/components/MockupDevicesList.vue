<template>
  <div v-if="devices.length" class="stack text-sm" style="gap: 0.25rem">
    <span class="text-xs font-medium" style="color: var(--muted)">{{ t('network.devices_from_vm') }}</span>
    <ul class="stack" style="gap: 0.125rem">
      <li v-for="d in devices" :key="d.address" class="flex items-center gap-2 flex-wrap">
        <DeviceStatusDot :reachable="d.reachable" />
        <span>{{ d.name }}</span>
        <code class="font-mono" style="color: var(--muted)">{{ d.address }}</code>
      </li>
    </ul>
  </div>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import type { ReservationDeviceInfo } from '@/types'
import DeviceStatusDot from './DeviceStatusDot.vue'

defineProps<{ devices: ReservationDeviceInfo[] }>()
const { t } = useI18n()
</script>
