import { useEffect, useState } from 'react'
import type { DragEvent } from 'react'

interface UseFileDropOptions {
  /** Ignora arquivos soltos (ex.: durante um envio). */
  disabled: boolean
  onDragStart: () => void
  onDropFiles: (files: File[]) => void
}

// Texto ou link arrastado não é tratado, só arquivos
const hasFiles = (e: DragEvent | globalThis.DragEvent) =>
  e.dataTransfer?.types.includes('Files') ?? false

export function useFileDrop({
  disabled,
  onDragStart,
  onDropFiles,
}: UseFileDropOptions) {
  const [isDragging, setIsDragging] = useState(false)

  // Impede o navegador de abrir um arquivo solto fora da área
  useEffect(() => {
    const block = (e: globalThis.DragEvent) => {
      if (!hasFiles(e) || e.defaultPrevented) return
      e.preventDefault()
      if (e.dataTransfer) e.dataTransfer.dropEffect = 'none'
    }
    window.addEventListener('dragover', block)
    window.addEventListener('drop', block)
    return () => {
      window.removeEventListener('dragover', block)
      window.removeEventListener('drop', block)
    }
  }, [])

  const onDragOver = (e: DragEvent) => {
    if (!hasFiles(e)) return
    e.preventDefault()
    e.dataTransfer.dropEffect = disabled ? 'none' : 'copy'
    if (disabled || isDragging) return
    setIsDragging(true)
    onDragStart()
  }

  const onDragLeave = (e: DragEvent) => {
    // Passar sobre um filho não conta como sair (evita piscar)
    if (e.currentTarget.contains(e.relatedTarget as Node | null)) return
    setIsDragging(false)
  }

  const onDrop = (e: DragEvent) => {
    if (!hasFiles(e)) return
    e.preventDefault()
    setIsDragging(false)
    if (disabled) return
    const files = Array.from(e.dataTransfer.files)
    if (files.length > 0) onDropFiles(files)
  }

  return {
    isDragging: isDragging && !disabled,
    dropHandlers: {
      onDragEnter: onDragOver,
      onDragOver,
      onDragLeave,
      onDrop,
    },
  }
}
