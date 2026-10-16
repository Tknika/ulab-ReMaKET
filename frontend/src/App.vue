<template>
  <RouterView />
  <ForceChangePasswordModal v-if="user?.must_change_password" />
</template>

<script setup lang="ts">
import { onMounted } from 'vue'
import { useAuth } from '@/composables/useAuth'
import ForceChangePasswordModal from '@/components/ForceChangePasswordModal.vue'

const { fetchMe, user } = useAuth()
onMounted(() => { fetchMe() })
</script>
