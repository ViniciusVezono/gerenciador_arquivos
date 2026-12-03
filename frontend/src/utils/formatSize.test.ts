import { describe, expect, it } from 'vitest'
import { formatSize } from './formatSize'

describe('formatSize', () => {
  it.each([
    [0, '0 Bytes'],
    [500, '500 Bytes'],
    [1024, '1 KB'],
    [2.4 * 1024 * 1024, '2,4 MB'],
  ])('formata %d bytes', (bytes, expected) => {
    expect(formatSize(bytes)).toBe(expected)
  })
})
