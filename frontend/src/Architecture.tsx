import { useEffect, useId, useRef, useState } from 'react'

export default function Architecture({ diagram }: { diagram: string }) {
  const target = useRef<HTMLDivElement>(null)
  const id = useId().replace(/[^a-zA-Z0-9]/g, '')
  const [error, setError] = useState(false)

  useEffect(() => {
    let active = true
    const element = target.current
    setError(false)
    if (!diagram) return
    async function render() {
      const { default: mermaid } = await import('mermaid')
      if (!active) return
      mermaid.initialize({
        startOnLoad: false, securityLevel: 'strict', theme: 'base', flowchart: { htmlLabels: false },
        themeVariables: { background: '#151918', primaryColor: '#233933', primaryTextColor: '#e6f4ed',
          primaryBorderColor: '#4e796b', lineColor: '#7eb3a1', fontFamily: 'system-ui', fontSize: '15px' },
      })
      const { svg } = await mermaid.render(`repo-architecture-${id}`, diagram)
      if (active && element) element.innerHTML = svg
    }
    render().catch(() => { if (active) setError(true) })
    return () => { active = false; element?.replaceChildren() }
  }, [diagram, id])

  if (!diagram) return <p className="muted">This snapshot has no indexed files to diagram.</p>
  return <><div className="diagram" ref={target} aria-label="Repository architecture diagram" />{error && <p role="alert">The diagram could not be rendered.</p>}</>
}
