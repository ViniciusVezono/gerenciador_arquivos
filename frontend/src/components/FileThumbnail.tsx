import { useState } from 'react'
import { File as FileIcon } from 'lucide-react'

interface FileThumbnailProps {
  url: string
  filename: string
  mimeType: string
}

/** Miniatura do arquivo; mostra um ícone se não for imagem ou se falhar. */
export function FileThumbnail({ url, filename, mimeType }: FileThumbnailProps) {
  const [failed, setFailed] = useState(false)

  if (failed || !url || !mimeType.startsWith('image/')) {
    return (
      <div
        role="img"
        aria-label={`Sem pré-visualização de ${filename}`}
        className="grid h-full w-full place-items-center text-slate-400"
      >
        <FileIcon aria-hidden="true" className="h-10 w-10" />
      </div>
    )
  }

  return (
    <img
      src={url}
      alt={filename}
      onError={() => setFailed(true)}
      className="h-full w-full object-cover transition duration-300 group-hover:scale-105"
    />
  )
}
