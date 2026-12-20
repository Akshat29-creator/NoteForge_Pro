/** Looping scripted Hero product demo — ZERO backend calls, pure CSS/Framer Motion. */

import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import { Check, FileCode2, FileText, Image as ImageIcon, Presentation, Sparkles } from 'lucide-react'

const DEMO_THEMES = [
  { name: 'Parchment', bg: '#FBF8F1', ink: '#2B2622', accent: '#C2532D', tableHead: '#C2532D', codeBg: '#F3EFE6', codeInk: '#2B2622', border: '#E3DACB' },
  { name: 'Blueprint', bg: '#F4F8FC', ink: '#0F2A43', accent: '#1565C0', tableHead: '#0F2A43', codeBg: '#0F1E33', codeInk: '#E6F0FA', border: '#C9DCEE' },
  { name: 'Terminal', bg: '#FFFFFF', ink: '#111827', accent: '#16A34A', tableHead: '#111827', codeBg: '#0B1020', codeInk: '#E5E7EB', border: '#D1D5DB' },
]

const TABLE_ROWS = [
  ['Exact Match', 'O(1)', 'O(log n)', 'O(1)'],
  ['Lower Bound', 'O(log n)', 'O(log n)', 'O(1)'],
  ['Answer Space', 'O(n log M)', 'O(n log M)', 'O(1)'],
]

const TYPED_PROMPT = 'Turn these slides & scan into DSA revision notes'

