import { useEffect, useRef } from 'react'
import * as monaco from 'monaco-editor/esm/vs/editor/editor.api'
import 'monaco-editor/esm/vs/basic-languages/python/python.contribution'
import 'monaco-editor/esm/vs/basic-languages/javascript/javascript.contribution'
import 'monaco-editor/esm/vs/basic-languages/typescript/typescript.contribution'
import 'monaco-editor/esm/vs/basic-languages/markdown/markdown.contribution'
import EditorWorker from 'monaco-editor/esm/vs/editor/editor.worker?worker'
import type { SourceFile } from './api'

self.MonacoEnvironment = { getWorker: () => new EditorWorker() }
monaco.editor.defineTheme('repolens', {
  base: 'vs-dark', inherit: true,
  rules: [{ token: 'keyword', foreground: 'C1AAFF' }, { token: 'string', foreground: '94D5BA' }],
  colors: { 'editor.background': '#151918', 'editorLineNumber.foreground': '#6e788a',
    'editor.lineHighlightBackground': '#202a27', 'editorLineNumber.activeForeground': '#c4d4f0' },
})

const language: Record<string, string> = { py: 'python', js: 'javascript', jsx: 'javascript',
  ts: 'typescript', tsx: 'typescript', md: 'markdown' }

export default function Editor({ file, line }: { file: SourceFile; line: number }) {
  const container = useRef<HTMLDivElement>(null)
  const editor = useRef<monaco.editor.IStandaloneCodeEditor | null>(null)

  useEffect(() => {
    if (!container.current) return
    const model = monaco.editor.createModel(file.text, language[file.path.split('.').at(-1) ?? ''] ?? 'plaintext')
    const instance = monaco.editor.create(container.current, {
      model, readOnly: true, automaticLayout: true, theme: 'repolens',
      minimap: { enabled: false }, scrollBeyondLastLine: false,
      fontSize: 13, lineHeight: 24, padding: { top: 16 }, ariaLabel: file.path,
    })
    editor.current = instance
    return () => { editor.current = null; instance.dispose(); model.dispose() }
  }, [file])

  useEffect(() => {
    editor.current?.setPosition({ lineNumber: line, column: 1 })
    editor.current?.revealLineInCenterIfOutsideViewport(line)
  }, [file, line])

  return <div className="editor" ref={container} />
}
