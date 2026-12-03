import { AxiosError } from 'axios'
import type { AxiosResponse } from 'axios'
import { describe, expect, it } from 'vitest'
import { getUploadErrorMessage } from './uploadError'

const apiError = (status: number, detail: string) =>
  new AxiosError('falha', undefined, undefined, undefined, {
    status,
    data: { detail },
  } as AxiosResponse)

describe('getUploadErrorMessage', () => {
  it('repassa a mensagem de validação da API', () => {
    expect(getUploadErrorMessage(apiError(400, 'Tipo não permitido.'))).toBe(
      'Tipo não permitido.',
    )
  })

  it('usa mensagem genérica em erro do servidor ou de rede', () => {
    const generic = 'Não foi possível enviar o arquivo. Tente novamente.'
    expect(getUploadErrorMessage(apiError(500, 'Internal server error'))).toBe(
      generic,
    )
    expect(getUploadErrorMessage(new Error('Network Error'))).toBe(generic)
  })
})