export function HeroDemo({ paused }: { paused: boolean }) {
  // Phase 0..7 loops smoothly every ~10s:
  // 0: files drop in, 1: prompt types, 2: streaming heading/tldr, 3: table rows, 4: code, 5: svg diagram, 6-7: theme flips
  const [tick, setTick] = useState(paused ? 6 : 0)

  useEffect(() => {
    if (paused) {
      setTick(6)
      return
    }
    const id = window.setInterval(() => {
      if (!document.hidden) setTick((t) => (t + 1) % 28)
    }, 340)
    return () => window.clearInterval(id)
  }, [paused])

  const filesDropped = tick >= 1
  const typedLen = tick < 2 ? 0 : Math.min(TYPED_PROMPT.length, (tick - 1) * 9)
  const showDoc = tick >= 6
  const rowsShown = tick < 8 ? 0 : Math.min(3, tick - 7)
  const showCode = tick >= 12
  const showDiagram = tick >= 15
  const themeIdx = tick >= 24 ? 2 : tick >= 20 ? 1 : 0
  const th = DEMO_THEMES[themeIdx]

  return (
    <div className="relative w-full max-w-[600px] mx-auto select-none" aria-label="Interactive looping demonstration of NoteForge Pro turning dropped files into themed PDF notes">
      {/* Floating parallax mini source cards (placed outside the window border at z-20 so zero text is clipped) */}
      <motion.div
        animate={paused ? undefined : { y: [-6, 6, -6], rotate: [-4, -2, -4] }}
        transition={{ duration: 7, repeat: Infinity, ease: 'easeInOut' }}
        className="hidden xl:flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl border shadow-lg text-[11px] font-medium absolute -left-10 -top-4 z-20"
        style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)', color: 'var(--nf-ink)' }}
      >
        <FileText className="w-3.5 h-3.5" style={{ color: '#C2532D' }} /> lec04.pdf
      </motion.div>
      <motion.div
        animate={paused ? undefined : { y: [5, -7, 5], rotate: [3, 5, 3] }}
        transition={{ duration: 8.5, repeat: Infinity, ease: 'easeInOut' }}
        className="hidden xl:flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl border shadow-lg text-[11px] font-medium absolute -right-8 -top-5 z-20"
        style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)', color: 'var(--nf-ink)' }}
      >
        <Presentation className="w-3.5 h-3.5" style={{ color: '#1565C0' }} /> slides.pptx
      </motion.div>
      <motion.div
        animate={paused ? undefined : { y: [-4, 6, -4], rotate: [-2, 1, -2] }}
        transition={{ duration: 6.5, repeat: Infinity, ease: 'easeInOut' }}
        className="hidden xl:flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl border shadow-lg text-[11px] font-medium absolute -right-6 -bottom-4 z-20"
        style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)', color: 'var(--nf-ink)' }}
      >
        <ImageIcon className="w-3.5 h-3.5" style={{ color: '#16A34A' }} /> scan.png
      </motion.div>

      {/* Main studio window mockup */}
      <div
        className="relative z-10 rounded-2xl border overflow-hidden shadow-2xl"
        style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}
      >
        {/* Top bar */}
        <div className="px-3.5 py-2.5 flex items-center justify-between border-b text-[11px]" style={{ borderColor: 'var(--nf-line)', color: 'var(--nf-muted)' }}>
          <div className="flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-rose-400/80" />
            <span className="w-2.5 h-2.5 rounded-full bg-amber-400/80" />
            <span className="w-2.5 h-2.5 rounded-full bg-emerald-400/80" />
            <span className="ml-2 font-medium" style={{ color: 'var(--nf-ink)' }}>NoteForge Pro Studio</span>
          </div>
          <div className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full font-medium" style={{ background: 'var(--nf-accent-soft)', color: 'var(--nf-accent)' }}>
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
            {th.name} · local
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-[0.86fr_1.14fr] min-h-[372px]">
          {/* Left chat / input pane */}
          <div className="p-3.5 flex flex-col justify-between border-b sm:border-b-0 sm:border-r" style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-bg)' }}>
            <div className="space-y-2.5">
              <div className="text-[10px] uppercase tracking-wider font-semibold" style={{ color: 'var(--nf-muted)' }}>Dropped Inputs</div>
              <div className="space-y-1.5">
                {[
                  { icon: FileText, label: 'dsa_ch04.pdf', meta: '12p · text' },
                  { icon: Presentation, label: 'recursion.pptx', meta: '18 slides' },
                  { icon: FileCode2, label: 'bs_template.py', meta: 'Python' },
                ].map((f, idx) => (
                  <motion.div
                    key={f.label}
                    initial={false}
                    animate={{ opacity: filesDropped ? 1 : 0.25, y: filesDropped ? 0 : -8 }}
                    transition={{ duration: 0.35, delay: idx * 0.08 }}
                    className="flex items-center justify-between px-2.5 py-1.5 rounded-lg border text-[11px]"
                    style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)', color: 'var(--nf-ink)' }}
                  >
                    <span className="inline-flex items-center gap-1.5 font-medium truncate">
                      <f.icon className="w-3 h-3 shrink-0" style={{ color: 'var(--nf-accent)' }} />
                      {f.label}
                    </span>
                    <span className="text-[9.5px] shrink-0" style={{ color: 'var(--nf-muted)' }}>{f.meta}</span>
                  </motion.div>
                ))}
              </div>

              {showDoc && (
                <div className="mt-2 p-2.5 rounded-xl border text-[10.5px] space-y-1" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)', color: 'var(--nf-ink)' }}>
                  <div className="flex items-center justify-between font-medium">
                    <span className="inline-flex items-center gap-1"><Sparkles className="w-3 h-3" style={{ color: 'var(--nf-accent)' }} /> Design Director</span>
                    <span className="text-emerald-600 inline-flex items-center gap-0.5"><Check className="w-3 h-3" /> {th.name}</span>
                  </div>
                  <div className="flex gap-1 pt-0.5">
                    {DEMO_THEMES.map((dt, i) => (
                      <span
                        key={dt.name}
                        className="h-1.5 flex-1 rounded-full transition-opacity duration-300"
                        style={{ background: dt.accent, opacity: i === themeIdx ? 1 : 0.25 }}
                      />
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Typed composer box */}
            <div className="mt-3 p-2.5 rounded-xl border text-[11px] min-h-[54px]" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)', color: 'var(--nf-ink)' }}>
              <span>{TYPED_PROMPT.slice(0, typedLen)}</span>
              {!paused && <span className="inline-block w-1.5 h-3 ml-0.5 align-middle nf-blink" style={{ background: 'var(--nf-accent)' }} />}
            </div>
          </div>

          {/* Right live A4 document pane flipping through 3 themes */}
          <div className="p-3.5 flex items-stretch" style={{ background: 'var(--nf-surface-2)' }}>
            <motion.div
              animate={{ backgroundColor: th.bg, color: th.ink, borderColor: th.border }}
              transition={{ duration: 0.45 }}
              className="w-full rounded-xl border shadow-sm p-3.5 space-y-2.5 overflow-hidden"
            >
              <div className="flex items-center justify-between">
                <div className="text-[13.5px] font-bold tracking-tight" style={{ fontFamily: "'Fraunces', Georgia, serif", color: th.accent }}>
                  {showDoc ? 'Binary Search & Lower Bound' : 'Waiting for stream…'}
                </div>
                <span className="text-[9px] font-mono opacity-65">A4</span>
              </div>

              {showDoc && (
                <div
                  className="text-[10px] leading-snug px-2.5 py-1.5 rounded-md border-l-2"
                  style={{ borderColor: th.accent, background: themeIdx === 1 ? 'rgba(21,101,192,0.08)' : themeIdx === 2 ? 'rgba(22,163,74,0.08)' : 'rgba(194,83,45,0.08)' }}
                >
                  <strong>TL;DR:</strong> Halve monotonic search space in <strong>O(log n)</strong>.
                </div>
              )}

              {/* Table filling row by row */}
              {rowsShown > 0 && (
                <table className="w-full text-[9.5px] rounded-md overflow-hidden border-collapse" style={{ border: `1px solid ${th.border}` }}>
                  <thead>
                    <tr style={{ background: th.tableHead, color: '#fff' }}>
                      <th className="py-1 px-1.5 text-left">Variant</th>
                      <th className="py-1 px-1 text-left">Best</th>
                      <th className="py-1 px-1 text-left">Worst</th>
                      <th className="py-1 px-1 text-left">Space</th>
                    </tr>
                  </thead>
                  <tbody>
                    {TABLE_ROWS.slice(0, rowsShown).map((row) => (
                      <motion.tr
                        key={row[0]}
                        initial={{ opacity: 0, y: 4 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ duration: 0.25 }}
                        className="border-t"
                        style={{ borderColor: th.border }}
                      >
                        <td className="py-1 px-1.5 font-medium">{row[0]}</td>
                        <td className="py-1 px-1 font-mono">{row[1]}</td>
                        <td className="py-1 px-1 font-mono">{row[2]}</td>
                        <td className="py-1 px-1 font-mono">{row[3]}</td>
                      </motion.tr>
                    ))}
                  </tbody>
                </table>
              )}

              {/* Code block */}
              {showCode && (
                <motion.pre
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0, backgroundColor: th.codeBg, color: th.codeInk }}
                  transition={{ duration: 0.3 }}
                  className="rounded-lg p-2 text-[9px] leading-relaxed font-mono overflow-hidden"
                >
                  {`def lower_bound(a, x):\n  lo, hi = 0, len(a)\n  while lo < hi:\n    mid = lo + (hi - lo) // 2`}
                </motion.pre>
              )}

              {/* Diagram drawing itself via stroke-dashoffset */}
              {showDiagram && (
                <div className="pt-0.5">
                  <svg viewBox="0 0 260 54" className="w-full h-12" aria-hidden="true">
                    {[
                      { x: 6, w: 66, label: '[lo, hi]' },
                      { x: 96, w: 68, label: 'check mid' },
                      { x: 188, w: 66, label: 'halve!' },
                    ].map((node, i) => (
                      <g key={node.label}>
                        <motion.rect
                          x={node.x}
                          y="10"
                          width={node.w}
                          height="30"
                          rx="7"
                          fill="none"
                          stroke={th.accent}
                          strokeWidth="1.6"
                          initial={{ pathLength: 0 }}
                          animate={{ pathLength: 1 }}
                          transition={{ duration: 0.5, delay: i * 0.14 }}
                        />
                        <text x={node.x + node.w / 2} y="29" textAnchor="middle" fontSize="9.5" fill={th.ink} fontFamily="JetBrains Mono, monospace">
                          {node.label}
                        </text>
                      </g>
                    ))}
                    <motion.path d="M 73 25 L 95 25 M 165 25 L 187 25" stroke={th.accent} strokeWidth="1.6" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 0.45, delay: 0.25 }} />
                  </svg>
                </div>
              )}
            </motion.div>
          </div>
        </div>
      </div>
    </div>
  )
}
