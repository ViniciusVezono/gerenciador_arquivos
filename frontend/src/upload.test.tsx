// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { Route } from './routes/index'

vi.mock('./services/image.queries', () => ({
  useImagesQuery: () => ({ data: [], isLoading: false }),
  useUploadMutation: () => ({
    isPending: false,
    isError: false,
    mutate: vi.fn(),
    reset: vi.fn(),
  }),
  useDeleteMutation: () => ({ isPending: false, mutate: vi.fn() }),
}))

// O plugin do router carrega o componente sob demanda
const Dashboard = Route.options.component as React.ComponentType & {
  preload?: () => Promise<unknown>
}

const select = (file: File) =>
  fireEvent.change(document.querySelector('#dropzone-file')!, {
    target: { files: [file] },
  })

const submitButton = () =>
  screen.getByRole<HTMLButtonElement>('button', { name: 'Fazer Upload' })

describe('área de upload', () => {
  beforeAll(async () => {
    await Dashboard.preload?.()
  })
  afterEach(cleanup)

  it('mostra os formatos aceitos e restringe o seletor', async () => {
    render(<Dashboard />)

    expect(
      await screen.findByText('PNG, JPG, JPEG, GIF, WEBP — até 10 MB'),
    ).toBeTruthy()
    expect(screen.getByText('Clique para selecionar imagem')).toBeTruthy()
    expect(
      document.querySelector('#dropzone-file')!.getAttribute('accept'),
    ).toBe(
      '.png,.jpg,.jpeg,.gif,.webp,image/png,image/jpeg,image/gif,image/webp',
    )
  })

  it('mostra erro e bloqueia o envio de arquivo inválido', async () => {
    render(<Dashboard />)
    await screen.findByText('Clique para selecionar imagem')

    select(new File(['a'], 'foto.png', { type: 'image/png' }))
    expect(submitButton().disabled).toBe(false)

    fireEvent.click(
      screen.getByRole('button', { name: 'Remover foto.png' }),
    )
    select(new File(['a'], 'notas.txt', { type: 'text/plain' }))
    expect(screen.getByRole('alert').textContent).toBe(
      'Formato não aceito. Use PNG, JPG, JPEG, GIF ou WEBP.',
    )
    expect(submitButton().disabled).toBe(true)

    select(new File(['a'], 'foto.webp', { type: 'image/webp' }))
    expect(screen.queryByRole('alert')).toBeNull()
    expect(submitButton().disabled).toBe(false)
  })
})
