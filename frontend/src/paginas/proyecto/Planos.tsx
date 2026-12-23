import '../../estilos/editor.css'
import { Circle, Database, FileDown, Image, MousePointer2, Orbit, OctagonX, PenLine, PlugZap, ScanSearch, ShowerHead, SquareDot, Torus, Zap } from 'lucide-react'
import { useCallback, useState } from 'react'
import { Link, useParams } from 'react-router'
import { pedir } from '../../api/cliente'
import { useCatalogo, useGeometriaBase } from '../../api/consultas'
import type { Documento } from '../../api/tipos'
import { leerNumero, valor } from '../../componentes/formato'
import { Boton, Campo, Cargando, MensajeError } from '../../componentes/ui'
import { useRed } from '../../red/almacen'
import { BarraRed, ModalGenerar } from '../../red/BarraRed'
import { type Herramienta, Lienzo } from '../../red/Lienzo'
import { ModalFondo } from '../../red/ModalFondo'
import { Propiedades } from '../../red/Propiedades'
import { useEditorRed } from '../../red/usarRed'

const HERRAMIENTAS: { id: Herramienta; nombre: string; icono: typeof Circle; pista?: string }[] = [
  { id: 'seleccionar', nombre: 'Seleccionar', icono: MousePointer2 },
  { id: 'tubo', nombre: 'Tubo', icono: PenLine, pista: 'Pulsa un punto tras otro para trazar el tubo. Esc para terminar.' },
  { id: 'boquilla', nombre: 'Boquilla', icono: ShowerHead, pista: 'Pulsa sobre un tubo para poner una boquilla en él, o en un sitio libre.' },
  { id: 'union', nombre: 'Unión', icono: SquareDot, pista: 'Pulsa sobre un tubo para dividirlo, o en un sitio libre.' },
  { id: 'valvula', nombre: 'Válvula', icono: Torus, pista: 'Pulsa sobre un tubo para poner la válvula.' },
  { id: 'suministro', nombre: 'Suministro', icono: PlugZap, pista: 'Pulsa donde llega el agua.' },
  { id: 'transformador', nombre: 'Transformador', icono: Zap, pista: 'Pulsa donde va el centro del transformador.' },
  { id: 'bomba', nombre: 'Bomba', icono: Orbit, pista: 'Pulsa donde va el centro de la bomba.' },
  { id: 'deposito', nombre: 'Depósito', icono: Database, pista: 'Pulsa donde va el centro del depósito.' },
  { id: 'obstaculo', nombre: 'Obstáculo', icono: OctagonX, pista: 'Pulsa donde va el centro del pilar, el cuadro o lo que estorbe.' },
]
const FORMATOS = [
  { id: 'pdf', nombre: 'PDF', uso: 'A3 a escala, para imprimir o enviar' },
  { id: 'dwg', nombre: 'DWG', uso: 'AutoCAD 2018 o posterior' },
  { id: 'dxf', nombre: 'DXF', uso: 'Cualquier programa de CAD' },
]

export function Component() {
  const id = useParams().id!
  const catalogo = useCatalogo().data!
  const { escena, lista, guardar } = useEditorRed(id)
  const geometria = useGeometriaBase(id, escena.data?.base?.documento_id)
  const dn = useRed((s) => s.dn)
  const [herramienta, setHerramienta] = useState<Herramienta>('seleccionar')
  const [altura, setAltura] = useState('0')
  const [recto, setRecto] = useState(true)
  const [modal, setModal] = useState<'fondo' | 'generar' | null>(null)
  const [escala, setEscala] = useState('')
  const terminar = useCallback(() => setHerramienta('seleccionar'), [])
  if (escena.error) return <main className="pagina"><MensajeError error={escena.error} /></main>
  if (!escena.data || !lista) return <Cargando />
  const activa = HERRAMIENTAS.find((h) => h.id === herramienta)!
  const cerrar = () => setModal(null)
  const conAltura = !['seleccionar', 'transformador', 'bomba', 'deposito', 'obstaculo'].includes(herramienta)

  return (
    <main className="editor">
      <div className="editor-barra" role="toolbar" aria-label="Opciones del plano">
        {conAltura && (
          <>
            <label className="en-linea">Altura (m)
              <input inputMode="decimal" value={altura} onChange={(e) => setAltura(e.target.value)} onBlur={() => leerNumero(altura) === null && setAltura('0')} />
            </label>
            {herramienta === 'tubo' && (
              <>
                <label className="en-linea">Diámetro
                  <select value={dn} onChange={(e) => useRed.setState({ dn: Number(e.target.value) })}>
                    {Object.keys(catalogo.diametros).map((d) => <option key={d} value={d}>DN{d}</option>)}
                  </select>
                </label>
                <label className="marcar"><input type="checkbox" checked={recto} onChange={(e) => setRecto(e.target.checked)} /> En ángulo recto</label>
              </>
            )}
          </>
        )}
        <div className="hueco" />
        <button type="button" className="herramienta" onClick={() => setModal('fondo')}><Image size={17} aria-hidden /> Plano de fondo</button>
        <Link className="herramienta" to={`/proyectos/${id}/lectura`}><ScanSearch size={17} aria-hidden /> Leer plano con IA</Link>
        <BarraRed id={id} guardar={guardar} />
        <Boton tono="principal" icono={<FileDown size={16} />} onClick={() => setModal('generar')}>Generar plano</Boton>
      </div>
      <div style={{ position: 'relative', display: 'grid', minHeight: 0 }}>
        <Lienzo escena={escena.data} geometria={geometria.data} herramienta={herramienta} alTerminar={terminar} altura={leerNumero(altura) ?? 0}
          alCambiarAltura={(z) => setAltura(valor(z))} recto={recto} />
        <div className="paleta" role="toolbar" aria-label="Herramientas de dibujo" aria-orientation="vertical">
          {HERRAMIENTAS.map(({ id: h, nombre, icono: Icono }) => (
            <button key={h} type="button" className="herramienta" title={nombre} aria-label={nombre} aria-pressed={h === herramienta} onClick={() => setHerramienta(h)}>
              <Icono size={17} aria-hidden /><span>{nombre}</span>
            </button>
          ))}
        </div>
        {activa.pista && <div className="lienzo-pista">{activa.pista}</div>}
      </div>
      <Propiedades proyecto={id} escena={escena.data} />
      {modal === 'fondo' && <ModalFondo id={id} base={escena.data.base} alCerrar={cerrar} />}
      {modal === 'generar' && (
        <ModalGenerar id={id} titulo="Generar plano" descripcion="Planta con cotas y cajetín, y tablas de tramos, accesorios, nodos y equipos." formatos={FORMATOS} guardar={guardar} alCerrar={cerrar}
          crear={(formatos) => pedir<Documento[]>(`/proyectos/${id}/plano`, { metodo: 'POST', cuerpo: { formatos, escala: escala ? Number(escala) : null } })}>
          <Campo etiqueta="Escala">
            <select value={escala} onChange={(e) => setEscala(e.target.value)}>
              <option value="">La mayor que quepa en A3</option>
              {catalogo.escalas.map((x) => <option key={x} value={x}>1:{x}</option>)}
            </select>
          </Campo>
        </ModalGenerar>
      )}
    </main>
  )
}
