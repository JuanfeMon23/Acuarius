<template>
  <div class="mx-auto max-w-3xl space-y-5 px-4 py-6">
    <UiPageHeader
      title="Mi perfil"
      :description="profileApi.displayName.value ? `Sesión de ${profileApi.displayName.value}. Gestiona tus datos y tu contraseña.` : 'Gestiona tus datos y tu contraseña.'"
    />

    <div v-if="profileApi.error.value" class="space-y-3">
      <UiAlert variant="danger" title="No pudimos cargar tu perfil" :message="profileApi.error.value" />
      <UiButton variant="secondary" @click="profileApi.load()">Intentar de nuevo</UiButton>
    </div>

    <div v-else-if="profileApi.loading.value && !profileApi.profile.value" class="flex items-center justify-center gap-2 py-16 text-text-muted" role="status">
      <UiSpinner size="md" color="primary" />
      <span>Cargando tu perfil…</span>
    </div>

    <template v-else-if="profileApi.profile.value">
      <ProfilePersonalCard :profile="profileApi.profile.value" :save="profileApi.save" />
      <ProfilePasswordCard :change="profileApi.changePassword" />
    </template>
  </div>
</template>

<script setup lang="ts">
// Cualquier paciente con sesión: sin tag (el backend no lo exige).
definePageMeta({ leo: {} })
useHead({ title: 'Mi perfil' })

const profileApi = useAccountProfile()
onMounted(() => profileApi.load())
</script>
