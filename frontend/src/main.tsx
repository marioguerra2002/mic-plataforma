import '@fontsource-variable/ibm-plex-sans'
import './estilos/base.css'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { ErrorApi } from './api/cliente'
import { Avisos } from './componentes/ui'
import { rutas } from './rutas'

const consultas = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      retry: (n, e) => n < 2 && !(e instanceof ErrorApi && e.estado >= 400 && e.estado < 500),
    },
  },
})

createRoot(document.getElementById('raiz')!).render(
  <StrictMode>
    <QueryClientProvider client={consultas}>
      <RouterProvider router={createBrowserRouter(rutas)} />
      <Avisos />
    </QueryClientProvider>
  </StrictMode>,
)
