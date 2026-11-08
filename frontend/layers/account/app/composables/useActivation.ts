import { ACTIVATION_STEPS, activationSchema } from '../utils/activationSchema'
import type { ActivationFailure } from '../utils/activationErrors'
import { passwordPolicyMessage } from '../utils/passwordPolicyErrors'
import { classifyActivationError } from '../utils/activationErrors'

/**
 * Lógica del alta por pasos: formulario (zod + vee-validate), paso actual,
 * envío a `POST /api/v1/account/activate` y clasificación del error.
 * Nada del formulario se guarda en el navegador (ni URL, ni localStorage).
 */
export function useActivation() {
  const api = useLeoAppApi()
  const step = ref(0)
  const failure = ref<ActivationFailure | null>(null)
  const createdUsername = ref<string | null>(null)
  const { secondsLeft, start: startWait } = useCountdown()
  const { policy } = usePasswordPolicy()

  const form = useZodForm(activationSchema(() => policy.value), {
    initialValues: {
      code: '', document_type: '', document_number: '', birth_date: '',
      username: '', email: '', password: '', password_confirm: ''
    }
  })

  /** Valida los campos del paso actual; avanza solo si todos son válidos. */
  async function next(): Promise<boolean> {
    const fields = ACTIVATION_STEPS[step.value]!.fields
    const results = await Promise.all(fields.map((field) => form.validateField(field)))
    if (!results.every((result) => result.valid)) return false
    failure.value = null
    step.value = Math.min(step.value + 1, ACTIVATION_STEPS.length - 1)
    return true
  }

  function back() {
    failure.value = null
    step.value = Math.max(0, step.value - 1)
  }

  const stepOfField = (field: string) => ACTIVATION_STEPS.findIndex((step) => (step.fields as readonly string[]).includes(field))

  const submit = form.submit(async (values) => {
    failure.value = null
    const { password_confirm: _confirm, ...payload } = values
    try {
      const out = await api.post<{ username: string }>('/account/activate', payload)
      createdUsername.value = out.username
    } catch (err) {
      const result = classifyActivationError(err, leoErrorMessage(err))
      failure.value = result
      if (result.kind === 'rate') startWait(result.retryAfterSeconds)
      if (result.kind === 'validation') {
        form.applyApiError(err)
        const unmet = passwordPolicyMessage(err, 'password', policy.value)
        if (unmet) form.setFieldError('password', unmet)
        const firstBad = Object.keys(form.errors.value).map(stepOfField).filter((stepIndex) => stepIndex >= 0).sort()[0]
        if (firstBad !== undefined) step.value = firstBad
      }
      if (result.kind !== 'validation') {
        form.setFieldValue('password', '')
        form.setFieldValue('password_confirm', '')
      }
      if (result.kind === 'neutral') step.value = 0
    }
  })

  return { form, step, failure, createdUsername, secondsLeft, policy, next, back, submit }
}
