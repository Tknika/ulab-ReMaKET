<template>
  <ModalShell :title="t('gateways.tunnel.title', { name: gateway.name })" max-width="44rem" @close="emit('close')">
    <div class="stack">
      <p class="text-sm">{{ t('gateways.tunnel.intro') }}</p>

      <div class="alert" role="status">
        <p class="font-medium">{{ t('gateways.tunnel.probable') }}: {{ t(`gateways.tunnel.cause.${d.cause}`, params) }}</p>
        <p class="text-sm mt-1">{{ t(`gateways.tunnel.explain.${d.cause}`, params) }}</p>
      </div>
      <p v-if="d.others_up > 0 && d.cause !== 'ISARD_VPN'" class="hint-box text-sm">{{ t('gateways.tunnel.others_ok_note') }}</p>

      <section class="stack" style="gap: 0.5rem">
        <h3 class="font-medium">{{ t('gateways.tunnel.checks_title') }}</h3>
        <ul class="text-sm list-disc pl-5 stack" style="gap: 0.25rem">
          <li v-for="check in CHECKS[d.cause]" :key="check" :data-check="check">{{ t(`gateways.tunnel.check.${check}`, params) }}</li>
        </ul>
      </section>

      <section class="stack" style="gap: 0.5rem">
        <h3 class="font-medium">{{ t('gateways.tunnel.facts_title') }}</h3>
        <dl class="grid gap-x-6 gap-y-2 text-sm" style="grid-template-columns: max-content 1fr">
          <template v-for="fact in facts" :key="fact.key">
            <dt style="color: var(--muted)">{{ t(`gateways.tunnel.fact.${fact.key}`) }}</dt>
            <dd :data-fact="fact.key">{{ fact.value }}</dd>
          </template>
        </dl>
      </section>

      <p class="text-xs" style="color: var(--muted)">{{ t('gateways.tunnel.limit') }}</p>

      <div class="flex gap-3 justify-end">
        <button type="button" class="button-secondary text-sm" @click="emit('open-isard')">{{ t('gateways.tunnel.open_isard') }}</button>
      </div>
    </div>
  </ModalShell>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Gateway, GatewayTunnelDiagnosis, TunnelCause } from '@/types'
import { formatMadridDateTime } from '@/utils/datetime'
import { endpointParts } from '@/utils/gatewayHealth'
import ModalShell from './ModalShell.vue'

// Por qué un gateway en línea no tiene túnel con IsardVDI: la causa probable que
// calcula la API, qué revisar y los datos en los que se basa. Solo administración.
const props = defineProps<{ gateway: Gateway; diagnosis: GatewayTunnelDiagnosis }>()
const emit = defineEmits<{ close: []; 'open-isard': [] }>()

const { t, locale } = useI18n()

type Check = 'dns' | 'udp' | 'route' | 'same_network' | 'remote_vpn' | 'isard_service'

// Lo que hay que revisar para cada causa, de lo más a lo menos probable.
const CHECKS: Record<TunnelCause, Check[]> = {
  DNS: ['dns'],
  ISARD_VPN: ['isard_service', 'remote_vpn'],
  UNREACHABLE: ['route', 'udp', 'same_network'],
  NETWORK_CHANGED: ['udp', 'same_network', 'remote_vpn'],
  PORT_BLOCKED: ['udp', 'remote_vpn', 'same_network'],
  NEVER_CONNECTED: ['udp', 'remote_vpn', 'same_network', 'isard_service'],
  LOST: ['udp', 'remote_vpn', 'isard_service'],
}

const d = computed(() => props.diagnosis)

function fmt(iso: string): string {
  return formatMadridDateTime(iso, locale.value, { dateStyle: 'short', timeStyle: 'short' })
}

const params = computed(() => {
  const { host, port } = endpointParts(d.value.endpoint)
  return {
    host,
    port,
    ip: d.value.endpoint_ip ?? host,
    before: d.value.last_up_wan ?? '—',
    now: props.gateway.wan_address ?? '—',
    total: d.value.others_down + 1,
  }
})

const facts = computed(() => {
  const x = d.value
  const dns =
    x.dns_ok === null
      ? t('gateways.tunnel.no_data')
      : x.dns_ok
        ? t('gateways.tunnel.dns_ok', { ip: x.endpoint_ip ?? '—' })
        : t('gateways.tunnel.dns_failed')
  let ping: string
  if (x.dns_ok === null) ping = t('gateways.tunnel.no_data')
  else if (x.ping_ok === null) ping = t('gateways.tunnel.ping_skipped')
  else if (x.ping_ok) ping = t('gateways.tunnel.ping_ok')
  else ping = x.others_ping_ok ? t('gateways.tunnel.ping_failed_others_ok') : t('gateways.tunnel.ping_failed')
  const handshake = props.gateway.tunnel_handshake_at
  const lastUp = x.last_up_at
    ? x.last_up_wan
      ? t('gateways.tunnel.last_up_from', { date: fmt(x.last_up_at), wan: x.last_up_wan })
      : fmt(x.last_up_at)
    : t('gateways.tunnel.never_with_vpn')
  const others =
    x.others_up + x.others_down === 0
      ? t('gateways.tunnel.others_none')
      : t('gateways.tunnel.others', { up: x.others_up, down: x.others_down })
  return [
    { key: 'endpoint', value: x.endpoint ?? '—' },
    { key: 'dns', value: dns },
    { key: 'ping', value: ping },
    { key: 'handshake', value: handshake ? fmt(handshake) : t('gateways.tunnel.never') },
    { key: 'last_up', value: lastUp },
    { key: 'wan', value: props.gateway.wan_address ?? '—' },
    { key: 'others', value: others },
  ]
})
</script>
