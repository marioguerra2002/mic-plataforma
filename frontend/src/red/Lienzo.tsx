import { type PointerEvent, useEffect, useMemo, useRef, useState } from 'react'
import type { Equipo, Escena, GeometriaBase, Nodo, TipoEquipo, TipoNodo, Tramo } from '../api/tipos'
import { valor } from '../componentes/formato'
import { anotar, cambiar, mover, seleccionar, useRed } from './almacen'
import { conTramo, contorno, crearNodo, limites, medidas, nuevoId, partirTramo, PASO, PREFIJO, proyectar, type Punto, redondear, siguienteEtiqueta } from './geometria'

export type Herramienta = 'seleccionar' | 'tubo' | TipoNodo | TipoEquipo
const NODOS: Herramienta[] = ['union', 'boquilla', 'valvula', 'suministro']
const EQUIPOS: Herramienta[] = ['transformador', 'bomba', 'deposito', 'obstaculo']

interface Vista { cx: number; cy: number; k: number }
interface Props {
  escena: Escena
  geometria: GeometriaBase | undefined
  herramienta: Herramienta
  alTerminar: () => void
  altura: number
  alCambiarAltura: (z: number) => void
  recto: boolean
}

const acotar = (v: number, a: number, b: number) => Math.min(b, Math.max(a, v))

