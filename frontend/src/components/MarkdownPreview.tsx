import React from 'react'
import { Trash2 } from 'lucide-react'
import {
  BlockSkeleton,
  ChartBlock,
  HighlightCodeBlock,
  KatexMath,
  MermaidBlock,
  PrereqMapBlock,
  StatCardsBlock,
  StepsBlock,
  SvgDsBlock,
  TimelineBlock,
} from './RichBlocks'

const BIGO_RE =
  /O\(\s*(1|log\s*n|n\s*log\s*n|n\^?2|n²|2\^?n|2ⁿ|n!|n|k|V\s*\+\s*E|log\s*V)\s*\)/g

function renderBigOChip(raw: string, key: number): React.ReactNode {
  const norm = raw.replace(/\s+/g, '').toLowerCase()
  const cls =
    norm === 'o(1)'
      ? 'bg-emerald-100 text-emerald-800 border-emerald-300'
      : norm.includes('n^2') || norm.includes('n²') || norm.includes('2^n') || norm.includes('2ⁿ') || norm.includes('n!')
        ? 'bg-rose-100 text-rose-800 border-rose-300'
        : 'bg-amber-100 text-amber-800 border-amber-300'
  return (
    <span
      key={key}
      className={`inline-block font-mono text-[0.82em] font-bold px-1.5 py-0 rounded-full border whitespace-nowrap ${cls}`}
    >
      {raw}
    </span>
  )
}

function renderPlainWithChipsAndFlags(text: string, keyRef: { k: number }): React.ReactNode[] {
  const out: React.ReactNode[] = []
  const parts = text.split(/(\[check\])/g)
  for (const part of parts) {
    if (part === '[check]') {
      out.push(
        <span
          key={keyRef.k++}
          title="Unsupported by source — review"
          className="inline-block ml-1 px-1.5 py-0 rounded-full bg-amber-100 text-amber-800 border border-amber-400 text-[0.68em] font-extrabold uppercase tracking-wide align-middle"
        >
          check
        </span>,
      )
      continue
    }
    let last = 0
    BIGO_RE.lastIndex = 0
    let m: RegExpExecArray | null
    while ((m = BIGO_RE.exec(part)) !== null) {
      if (m.index > last) out.push(part.slice(last, m.index))
      out.push(renderBigOChip(m[0], keyRef.k++))
      last = m.index + m[0].length
    }
    if (last < part.length) out.push(part.slice(last))
  }
  return out
}

export function normalizeMarkdownCallouts(raw: string): string {
  let text = (raw || '').replace(/\r\n/g, '\n')
  // Bug #1 fix: split single-line '# Title > **TL;DR:** text' into H1 + blockquote
  text = text.replace(
    /^(#\s+[^\n>]+?)\s+>\s*(\*{0,2}TL;?DR:?\*{0,2})/gim,
    '$1\n\n> $2',
  )
  // Merge '> **TL;DR:**\nnext plain line' into a single non-empty blockquote
  text = text.replace(
    /^(>\s*\*{0,2}TL;?DR:?\*{0,2})\s*\n(?!>|\s*#|```|:::|\s*$)([^\n]+)/gim,
    '$1 $2',
  )
  // Drop completely empty callout blocks ::: type\n:::
  text = text.replace(/:::\s*[a-zA-Z0-9_-]+\s*\n\s*:::\s*\n?/g, '')
  // Drop empty standalone '> **TL;DR:**' lines
  text = text.replace(/^>\s*\*{0,2}TL;?DR:?\*{0,2}\s*$/gim, '')
  // Convert inline/backtick-wrapped callouts '`::: definition` text`' into real ::: blocks
  const outLines: string[] = []
  let inFence = false
  for (const line of text.split('\n')) {
    const st = line.trim()
    if (st.startsWith('```')) {
      inFence = !inFence
      outLines.push(line)
      continue
    }
    if (inFence) {
      outLines.push(line)
      continue
    }
    const m = st.match(/^`?:::\s*([a-zA-Z0-9_-]+)`?\s+(.+?)\s*(?::::)?`?\s*$/)
    if (m && !st.startsWith('::::') && m[2].trim().length > 0) {
      const parts = m[2].trim().replace(/`$/, '').split(/\s+`?:::\s*([a-zA-Z0-9_-]+)`?\s+/)
      if (parts[0].trim()) {
        outLines.push(`::: ${m[1].toLowerCase()}\n${parts[0].trim().replace(/`$/, '')}\n:::`)
      }
      for (let i = 1; i + 1 < parts.length; i += 2) {
        const nb = parts[i + 1].trim().replace(/`$/, '')
        if (nb) outLines.push(`\n::: ${parts[i].toLowerCase()}\n${nb}\n:::`)
      }
      continue
    }
    outLines.push(line)
  }
  return outLines.join('\n')
}

