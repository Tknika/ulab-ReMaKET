<template>
  <RouterView />
  <!-- Quien suplanta no puede fijar la contraseña del usuario: no se le bloquea la web. -->
  <ForceChangePasswordModal v-if="user?.must_change_password && !isImpersonating" />
  <ImpersonationBanner />
</template>

<script setup lang="ts">
import { onMounted } from 'vue'
import { useAuth } from '@/composables/useAuth'
import ForceChangePasswordModal from '@/components/ForceChangePasswordModal.vue'
import ImpersonationBanner from '@/components/ImpersonationBanner.vue'

const { fetchMe, user, isImpersonating } = useAuth()
onMounted(() => { fetchMe() })
</script>
