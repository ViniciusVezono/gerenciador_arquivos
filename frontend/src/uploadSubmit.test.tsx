// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { AxiosError } from 'axios'
import type { AxiosResponse } from 'axios'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { Route } from './routes/index'

const upload = vi.hoisted(
  (): {
    isPending: boolean
    isError: boolean
    error: unknown
    mutate: ReturnType<typeof vi.fn>
    reset: ReturnType<typeof vi.fn>
  } => ({
    isPending: false,
    isError: false,
    error: null,
    mutate: vi.fn(),
    reset: vi.fn(),
  }),
)

vi.mock('./services/image.queries', () => ({
  useImagesQuery: () => ({ data: [], isLoading: false }),
  useUploadMutation: () => upload,
  useDeleteMutation: () => ({ isPending: false, mutate: vi.fn() }),
}))

const Dashboard = Route.options.component as React.ComponentType & {
  preload?: () => Promise<unknown>
}

const select = (file: File) =>
  fireEvent.change(document.querySelector('#dropzone-file')!, {
    target: { files: [file] },
  })

describe('envio na área de upload', () => {
  beforeAll(async () => {
    await Dashboard.preload?.()
  })
  afterEach(() => {
    cleanup()
    upload.isPending = false
    upload.isError = false
    upload.error = null
    upload.mutate.mockClear()
  })

  it('não envia imagem acima de 10 MB', async () => {
    render(<Dashboard />)
    await screen.findByText('Clique para selecionar imagem')
    const file = new File(['a'], 'grande.png', { type: 'image/png' })
    Object.defineProperty(file, 'size', { value: 10 * 1024 * 1024 + 1 })

    select(file)
    fireEvent.submit(document.querySelector('form')!)

    expect(screen.getByRole('alert').textContent).toBe(
      'Arquivo muito grande. O limite é 10 MB.',
    )
    expect(upload.mutate).not.toHaveBeenCalled()
  })

  it('envia o arquivo válido selecionado', async () => {
    render(<Dashboard />)
    await screen.findByText('Clique para selecionar imagem')
    const file = new File(['a'], 'foto.png', { type: 'image/png' })

    select(file)
    fireEvent.click(screen.getByRole('button', { name: 'Fazer Upload' }))

    expect(upload.mutate.mock.calls[0][0]).toBe(file)
  })

  it('bloqueia a troca de arquivo durante o envio', async () => {
    upload.isPending = true

    render(<Dashboard />)
    await screen.findByText('Clique para selecionar imagem')

    expect(
      document.querySelector<HTMLInputElement>('#dropzone-file')!.disabled,
    ).toBe(true)
    expect(
      screen.getByRole<HTMLButtonElement>('button', {
        name: 'Enviando para o S3...',
      }).disabled,
    ).toBe(true)
  })

  it('mostra a mensagem de validação devolvida pela API', async () => {
    upload.isError = true
    upload.error = new AxiosError('falha', undefined, undefined, undefined, {
      status: 400,
      data: { detail: 'Formato não aceito. Use PNG, JPG, JPEG, GIF ou WEBP.' },
    } as AxiosResponse)

    render(<Dashboard />)

    expect((await screen.findByRole('alert')).textContent).toBe(
      'Formato não aceito. Use PNG, JPG, JPEG, GIF ou WEBP.',
    )
  })
})
