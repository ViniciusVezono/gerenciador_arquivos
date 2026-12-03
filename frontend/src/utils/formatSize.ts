/** Tamanho legível, com vírgula decimal (pt-BR): "2,4 MB". */
export function formatSize(bytes: number): string {
  if (bytes === 0) return '0 Bytes'
  const k = 1024
  const sizes = ['Bytes', 'KB', 'MB']
  const i = Math.floor(Math.log(bytes) / Math.log(k))
  const value = bytes / Math.pow(k, i)
  return `${value.toLocaleString('pt-BR', { maximumFractionDigits: 1 })} ${sizes[i]}`
}
