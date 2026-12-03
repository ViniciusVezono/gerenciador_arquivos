import { isAxiosError } from 'axios'

const DEFAULT_MESSAGE = 'Não foi possível enviar o arquivo. Tente novamente.'

/** Usa a mensagem da API quando houver; senão, uma mensagem genérica. */
export function getUploadErrorMessage(error: unknown): string {
  if (isAxiosError<{ detail?: unknown }>(error)) {
    const detail = error.response?.data.detail
    // Erros 5xx podem vir em inglês; só repassa os de validação (400)
    if (error.response?.status === 400 && typeof detail === 'string') {
      return detail
    }
  }
  return DEFAULT_MESSAGE
}
