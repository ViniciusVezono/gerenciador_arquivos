// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { Route } from './routes/index'

vi.mock('./services/image.queries', () => ({
  useImagesQuery: () => ({ data: [], isLoading: false }),
  useUploadMutation: () => ({ isPending: false, isError: false, reset: vi.fn() }),
  useDeleteMutation: () => ({ isPending: false, mutate: vi.fn() }),
}))

const Dashboard = Route.options.component as React.ComponentType & {
  preload?: () => Promise<unknown>
}

const drop = (target: Element, file: File) =>
  fireEvent.drop(target, {
    dataTransfer: { files: [file], types: ['Files'] },
  })

describe('soltar no card', () => {
  beforeAll(async () => {
    await Dashboard.preload?.()
  })
  afterEach(cleanup)

  it('aceita soltar no card fora da área tracejada e troca o arquivo', async () => {
    render(<Dashboard />)
    await screen.findByText('Clique para selecionar imagem')
    const button = document.querySelector('button[type="submit"]')!

    drop(button, new File(['a'], 'um.png', { type: 'image/png' }))
    drop(button, new File(['a'], 'dois.png', { type: 'image/png' }))

    expect(screen.getByText('Selecionado: dois.png')).toBeTruthy()
    expect(screen.queryByText('Selecionado: um.png')).toBeNull()
  })

  it('rejeita imagem solta acima de 10 MB', async () => {
    render(<Dashboard />)
    await screen.findByText('Clique para selecionar imagem')
    const file = new File(['a'], 'grande.png', { type: 'image/png' })
    Object.defineProperty(file, 'size', { value: 10 * 1024 * 1024 + 1 })

    drop(document.querySelector('label')!, file)

    expect(screen.getByRole('alert').textContent).toBe(
      'Arquivo muito grande. O limite é 10 MB.',
    )
  })
})
