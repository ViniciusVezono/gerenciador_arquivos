import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

const read = (name: string) =>
  readFileSync(new URL(`../public/${name}`, import.meta.url))

describe('ícones do app', () => {
  it.each([192, 512])('logo%i.png tem o tamanho declarado', (size) => {
    const png = read(`logo${size}.png`)

    expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([size, size])
  })

  it('favicon.ico contém 16, 32 e 64 px', () => {
    const ico = read('favicon.ico')
    const sizes = Array.from(
      { length: ico.readUInt16LE(4) },
      (_, index) => ico[6 + index * 16],
    )

    expect(sizes).toEqual([16, 32, 64])
  })
})
