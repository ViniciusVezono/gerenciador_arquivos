export const ACCEPTED_MIME_TYPES = [
  'image/png',
  'image/jpeg',
  'image/gif',
  'image/webp',
]
export const ACCEPTED_EXTENSIONS = ['png', 'jpg', 'jpeg', 'gif', 'webp']
export const ACCEPT_ATTRIBUTE = [
  ...ACCEPTED_EXTENSIONS.map((extension) => `.${extension}`),
  ...ACCEPTED_MIME_TYPES,
].join(',')
export const MAX_FILE_SIZE = 10 * 1024 * 1024

export const INVALID_FORMAT_MESSAGE =
  'Formato não aceito. Use PNG, JPG, JPEG, GIF ou WEBP.'
export const FILE_TOO_LARGE_MESSAGE = 'Arquivo muito grande. O limite é 10 MB.'

export const MULTIPLE_FILES_MESSAGE = 'Envie uma imagem por vez.'

/** Retorna a mensagem de erro, ou null quando o arquivo é válido. */
export function validateImageFile(file: File): string | null {
  const name = file.name.toLowerCase()

  if (
    !ACCEPTED_MIME_TYPES.includes(file.type) ||
    !ACCEPTED_EXTENSIONS.some((extension) => name.endsWith(`.${extension}`))
  ) {
    return INVALID_FORMAT_MESSAGE
  }
  if (file.size > MAX_FILE_SIZE) {
    return FILE_TOO_LARGE_MESSAGE
  }
  return null
}
