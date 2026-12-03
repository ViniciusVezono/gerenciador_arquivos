import { useEffect, useState } from 'react'
import { Image as ImageIcon } from 'lucide-react'
import { formatSize } from '../utils/formatSize'

interface SelectedFileProps {
  file: File
  disabled: boolean
  onRemove: () => void
}

/** Arquivo escolhido: miniatura, nome, tamanho e botão para remover. */
export function SelectedFile({ file, disabled, onRemove }: SelectedFileProps) {
  const [url, setUrl] = useState<string | null>(null)
  const [failed, setFailed] = useState(false)

  // A URL é liberada ao trocar de arquivo ou quando o componente sai da tela
  useEffect(() => {
    const objectUrl = URL.createObjectURL(file)
    setUrl(objectUrl)
    setFailed(false)
    return () => URL.revokeObjectURL(objectUrl)
  }, [file])

  return (
    <div className="flex items-center gap-3 rounded-2xl border border-slate-200 p-3">
      <div className="grid h-20 w-20 flex-none place-items-center overflow-hidden rounded-xl bg-slate-100 text-slate-500">
        {url && !failed ? (
          <img
            src={url}
            alt={`Pré-visualização de ${file.name}`}
            onError={() => setFailed(true)}
            className="h-full w-full object-cover"
          />
        ) : (
          <ImageIcon aria-hidden="true" className="h-8 w-8" />
        )}
      </div>

      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-semibold" title={file.name}>
          {file.name}
        </p>
        <p className="text-xs text-slate-600">{formatSize(file.size)}</p>
      </div>

      <button
        type="button"
        onClick={onRemove}
        disabled={disabled}
        aria-label={`Remover ${file.name}`}
        className="min-h-11 flex-none rounded-xl border border-slate-200 bg-white px-3 text-sm font-semibold text-red-700 transition hover:bg-red-50 disabled:opacity-50"
      >
        Remover
      </button>
    </div>
  )
}