export function isShortKeyTerm(text: string): boolean {
  // Bug #5 fix: ONLY 1-4 word short key terms with no trailing colon/sentence punct become chips
  const clean = text.replace(/[*_`]/g, '').trim()
  if (!clean || clean.length > 36) return false
  if (/[:.!?;,]$/.test(clean) || clean.includes(':')) return false
  const words = clean.split(/\s+/).filter(Boolean)
  return words.length >= 1 && words.length <= 4
}

function renderInline(text: string): React.ReactNode[] {
  const nodes: React.ReactNode[] = []
  const pattern = /(\$[^\$\n]+\$|`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*)/g
  let lastIndex = 0
  let match: RegExpExecArray | null
  const keyRef = { k: 0 }
  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(...renderPlainWithChipsAndFlags(text.slice(lastIndex, match.index), keyRef))
    }
    const token = match[0]
    if (token.startsWith('$') && token.endsWith('$') && token.length > 2) {
      nodes.push(<KatexMath key={keyRef.k++} latex={token.slice(1, -1)} display={false} />)
    } else if (token.startsWith('`')) {
      nodes.push(
        <code key={keyRef.k++} className="inline">
          {token.slice(1, -1)}
        </code>,
      )
    } else if (token.startsWith('**')) {
      const inner = token.slice(2, -2)
      const isChip = isShortKeyTerm(inner)
      nodes.push(
        <strong key={keyRef.k++} className={isChip ? 'nf-chip' : undefined}>
          {renderInline(inner)}
        </strong>,
      )
    } else if (token.startsWith('*')) {
      nodes.push(<em key={keyRef.k++}>{token.slice(1, -1)}</em>)
    }
    lastIndex = match.index + token.length
  }
  if (lastIndex < text.length) {
    nodes.push(...renderPlainWithChipsAndFlags(text.slice(lastIndex), keyRef))
  }
  return nodes
}

const CALLOUT_LABELS: Record<string, string> = {
  definition: 'Definition',
  remember: 'Remember',
  example: 'Example',
  warning: 'Warning',
  tip: 'Pro Tip',
  'exam-alert': 'Exam Alert',
  mnemonic: 'Mnemonic',
  'fun-fact': 'Fun Fact',
  'ai-added': 'AI-Added',
}

interface MarkdownViewProps {
  markdown: string
  streaming?: boolean
  codeTheme?: 'dark' | 'light'
  sources?: Array<{
    id: string
    filename: string
    caption?: string | null
    source_type: string
    include_mode: string
  }>
  onRemoveAiAdded?: (blockText: string) => void
  onMermaidFixed?: (oldCode: string, newCodeOrFallback: string, isFallback: boolean) => void
}