export function Lienzo({ escena, geometria, herramienta, alTerminar, altura, alCambiarAltura, recto }: Props) {
  const { red, seleccion, dn, material } = useRed()
  const svg = useRef<SVGSVGElement>(null)
  const [t, setT] = useState({ w: 0, h: 0 })
  const [vista, setVista] = useState<Vista | null>(null)
  const [inicio, setInicio] = useState<string | null>(null) // punto desde el que se está trazando un tubo
  const [raton, setRaton] = useState<Punto | null>(null)
  const dedos = useRef(new Map<number, Punto>())
  const gesto = useRef<{ tipo: 'vista' | 'nodo' | 'equipo' | 'pulsar'; id?: string; de: Punto; origen?: Punto; movido: boolean; v: Vista } | null>(null)
  const nodos = useMemo(() => new Map(red.nodos.map((n) => [n.id, n])), [red.nodos])

  const encajar = () => {
    const l = limites(useRed.getState().red, escena.recinto, escena.transformadores)
    const { clientWidth: w, clientHeight: h } = svg.current!
    const margen = w > 700 ? 175 : 60 // deja libre la paleta de herramientas
    const k = acotar(Math.min((w - 2 * margen) / Math.max(l.x1 - l.x0, 1), (h - 110) / Math.max(l.y1 - l.y0, 1)), 0.5, 400)
    setVista({ cx: (l.x0 + l.x1) / 2, cy: (l.y0 + l.y1) / 2, k })
  }
  useEffect(() => {
    const o = new ResizeObserver(([e]) => setT({ w: e.contentRect.width, h: e.contentRect.height }))
    o.observe(svg.current!)
    encajar()
    return () => o.disconnect()
    // Solo al abrir: después la vista es del usuario.
  }, [])

  useEffect(() => { if (herramienta !== 'tubo') setInicio(null) }, [herramienta])
  useEffect(() => {
    const tecla = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest?.('input, textarea, select, dialog')) return
      if (e.key === 'Escape') {
        if (inicio) setInicio(null)
        else { alTerminar(); seleccionar(null) }
      }
      const paso = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key]
      const s = useRed.getState().seleccion
      if (paso && s) {
        e.preventDefault()
        const d = e.shiftKey ? 1 : PASO
        const m = <T extends Nodo | Equipo>(x: T): T => (x.id === s ? { ...x, x: redondear(x.x + paso[0] * d), y: redondear(x.y + paso[1] * d) } : x)
        cambiar((r) => ({ ...r, nodos: r.nodos.map(m), equipos: r.equipos.map(m) }))
      }
    }
    addEventListener('keydown', tecla)
    return () => removeEventListener('keydown', tecla)
  }, [inicio, alTerminar])

  // React registra la rueda como pasiva y no deja evitar el desplazamiento de la página.
  useEffect(() => {
    const e = svg.current!
    const rueda = (ev: WheelEvent) => {
      ev.preventDefault()
      const r = e.getBoundingClientRect()
      acercar(Math.exp(-ev.deltaY * (ev.ctrlKey ? 0.01 : 0.0015)), ev.clientX - r.left, ev.clientY - r.top)
    }
    e.addEventListener('wheel', rueda, { passive: false })
    return () => e.removeEventListener('wheel', rueda)
  }, [])

  function acercar(f: number, px?: number, py?: number) {
    setVista((v) => {
      if (!v) return v
      const { clientWidth: w, clientHeight: h } = svg.current!
      const k = acotar(v.k * f, 0.5, 1500)
      const [dx, dy] = [(px ?? w / 2) - w / 2, (py ?? h / 2) - h / 2]
      return { k, cx: v.cx + dx / v.k - dx / k, cy: v.cy - dy / v.k + dy / k }
    })
  }

  const v = vista ?? { cx: 0, cy: 0, k: 40 }
  const X = (x: number) => (x - v.cx) * v.k + t.w / 2
  const Y = (y: number) => t.h / 2 - (y - v.cy) * v.k
  const pantalla = (e: PointerEvent): Punto => {
    const r = svg.current!.getBoundingClientRect()
    return { x: e.clientX - r.left, y: e.clientY - r.top }
  }
  const metros = (p: Punto): Punto => ({ x: (p.x - t.w / 2) / v.k + v.cx, y: (t.h / 2 - p.y) / v.k + v.cy })

  // ---------- qué hay debajo del puntero ----------
  const nodoEn = (m: Punto): Nodo | undefined => {
    const cerca = red.nodos.filter((n) => Math.hypot(n.x - m.x, n.y - m.y) * v.k < 13).sort((a, b) => b.z - a.z)
    if (cerca.length < 2) return cerca[0]
    const d0 = Math.min(...cerca.map((n) => Math.hypot(n.x - m.x, n.y - m.y)))
    const juntos = cerca.filter((n) => Math.hypot(n.x - m.x, n.y - m.y) - d0 < 0.02)
    // Varios puntos a distinta altura en el mismo sitio: cada pulsación pasa al siguiente.
    return juntos[(juntos.findIndex((n) => n.id === seleccion) + 1) % juntos.length]
  }
  const tramoEn = (m: Punto): { tramo: Tramo; t: number } | undefined => {
    let mejor: { tramo: Tramo; t: number; d: number } | undefined
    for (const tramo of red.tramos) {
      const p = proyectar(nodos.get(tramo.desde)!, nodos.get(tramo.hasta)!, m)
      if (p.distancia * v.k < 9 && (!mejor || p.distancia < mejor.d)) mejor = { tramo, t: p.t, d: p.distancia }
    }
    return mejor
  }
  const equipoEn = (m: Punto) => [...red.equipos].reverse().find((e) => {
    const g = (-e.giro * Math.PI) / 180
    const [dx, dy] = [m.x - e.x, m.y - e.y]
    const md = medidas(e, escena.transformadores)
    return Math.abs(dx * Math.cos(g) - dy * Math.sin(g)) <= (md.largo ?? 1) / 2 && Math.abs(dx * Math.sin(g) + dy * Math.cos(g)) <= (md.ancho ?? 1) / 2
  })

  const desde = inicio ? nodos.get(inicio) : undefined
  const ajustar = (m: Punto): Punto => {
    if (recto && desde && herramienta === 'tubo') m = Math.abs(m.x - desde.x) > Math.abs(m.y - desde.y) ? { x: m.x, y: desde.y } : { x: desde.x, y: m.y }
    return { x: redondear(m.x, PASO), y: redondear(m.y, PASO) }
  }

  function pulsar(m: Punto) {
    if (herramienta === 'seleccionar') return seleccionar((nodoEn(m) ?? tramoEn(m)?.tramo ?? equipoEn(m))?.id ?? null)
    if (EQUIPOS.includes(herramienta)) {
      const tipo = herramienta as TipoEquipo
      const p = ajustar(m)
      const usados = red.equipos.map((e) => e.referencia)
      const referencia = tipo === 'transformador' ? (Object.keys(escena.transformadores).find((r) => !usados.includes(r)) ?? 'T1') : null
      const id = nuevoId()
      cambiar((r) => ({ ...r, equipos: [...r.equipos, { id, etiqueta: siguienteEtiqueta(r.equipos, PREFIJO[tipo], 1), tipo, referencia, ...p, z: 0, giro: 0, largo: null, ancho: null, alto: null, descripcion: null }] }))
      seleccionar(id)
      return alTerminar()
    }
    if (NODOS.includes(herramienta)) {
      const tipo = herramienta as TipoNodo
      const n = nodoEn(m)
      if (n) { // convertir un punto existente
        cambiar((r) => ({ ...r, nodos: r.nodos.map((x) => (x.id === n.id && x.tipo !== tipo ? { ...x, tipo, etiqueta: siguienteEtiqueta(r.nodos, PREFIJO[tipo]) } : x)) }))
        return seleccionar(n.id)
      }
      const enTubo = tramoEn(m)
      let id = ''
      cambiar((r) => {
        if (enTubo) {
          const p = partirTramo(r, enTubo.tramo, enTubo.t, tipo)
          id = p.nodo.id
          return p.red
        }
        const nuevo = crearNodo(r, tipo, ajustar(m), altura)
        id = nuevo.id
        return { ...r, nodos: [...r.nodos, nuevo] }
      })
      return seleccionar(id)
    }
    // Tubo: cada pulsación une con el punto anterior.
    const n = nodoEn(m)
    const enTubo = n ? undefined : tramoEn(m)
    let id = n?.id ?? ''
    let z = n?.z ?? altura
    cambiar((r) => {
      if (enTubo) {
        const p = partirTramo(r, enTubo.tramo, enTubo.t, 'union')
        r = p.red
        id = p.nodo.id
        z = p.nodo.z
      } else if (!n) {
        const nuevo = crearNodo(r, 'union', ajustar(m), altura)
        r = { ...r, nodos: [...r.nodos, nuevo] }
        id = nuevo.id
      }
      return inicio ? conTramo(r, inicio, id, dn, material) : r
    })
    alCambiarAltura(z)
    setInicio(id)
  }

  // ---------- puntero ----------
  const bajar = (e: PointerEvent<SVGSVGElement>) => {
    if (e.button > 1) return
    e.currentTarget.setPointerCapture(e.pointerId)
    e.currentTarget.focus({ preventScroll: true })
    const p = pantalla(e)
    dedos.current.set(e.pointerId, p)
    if (dedos.current.size > 1) { gesto.current = null; return }
    const m = metros(p)
    const base = { de: p, movido: false, v }
    if (e.button === 1) gesto.current = { tipo: 'vista', ...base }
    else if (herramienta === 'seleccionar') {
      // Se arrastra lo seleccionado si está debajo; si no, lo que haya. Los tubos no se arrastran: se mueven sus extremos.
      const sel = red.nodos.find((n) => n.id === seleccion && Math.hypot(n.x - m.x, n.y - m.y) * v.k < 13)
      const n = sel ?? nodoEn(m)
      const q = n || tramoEn(m) ? undefined : equipoEn(m)
      gesto.current = n ? { tipo: 'nodo', id: n.id, origen: n, ...base } : q ? { tipo: 'equipo', id: q.id, origen: q, ...base } : { tipo: 'vista', ...base }
    } else gesto.current = { tipo: 'pulsar', ...base }
  }
  const arrastrar = (e: PointerEvent<SVGSVGElement>) => {
    const p = pantalla(e)
    setRaton(metros(p))
    const previo = dedos.current.get(e.pointerId)
    if (previo && dedos.current.size === 2) { // dos dedos: acercar y desplazar
      const otro = [...dedos.current].find(([i]) => i !== e.pointerId)![1]
      const f = Math.hypot(p.x - otro.x, p.y - otro.y) / Math.max(1, Math.hypot(previo.x - otro.x, previo.y - otro.y))
      acercar(f, (p.x + otro.x) / 2, (p.y + otro.y) / 2)
      setVista((w) => w && { ...w, cx: w.cx - (p.x - previo.x) / 2 / w.k, cy: w.cy + (p.y - previo.y) / 2 / w.k })
      dedos.current.set(e.pointerId, p)
      return
    }
    const g = gesto.current
    if (!g) return
    const [dx, dy] = [p.x - g.de.x, p.y - g.de.y]
    if (!g.movido && Math.hypot(dx, dy) < (e.pointerType === 'touch' ? 9 : 4)) return
    if (!g.movido) {
      g.movido = true
      if (g.tipo === 'nodo' || g.tipo === 'equipo') { anotar(); seleccionar(g.id!) }
    }
    if (g.tipo === 'vista' || g.tipo === 'pulsar') setVista({ ...g.v, cx: g.v.cx - dx / g.v.k, cy: g.v.cy + dy / g.v.k })
    else {
      const a = { x: redondear(g.origen!.x + dx / v.k, PASO), y: redondear(g.origen!.y - dy / v.k, PASO) }
      mover((r) => g.tipo === 'nodo' ? { ...r, nodos: r.nodos.map((n) => (n.id === g.id ? { ...n, ...a } : n)) } : { ...r, equipos: r.equipos.map((q) => (q.id === g.id ? { ...q, ...a } : q)) })
    }
  }
  const soltar = (e: PointerEvent<SVGSVGElement>) => {
    const eraUno = dedos.current.size === 1
    dedos.current.delete(e.pointerId)
    const g = gesto.current
    gesto.current = null
    if (g && !g.movido && eraUno && e.type === 'pointerup' && e.button === 0) pulsar(metros(pantalla(e)))
  }

  // ---------- dibujo ----------
  const r = escena.recinto
  const b = escena.base
  const trazoBase = useMemo(() => geometria?.polilineas.map((l) => `M${l.map(([x, y]) => `${x} ${y}`).join('L')}`).join('') ?? '', [geometria])
  const malla = v.k > 28 ? 1 : v.k > 5 ? 5 : 20
  const textos = v.k > 24
  const destino = raton && herramienta !== 'seleccionar' ? (nodoEn(raton) ?? ajustar(raton)) : null

  return (
    <div className="lienzo">
      <svg ref={svg} tabIndex={0} role="application" aria-label="Plano en planta. La lista de elementos está en el panel de propiedades." className={herramienta === 'seleccionar' ? '' : 'dibujando'}
        onPointerDown={bajar} onPointerMove={arrastrar} onPointerUp={soltar} onPointerCancel={soltar} onPointerLeave={() => setRaton(null)}>
        <defs>
          <pattern id="malla" width={malla * v.k} height={malla * v.k} x={X(0) % (malla * v.k)} y={Y(0) % (malla * v.k)} patternUnits="userSpaceOnUse">
            <path d={`M${malla * v.k} 0H0V${malla * v.k}`} fill="none" stroke="#e6eaed" />
          </pattern>
        </defs>
        <rect width="100%" height="100%" fill="url(#malla)" />
        {b?.visible && geometria && (
          <g className="fondo">
            <path d={trazoBase} transform={`translate(${X(b.dx)} ${Y(b.dy)}) scale(${v.k * b.escala} ${-v.k * b.escala})`} vectorEffect="non-scaling-stroke" />
            {geometria.textos.map((x, i) => x.h * b.escala * v.k > 5 && (
              <text key={i} fontSize={x.h * b.escala * v.k * 1.35} transform={`translate(${X(b.dx + x.x * b.escala)} ${Y(b.dy + x.y * b.escala)}) rotate(${-x.g})`}>{x.s}</text>
            ))}
          </g>
        )}
        {r.largo && r.ancho && (
          <g className="recinto">
            <rect x={X(0)} y={Y(r.ancho)} width={r.largo * v.k} height={r.ancho * v.k} />
            <text x={X(r.largo / 2)} y={Y(0) + 20} textAnchor="middle">{valor(r.largo)} m</text>
            <text transform={`translate(${X(0) - 10} ${Y(r.ancho / 2)}) rotate(-90)`} textAnchor="middle">{valor(r.ancho)} m</text>
          </g>
        )}
        {red.equipos.map((e) => {
          const m = medidas(e, escena.transformadores)
          const falta = !(m.largo && m.ancho && m.alto)
          const clase = `equipo equipo-${e.tipo} ${falta ? 'falta' : ''} ${e.id === seleccion ? 'elegido' : ''}`
          return (
            <g key={e.id} className={clase}>
              {e.tipo === 'deposito' ? <circle cx={X(e.x)} cy={Y(e.y)} r={((m.largo ?? 1) / 2) * v.k} />
                : <polygon points={contorno(e, m).map((p) => `${X(p.x)},${Y(p.y)}`).join(' ')} />}
              {e.tipo === 'obstaculo' && <path d={[[0, 2], [1, 3]].map((par) => `M${par.map((i) => { const p = contorno(e, m)[i]; return `${X(p.x)} ${Y(p.y)}` }).join('L')}`).join('')} />}
              <text x={X(e.x)} y={Y(e.y) + 4} textAnchor="middle">{e.etiqueta}{falta ? ' (sin medidas)' : ''}</text>
            </g>
          )
        })}
        {red.tramos.map((x) => {
          const [a, c] = [nodos.get(x.desde)!, nodos.get(x.hasta)!]
          const [x1, y1, x2, y2] = [X(a.x), Y(a.y), X(c.x), Y(c.y)]
          const largo = Math.hypot(x2 - x1, y2 - y1)
          let g = (Math.atan2(y2 - y1, x2 - x1) * 180) / Math.PI
          if (g >= 90) g -= 180 // siempre legible: de izquierda a derecha o de abajo arriba
          else if (g < -90) g += 180
          return (
            <g key={x.id} className={`tramo ${x.id === seleccion ? 'elegido' : ''}`}>
              {largo < 2 ? <circle cx={x1} cy={y1} r={9} /> : <line x1={x1} y1={y1} x2={x2} y2={y2} />}
              {textos && largo > 74 && <text transform={`translate(${(x1 + x2) / 2} ${(y1 + y2) / 2}) rotate(${g})`} y={-6} textAnchor="middle">{x.etiqueta} DN{x.dn}</text>}
            </g>
          )
        })}
        {herramienta === 'tubo' && desde && destino && (
          <g className="guia">
            <line x1={X(desde.x)} y1={Y(desde.y)} x2={X(destino.x)} y2={Y(destino.y)} />
            <text x={(X(desde.x) + X(destino.x)) / 2 + 8} y={(Y(desde.y) + Y(destino.y)) / 2 - 8}>{valor(redondear(Math.hypot(destino.x - desde.x, destino.y - desde.y)))} m</text>
          </g>
        )}
        {red.nodos.map((n) => <SimboloNodo key={n.id} n={n} x={X(n.x)} y={Y(n.y)} elegido={n.id === seleccion || n.id === inicio} texto={textos} />)}
        {destino && <circle className="puntero" cx={X(destino.x)} cy={Y(destino.y)} r={5} />}
      </svg>
      <div className="lienzo-zoom">
        <button type="button" className="icono" aria-label="Acercar" onClick={() => acercar(1.3)}>+</button>
        <button type="button" className="icono" aria-label="Alejar" onClick={() => acercar(1 / 1.3)}>−</button>
        <button type="button" className="icono" aria-label="Ver todo" title="Ver todo" onClick={encajar}>⤢</button>
      </div>
      {raton && <div className="lienzo-posicion">{valor(redondear(raton.x, 0.01))} ; {valor(redondear(raton.y, 0.01))} m</div>}
    </div>
  )
}

function SimboloNodo({ n, x, y, elegido, texto }: { n: Nodo; x: number; y: number; elegido: boolean; texto: boolean }) {
  return (
    <g className={`nodo nodo-${n.tipo} ${elegido ? 'elegido' : ''}`} transform={`translate(${x} ${y})`}>
      {elegido && <circle className="halo" r={12} />}
      {n.tipo === 'boquilla' && <><g transform={`rotate(${-n.giro})`}><path d="M0 0L13 -7M0 0L13 7" /></g><circle r={4.5} /></>}
      {n.tipo === 'union' && <circle r={3.2} />}
      {n.tipo === 'valvula' && <path className="hueco" d="M-9 -6V6L9 -6V6Z" />}
      {n.tipo === 'suministro' && <><rect className="hueco" x={-8} y={-8} width={16} height={16} /><circle r={3.5} /></>}
      {(elegido || (texto && n.tipo !== 'union')) && <text x={7} y={-21}>{n.etiqueta}</text>}
    </g>
  )
}
