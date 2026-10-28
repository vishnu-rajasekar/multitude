// Workflow chart page: /workflow.html
import '@fontsource/ibm-plex-sans/400.css'
import '@fontsource/ibm-plex-sans/600.css'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Workflow } from './Workflow'
import './workflow.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Workflow />
  </StrictMode>,
)
