import { z } from 'zod'
import type { PasswordPolicy } from '#andromeda/utils/passwordPolicy'
import { zLazyPassword } from './lazyPassword'

/** Alfabeto de los códigos del laboratorio (sin 0, O, 1, I). */
const CODE_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
const CODE_LENGTH = 10

/** "abcdefghjk" -> "ABCDE-FGHJK": solo caracteres válidos, en mayúscula, con guion tras 5. */
export function maskActivationCode(raw: string): string {
  const clean = [...raw.toUpperCase()].filter((char) => CODE_ALPHABET.includes(char)).slice(0, CODE_LENGTH).join('')
  return clean.length > 5 ? `${clean.slice(0, 5)}-${clean.slice(5)}` : clean
}

/** Código sin guion ni espacios, como se envía. */
export const normalizeActivationCode = (value: string) => value.replace(/[^A-Za-z0-9]/g, '').toUpperCase()

export const DOCUMENT_TYPES = [
  { value: 'CC', label: 'Cédula de ciudadanía' },
  { value: 'TI', label: 'Tarjeta de identidad' },
  { value: 'CE', label: 'Cédula de extranjería' },
  { value: 'PA', label: 'Pasaporte' },
  { value: 'RC', label: 'Registro civil' },
  { value: 'PEP', label: 'Permiso especial de permanencia' },
  { value: 'PPT', label: 'Permiso por protección temporal' }
] as const

export const USERNAME_RE = /^[a-z0-9]([a-z0-9._-]{1,62})[a-z0-9]$/
export const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

const required = (message: string) => z.string({ required_error: message }).trim().min(1, message)

/**
 * Formulario de alta. La política de contraseña es la del servidor
 * (`usePasswordPolicy`) y se lee en cada validación; el backend sigue siendo la autoridad.
 */
export const activationSchema = (policy: () => PasswordPolicy) => z.object({
  code: z.string({ required_error: 'Escribe el código de tu comprobante.' }).transform(normalizeActivationCode).pipe(
    z.string().length(CODE_LENGTH, 'Escribe el código completo (10 caracteres, como en tu comprobante).')
      .refine((value) => [...value].every((char) => CODE_ALPHABET.includes(char)), 'El código tiene caracteres que no existen en los códigos del laboratorio.')
  ),
  document_type: z.enum(DOCUMENT_TYPES.map((documentType) => documentType.value) as [string, ...string[]], { errorMap: () => ({ message: 'Elige el tipo de documento.' }) }),
  document_number: required('Escribe tu número de documento.').regex(/^[A-Za-z0-9]{3,20}$/, 'Usa solo letras y números, sin puntos ni espacios.'),
  birth_date: required('Indica tu fecha de nacimiento.').refine((value) => {
    const date = new Date(`${value}T00:00:00`)
    return !Number.isNaN(date.getTime()) && date.getFullYear() >= 1900 && date.getTime() <= Date.now()
  }, 'La fecha de nacimiento no es válida.'),
  username: z.string({ required_error: 'Elige un usuario.' }).trim().toLowerCase().refine((value) => USERNAME_RE.test(value),
    'Usa de 3 a 64 caracteres: minúsculas, números, punto, guion o guion bajo.'),
  email: required('Escribe tu correo.').regex(EMAIL_RE, 'Escribe un correo válido, por ejemplo nombre@correo.com.'),
  password: zLazyPassword(policy),
  password_confirm: z.string({ required_error: 'Repite la contraseña.' }).min(1, 'Repite la contraseña.')
}).refine((values) => values.password === values.password_confirm, { path: ['password_confirm'], message: 'Las contraseñas no coinciden.' })

export type ActivationInput = z.input<ReturnType<typeof activationSchema>>

/** Campos de cada paso del formulario. */
export const ACTIVATION_STEPS = [
  { title: 'Tu código', fields: ['code'] },
  { title: 'Tus datos', fields: ['document_type', 'document_number', 'birth_date'] },
  { title: 'Tu cuenta', fields: ['username', 'email', 'password', 'password_confirm'] }
] as const
