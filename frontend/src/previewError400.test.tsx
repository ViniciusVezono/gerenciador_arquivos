// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { AxiosError } from 'axios'
import type { AxiosResponse } from 'axios'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { Route } from './routes/index'

const message = 'Formato não aceito. Use PNG, JPG, JPEG, GIF ou WEBP.'

vi.mock('./services/image.queries', () => ({
  useImagesQuery: () => ({ data: [], isLoading: false }),
  useUploadMutation: () => ({
    isPending: false,
    isError: true,
    error: new AxiosError('falha', undefined, undefined, undefined, {
      status: 400,
      data: { detail: message },
    } as AxiosResponse),
    mutate: vi.fn(),
    reset: vi.fn(),
  }),
  useDeleteMutation: () => ({ isPending: false, mutate: vi.fn() }),
}))

const Dashboard = Route.options.component as React.ComponentType & {
  preload?: () => Promise<unknown>
}

describe('erro 400 com arquivo selecionado', () => {
  beforeAll(async () => {
    await Dashboard.preload?.()
    URL.createObjectURL = vi.fn(() => 'blob:qa')
    URL.revokeObjectURL = vi.fn()
  })
  afterEach(cleanup)

  it('mostra a mensagem da API, mantém o arquivo e oferece nova tentativa', async () => {
    render(<Dashboard />)
    await screen.findByText('Clique para selecionar imagem')

    fireEvent.change(document.querySelector('#dropzone-file')!, {
      target: { files: [new File(['a'], 'foto.png', { type: 'image/png' })] },
    })

    expect(screen.getByRole('alert').textContent).toBe(message)
    expect(screen.getByAltText('Pré-visualização de foto.png')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Tentar novamente' })).toBeTruthy()
  })
})
