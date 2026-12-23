import { FileUp } from 'lucide-react'
import { type DragEvent, useState } from 'react'
import { tamano } from './formato'

export function ZonaArchivo({ archivo, alElegir, acepta, texto = 'Elige un archivo o arrástralo aquí' }: {
  archivo: File | null; alElegir: (f: File) => void; acepta: string; texto?: string
}) {
  const [encima, setEncima] = useState(false)
  const soltar = (e: DragEvent) => {
    e.preventDefault()
    setEncima(false)
    const f = e.dataTransfer.files[0]
    if (f) alElegir(f)
  }
  return (
    <label
      className={`zona-archivo ${encima ? 'encima' : ''}`}
      onDragOver={(e) => { e.preventDefault(); setEncima(true) }}
      onDragLeave={() => setEncima(false)}
      onDrop={soltar}
    >
      <input type="file" accept={acepta} onChange={(e) => e.target.files?.[0] && alElegir(e.target.files[0])} />
      <FileUp size={22} aria-hidden />
      {archivo ? <><strong>{archivo.name}</strong><small>{tamano(archivo.size)}</small></> : <strong>{texto}</strong>}
      <small>{acepta.replaceAll('.', '').replaceAll(',', ', ')}</small>
    </label>
  )
}
