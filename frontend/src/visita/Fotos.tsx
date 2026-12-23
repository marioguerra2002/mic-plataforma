import { Camera, X } from 'lucide-react'
import { useEffect, useMemo } from 'react'

export function Fotos({ fotos, alCambiar }: { fotos: File[]; alCambiar: (f: File[]) => void }) {
  const vistas = useMemo(() => fotos.map((f) => URL.createObjectURL(f)), [fotos])
  useEffect(() => () => vistas.forEach((v) => URL.revokeObjectURL(v)), [vistas])
  return (
    <div className="campo">
      <span>Fotos</span>
      <div className="fotos">
        {vistas.map((v, i) => (
          <div key={v}>
            <img src={v} alt={`Foto ${i + 1}`} />
            <button type="button" className="icono" aria-label={`Quitar foto ${i + 1}`} onClick={() => alCambiar(fotos.filter((_, k) => k !== i))}><X size={15} /></button>
          </div>
        ))}
        <label className="foto-nueva">
          {/* Con estos formatos, el iPhone convierte sus fotos a JPG. */}
          <input type="file" accept="image/jpeg,image/png,image/webp" multiple onChange={(e) => { alCambiar([...fotos, ...(e.target.files ?? [])]); e.target.value = '' }} />
          <Camera size={20} aria-hidden /> Añadir
        </label>
      </div>
      <small>Donde se lea la medida o la placa. Es la prueba del dato.</small>
    </div>
  )
}