export const ContinuousMarkdownPreview: React.FC<MarkdownViewProps> = ({
  markdown,
  streaming = false,
  codeTheme = 'dark',
  sources = [],
  onRemoveAiAdded,
  onMermaidFixed,
}) => {
  const lines = normalizeMarkdownCallouts(markdown).split('\n')
  const elements: React.ReactNode[] = []
  let i = 0
  let key = 0

  while (i < lines.length) {
    const line = lines[i]
    if (!line.trim()) {
      i++
      continue
    }

    // Block math $$ ... $$
    if (line.trim().startsWith('$$')) {
      const rest = line.trim().slice(2)
      if (rest.endsWith('$$') && rest.length >= 2) {
        elements.push(<KatexMath key={key++} latex={rest.slice(0, -2).trim()} display />)
        i++
        continue
      }
      const mathLines: string[] = rest ? [rest] : []
      i++
      let closed = false
      while (i < lines.length) {
        if (lines[i].trim().endsWith('$$')) {
          const piece = lines[i].trim().slice(0, -2)
          if (piece) mathLines.push(piece)
          closed = true
          i++
          break
        }
        mathLines.push(lines[i])
        i++
      }
      if (!closed && streaming) {
        elements.push(<BlockSkeleton key={key++} label="equation" />)
      } else {
        elements.push(<KatexMath key={key++} latex={mathLines.join('\n').trim()} display />)
      }
      continue
    }

    // Fenced blocks: mermaid, chart, svg-ds, prereq, stat-cards, timeline, steps, or code
    if (line.trimStart().startsWith('```')) {
      const langHeader = line.trim().slice(3).trim()
      const langLow = (langHeader.split(/\s+/)[0] || '').toLowerCase()
      const bodyLines: string[] = []
      i++
      let closed = false
      while (i < lines.length) {
        if (lines[i].trimStart().startsWith('```')) {
          closed = true
          i++
          break
        }
        bodyLines.push(lines[i])
        i++
      }
      const body = bodyLines.join('\n')

      if (langLow === 'mermaid') {
        elements.push(
          <MermaidBlock
            key={key++}
            code={body}
            closed={closed}
            streaming={streaming}
            onAutoFixCode={onMermaidFixed}
          />,
        )
      } else if (langLow === 'chart') {
        elements.push(
          <ChartBlock key={key++} jsonSpec={body} closed={closed} streaming={streaming} />,
        )
      } else if (langLow === 'svg-ds') {
        elements.push(
          <SvgDsBlock key={key++} spec={body} closed={closed} streaming={streaming} />,
        )
      } else if (langLow === 'prereq') {
        elements.push(<PrereqMapBlock key={key++} raw={body} />)
      } else if (langLow === 'stat-cards') {
        elements.push(<StatCardsBlock key={key++} raw={body} />)
      } else if (langLow === 'timeline') {
        elements.push(<TimelineBlock key={key++} raw={body} />)
      } else if (langLow === 'steps') {
        elements.push(<StepsBlock key={key++} raw={body} />)
      } else {
        elements.push(
          <HighlightCodeBlock
            key={key++}
            langHeader={langHeader}
            code={body}
            closed={closed}
            streaming={streaming}
            codeTheme={codeTheme}
          />,
        )
      }
      continue
    }

    // Custom callout ::: type ... ::: (with one-click remove for ai-added!)
    const calloutMatch = line.trim().match(/^:::\s*([a-zA-Z0-9_-]+)\s*$/)
    if (calloutMatch) {
      const cType = calloutMatch[1].toLowerCase()
      const startLine = lines[i]
      const bodyLines: string[] = []
      i++
      while (i < lines.length && lines[i].trim() !== ':::') {
        bodyLines.push(lines[i])
        i++
      }
      const hadClose = i < lines.length && lines[i].trim() === ':::'
      if (hadClose) i++
      const rawBlock = `${startLine}\n${bodyLines.join('\n')}${hadClose ? '\n:::' : ''}`
      if (!streaming && bodyLines.every((bl) => !bl.trim())) {
        continue
      }

      const cssClass = [
        'definition',
        'remember',
        'example',
        'warning',
        'tip',
        'exam-alert',
        'mnemonic',
        'fun-fact',
        'ai-added',
      ].includes(cType)
        ? `callout-${cType}`
        : 'callout-definition'

      elements.push(
        <div
          key={key++}
          className={`callout ${cssClass} ${cType === 'ai-added' ? 'border-dashed' : ''}`}
        >
          <div className="callout-title flex items-center justify-between">
            <span className="flex items-center gap-1.5">
              <span>{CALLOUT_LABELS[cType] ?? cType}</span>
              {cType === 'ai-added' && (
                <span className="px-1.5 py-0 rounded-full bg-purple-200 text-purple-900 text-[9px] font-bold">
                  general knowledge
                </span>
              )}
            </span>
            {cType === 'ai-added' && onRemoveAiAdded && (
              <button
                onClick={() => onRemoveAiAdded(rawBlock)}
                className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-purple-100 hover:bg-purple-200 text-purple-800 text-[9.5px] font-semibold normal-case tracking-normal"
                title="Remove this AI-added block in one click"
              >
                <Trash2 className="w-2.5 h-2.5" />
                Remove
              </button>
            )}
          </div>
          <div>
            {bodyLines.map((bl, idx) =>
              bl.trim() ? (
                <p key={idx} className="!mb-1 last:!mb-0">
                  {renderInline(bl)}
                </p>
              ) : null,
            )}
          </div>
        </div>,
      )
      continue
    }

    // Markdown table (with automatic dry-run changed-cell highlighting when col 1 = Step!)
    if (
      line.includes('|') &&
      i + 1 < lines.length &&
      /^\s*\|?[\s:-]+\|[\s|:-]+\s*$/.test(lines[i + 1])
    ) {
      const parseRow = (r: string) =>
        r
          .trim()
          .replace(/^\|/, '')
          .replace(/\|$/, '')
          .split('|')
          .map((c) => c.trim())
      const headers = parseRow(line)
      const isDryRun = ['step', 'iter', 'iteration', 'pass'].includes(
        (headers[0] || '').toLowerCase(),
      )
      i += 2
      const rows: string[][] = []
      while (i < lines.length && lines[i].includes('|') && lines[i].trim()) {
        rows.push(parseRow(lines[i]))
        i++
      }
      elements.push(
        <table key={key++}>
          <thead>
            <tr>
              {headers.map((h, hi) => (
                <th key={hi}>{renderInline(h)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, ri) => (
              <tr key={ri}>
                {headers.map((_, ci) => {
                  const val = r[ci] ?? ''
                  const prevVal = ri > 0 ? rows[ri - 1][ci] ?? '' : val
                  const changed =
                    isDryRun && ri > 0 && ci > 0 && ci < headers.length - 1 && val !== prevVal
                  return (
                    <td
                      key={ci}
                      className={
                        changed
                          ? '!bg-amber-100 !text-amber-900 font-bold border-b-2 !border-b-amber-400'
                          : ''
                      }
                      title={changed ? `Changed from ${prevVal}` : undefined}
                    >
                      {renderInline(val)}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>,
      )
      continue
    }

    // Headings
    const hMatch = line.match(/^(#{1,3})\s+(.+)$/)
    if (hMatch) {
      const lvl = hMatch[1].length
      const content = renderInline(hMatch[2])
      if (lvl === 1) elements.push(<h1 key={key++}>{content}</h1>)
      else if (lvl === 2) elements.push(<h2 key={key++}>{content}</h2>)
      else elements.push(<h3 key={key++}>{content}</h3>)
      i++
      continue
    }

    // Blockquote
    if (line.trimStart().startsWith('>')) {
      const bqLines: string[] = []
      while (i < lines.length && lines[i].trimStart().startsWith('>')) {
        bqLines.push(lines[i].replace(/^\s*>\s?/, ''))
        i++
      }
      const joinedPlain = bqLines.join(' ').replace(/[*_`]/g, '').trim().toLowerCase()
      if (!streaming && (!joinedPlain || joinedPlain === 'tl;dr:' || joinedPlain === 'tldr:' || joinedPlain === 'tl;dr')) {
        continue
      }
      elements.push(
        <blockquote key={key++}>
          {bqLines.map((bl, bi) => (
            <p key={bi} className="!mb-1 last:!mb-0">
              {renderInline(bl)}
            </p>
          ))}
        </blockquote>,
      )
      continue
    }

    // Unordered list
    if (/^\s*[-*]\s+/.test(line)) {
      const items: string[] = []
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*]\s+/, ''))
        i++
      }
      elements.push(
        <ul key={key++}>
          {items.map((it, ii) => (
            <li key={ii}>{renderInline(it)}</li>
          ))}
        </ul>,
      )
      continue
    }

    // Ordered list
    if (/^\s*\d+\.\s+/.test(line)) {
      const items: string[] = []
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*\d+\.\s+/, ''))
        i++
      }
      elements.push(
        <ol key={key++}>
          {items.map((it, ii) => (
            <li key={ii}>{renderInline(it)}</li>
          ))}
        </ol>,
      )
      continue
    }

    // Custom image embed ![[img:filename|caption|legend=...|size=half|align=right]]
    const imgMatch = line.trim().match(/^!\[\[img:([^\]]+)\]\]$/)
    if (imgMatch) {
      const parts = imgMatch[1].split('|').map((p) => p.trim())
      const fname = parts[0]
      const legendPart = parts.find((p) => p.startsWith('legend='))?.slice(7) || ''
      const legendItems = legendPart.split(';').map((x) => x.trim()).filter(Boolean)
      const cap = parts.slice(1).find((p) => !p.includes('=')) || fname
      const found = sources.find(
        (s) =>
          s.source_type === 'image' &&
          s.include_mode !== 'ignore' &&
          s.filename.toLowerCase() === fname.toLowerCase(),
      )
      if (found) {
        elements.push(
          <figure key={key++} className="my-4 p-2.5 rounded-xl border border-slate-200 bg-slate-50 shadow-sm text-center">
            <img
              src={`/api/sources/${found.id}/file`}
              alt={cap}
              className="mx-auto max-w-full max-h-[360px] rounded-lg object-contain"
            />
            {(cap || legendItems.length > 0) && (
              <figcaption className="text-[11px] text-slate-600 font-medium mt-2 space-y-1.5">
                {cap && <div>{cap}</div>}
                {legendItems.length > 0 && (
                  <div className="flex flex-wrap justify-center gap-1.5">
                    {legendItems.map((it, li) => {
                      const low = it.toLowerCase()
                      const dot =
                        low.includes('blue') || low.includes('input') || low.includes('request')
                          ? '#2563EB'
                          : low.includes('teal') || low.includes('green') || low.includes('health') || low.includes('balanc')
                            ? '#0D9488'
                            : low.includes('coral') || low.includes('red') || low.includes('fail') || low.includes('bottleneck')
                              ? '#DC2626'
                              : '#64748B'
                      return (
                        <span
                          key={li}
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-white border border-slate-200 text-[10px] font-semibold text-slate-700"
                        >
                          <span className="w-1.5 h-1.5 rounded-full shrink-0" style={{ background: dot }} />
                          {it}
                        </span>
                      )
                    })}
                  </div>
                )}
              </figcaption>
            )}
          </figure>,
        )
      } else {
        elements.push(
          <div key={key++} className="my-2 px-3 py-1.5 rounded bg-amber-50 border border-amber-200 text-[11px] text-amber-800">
            Missing image: <code>{fname}</code>
          </div>,
        )
      }
      i++
      continue
    }

    if (/^---+$/.test(line.trim())) {
      elements.push(<hr key={key++} className="my-4 border-slate-200" />)
      i++
      continue
    }

    // Paragraph
    const paraLines: string[] = [line]
    i++
    while (
      i < lines.length &&
      lines[i].trim() &&
      !lines[i].match(/^(#{1,3}\s|>|```|:::|\$\$|\s*[-*]\s+|\s*\d+\.\s+|!\[\[img:)/)
    ) {
      paraLines.push(lines[i])
      i++
    }
    elements.push(<p key={key++}>{renderInline(paraLines.join(' '))}</p>)
  }

  return (
    <div className="nf-doc">
      {elements}
      {streaming && <span className="nf-cursor" aria-label="Streaming cursor" />}
    </div>
  )
}
