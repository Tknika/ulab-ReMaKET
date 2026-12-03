<template>
  <div class="stack" style="gap: 1rem">
    <div>
      <h3 class="font-bold" style="font-family: var(--font-display)">{{ t('network.title') }}</h3>
      <p class="text-xs" style="color: var(--muted)">{{ t('network.intro') }}</p>
    </div>

    <div class="form-grid">
      <div class="field-row">
        <label for="net-subnet" class="text-sm font-medium" style="color: var(--muted)">{{ t('network.subnet') }}</label>
        <input id="net-subnet" v-model="model.subnet" type="text" class="field font-mono" placeholder="192.168.0.0/24" required />
      </div>
      <div class="field-row">
        <label for="net-router" class="text-sm font-medium" style="color: var(--muted)">{{ t('network.router_ip') }}</label>
        <input id="net-router" v-model="model.router_ip" type="text" class="field font-mono" placeholder="192.168.0.254" required />
        <p class="text-xs" style="color: var(--muted)">{{ t('network.router_ip_hint') }}</p>
      </div>
    </div>

    <div class="stack" style="gap: 0.5rem">
      <label class="flex items-center gap-2 cursor-pointer text-sm font-medium" style="color: var(--muted)">
        <input v-model="model.dhcp_enabled" type="checkbox" class="rounded" />
        {{ t('network.dhcp') }}
      </label>
      <div v-if="model.dhcp_enabled" class="form-grid">
        <div class="field-row">
          <label for="net-dhcp-start" class="text-xs" style="color: var(--muted)">{{ t('network.dhcp_start') }}</label>
          <input id="net-dhcp-start" v-model="model.dhcp_start" type="text" class="field font-mono" />
        </div>
        <div class="field-row">
          <label for="net-dhcp-end" class="text-xs" style="color: var(--muted)">{{ t('network.dhcp_end') }}</label>
          <input id="net-dhcp-end" v-model="model.dhcp_end" type="text" class="field font-mono" />
        </div>
      </div>
      <p class="text-xs" style="color: var(--muted)">{{ t('network.dhcp_hint') }}</p>
    </div>

    <div class="stack" style="gap: 0.5rem">
      <div class="flex items-center justify-between">
        <span class="text-sm font-medium" style="color: var(--muted)">{{ t('network.devices') }}</span>
        <button type="button" class="button-secondary text-xs px-3 py-1.5" @click="addDevice">+ {{ t('network.add_device') }}</button>
      </div>
      <table v-if="model.devices.length" class="data-table">
        <thead>
          <tr>
            <th>{{ t('network.device_name') }}</th>
            <th>{{ t('network.device_ip') }}</th>
            <th>{{ t('network.device_published') }}</th>
            <th>{{ t('network.device_status') }}</th>
            <th><span class="sr-only">{{ t('common.actions') }}</span></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(device, i) in model.devices" :key="i">
            <td><input v-model="device.name" type="text" class="field" maxlength="64" :aria-label="t('network.device_name')" required /></td>
            <td><input v-model="device.ip" type="text" class="field font-mono" maxlength="15" :aria-label="t('network.device_ip')" required /></td>
            <td class="font-mono text-sm">{{ published(device.ip) ?? '—' }}</td>
            <td><DeviceStatusDot :reachable="statuses?.[device.ip.trim()] ?? null" label-visible /></td>
            <td>
              <button type="button" class="btn-icon--danger" :aria-label="t('network.remove_device')" @click="model.devices.splice(i, 1)">✕</button>
            </td>
          </tr>
        </tbody>
      </table>
      <p class="text-xs" style="color: var(--muted)">
        {{ publishedSubnet ? t('network.published_hint', { subnet: publishedSubnet }) : t('network.no_gateway_hint') }}
      </p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import type { MockupNetworkInput } from '@/types'
import { publishedIp } from '@/utils/ipv4'
import DeviceStatusDot from './DeviceStatusDot.vue'

const props = defineProps<{
  /** Subred que ven las máquinas de IsardVDI (la del gateway de la maqueta, si lo tiene). */
  publishedSubnet: string | null
  /** Último estado de cada equipo guardado, por IP local (null: sin datos). */
  statuses?: Record<string, boolean | null>
}>()
const model = defineModel<Required<MockupNetworkInput> & { devices: { name: string; ip: string }[] }>({ required: true })

const { t } = useI18n()

function published(ip: string): string | null {
  return publishedIp(ip, model.value.subnet, props.publishedSubnet)
}

function addDevice() {
  model.value.devices.push({ name: '', ip: '' })
}
</script>
