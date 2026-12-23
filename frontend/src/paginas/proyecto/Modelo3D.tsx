import '../../estilos/editor.css'
import { FileDown, Ruler } from 'lucide-react'
import { useCallback, useState } from 'react'
import { useParams } from 'react-router'
import { pedir } from '../../api/cliente'
import { useCatalogo } from '../../api/consultas'
import type { Documento } from '../../api/tipos'
import { Boton, Cargando, MensajeError } from '../../componentes/ui'
import { BarraRed, ModalGenerar } from '../../red/BarraRed'
import Escena3D, { type NombreVista, type Punto3 } from '../../red/Escena3D'
import { Propiedades } from '../../red/Propiedades'
import { useEditorRed } from '../../red/usarRed'

const VISTAS: { id: NombreVista; nombre: string }[] = [{ id: 'iso', nombre: 'Perspectiva' }, { id: 'planta', nombre: 'Planta' }, { id: 'frente', nombre: 'Frente' }, { id: 'lado', nombre: 'Lado' }]
const FORMATOS = [
  { id: 'step', nombre: 'STEP', uso: 'Sólidos para SolidWorks, Inventor, FreeCAD o AutoCAD' },
  { id: 'dwg', nombre: 'DWG 3D', uso: 'AutoCAD 2018 o posterior, con capas' },
  { id: 'dxf', nombre: 'DXF 3D', uso: 'Cualquier programa de CAD, con capas' },
  { id: 'glb', nombre: 'GLB', uso: 'Para enseñarlo en una web, una presentación o un visor' },
]

export function Component() {
  const id = useParams().id!
  const diametros = useCatalogo().data!.diametros
  const { escena, lista, guardar } = useEditorRed(id)
  const [vista, setVista] = useState<{ nombre: NombreVista; n: number }>({ nombre: 'iso', n: 0 })
  const [midiendo, setMidiendo] = useState(false)
  const [puntos, setPuntos] = useState<Punto3[]>([])
  const [generar, setGenerar] = useState(false)
  const medir = useCallback((p: Punto3) => setPuntos((x) => (x.length === 1 ? [x[0], p] : [p])), [])
  if (escena.error) return <main className="pagina"><MensajeError error={escena.error} /></main>
  if (!escena.data || !lista) return <Cargando texto="Cargando el modelo…" />
  return (
    <main className="editor">
      <div className="editor-barra" role="toolbar" aria-label="Herramientas del modelo">
        {VISTAS.map((v) => <button key={v.id} type="button" className="herramienta" onClick={() => setVista((x) => ({ nombre: v.id, n: x.n + 1 }))}>{v.nombre}</button>)}
        <hr />
        <button type="button" className="herramienta" aria-pressed={midiendo} onClick={() => { setMidiendo(!midiendo); setPuntos([]) }}><Ruler size={17} aria-hidden /> Medir</button>
        <div className="hueco" />
        <BarraRed id={id} guardar={guardar} />
        <Boton tono="principal" icono={<FileDown size={16} />} onClick={() => setGenerar(true)}>Generar modelo</Boton>
      </div>
      <div className="vista3d">
        <Escena3D escena={escena.data} diametros={diametros} midiendo={midiendo} puntos={puntos} alMedir={medir} vista={vista} />
        {midiendo && <div className="lienzo-pista">{puntos.length === 1 ? 'Pulsa el segundo punto.' : 'Pulsa dos puntos para medir la distancia. En las uniones y boquillas se mide desde su centro.'}</div>}
      </div>
      <Propiedades proyecto={id} escena={escena.data} />
      {generar && (
        <ModalGenerar id={id} titulo="Generar modelo 3D" descripcion="Tuberías, boquillas, equipos y suelo del recinto, con sus medidas reales. Los tubos son macizos: el modelo sirve para ver recorridos y espacio, no para fabricar."
          formatos={FORMATOS} guardar={guardar} alCerrar={() => setGenerar(false)}
          crear={(formatos) => pedir<Documento[]>(`/proyectos/${id}/modelo`, { metodo: 'POST', cuerpo: { formatos } })} />
      )}
    </main>
  )
}
