<template>
  <RouterView />
  <!-- Quien suplanta no puede fijar la contraseña del usuario: no se le bloquea la web. -->
  <ForceChangePasswordModal v-if="user?.must_change_password && !isImpersonating" />
  <ImpersonationBanner />
  <NewVersionNotice />
</template>

<script setup lang="ts">
import { onMounted } from 'vue'
import { useAuth } from '@/composables/useAuth'
import { useServerEvents } from '@/composables/useServerEvents'
import ForceChangePasswordModal from '@/components/ForceChangePasswordModal.vue'
import ImpersonationBanner from '@/components/ImpersonationBanner.vue'
import NewVersionNotice from '@/components/NewVersionNotice.vue'

const { fetchMe, user, isImpersonating } = useAuth()
// Avisos del servidor en tiempo real: actualizan los datos de las pantallas.
useServerEvents()
onMounted(() => { fetchMe() })
</script>
