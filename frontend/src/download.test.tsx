// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { Route } from './routes/index'

const image = {
  id: 1,
  filename: 'perdida.png',
  url: 'http://s3.exemplo/perdida.png',
  mime_type: 'image/png',
  size: 10,
  created_at: '2026-01-01T00:00:00Z',
}

vi.mock('./services/image.queries', () => ({
  useImagesQuery: () => ({ data: [image], isLoading: false }),
  useUploadMutation: () => ({ isPending: false, isError: false }),
  useDeleteMutation: () => ({ isPending: false, mutate: vi.fn() }),
}))

const Dashboard = Route.options.component as React.ComponentType & {
  preload?: () => Promise<unknown>
}

describe('Baixar', () => {
  beforeAll(async () => {
    await Dashboard.preload?.()
  })
  afterEach(() => {
    cleanup()
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('não salva a resposta de erro como se fosse o arquivo', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response('erro', { status: 404 })),
    )
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const open = vi.spyOn(window, 'open').mockReturnValue(null)
    const save = vi.spyOn(HTMLAnchorElement.prototype, 'click')

    render(<Dashboard />)
    fireEvent.click(await screen.findByRole('button', { name: 'Baixar' }))

    await vi.waitFor(() => expect(open).toHaveBeenCalledWith(image.url, '_blank'))
    expect(save).not.toHaveBeenCalled()
  })
})
