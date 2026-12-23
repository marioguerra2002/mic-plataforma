import { Edges, Html, Line, OrbitControls } from '@react-three/drei'
import { Canvas, type ThreeEvent, useThree } from '@react-three/fiber'
import { type ComponentRef, useEffect, useMemo, useRef } from 'react'
import { Quaternion, Vector3 } from 'three'
import type { Escena, Nodo } from '../api/tipos'
import { valor } from '../componentes/formato'
import { seleccionar, useRed } from './almacen'
import { limites, medidas } from './geometria'

export type Punto3 = [number, number, number]
export type NombreVista = 'iso' | 'planta' | 'frente' | 'lado'
const COLOR = { transformador: '#6b8090', bomba: '#2a62ad', deposito: '#73a6cc', obstaculo: '#a9a196' }
const ELEGIDO = '#f0a020'
const EJE = new Vector3(0, 1, 0) // los cilindros de three se crean a lo largo de Y

interface Props {
  escena: Escena
  diametros: Record<string, number>
  midiendo: boolean
  puntos: Punto3[]
  alMedir: (p: Punto3) => void
  vista: { nombre: NombreVista; n: number }
}

export default function Escena3D(p: Props) {
  return (
    <Canvas frameloop="demand" dpr={[1, 2]} camera={{ fov: 38, near: 0.05, far: 5000, up: [0, 0, 1] }} onPointerMissed={() => !p.midiendo && seleccionar(null)}>
      <color attach="background" args={['#eef1f3']} />
      <hemisphereLight args={['#ffffff', '#b9c2ca', 1.7]} />
      <directionalLight position={[6, -9, 14]} intensity={1.9} />
      <Contenido {...p} />
    </Canvas>
  )
}

function Contenido({ escena, diametros, midiendo, puntos, alMedir, vista }: Props) {
  const { red, seleccion } = useRed()
  const nodos = useMemo(() => new Map(red.nodos.map((n) => [n.id, n])), [red.nodos])
  const radios = useMemo(() => {
    const r = new Map<string, number>()
    for (const t of red.tramos) for (const n of [t.desde, t.hasta]) r.set(n, Math.max(r.get(n) ?? 0, diametros[t.dn] / 2000))
    return r
  }, [red.tramos, diametros])
  const pulsar = (id: string | null, centro?: Punto3) => (e: ThreeEvent<MouseEvent>) => {
    if (e.delta > 5) return // era un giro de cámara
    e.stopPropagation()
    if (midiendo) alMedir(centro ?? [e.point.x, e.point.y, e.point.z])
    else seleccionar(id)
  }
  const r = escena.recinto
  return (
    <>
      <Camara escena={escena} vista={vista} />
      {r.largo && r.ancho && (
        <group>
          <mesh position={[r.largo / 2, r.ancho / 2, -0.025]} onClick={pulsar(null)}>
            <boxGeometry args={[r.largo, r.ancho, 0.05]} /><meshStandardMaterial color="#d3d8dc" roughness={0.95} />
          </mesh>
          {r.alto && (
            <mesh position={[r.largo / 2, r.ancho / 2, r.alto / 2]} raycast={() => null}>
              <boxGeometry args={[r.largo, r.ancho, r.alto]} /><meshBasicMaterial transparent opacity={0} depthWrite={false} /><Edges color="#97a2ac" />
            </mesh>
          )}
        </group>
      )}
      {red.equipos.map((e) => {
        const m = medidas(e, escena.transformadores)
        if (!m.largo || !m.ancho || !m.alto) return null
        const material = <meshStandardMaterial color={e.id === seleccion ? ELEGIDO : COLOR[e.tipo]} roughness={0.65} metalness={0.1} />
        return e.tipo === 'deposito' ? (
          <mesh key={e.id} position={[e.x, e.y, e.z + m.alto / 2]} rotation={[Math.PI / 2, 0, 0]} onClick={pulsar(e.id)}>
            <cylinderGeometry args={[m.largo / 2, m.largo / 2, m.alto, 48]} />{material}
          </mesh>
        ) : (
          <mesh key={e.id} position={[e.x, e.y, e.z + m.alto / 2]} rotation={[0, 0, (e.giro * Math.PI) / 180]} onClick={pulsar(e.id)}>
            <boxGeometry args={[m.largo, m.ancho, m.alto]} />{material}<Edges color="#33414d" />
          </mesh>
        )
      })}
      {red.tramos.map((t) => (
        <Cilindro key={t.id} a={nodos.get(t.desde)!} b={nodos.get(t.hasta)!} r={diametros[t.dn] / 2000} color={t.id === seleccion ? ELEGIDO : '#b3221c'} alPulsar={pulsar(t.id)} />
      ))}
      {red.nodos.map((n) => <Punto key={n.id} n={n} r={radios.get(n.id) ?? 0.02} elegido={n.id === seleccion} alPulsar={pulsar(n.id, [n.x, n.y, n.z])} />)}
      {puntos.map((q, i) => <mesh key={i} position={q} raycast={() => null}><sphereGeometry args={[0.05, 16, 12]} /><meshBasicMaterial color="#1b4672" depthTest={false} /></mesh>)}
      {puntos.length === 2 && (
        <>
          <Line points={puntos} color="#1b4672" lineWidth={2.5} depthTest={false} />
          <Html center position={puntos[0].map((c, i) => (c + puntos[1][i]) / 2) as Punto3} style={{ pointerEvents: 'none' }}>
            <div className="medida">{valor(Math.round(Math.hypot(...puntos[0].map((c, i) => c - puntos[1][i])) * 1000) / 1000)} m</div>
          </Html>
        </>
      )}
    </>
  )
}

