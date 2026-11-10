<template>
  <div class="mx-auto max-w-4xl space-y-5 px-4 py-6">
    <UiPageHeader title="Mi familia" description="Comparte tus resultados con las personas que tú elijas, y consulta los que ellas compartan contigo." />

    <UiAlert variant="info" title="Qué se comparte">
      <ul class="list-disc space-y-1 pl-5">
        <li>Por defecto <strong>no se comparte nada</strong>, aunque estés en un grupo familiar.</li>
        <li>Tú decides, persona por persona, con quién compartes tus resultados. Puedes dejar de compartir cuando quieras.</li>
        <li>Quien recibe lo que compartes puede ver tus resultados y descargarlos. No ve nada más de tu cuenta.</li>
        <li>Solo ves los resultados de otra persona si ella decidió compartirlos contigo.</li>
      </ul>
    </UiAlert>

    <div v-if="familyApi.error.value" class="space-y-3">
      <UiAlert variant="danger" title="No pudimos cargar tu grupo familiar" :message="familyApi.error.value" />
      <UiButton variant="secondary" @click="familyApi.load()">Intentar de nuevo</UiButton>
    </div>

    <div v-else-if="familyApi.loading.value && !overview" class="flex items-center justify-center gap-2 py-16 text-text-muted" role="status">
      <UiSpinner size="md" color="primary" />
      <span>Cargando tu grupo familiar…</span>
    </div>

    <template v-else-if="overview">
      <!-- Invitaciones recibidas -->
      <UiCard v-if="overview.invitations_received.length" title="Invitaciones que recibiste" description="Alguien te invitó a su grupo familiar. Unirte no comparte nada por sí solo.">
        <ul class="divide-y divide-border">
          <li v-for="invitation in overview.invitations_received" :key="invitation.id" class="flex flex-col gap-3 py-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p class="font-medium">{{ invitation.inviter_display_name }}</p>
              <p class="text-xs text-text-muted">{{ expiryText(invitation.expires_at) }}</p>
            </div>
            <LeoCan tag="acuarius.family.respond">
              <div class="flex gap-2">
                <UiButton class="flex-1 sm:flex-none" :loading="familyApi.busy.value === `inv:${invitation.id}`" :disabled="!!familyApi.busy.value" @click="familyApi.accept(invitation.id)">Aceptar</UiButton>
                <UiButton class="flex-1 sm:flex-none" variant="secondary" :disabled="!!familyApi.busy.value" @click="familyApi.reject(invitation.id)">Rechazar</UiButton>
              </div>
            </LeoCan>
          </li>
        </ul>
      </UiCard>

      <!-- Mi grupo -->
      <UiCard as="section" title="Mi grupo familiar" aria-label="Mi grupo familiar">
        <div v-if="!overview.group" class="space-y-1 py-2">
          <p class="font-medium">Todavía no tienes un grupo familiar.</p>
          <p class="text-sm text-text-muted">Invita a un familiar con su documento. Cuando acepte, ustedes quedan en el mismo grupo.</p>
        </div>

        <template v-else>
          <ul class="divide-y divide-border">
            <li v-for="member in overview.group.members" :key="member.patient_id" class="flex flex-col gap-3 py-3 sm:flex-row sm:items-center sm:justify-between">
              <div class="flex flex-wrap items-center gap-2">
                <span class="font-medium">{{ member.is_me ? 'Tú' : member.display_name }}</span>
                <span v-if="member.is_me" class="text-sm text-text-muted">({{ member.display_name }})</span>
                <UiStatusBadge v-if="member.is_creator" variant="primary" label="Creó el grupo" />
              </div>

              <div v-if="!member.is_me" class="flex flex-wrap items-center gap-3">
                <LeoCan tag="acuarius.family.manage">
                  <UiCheckbox
                    :model-value="isSharingWith(overview, member.patient_id)"
                    :label="`Compartir mis resultados con ${member.display_name}`"
                    :disabled="!!familyApi.busy.value"
                    @update:model-value="(enabled: boolean) => familyApi.setShare(member.patient_id, enabled, member.display_name)"
                  />
                  <UiButton
                    v-if="canRemove(overview.group, member)"
                    variant="danger-ghost"
                    size="sm"
                    :aria-label="`Quitar a ${member.display_name} del grupo`"
                    :disabled="!!familyApi.busy.value"
                    @click="toRemove = member"
                  >Quitar</UiButton>
                </LeoCan>
              </div>
            </li>
          </ul>

          <LeoCan tag="acuarius.family.manage">
            <div class="mt-4 border-t border-border pt-4">
              <UiButton variant="danger-ghost" :disabled="!!familyApi.busy.value" @click="leaveOpen = true">Salir del grupo</UiButton>
            </div>
          </LeoCan>
        </template>
      </UiCard>

      <!-- Resultados que comparten conmigo -->
      <UiCard v-if="overview.shares_received.length" title="Comparten sus resultados contigo">
        <ul class="space-y-1 text-sm">
          <li v-for="share in overview.shares_received" :key="share.patient_id">{{ share.display_name }}</li>
        </ul>
        <template #footer>
          <UiButton variant="secondary" size="sm" to="/resultados">Ver sus resultados</UiButton>
        </template>
      </UiCard>

      <!-- Invitar -->
      <LeoCan tag="acuarius.family.invite">
        <UiCard as="section" title="Invitar a un familiar" description="Escribe el documento de la persona. Por su privacidad, no te diremos si está registrada o no.">
          <form class="space-y-4" novalidate @submit.prevent="onInvite">
            <UiAlert v-if="inviteNotice" variant="info" :message="inviteNotice" data-testid="invite-notice" />
            <UiAlert v-if="invite.formError.value" variant="danger" :message="invite.formError.value" />
            <UiAlert v-if="documentTypes.error.value" variant="danger" data-testid="document-types-error">
              <p>{{ documentTypes.error.value }}</p>
              <UiButton variant="secondary" size="sm" class="mt-2" @click="documentTypes.load()">Reintentar</UiButton>
            </UiAlert>
            <div class="grid gap-4 sm:grid-cols-2">
              <UiFormField name="document_type" label="Tipo de documento" required>
                <UiSelect :options="documentTypes.options.value" :disabled="documentTypes.loading.value" placeholder="Elige una opción" />
              </UiFormField>
              <UiFormField name="document_number" label="Número de documento" required>
                <UiTextInput autocomplete="off" />
              </UiFormField>
            </div>
            <UiButton type="submit" :loading="invite.isSubmitting.value" class="w-full sm:w-auto">Enviar invitación</UiButton>
          </form>
        </UiCard>
      </LeoCan>

      <!-- Invitaciones enviadas -->
      <UiCard v-if="overview.invitations_sent.length" title="Invitaciones que enviaste">
        <ul class="divide-y divide-border">
          <li v-for="invitation in overview.invitations_sent" :key="invitation.id" class="flex flex-col gap-3 py-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p class="font-medium">{{ invitation.invitee_display_name }}</p>
              <p class="text-xs text-text-muted">Esperando respuesta · {{ expiryText(invitation.expires_at) }}</p>
            </div>
            <LeoCan tag="acuarius.family.invite">
              <UiButton variant="secondary" size="sm" :loading="familyApi.busy.value === `inv:${invitation.id}`" :disabled="!!familyApi.busy.value" :aria-label="`Cancelar la invitación a ${invitation.invitee_display_name}`" @click="familyApi.cancel(invitation.id)">
                Cancelar invitación
              </UiButton>
            </LeoCan>
          </li>
        </ul>
      </UiCard>
    </template>

    <UiConfirmModal
      v-model:open="leaveOpen"
      title="¿Salir del grupo familiar?"
      message="Dejarás de compartir tus resultados con el grupo y ya no verás los que compartieron contigo. Para volver, alguien tendrá que invitarte de nuevo."
      confirm-label="Sí, salir"
      :loading="familyApi.busy.value === 'leave'"
      @confirm="onLeave"
    />
    <UiConfirmModal
      :open="!!toRemove"
      :title="`¿Quitar a ${toRemove?.display_name ?? ''} del grupo?`"
      message="Dejará de ver tus resultados y tú los suyos. Esta acción no se puede deshacer, pero podrás invitarla de nuevo."
      confirm-label="Sí, quitar"
      :loading="!!toRemove && familyApi.busy.value === `member:${toRemove.patient_id}`"
      @update:open="(isOpen: boolean) => { if (!isOpen) toRemove = null }"
      @confirm="onRemove"
    />
  </div>
</template>

<script setup lang="ts">
import { canRemove, expiryText, inviteSchema, isSharingWith } from '../utils/familyView'
import type { Member } from '../utils/familyView'

definePageMeta({ leo: { tag: 'acuarius.family.view' } })
useHead({ title: 'Mi familia' })

const familyApi = useFamily()
const documentTypes = useDocumentTypes()
const overview = computed(() => familyApi.overview.value)
const leaveOpen = ref(false)
const toRemove = ref<Member | null>(null)
const inviteNotice = ref<string | null>(null)

const invite = useZodForm(inviteSchema, { initialValues: { document_type: '', document_number: '' } })
const onInvite = invite.submit(async (values) => {
  inviteNotice.value = null
  inviteNotice.value = await familyApi.invite(values.document_type, values.document_number)
  invite.reset()
})

async function onLeave() {
  if (await familyApi.leave()) leaveOpen.value = false
}
async function onRemove() {
  if (!toRemove.value) return
  if (await familyApi.removeMember(toRemove.value.patient_id, toRemove.value.display_name)) toRemove.value = null
}

familyApi.load()
</script>
