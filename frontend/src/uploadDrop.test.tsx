// @vitest-environment jsdom
import {
  cleanup,
  createEvent,
  fireEvent,
  render,
  screen,
} from '@testing-library/react'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { Route } from './routes/index'

const upload = vi.hoisted(() => ({
  isPending: false,
  isError: false,
  error: null,
  mutate: vi.fn(),
  reset: vi.fn(),
}))

vi.mock('./services/image.queries', () => ({
  useImagesQuery: () => ({ data: [], isLoading: false }),
  useUploadMutation: () => upload,
  useDeleteMutation: () => ({ isPending: false, mutate: vi.fn() }),
}))

const Dashboard = Route.options.component as React.ComponentType & {
  preload?: () => Promise<unknown>
}

const png = (name = 'foto.png') => new File(['a'], name, { type: 'image/png' })
const transfer = (files: File[], types = ['Files']) => ({
  dataTransfer: { files, types, dropEffect: 'copy' },
})
const area = () => document.querySelector('label')!
const form = () => document.querySelector('form')!
const removeButton = () => screen.queryByRole('button', { name: /^Remover/ })
const button = () =>
  document.querySelector<HTMLButtonElement>('button[type="submit"]')!

const setup = async () => {
  render(<Dashboard />)
  await screen.findByText('Clique para selecionar imagem')
}

describe('arrastar e soltar', () => {
  beforeAll(async () => {
    await Dashboard.preload?.()
  })
  afterEach(() => {
    cleanup()
    upload.isPending = false
  })

  it('mostra o estado "arrastando" sem piscar sobre os filhos', async () => {
    await setup()

    fireEvent.dragEnter(area(), transfer([]))
    expect(screen.getByText('Solte a imagem aqui')).toBeTruthy()

    // jsdom não preenche relatedTarget em eventos de arraste
    const leave = (to: Element) => {
      const event = createEvent.dragLeave(area(), transfer([]))
      Object.defineProperty(event, 'relatedTarget', { value: to })
      fireEvent(area(), event)
    }
    leave(area().querySelector('p')!)
    expect(screen.queryByText('Solte a imagem aqui')).toBeTruthy()
    leave(document.body)
    expect(screen.queryByText('Solte a imagem aqui')).toBeNull()
  })

  it('seleciona a imagem solta', async () => {
    await setup()

    const notCancelled = fireEvent.drop(area(), transfer([png()]))

    expect(notCancelled).toBe(false)
    expect(screen.getByTitle('foto.png')).toBeTruthy()
    expect(button().disabled).toBe(false)
  })

  it.each([
    [
      [new File(['a'], 'a.txt', { type: 'text/plain' })],
      'Formato não aceito. Use PNG, JPG, JPEG, GIF ou WEBP.',
    ],
    [[png('a.png'), png('b.png')], 'Envie uma imagem por vez.'],
  ])('mostra erro e limpa a seleção anterior', async (files, message) => {
    await setup()
    fireEvent.drop(area(), transfer([png()]))

    fireEvent.drop(form(), transfer(files))

    expect(screen.getByRole('alert').textContent).toBe(message)
    expect(removeButton()).toBeNull()
    expect(button().disabled).toBe(true)

    fireEvent.dragEnter(area(), transfer([]))
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('ignora arquivos soltos durante o envio', async () => {
    upload.isPending = true
    await setup()

    fireEvent.dragEnter(area(), transfer([]))
    const notCancelled = fireEvent.drop(area(), transfer([png()]))

    expect(notCancelled).toBe(false)
    expect(screen.queryByText('Solte a imagem aqui')).toBeNull()
    expect(removeButton()).toBeNull()
  })

  it('impede o navegador de abrir arquivo solto fora da área', async () => {
    await setup()

    expect(fireEvent.dragOver(document.body, transfer([]))).toBe(false)
    expect(fireEvent.drop(document.body, transfer([png()]))).toBe(false)
    expect(fireEvent.drop(document.body, transfer([], ['text/plain']))).toBe(
      true,
    )
  })
})
