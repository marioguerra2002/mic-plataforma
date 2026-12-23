import { useState } from 'react'
import { pedir } from '../api/cliente'
import { useAccion, useDocumentos } from '../api/consultas'
import type { Documento, Escena, PlanoBase } from '../api/tipos'
import { leerNumero, valor } from '../componentes/formato'
import { Boton, Campo, Modal } from '../componentes/ui'
import { ZonaArchivo } from '../componentes/ZonaArchivo'
import { fijarVersion } from './almacen'

/** Elegir o ajustar el plano recibido que se ve debajo del trazado. */
export function ModalFondo({ id, base, alCerrar }: { id: string; base: PlanoBase | null; alCerrar: () => void }) {
  // El fondo que había al abrir: si cambiara a medias, se vería el otro formulario y este no llegaría a cerrarse.
  const [inicial] = useState(base)
  return inicial ? <Ajustar id={id} base={inicial} alCerrar={alCerrar} /> : <Elegir id={id} alCerrar={alCerrar} />
}

const alGuardar = (alCerrar: () => void) => ({ onSuccess: (e: Escena) => { fijarVersion(e.version); alCerrar() } })

function Elegir({ id, alCerrar }: { id: string; alCerrar: () => void }) {
  const planos = useDocumentos(id).data?.filter((d) => !d.generado && /\.(dxf|dwg)$/i.test(d.nombre)) ?? []
  const [elegido, setElegido] = useState('')
  const [archivo, setArchivo] = useState<File | null>(null)
  const [unidad, setUnidad] = useState('')
  const [subido, setSubido] = useState<string | null>(null)
  const poner = useAccion(async () => {
    let documento = elegido || subido
    if (!documento) {
      const f = new FormData()
      f.append('tipo', 'Plano recibido')
      f.append('archivo', archivo!)
      documento = (await pedir<Documento>(`/proyectos/${id}/documentos`, { metodo: 'POST', cuerpo: f })).id
      setSubido(documento) // si falla la lectura, no hay que volver a subirlo
    }
    return pedir<Escena>(`/proyectos/${id}/plano-base`, { metodo: 'POST', cuerpo: { documento_id: documento, unidad: unidad || null } })
  }, { proyecto: id, hecho: 'Plano de fondo colocado' })
  return (
    <Modal titulo="Plano de fondo" descripcion="El plano del cliente, para dibujar encima. Se coloca con su esquina inferior izquierda en el origen." enviar="Colocar" alCerrar={alCerrar}
      bloqueado={!elegido && !archivo} error={poner.error} ocupado={poner.isPending} alEnviar={() => poner.mutate(undefined, alGuardar(alCerrar))}>
      {planos.length > 0 && (
        <Campo etiqueta="Del expediente">
          <select value={elegido} onChange={(e) => setElegido(e.target.value)}><option value="">Subir otro</option>{planos.map((d) => <option key={d.id} value={d.id}>{d.nombre}</option>)}</select>
        </Campo>
      )}
      {!elegido && <ZonaArchivo archivo={archivo} alElegir={(f) => { setArchivo(f); setSubido(null) }} acepta=".dxf,.dwg" />}
      <Campo etiqueta="Unidad del dibujo" ayuda="Casi siempre la indica el propio archivo.">
        <select value={unidad} onChange={(e) => setUnidad(e.target.value)}>
          <option value="">La que indique el archivo</option><option value="mm">Milímetros</option><option value="cm">Centímetros</option><option value="m">Metros</option>
        </select>
      </Campo>
    </Modal>
  )
}

function Ajustar({ id, base, alCerrar }: { id: string; base: PlanoBase; alCerrar: () => void }) {
  const [d, setD] = useState({ dx: valor(base.dx), dy: valor(base.dy), escala: String(base.escala).replace('.', ',') })
  const [visible, setVisible] = useState(base.visible)
  const guardar = useAccion(async () => {
    const [dx, dy, escala] = [d.dx, d.dy, d.escala].map(leerNumero)
    if (dx === null || dy === null || !escala || escala <= 0) throw new Error('Revisa los números: la escala debe ser mayor que cero.')
    return pedir<Escena>(`/proyectos/${id}/plano-base`, { metodo: 'PATCH', cuerpo: { dx, dy, escala, visible } })
  }, { proyecto: id })
  const quitar = useAccion(() => pedir<Escena>(`/proyectos/${id}/plano-base`, { metodo: 'DELETE' }), { proyecto: id, hecho: 'Plano de fondo quitado' })
  const pon = (k: keyof typeof d) => (e: { target: { value: string } }) => setD((x) => ({ ...x, [k]: e.target.value }))
  return (
    <Modal titulo="Ajustar el plano de fondo" descripcion={`Mide ${valor(base.ancho * base.escala)} × ${valor(base.alto * base.escala)} m.`} alCerrar={alCerrar}
      error={guardar.error ?? quitar.error} ocupado={guardar.isPending || quitar.isPending} alEnviar={() => guardar.mutate(undefined, alGuardar(alCerrar))}>
      <div className="campos">
        <Campo etiqueta="Mover en X (m)"><input inputMode="decimal" value={d.dx} onChange={pon('dx')} /></Campo>
        <Campo etiqueta="Mover en Y (m)"><input inputMode="decimal" value={d.dy} onChange={pon('dy')} /></Campo>
        <Campo etiqueta="Escala" ayuda="1 lo deja como está; 0,5 lo reduce a la mitad."><input inputMode="decimal" value={d.escala} onChange={pon('escala')} /></Campo>
      </div>
      <label className="marcar"><input type="checkbox" checked={visible} onChange={(e) => setVisible(e.target.checked)} /> Mostrarlo en el editor y en los planos generados</label>
      <div><Boton onClick={() => quitar.mutate(undefined, alGuardar(alCerrar))}>Quitar del plano</Boton></div>
    </Modal>
  )
}