function Cilindro({ a, b, r, color, alPulsar }: { a: Nodo; b: Nodo; r: number; color: string; alPulsar: (e: ThreeEvent<MouseEvent>) => void }) {
  const { centro, giro, largo } = useMemo(() => {
    const d = new Vector3(b.x - a.x, b.y - a.y, b.z - a.z)
    const largo = d.length()
    return { largo, giro: new Quaternion().setFromUnitVectors(EJE, d.normalize()), centro: [(a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2] as Punto3 }
  }, [a, b])
  return (
    <mesh position={centro} quaternion={giro} onClick={alPulsar}>
      <cylinderGeometry args={[r, r, largo, 20]} /><meshStandardMaterial color={color} roughness={0.45} metalness={0.15} />
    </mesh>
  )
}

function Punto({ n, r, elegido, alPulsar }: { n: Nodo; r: number; elegido: boolean; alPulsar: (e: ThreeEvent<MouseEvent>) => void }) {
  const giro = useMemo(() => {
    const [g, i] = [(n.giro * Math.PI) / 180, (n.inclinacion * Math.PI) / 180]
    return new Quaternion().setFromUnitVectors(EJE, new Vector3(Math.cos(i) * Math.cos(g), Math.cos(i) * Math.sin(g), Math.sin(i)))
  }, [n.giro, n.inclinacion])
  const grande = n.tipo === 'valvula' || n.tipo === 'suministro'
  return (
    <group position={[n.x, n.y, n.z]} onClick={alPulsar}>
      <mesh><sphereGeometry args={[r * (grande ? 1.6 : 1.02), 20, 14]} /><meshStandardMaterial color={elegido ? ELEGIDO : grande ? '#24588f' : '#8d1a16'} roughness={0.5} /></mesh>
      {n.tipo === 'boquilla' && (
        <group quaternion={giro}>
          <mesh position={[0, 0.06, 0]}><cylinderGeometry args={[Math.max(r * 1.8, 0.035), r * 1.15, 0.12, 20]} /><meshStandardMaterial color={elegido ? ELEGIDO : '#d9a633'} roughness={0.35} metalness={0.4} /></mesh>
        </group>
      )}
    </group>
  )
}

function Camara({ escena, vista }: { escena: Escena; vista: Props['vista'] }) {
  const { camera, invalidate } = useThree()
  const controles = useRef<ComponentRef<typeof OrbitControls>>(null)
  useEffect(() => {
    const l = limites(useRed.getState().red, escena.recinto, escena.transformadores)
    const alto = escena.recinto.alto ?? 3
    const centro = new Vector3((l.x0 + l.x1) / 2, (l.y0 + l.y1) / 2, vista.nombre === 'planta' ? 0 : alto / 3)
    const d = Math.max(l.x1 - l.x0, l.y1 - l.y0, alto, 2) * 1.75
    // En planta se deja una inclinación mínima: mirando justo hacia abajo la cámara no sabe dónde está el norte.
    const dir = { iso: [-0.55, -0.75, 0.55], planta: [0, -0.001, 1], frente: [0, -1, 0.02], lado: [1, 0, 0.02] }[vista.nombre]
    camera.up.set(0, 0, 1)
    camera.position.copy(centro).addScaledVector(new Vector3(...dir).normalize(), d)
    controles.current?.target.copy(centro)
    controles.current?.update()
    invalidate()
    // Solo al pedir una vista; editar no debe mover la cámara.
  }, [vista])
  return <OrbitControls ref={controles} makeDefault enableDamping={false} maxDistance={2000} />
}
