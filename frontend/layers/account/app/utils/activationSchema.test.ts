import { describe, expect, it } from 'vitest'
import type { PasswordPolicy } from '#andromeda/utils/passwordPolicy'
import { activationSchema as buildActivationSchema, maskActivationCode, normalizeActivationCode } from './activationSchema'

const valid = {
  code: 'ABCDE-FGHJK', document_type: 'CC', document_number: '123456789', birth_date: '1990-05-17',
  username: 'Ana.Perez', email: 'ana@correo.com', password: 'Clave-Segura-2026', password_confirm: 'Clave-Segura-2026'
}

describe('máscara del código', () => {
  it('formatea ABCDE-FGHJK, en mayúscula y sin caracteres inválidos', () => {
    expect(maskActivationCode('abcdefghjk')).toBe('ABCDE-FGHJK')
    expect(maskActivationCode('abc')).toBe('ABC')
    expect(maskActivationCode('ab cd-e fg')).toBe('ABCDE-FG')
    expect(maskActivationCode('0O1I ABCDE')).toBe('ABCDE')
    expect(maskActivationCode('ABCDEFGHJKLMN')).toBe('ABCDE-FGHJK')
  })
  it('normaliza quitando el guion', () => expect(normalizeActivationCode('abcde-fghjk')).toBe('ABCDEFGHJK'))
})

const STRICT: PasswordPolicy = {
  min_length: 12, max_length: 128, require_lowercase: true, require_uppercase: true, require_digit: true, require_symbol: true
}
let policy = STRICT
const activationSchema = buildActivationSchema(() => policy)

describe('activationSchema', () => {
  it('acepta datos válidos y normaliza código y usuario', () => {
    const result = activationSchema.safeParse(valid)
    expect(result.success).toBe(true)
    if (result.success) {
      expect(result.data.code).toBe('ABCDEFGHJK')
      expect(result.data.username).toBe('ana.perez')
    }
  })
  const fails = (patch: object, path: string) => {
    const result = activationSchema.safeParse({ ...valid, ...patch })
    expect(result.success).toBe(false)
    if (!result.success) expect(result.error.issues.map((issue) => issue.path[0])).toContain(path)
  }
  it('rechaza código incompleto o con caracteres inexistentes', () => {
    fails({ code: 'ABCDE' }, 'code')
    fails({ code: 'ABCDE-FGH0K' }, 'code')
  })
  it('acepta cualquier tipo de documento no vacío: el catálogo lo valida el backend', () => {
    expect(activationSchema.safeParse({ ...valid, document_type: 'NUEVO' }).success).toBe(true)
  })
  it('rechaza documento, fecha, usuario y correo inválidos', () => {
    fails({ document_type: '' }, 'document_type')
    fails({ document_type: '   ' }, 'document_type')
    fails({ document_number: '12.345' }, 'document_number')
    fails({ birth_date: '2999-01-01' }, 'birth_date')
    fails({ birth_date: '' }, 'birth_date')
    fails({ username: 'a' }, 'username')
    fails({ email: 'sin-arroba' }, 'email')
  })
  it('rechaza contraseña débil y confirmación distinta', () => {
    fails({ password: 'corta', password_confirm: 'corta' }, 'password')
    fails({ password_confirm: 'Otra-Clave-2026!' }, 'password_confirm')
  })
  it('valida la contraseña con la política vigente del servidor', () => {
    policy = { ...STRICT, min_length: 6, require_uppercase: false, require_digit: false, require_symbol: false }
    expect(activationSchema.safeParse({ ...valid, password: 'abcdef', password_confirm: 'abcdef' }).success).toBe(true)
    policy = STRICT
    fails({ password: 'abcdef', password_confirm: 'abcdef' }, 'password')
  })
})
