import { existsSync, readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

const read = (path: string) =>
  readFileSync(new URL(`../${path}`, import.meta.url), 'utf8')

describe('identidade do app', () => {
  const html = read('index.html')
  const manifest = JSON.parse(read('public/manifest.json'))

  it('define idioma, título, favicon e manifest no HTML', () => {
    expect(html).toContain('<html lang="pt-BR">')
    expect(html).toContain('<title>Gerenciador de Arquivos</title>')
    expect(html).toContain('<link rel="icon" href="/favicon.ico" />')
    expect(html).toContain('<link rel="manifest" href="/manifest.json" />')
  })

  it('usa o nome do app e ícones existentes no manifest', () => {
    expect(manifest.name).toBe('Gerenciador de Arquivos')
    expect(manifest.short_name).toBe('Arquivos')
    for (const icon of manifest.icons) {
      expect(
        existsSync(new URL(`../public/${icon.src}`, import.meta.url)),
      ).toBe(true)
    }
  })
})
