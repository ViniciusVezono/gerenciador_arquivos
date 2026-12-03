import { describe, expect, it } from 'vitest'
import {
  FILE_TOO_LARGE_MESSAGE,
  INVALID_FORMAT_MESSAGE,
  MAX_FILE_SIZE,
  validateImageFile,
} from './fileValidation'

const makeFile = (name: string, type: string, size = 1024) => {
  const file = new File([''], name, { type })
  Object.defineProperty(file, 'size', { value: size })
  return file
}

describe('validateImageFile', () => {
  it.each([
    ['foto.png', 'image/png'],
    ['foto.jpg', 'image/jpeg'],
    ['foto.JPEG', 'image/jpeg'],
    ['foto.gif', 'image/gif'],
    ['foto.webp', 'image/webp'],
  ])('aceita %s', (name, type) => {
    expect(validateImageFile(makeFile(name, type))).toBeNull()
  })

  it.each([
    ['notas.txt', 'text/plain'],
    ['icone.svg', 'image/svg+xml'],
    ['foto.bmp', 'image/bmp'],
    ['notas.txt', 'image/png'],
    ['foto.png', 'text/plain'],
    ['sem-extensao', 'image/png'],
    ['png', 'image/png'],
  ])('rejeita %s (%s)', (name, type) => {
    expect(validateImageFile(makeFile(name, type))).toBe(INVALID_FORMAT_MESSAGE)
  })

  it('aceita arquivo com exatamente 10 MB', () => {
    const file = makeFile('foto.png', 'image/png', MAX_FILE_SIZE)
    expect(validateImageFile(file)).toBeNull()
  })

  it('rejeita arquivo maior que 10 MB', () => {
    const file = makeFile('foto.png', 'image/png', MAX_FILE_SIZE + 1)
    expect(validateImageFile(file)).toBe(FILE_TOO_LARGE_MESSAGE)
  })
})
