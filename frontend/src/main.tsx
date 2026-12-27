import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import { registerSW } from 'virtual:pwa-register'
import App from './App'
import './index.css'
import { startSync } from './offline/sync'
import { refreshAppearance } from './theme/appearance'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // Run query functions even when the browser says it is offline: they fall back to the
      // copies saved on the device instead of waiting for a connection.
      networkMode: 'always',
      retry: 1,
      staleTime: 30_000,
    },
  },
})

refreshAppearance()
registerSW({ immediate: true })
startSync()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
