import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@epm2mod/ui/theme.css'
import App from './App'
import { moved } from './moved'
import { href, sitePath } from './router'

// An old link to a Docs page opens the page that has its content now.
const doc = moved(sitePath(window.location.pathname).replace(/^docs\//, ''), window.location.hash)
if (doc) window.history.replaceState(null, '', href('docs', `/${doc}`))

const root = document.getElementById('root')
if (!root) throw new Error('no #root element')
createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
