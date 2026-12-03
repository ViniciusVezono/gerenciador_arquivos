// @vitest-environment jsdom
// Fluxo integrado: só o Clerk e a chamada à API são simulados.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { Route } from './routes/index'
import type { ImageItem } from './types/image.types'

const api = vi.hoisted(() => ({
  fetchImages: vi.fn(),
  uploadImage: vi.fn(),
  deleteImage: vi.fn(),
}))

vi.mock('./services/image.service', () => api)
vi.mock('@clerk/react', () => ({
  useAuth: () => ({ getToken: async () => 'token-ficticio' }),
}))

const Dashboard = Route.options.component as React.ComponentType & {
  preload?: () => Promise<unknown>
}

const saved = {
  id: 1,
  filename: 'foto.png',
  url: 'http://s3.exemplo/foto.png',
  mime_type: 'image/png',
  size: 2048,
  created_at: '2026-01-01T00:00:00Z',
} as ImageItem

describe('selecionar, enviar, listar e excluir', () => {
  beforeAll(async () => {
    await Dashboard.preload?.()
    URL.createObjectURL = vi.fn(() => 'blob:preview')
    URL.revokeObjectURL = vi.fn()
  })
  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
  })

  it('percorre o fluxo com arraste, erro, nova tentativa e exclusão', async () => {
    let images: ImageItem[] = []
    api.fetchImages.mockImplementation(async () => images)
    api.uploadImage
      .mockRejectedValueOnce(new Error('sem rede'))
      .mockImplementation(async () => {
        images = [saved]
        return saved
      })
    api.deleteImage.mockImplementation(async () => {
      images = []
    })
    vi.stubGlobal('confirm', () => true)
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.spyOn(console, 'log').mockImplementation(() => {})

    render(
      <QueryClientProvider client={new QueryClient()}>
        <Dashboard />
      </QueryClientProvider>,
    )
    await screen.findByText(/Nenhum arquivo encontrado/)

    const file = new File(['a'], 'foto.png', { type: 'image/png' })
    fireEvent.drop(document.querySelector('form')!, {
      dataTransfer: { files: [file], types: ['Files'] },
    })
    expect(screen.getByAltText('Pré-visualização de foto.png')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Fazer Upload' }))
    expect((await screen.findByRole('alert')).textContent).toBe(
      'Não foi possível enviar a imagem. Tente novamente.',
    )

    fireEvent.click(screen.getByRole('button', { name: 'Tentar novamente' }))
    expect((await screen.findByRole('status')).textContent).toBe(
      'Imagem enviada com sucesso.',
    )
    expect(screen.queryByAltText('Pré-visualização de foto.png')).toBeNull()
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:preview')
    expect((await screen.findByAltText('foto.png')).getAttribute('src')).toBe(
      saved.url,
    )
    expect(api.uploadImage).toHaveBeenLastCalledWith('token-ficticio', file)

    fireEvent.click(screen.getByTitle('Deletar Arquivo'))
    expect(await screen.findByText(/Nenhum arquivo encontrado/)).toBeTruthy()
  })
})
