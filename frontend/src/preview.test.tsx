// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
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

let created = 0
const createUrl = vi.fn((_file: Blob) => `blob:${++created}`)
const revokeUrl = vi.fn()

const png = (name: string) => new File(['a'], name, { type: 'image/png' })
const input = () => document.querySelector<HTMLInputElement>('#dropzone-file')!
const thumbnail = (name: string) =>
  screen.queryByAltText(`Pré-visualização de ${name}`)
const submit = () =>
  document.querySelector<HTMLButtonElement>('button[type="submit"]')!
const drop = (file: File) =>
  fireEvent.drop(document.querySelector('form')!, {
    dataTransfer: { files: [file], types: ['Files'] },
  })

const setup = async () => {
  const view = render(<Dashboard />)
  await screen.findByText('Clique para selecionar imagem')
  return view
}

describe('preview antes do upload', () => {
  beforeAll(async () => {
    URL.createObjectURL = createUrl
    URL.revokeObjectURL = revokeUrl
    await Dashboard.preload?.()
  })
  afterEach(() => {
    cleanup()
    upload.isPending = false
    upload.isError = false
    upload.error = null
    upload.mutate.mockReset()
    createUrl.mockClear()
    revokeUrl.mockClear()
    created = 0
  })

  it('mostra a miniatura ao selecionar e libera a URL ao trocar', async () => {
    await setup()
    fireEvent.change(input(), { target: { files: [png('um.png')] } })
    expect(thumbnail('um.png')!.getAttribute('src')).toBe('blob:1')

    drop(png('dois.png'))

    expect(thumbnail('dois.png')!.getAttribute('src')).toBe('blob:2')
    expect(revokeUrl).toHaveBeenCalledWith('blob:1')
  })

  it('remove a seleção, libera a URL e leva o foco ao seletor', async () => {
    await setup()
    drop(png('um.png'))

    fireEvent.click(screen.getByRole('button', { name: 'Remover um.png' }))

    expect(thumbnail('um.png')).toBeNull()
    expect(revokeUrl).toHaveBeenCalledWith('blob:1')
    expect(document.activeElement).toBe(input())
    expect(submit().disabled).toBe(true)
  })

  it('libera a URL ao sair da tela', async () => {
    const view = await setup()
    drop(png('um.png'))

    view.unmount()

    expect(revokeUrl).toHaveBeenCalledTimes(createUrl.mock.calls.length)
  })

  it('volta ao vazio com aviso após o envio', async () => {
    upload.mutate.mockImplementation((_file, options) => options.onSuccess())
    await setup()
    drop(png('um.png'))

    fireEvent.click(submit())

    expect(screen.getByRole('status').textContent).toBe(
      'Imagem enviada com sucesso.',
    )
    expect(thumbnail('um.png')).toBeNull()
    expect(revokeUrl).toHaveBeenCalledWith('blob:1')

    drop(png('dois.png'))
    expect(screen.queryByRole('status')).toBeNull()
  })

  it('mantém o arquivo no erro de envio e permite tentar de novo', async () => {
    const view = await setup()
    drop(png('um.png'))
    upload.isError = true
    upload.error = new Error('Network Error')
    view.rerender(<Dashboard />)

    expect(thumbnail('um.png')).toBeTruthy()
    expect(screen.getByRole('alert').textContent).toBe(
      'Não foi possível enviar a imagem. Tente novamente.',
    )
    expect(submit().textContent).toBe('Tentar novamente')
    fireEvent.click(submit())
    expect(upload.mutate).toHaveBeenCalledTimes(1)
  })

  it('bloqueia "Remover" durante o envio', async () => {
    const view = await setup()
    drop(png('um.png'))
    upload.isPending = true
    view.rerender(<Dashboard />)

    expect(
      screen.getByRole<HTMLButtonElement>('button', { name: 'Remover um.png' })
        .disabled,
    ).toBe(true)
    expect(submit().textContent).toBe('Enviando…')
  })

  it('usa um ícone quando a miniatura não carrega', async () => {
    await setup()
    drop(png('um.png'))

    fireEvent.error(thumbnail('um.png')!)

    expect(thumbnail('um.png')).toBeNull()
    expect(screen.getByTitle('um.png')).toBeTruthy()
  })
})
