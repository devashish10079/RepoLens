import type { FileEntry, Review } from './api'

export function groupFiles(files: FileEntry[], filter: string) {
  const groups = new Map<string, FileEntry[]>()
  const query = filter.trim().toLowerCase()
  for (const file of files) {
    if (!file.path.toLowerCase().includes(query)) continue
    const separator = file.path.lastIndexOf('/')
    const folder = separator === -1 ? 'Root' : file.path.slice(0, separator)
    const group = groups.get(folder) ?? []
    group.push(file)
    groups.set(folder, group)
  }
  return [...groups]
}

export function reviewCoverage(review: Review) {
  if (review.changed_files === null) return `${review.reviewed_files} Python files scanned`
  const coverage = `${review.reviewed_files} of ${review.changed_files} changed files had patches reviewed`
  return review.ai_files ? `${coverage} · ${review.ai_files} analyzed by AI` : coverage
}
