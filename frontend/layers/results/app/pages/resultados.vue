<template>
  <div class="mx-auto max-w-5xl space-y-5 px-4 py-6">
    <UiPageHeader
      title="Mis resultados"
      description="Aquí encuentras los resultados de tus exámenes cuando el laboratorio los termina."
    />

    <UiCard v-if="resultsApi.options.value.length > 1">
      <div class="max-w-sm">
        <UiFormField label="Ver resultados de" hint="Aparecen las personas de tu familia que decidieron compartir sus resultados contigo.">
          <UiSelect :model-value="resultsApi.patientId.value" :options="resultsApi.options.value" @update:model-value="resultsApi.selectPatient" />
        </UiFormField>
      </div>
    </UiCard>

    <UiAlert v-if="resultsApi.downloadError.value && !selected" variant="danger" title="No se pudo descargar el PDF" :message="resultsApi.downloadError.value" />

    <div v-if="orderStatuses.error.value" class="space-y-3">
      <UiAlert variant="warning" title="No pudimos cargar los nombres de los estados" :message="orderStatuses.error.value" />
      <UiButton variant="secondary" @click="orderStatuses.load()">Intentar de nuevo</UiButton>
    </div>

    <!-- Error de carga -->
    <div v-if="resultsApi.error.value" class="space-y-3">
      <UiAlert variant="danger" title="No pudimos cargar los resultados" :message="resultsApi.error.value" />
      <UiButton variant="secondary" @click="resultsApi.loadList()">Intentar de nuevo</UiButton>
    </div>

    <!-- Cargando (primera vez) -->
    <div v-else-if="resultsApi.loading.value && !resultsApi.data.value" class="flex items-center justify-center gap-2 py-16 text-text-muted" role="status">
      <UiSpinner size="md" color="primary" />
      <span>Cargando tus resultados…</span>
    </div>

    <!-- Vacío -->
    <UiCard v-else-if="resultsApi.data.value && resultsApi.data.value.items.length === 0">
      <div class="space-y-2 py-6 text-center">
        <p class="text-lg font-semibold">Aún no hay resultados para mostrar</p>
        <p class="text-sm text-text-muted">
          <template v-if="resultsApi.patientId.value">{{ resultsApi.ownerName.value }} todavía no tiene resultados disponibles.</template>
          <template v-else>Cuando el laboratorio termine tus exámenes, aparecerán aquí. Si ya pasó el tiempo que te indicaron, consulta con el laboratorio.</template>
        </p>
      </div>
    </UiCard>

    <template v-else-if="resultsApi.data.value">
      <p class="text-sm text-text-muted" aria-live="polite">
        Resultados de <strong class="text-text">{{ resultsApi.ownerName.value }}</strong>
      </p>

      <!-- Móvil: tarjetas -->
      <ul class="space-y-3 sm:hidden" :aria-busy="resultsApi.loading.value || undefined" aria-label="Órdenes con resultados">
        <li v-for="order in resultsApi.data.value.items" :key="order.order_number">
          <UiCard as="article" :padding="'sm'">
            <div class="space-y-3">
              <div class="flex items-start justify-between gap-2">
                <p class="font-semibold">{{ formatDateTime(order.date) }}</p>
                <UiStatusBadge dot :variant="statusOf(order.status).variant" :label="statusOf(order.status).label" />
              </div>
              <p class="text-sm text-text-muted">{{ testsSummary(order.tests) }}</p>
              <div class="flex flex-wrap gap-2">
                <UiButton size="md" class="flex-1" @click="open(order.order_number)">Ver resultados</UiButton>
                <LeoCan v-if="order.has_pdf" tag="acuarius.results.download">
                  <OrderPdfButton :order-number="order.order_number" :loading="resultsApi.downloading.value === order.order_number" :disabled="!!resultsApi.downloading.value" @download="resultsApi.downloadPdf" />
                </LeoCan>
              </div>
            </div>
          </UiCard>
        </li>
      </ul>
      <UiPagination
        class="sm:hidden"
        :page="resultsApi.data.value.page"
        :page-size="resultsApi.data.value.page_size"
        :total="resultsApi.data.value.total"
        @update:page="resultsApi.goToPage"
      />

      <!-- Pantallas amplias: tabla -->
      <UiDataTable
        class="hidden sm:block"
        :columns="columns"
        :rows="rows"
        :loading="resultsApi.loading.value"
        :row-key="(row) => row.order_number"
        :page="resultsApi.data.value.page"
        :page-size="resultsApi.data.value.page_size"
        :total="resultsApi.data.value.total"
        @update:page="resultsApi.goToPage"
      >
        <template #cell-date="{ row }">{{ formatDateTime(row.date) }}</template>
        <template #cell-tests="{ row }">{{ testsSummary(row.tests, 4) }}</template>
        <template #cell-status="{ row }">
          <UiStatusBadge dot :variant="statusOf(row.status).variant" :label="statusOf(row.status).label" />
        </template>
        <template #cell-actions="{ row }">
          <div class="flex justify-end gap-2">
            <UiButton size="sm" @click="open(row.order_number)">Ver resultados</UiButton>
            <LeoCan v-if="row.has_pdf" tag="acuarius.results.download">
              <OrderPdfButton size="sm" :order-number="row.order_number" :loading="resultsApi.downloading.value === row.order_number" :disabled="!!resultsApi.downloading.value" @download="resultsApi.downloadPdf" />
            </LeoCan>
          </div>
        </template>
      </UiDataTable>
    </template>

    <ResultDetailModal
      v-if="selected"
      :open="!!selected"
      :order-number="selected"
      :detail="resultsApi.detail.value"
      :loading="resultsApi.detailLoading.value"
      :error="resultsApi.detailError.value"
      :downloading="resultsApi.downloading.value === selected"
      :download-error="resultsApi.downloadError.value"
      :has-pdf="selectedHasPdf"
      @close="close"
      @retry="open(selected)"
      @download="resultsApi.downloadPdf"
    />
  </div>
</template>

<script setup lang="ts">
import type { UiDataTableColumn } from '#andromeda/components/ui/UiDataTable.vue'
import { statusLabel, testsSummary } from '../utils/resultsView'
import type { OrderSummary } from '../utils/resultsView'

definePageMeta({ leo: { tag: 'acuarius.results.view' } })
useHead({ title: 'Mis resultados' })

type Row = OrderSummary & { actions: string }
const columns: UiDataTableColumn<Row>[] = [
  { key: 'date', label: 'Fecha' },
  { key: 'tests', label: 'Pruebas' },
  { key: 'status', label: 'Estado' },
  { key: 'actions', label: 'Acciones', class: 'text-right' }
]

const resultsApi = useResults()
const orderStatuses = useOrderStatuses()
const statusOf = (status: string) => statusLabel(status, orderStatuses.statuses.value)
const selected = ref<string | null>(null)
const rows = computed<Row[]>(() => (resultsApi.data.value?.items ?? []).map((order) => ({ ...order, actions: '' })))
const selectedHasPdf = computed(() => !!resultsApi.data.value?.items.find((order) => order.order_number === selected.value)?.has_pdf)

async function open(orderNumber: string) {
  selected.value = orderNumber
  await resultsApi.openOrder(orderNumber)
}
function close() {
  selected.value = null
  resultsApi.closeOrder()
}

resultsApi.init()
</script>
