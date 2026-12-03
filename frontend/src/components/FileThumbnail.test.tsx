// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { FileThumbnail } from './FileThumbnail'

const url = 'http://s3.exemplo/foto.png'
const fallback = { name: 'Sem pré-visualização de foto.png' }

describe('FileThumbnail', () => {
  afterEach(cleanup)

  it('mostra a imagem', () => {
    render(<FileThumbnail url={url} filename="foto.png" mimeType="image/png" />)

    expect(screen.getByAltText('foto.png').getAttribute('src')).toBe(url)
  })

  it('mostra o ícone quando a URL falha', () => {
    render(<FileThumbnail url={url} filename="foto.png" mimeType="image/png" />)

    fireEvent.error(screen.getByAltText('foto.png'))

    expect(screen.queryByAltText('foto.png')).toBeNull()
    expect(screen.getByRole('img', fallback)).toBeTruthy()
  })

  it('mostra o ícone para arquivo que não é imagem', () => {
    render(
      <FileThumbnail url={url} filename="foto.png" mimeType="text/plain" />,
    )

    expect(screen.queryByAltText('foto.png')).toBeNull()
    expect(screen.getByRole('img', fallback)).toBeTruthy()
  })
})
