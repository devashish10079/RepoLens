import { describe, expect, it } from 'vitest'
import type { Review } from './api'
import { fileQuery, request } from './api'
import { groupFiles, reviewCoverage } from './workspace'

describe('workspace', () => {
  it('groups and filters files by path', () => {
    const readme = { path: 'README.md', lines: 10 }
    const route = { path: 'app/routes/a.py', lines: 4 }
    expect(groupFiles([readme, route], '')).toEqual([['Root', [readme]], ['app/routes', [route]]])
    expect(groupFiles([readme, route], '  ROUTES ')).toEqual([['app/routes', [route]]])
  })

  it('encodes paths without splitting the query string', () => {
    expect(fileQuery('a/b # &.py')).toBe('/file?path=a%2Fb+%23+%26.py')
  })

  it('describes partial patch coverage and the subset reviewed by AI', () => {
    const base: Review = { title: '', changed_files: 10, reviewed_files: 7, ai_files: 3, mode: 'ai + static', note: null, findings: [] }
    expect(reviewCoverage(base)).toBe('7 of 10 changed files had patches reviewed · 3 analyzed by AI')
    expect(reviewCoverage({ ...base, changed_files: null })).toBe('7 Python files scanned')
  })

  it('surfaces an API error with its useful message', async () => {
    const original = globalThis.fetch
    globalThis.fetch = async () => Response.json({ detail: 'GitHub rate limit reached.' }, { status: 429 })
    try {
      await expect(request('/repositories')).rejects.toThrow('GitHub rate limit reached.')
    } finally {
      globalThis.fetch = original
    }
  })
})
