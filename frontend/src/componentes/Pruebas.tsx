import { urlDocumento } from '../api/cliente'
import { useDocumentos } from '../api/consultas'

/** Fotos y documentos que demuestran un dato. */
export function Pruebas({ proyecto, dato }: { proyecto: string; dato: string }) {
  const lista = useDocumentos(proyecto).data?.filter((d) => d.dato === dato) ?? []
  if (!lista.length) return null
  return (
    <div className="fotos" aria-label="Fotos de este dato">
      {lista.map((d) => (
        <a key={d.id} href={urlDocumento(proyecto, d.id, true)} target="_blank" rel="noreferrer" title={d.nombre}>
          {/\.(jpe?g|png|webp)$/i.test(d.nombre) ? <img src={urlDocumento(proyecto, d.id, true)} alt={d.nombre} loading="lazy" /> : d.nombre}
        </a>
      ))}
    </div>
  )
}
