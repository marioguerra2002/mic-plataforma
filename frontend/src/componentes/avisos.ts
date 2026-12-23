import { create } from 'zustand'

interface Aviso { id: number; texto: string; tipo: 'info' | 'error' }

export const useAvisos = create<{ lista: Aviso[] }>(() => ({ lista: [] }))
let siguiente = 1

export function quitarAviso(id: number) {
  useAvisos.setState((s) => ({ lista: s.lista.filter((a) => a.id !== id) }))
}

export function avisar(texto: string, tipo: Aviso['tipo'] = 'info') {
  const id = siguiente++
  useAvisos.setState((s) => ({ lista: [...s.lista.filter((a) => a.tipo === 'error').slice(-2), { id, texto, tipo }] }))
  setTimeout(() => quitarAviso(id), tipo === 'error' ? 9000 : 4000)
}
