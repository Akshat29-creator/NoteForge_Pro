/**
 * Balanced-delimiter Mermaid 11 sanitizer mirroring backend/render/mermaid_sanitize.py.
 * Fixes nested brackets (e.g. Init[Window = [], MaxSum = 0]), unquoted (), <br/>, <=, >=,
 * LaTeX $...$ inside labels, 'dir TB' typos, reserved lowercase 'end' node IDs, unclosed
 * subgraphs, special chars in edge labels, and clashing style/classDef lines.
 */

const FLOWCHART_HEADER_RE = /^(flowchart|graph)(?:\s+(TB|TD|BT|LR|RL))?\s*$/i
const OTHER_HEADER_RE =
  /^(sequencediagram|classdiagram|erdiagram|statediagram(?:-v2)?|mindmap|timeline|gitgraph|pie|journey|gantt|quadrantchart|requirementdiagram|c4context|c4container|c4component|zenuml|sankey-beta|xychart-beta|block-beta|packet-beta|kanban|architecture-beta)/i
const NODE_ID_RE = /[A-Za-z0-9_]/
const SPECIAL_LABEL_RE = /[()[\]{}<>:/&,;#=+$?*!@%]/

const LATEX_FIXES: Array<[RegExp, string]> = [
  [/\\leq\b|\\le\b/g, '<='],
  [/\\geq\b|\\ge\b/g, '>='],
  [/\\neq\b|\\ne\b/g, '!='],
  [/\\times\b/g, 'x'],
  [/\\cdot\b/g, '*'],
  [/\\to\b|\\rightarrow\b/g, '->'],
  [/\\leftarrow\b/g, '<-'],
  [/\\approx\b/g, '~='],
  [/\\infty\b/g, 'inf'],
  [/\\sum\b/g, 'sum'],
]

function cleanLabelText(lbl: string): string {
  let s = lbl
    .trim()
    .replace(/[\u201c\u201d]/g, "'")
    .replace(/[\u2018\u2019]/g, "'")
    .replace(/\u2264/g, '<=')
    .replace(/\u2265/g, '>=')
    .replace(/\u2260/g, '!=')
  if (s.includes('$')) {
    s = s.replace(/\$\$/g, '').replace(/\$/g, '')
  }
  for (const [pat, repl] of LATEX_FIXES) {
    s = s.replace(pat, repl)
  }
  return s.replace(/"/g, "'").trim()
}

function findMatchingDelim(text: string, start: number, openCh: string, closeCh: string): number {
  let depth = 0
  let inQuote = false
  for (let i = start; i < text.length; i++) {
    const ch = text[i]
    if (ch === '"' && (i === 0 || text[i - 1] !== '\\')) {
      inQuote = !inQuote
    } else if (!inQuote) {
      if (ch === openCh) depth += 1
      else if (ch === closeCh) {
        depth -= 1
        if (depth === 0) return i
      }
    }
  }
  return -1
}

function findMatchingShapeCloser(text: string, start: number, openCh: string, closeCh: string, closeTwo: string): number {
  let depth = 0
  let inQuote = false
  for (let i = start; i < text.length; i++) {
    const ch = text[i]
    if (ch === '"' && (i === 0 || text[i - 1] !== '\\')) {
      inQuote = !inQuote
    } else if (!inQuote) {
      if (ch === openCh) depth += 1
      else if (ch === closeCh) {
        if (depth === 0 && text.slice(i, i + 2) === closeTwo) return i
        if (depth > 0) depth -= 1
      }
    }
  }
  return -1
}

function matchNodeShape(line: string, pos: number): [string, string, string, number] | null {
  if (pos >= line.length) return null
  const two = line.slice(pos, pos + 2)
  const one = line[pos]

  if (two === '([') {
    const e = findMatchingShapeCloser(line, pos + 2, '[', ']', '])')
    if (e !== -1) return ['([', line.slice(pos + 2, e), '])', e + 2]
  }
  if (two === '[[') {
    const e = findMatchingShapeCloser(line, pos + 2, '[', ']', ']]')
    if (e !== -1) return ['[[', line.slice(pos + 2, e), ']]', e + 2]
  }
  if (two === '[(') {
    const e = findMatchingShapeCloser(line, pos + 2, '(', ')', ')]')
    if (e !== -1) return ['[(', line.slice(pos + 2, e), ')]', e + 2]
  }
  if (two === '((') {
    const e = findMatchingShapeCloser(line, pos + 2, '(', ')', '))')
    if (e !== -1) return ['((', line.slice(pos + 2, e), '))', e + 2]
  }
  if (two === '{{') {
    const e = findMatchingShapeCloser(line, pos + 2, '{', '}', '}}')
    if (e !== -1) return ['{{', line.slice(pos + 2, e), '}}', e + 2]
  }
  if (one === '[') {
    const e = findMatchingDelim(line, pos, '[', ']')
    if (e !== -1) return ['[', line.slice(pos + 1, e), ']', e + 1]
  }
  if (one === '{') {
    const e = findMatchingDelim(line, pos, '{', '}')
    if (e !== -1) return ['{', line.slice(pos + 1, e), '}', e + 1]
  }
  if (one === '(') {
    const e = findMatchingDelim(line, pos, '(', ')')
    if (e !== -1) return ['(', line.slice(pos + 1, e), ')', e + 1]
  }
  return null
}

function sanitizeFlowchartLine(rawLine: string): string {
  const line = rawLine.replace(/\s+--\s+(?!>)([^\n]+?)\s+-->/g, (_, rawLbl: string) => {
    const trimmed = rawLbl.trim()
    if (trimmed.startsWith('"') && trimmed.endsWith('"')) {
      return `-->|"${cleanLabelText(trimmed.slice(1, -1))}"|`
    }
    const cleaned = cleanLabelText(trimmed)
    return SPECIAL_LABEL_RE.test(cleaned) ? `-->|"${cleaned}"|` : ` -- ${cleaned} -->`
  })

  const out: string[] = []
  let i = 0
  const n = line.length
  while (i < n && (line[i] === ' ' || line[i] === '\t')) {
    out.push(line[i])
    i += 1
  }

  while (i < n) {
    const ch = line[i]
    if (ch === '|') {
      const endPipe = line.indexOf('|', i + 1)
      if (endPipe !== -1) {
        const inner = line.slice(i + 1, endPipe)
        if (inner.length >= 2 && inner.startsWith('"') && inner.endsWith('"')) {
          out.push(`|"${cleanLabelText(inner.slice(1, -1))}"|`)
        } else {
          const cleaned = cleanLabelText(inner)
          out.push(SPECIAL_LABEL_RE.test(cleaned) ? `|"${cleaned}"|` : `|${cleaned}|`)
        }
        i = endPipe + 1
        continue
      }
    }

    if (NODE_ID_RE.test(ch)) {
      let j = i
      while (j < n && NODE_ID_RE.test(line[j])) j += 1
      const ident = line.slice(i, j)
      const shape = matchNodeShape(line, j)
      if (shape) {
        const [openD, inner, closeD, endIdx] = shape
        const safeId = ident === 'end' ? 'EndNode' : ident
        const stInner = inner.trim()
        if (stInner.length >= 2 && stInner.startsWith('"') && stInner.endsWith('"')) {
          out.push(`${safeId}${openD}"${cleanLabelText(stInner.slice(1, -1))}"${closeD}`)
        } else {
          const norm = cleanLabelText(inner)
          out.push(SPECIAL_LABEL_RE.test(norm) ? `${safeId}${openD}"${norm}"${closeD}` : `${safeId}${openD}${norm}${closeD}`)
        }
        i = endIdx
        continue
      }
      if (ident === 'end' && line.trim() !== 'end') {
        const before = line.slice(0, i).trimEnd()
        const after = line.slice(j).trimStart()
        const prevOk = i === 0 || /(-->|-\.->|==>|->|---|\||&)$/.test(before)
        const nextOk = /^(-->|-\.->|==>|->|---|&|:::|;)/.test(after)
        if (prevOk || nextOk) {
          out.push('EndNode')
          i = j
          continue
        }
      }
      out.push(ident)
      i = j
      continue
    }

    if (ch === '"') {
      const endQ = line.indexOf('"', i + 1)
      if (endQ !== -1) {
        out.push(line.slice(i, endQ + 1))
        i = endQ + 1
        continue
      }
    }

    out.push(ch)
    i += 1
  }

  return out.join('')
}

export function sanitizeMermaid(code: string): string {
  let rawText = (code || '').replace(/\r\n/g, '\n').trim()
  rawText = rawText.replace(/^```(?:mermaid)?\s*\n?/i, '').replace(/\n?```\s*$/, '').trim()
  if (!rawText) return ''
  rawText = rawText.replace(/[\u201c\u201d]/g, '"').replace(/[\u2018\u2019]/g, "'")

  const lines = rawText.split('\n')
  let headerIdx = -1
  let isFlowchart = false
  for (let idx = 0; idx < lines.length; idx++) {
    const st = lines[idx].trim()
    if (!st || st.startsWith('%%')) continue
    headerIdx = idx
    const hm = st.match(FLOWCHART_HEADER_RE)
    if (hm) {
      isFlowchart = true
      lines[idx] = `${hm[1].toLowerCase()} ${(hm[2] || 'TD').toUpperCase()}`
    } else if (OTHER_HEADER_RE.test(st)) {
      isFlowchart = false
    }
    break
  }

  const out: string[] = []
  let sgDepth = 0
  let sgCounter = 0

  for (let idx = 0; idx < lines.length; idx++) {
    const raw = lines[idx]
    const st = raw.trim()
    if (/^(?:style|classDef|linkStyle)\s+/i.test(st)) continue
    if (st.startsWith('%%{init:') && st.slice(3).includes('%%')) continue
    if (idx === headerIdx || !st || st.startsWith('%%')) {
      out.push(raw)
      continue
    }

    if (isFlowchart) {
      if (/^dir\s+(TB|TD|BT|LR|RL)\s*$/i.test(st)) {
        out.push(raw.replace(/\bdir\b/i, 'direction'))
        continue
      }
      if (/^subgraph\b/i.test(st)) {
        sgDepth += 1
        const indent = raw.slice(0, raw.length - raw.trimStart().length)
        const rest = st.slice('subgraph'.length).trim()
        const mIdTitle = rest.match(/^([A-Za-z0-9_]+)\s*\[([\s\S]+)\]\s*$/)
        if (mIdTitle) {
          const titleRaw = mIdTitle[2].trim()
          const title = cleanLabelText(titleRaw.startsWith('"') && titleRaw.endsWith('"') ? titleRaw.slice(1, -1) : titleRaw)
          out.push(`${indent}subgraph ${mIdTitle[1]} ["${title}"]`)
          continue
        }
        if (rest.startsWith('"') && rest.endsWith('"')) {
          sgCounter += 1
          out.push(`${indent}subgraph sg_${sgCounter} ["${cleanLabelText(rest.slice(1, -1))}"]`)
          continue
        }
        if (/[\s()/:,\-]/.test(rest)) {
          sgCounter += 1
          out.push(`${indent}subgraph sg_${sgCounter} ["${cleanLabelText(rest)}"]`)
          continue
        }
        out.push(raw)
        continue
      }
      if (st === 'end') {
        if (sgDepth > 0) {
          sgDepth -= 1
          out.push(raw)
        }
        continue
      }
      const cleanedRaw = raw
        .replace(/\u2192/g, '-->')
        .replace(/\u2264/g, '<=')
        .replace(/\u2265/g, '>=')
        .replace(/\u2260/g, '!=')
      out.push(sanitizeFlowchartLine(cleanedRaw))
    } else {
      out.push(raw)
    }
  }

  while (sgDepth > 0) {
    out.push('end')
    sgDepth -= 1
  }

  return out.join('\n')
}
