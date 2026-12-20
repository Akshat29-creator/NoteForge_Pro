/** Sections 3..14 for the NoteForge Pro marketing landing page — 100% offline, zero fabricated stats. */

import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion, useInView } from 'framer-motion'
import {
  ArrowRight,
  ArrowUp,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Code2,
  Copy,
  Cpu,
  Database,
  Download,
  FileText,
  GitBranch,
  HardDrive,
  ImagePlus,
  KeyRound,
  Layers,
  Lock,
  MessageSquare,
  Palette,
  Scale,
  Server,
  Shield,
  ShieldAlert,
  Sparkles,
  Terminal,
  Users,
  Zap,
} from 'lucide-react'
import landingData from '../data/landingContent.json'
import { navigate } from '../utils/authClient'

const FADE_UP = {
  hidden: { opacity: 0, y: 20 },
  visible: { opacity: 1, y: 0, transition: { duration: 0.5, ease: [0.22, 1, 0.36, 1] as [number, number, number, number] } },
}

/* ---------- 3. Trust Strip ---------- */
function CountUpChip({ value, suffix, label, paused }: { value: number; suffix: string; label: string; paused: boolean }) {
  const ref = useRef<HTMLDivElement | null>(null)
  const inView = useInView(ref, { once: true, amount: 0.5 })
  const [n, setN] = useState(paused ? value : 0)

  useEffect(() => {
    if (!inView) return
    if (paused || value === 0) {
      setN(value)
      return
    }
    let start = 0
    const dur = 650
    const t0 = performance.now()
    let raf = 0
    const step = (now: number) => {
      const p = Math.min(1, (now - t0) / dur)
      start = Math.round(value * (1 - Math.pow(1 - p, 3)))
      setN(start)
      if (p < 1) raf = window.requestAnimationFrame(step)
    }
    raf = window.requestAnimationFrame(step)
    return () => window.cancelAnimationFrame(raf)
  }, [inView, value, paused])

  return (
    <div
      ref={ref}
      className="px-4 py-2 rounded-full border inline-flex items-center gap-2 text-[13px]"
      style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}
    >
      <span className="font-semibold tabular-nums" style={{ color: 'var(--nf-accent)' }}>
        {label === 'Multi-user' ? 'Multi-user' : `${n}${suffix}`}
      </span>
      {label !== 'Multi-user' && <span style={{ color: 'var(--nf-muted)' }}>{label}</span>}
      {label === 'Multi-user' && <span style={{ color: 'var(--nf-muted)' }}>isolated</span>}
    </div>
  )
}

export function TrustStrip({ paused }: { paused: boolean }) {
  const items = landingData.landing.trust.marquee_items
  return (
    <section className="py-12 border-y overflow-hidden" style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-surface)' }}>
      <div className="max-w-6xl mx-auto px-5 flex flex-wrap items-center justify-center gap-3 mb-7">
        {landingData.landing.trust.stats.map((st) => (
          <CountUpChip key={st.label} value={st.value} suffix={st.suffix} label={st.label} paused={paused} />
        ))}
      </div>
      <div className="relative overflow-hidden" aria-label="Supported input formats">
        <div
          className={`flex gap-3 whitespace-nowrap ${paused ? 'flex-wrap justify-center px-4' : 'nf-marquee w-max'}`}
        >
          {(paused ? items : [...items, ...items]).map((it, i) => (
            <span
              key={`${it}-${i}`}
              className="px-3.5 py-1.5 rounded-lg border text-[12px] font-mono font-medium"
              style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)', color: 'var(--nf-muted)' }}
            >
              {it}
            </span>
          ))}
        </div>
      </div>
    </section>
  )
}

/* ---------- 4. How It Works (scroll-pinned 4-step story) ---------- */
export function HowItWorks({ paused }: { paused: boolean }) {
  const steps = landingData.landing.how_it_works.steps
  const [active, setActive] = useState(0)
  const stepRefs = useRef<Array<HTMLDivElement | null>>([])

  useEffect(() => {
    const obs = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (e.isIntersecting) {
            const idx = Number((e.target as HTMLElement).dataset.stepIdx ?? 0)
            setActive(idx)
          }
        }
      },
      { rootMargin: '-35% 0px -45% 0px', threshold: 0.1 },
    )
    stepRefs.current.forEach((el) => el && obs.observe(el))
    return () => obs.disconnect()
  }, [])

  return (
    <section id="how-it-works" className="py-24 max-w-6xl mx-auto px-5">
      <div className="max-w-2xl mb-14">
        <div className="text-[12px] uppercase tracking-widest font-semibold mb-2" style={{ color: 'var(--nf-accent)' }}>
          {landingData.landing.how_it_works.eyebrow}
        </div>
        <h2 className="text-3xl sm:text-4xl font-semibold tracking-tight leading-tight" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>
          {landingData.landing.how_it_works.title}
        </h2>
      </div>

      <div className="grid lg:grid-cols-[0.95fr_1.05fr] gap-10 items-start">
        <div className="space-y-4">
          {steps.map((st, idx) => {
            const isAct = active === idx
            return (
              <div
                key={st.number}
                data-step-idx={idx}
                ref={(el) => { stepRefs.current[idx] = el }}
                onClick={() => setActive(idx)}
                className="p-6 rounded-2xl border cursor-pointer transition-all duration-200"
                style={{
                  background: isAct ? 'var(--nf-surface)' : 'transparent',
                  borderColor: isAct ? 'var(--nf-accent)' : 'var(--nf-line)',
                  boxShadow: isAct ? 'var(--nf-shadow-md)' : 'none',
                }}
              >
                <div className="flex items-center justify-between mb-2">
                  <span className="font-mono text-[12px] font-semibold" style={{ color: 'var(--nf-accent)' }}>{st.number}</span>
                  <span className="text-[11px] px-2 py-0.5 rounded-full" style={{ background: 'var(--nf-accent-soft)', color: 'var(--nf-accent)' }}>{st.tag}</span>
                </div>
                <h3 className="text-xl font-semibold mb-1.5" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>{st.title}</h3>
                <p className="text-[14px] leading-relaxed" style={{ color: 'var(--nf-muted)' }}>{st.description}</p>
              </div>
            )
          })}
        </div>

        {/* Sticky morphing UI panel */}
        <div className="lg:sticky lg:top-24">
          <div className="rounded-2xl border p-6 shadow-xl min-h-[360px] flex flex-col justify-between" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
            <div className="flex items-center justify-between pb-3 border-b text-[12px]" style={{ borderColor: 'var(--nf-line)', color: 'var(--nf-muted)' }}>
              <span className="font-semibold" style={{ color: 'var(--nf-ink)' }}>Stage {steps[active].number} · {steps[active].tag}</span>
              <span className="font-mono">{active + 1} / 4</span>
            </div>

            <AnimatePresence mode="wait">
              <motion.div
                key={active}
                initial={paused ? false : { opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                exit={paused ? undefined : { opacity: 0, y: -10 }}
                transition={{ duration: 0.28 }}
                className="py-6 flex-1 flex flex-col justify-center"
              >
                {active === 0 && (
                  <div className="space-y-3">
                    <div className="border-2 border-dashed rounded-xl p-6 text-center space-y-2" style={{ borderColor: 'var(--nf-accent)', background: 'var(--nf-accent-soft)' }}>
                      <Layers className="w-7 h-7 mx-auto" style={{ color: 'var(--nf-accent)' }} />
                      <div className="text-[14px] font-semibold">Drop files or press Ctrl+V</div>
                      <div className="text-[12px]" style={{ color: 'var(--nf-muted)' }}>PDF · PPTX · DOCX · XLSX · Scans · Code</div>
                    </div>
                    <div className="flex flex-wrap gap-2 text-[11.5px]">
                      {['lecture_04.pdf (10p)', 'whiteboard.jpg (OCR)', 'search.py'].map((c) => (
                        <span key={c} className="px-2.5 py-1 rounded-lg border font-mono" style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }}>{c}</span>
                      ))}
                    </div>
                  </div>
                )}
                {active === 1 && (
                  <div className="space-y-3">
                    <div className="text-[12.5px] font-medium" style={{ color: 'var(--nf-muted)' }}>I found 6 topics, ~4,200 words, 8 code blocks, 3 diagrams.</div>
                    <div className="grid grid-cols-3 gap-2.5">
                      {[
                        { l: 'Cheat Sheet', p: '2–3p', rec: false },
                        { l: 'Standard', p: '6–8p', rec: true },
                        { l: 'Deep Dive', p: '11–13p', rec: false },
                      ].map((opt) => (
                        <div key={opt.l} className="p-3 rounded-xl border text-center" style={{ borderColor: opt.rec ? 'var(--nf-accent)' : 'var(--nf-line)', background: opt.rec ? 'var(--nf-accent-soft)' : 'var(--nf-bg)' }}>
                          {opt.rec && <div className="text-[9.5px] font-bold uppercase mb-1" style={{ color: 'var(--nf-accent)' }}>Recommended</div>}
                          <div className="text-[12.5px] font-semibold">{opt.l}</div>
                          <div className="font-mono text-[13px] mt-0.5">{opt.p}</div>
                        </div>
                      ))}
                    </div>
                    <div className="text-[11.5px] px-3 py-2 rounded-lg border" style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)', color: 'var(--nf-muted)' }}>
                      No-padding guard active: AI additions require explicit opt-in and stay tagged <span className="font-mono">AI-added</span>.
                    </div>
                  </div>
                )}
                {active === 2 && (
                  <div className="space-y-3 font-mono text-[12px]">
                    <div className="px-3 py-2 rounded-lg border-l-4 font-sans text-[12.5px]" style={{ borderColor: 'var(--nf-accent)', background: 'var(--nf-bg)' }}>
                      <strong>TL;DR:</strong> Streaming directly to your document panel with zero layout shift.
                    </div>
                    <div className="p-3 rounded-lg bg-[#0B1020] text-emerald-300 space-y-1 text-[11.5px]">
                      <div>def binary_search(nums, target):</div>
                      <div className="pl-4">lo, hi = 0, len(nums) - 1</div>
                      <div className="pl-4">...</div>
                    </div>
                    <div className="inline-flex items-center gap-1.5 text-[11.5px] font-sans px-2.5 py-1 rounded-full bg-emerald-500/15 text-emerald-700 font-semibold">
                      <Check className="w-3.5 h-3.5" /> Mermaid diagram validated · Python verified
                    </div>
                  </div>
                )}
                {active === 3 && (
                  <div className="grid grid-cols-3 gap-2.5">
                    {['parchment', 'blueprint', 'terminal'].map((tid) => (
                      <div key={tid} className="rounded-xl overflow-hidden border shadow-sm" style={{ borderColor: 'var(--nf-line)' }}>
                        <img
                          src={`/landing/themes/${tid}_flowing.webp`}
                          alt={`${tid} PDF theme preview`}
                          loading="lazy"
                          className="w-full h-36 object-cover object-top"
                        />
                        <div className="py-1.5 text-center text-[11px] font-medium capitalize" style={{ background: 'var(--nf-bg)' }}>{tid}</div>
                      </div>
                    ))}
                  </div>
                )}
              </motion.div>
            </AnimatePresence>

            <div className="flex gap-1.5">
              {steps.map((_, i) => (
                <button
                  key={i}
                  aria-label={`Jump to step ${i + 1}`}
                  onClick={() => setActive(i)}
                  className="h-1.5 flex-1 rounded-full transition-colors"
                  style={{ background: i <= active ? 'var(--nf-accent)' : 'var(--nf-line)' }}
                />
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

/* ---------- 5. Features Bento Grid ---------- */
const FEATURE_ICONS: Record<string, React.ReactNode> = {
  universal: <Layers className="w-4 h-4" />,
  streaming: <Zap className="w-4 h-4" />,
  advisor: <Scale className="w-4 h-4" />,
  director: <Palette className="w-4 h-4" />,
  cs_modes: <Code2 className="w-4 h-4" />,
  verify_code: <Terminal className="w-4 h-4" />,
  diagrams: <GitBranch className="w-4 h-4" />,
  qa: <MessageSquare className="w-4 h-4" />,
  speeds: <Cpu className="w-4 h-4" />,
  exports: <Download className="w-4 h-4" />,
  multiuser: <Users className="w-4 h-4" />,
  illustrations: <ImagePlus className="w-4 h-4" />,
}

function BentoCard({ card, paused }: { card: (typeof landingData.landing.features.cards)[number]; paused: boolean }) {
  const [tilt, setTilt] = useState({ x: 0, y: 0 })
  const spanCls =
    card.span === 'wide' ? 'md:col-span-2' : card.span === 'tall' ? 'md:row-span-2' : ''

  return (
    <motion.div
      variants={FADE_UP}
      initial={paused ? false : 'hidden'}
      whileInView="visible"
      viewport={{ once: true, amount: 0.18 }}
      onMouseMove={(e) => {
        if (paused) return
        const r = e.currentTarget.getBoundingClientRect()
        const px = (e.clientX - r.left) / r.width - 0.5
        const py = (e.clientY - r.top) / r.height - 0.5
        setTilt({ x: -py * 4.5, y: px * 4.5 })
      }}
      onMouseLeave={() => setTilt({ x: 0, y: 0 })}
      style={{
        background: 'var(--nf-surface)',
        borderColor: 'var(--nf-line)',
        transform: `perspective(800px) rotateX(${tilt.x}deg) rotateY(${tilt.y}deg)`,
        transition: 'transform 160ms ease, box-shadow 180ms ease, border-color 180ms ease',
      }}
      className={`p-5 rounded-2xl border hover:shadow-lg flex flex-col justify-between gap-4 ${spanCls}`}
    >
      <div className="space-y-2">
        <div className="w-8 h-8 rounded-xl flex items-center justify-center" style={{ background: 'var(--nf-accent-soft)', color: 'var(--nf-accent)' }}>
          {FEATURE_ICONS[card.id] ?? <Sparkles className="w-4 h-4" />}
        </div>
        <h3 className="text-[16px] font-semibold" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>{card.title}</h3>
        <p className="text-[13.5px] leading-relaxed" style={{ color: 'var(--nf-muted)' }}>{card.description}</p>
      </div>

      {card.id === 'advisor' && (
        <div className="p-3 rounded-xl border space-y-2" style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }}>
          <div className="text-[11px] font-medium" style={{ color: 'var(--nf-muted)' }}>Suggested lengths</div>
          {[
            { label: 'Cheat Sheet', pages: '2 pages', pct: '22%' },
            { label: 'Standard', pages: '6 pages', pct: '56%' },
            { label: 'Deep Dive', pages: '12 pages', pct: '94%' },
          ].map((b) => (
            <div key={b.label} className="space-y-1 text-[11px]">
              <div className="flex justify-between font-medium"><span>{b.label}</span><span className="font-mono" style={{ color: 'var(--nf-accent)' }}>{b.pages}</span></div>
              <div className="h-1.5 rounded-full overflow-hidden" style={{ background: 'var(--nf-line)' }}>
                <motion.div
                  initial={paused ? false : { width: 0 }}
                  whileInView={{ width: b.pct }}
                  viewport={{ once: true }}
                  transition={{ duration: 0.7 }}
                  className="h-full rounded-full"
                  style={{ background: 'var(--nf-accent)' }}
                />
              </div>
            </div>
          ))}
        </div>
      )}

      {card.id === 'verify_code' && (
        <div className="inline-flex self-start items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-500/15 text-emerald-700 text-[11.5px] font-semibold">
          <Check className="w-3.5 h-3.5" /> Verified · restricted sandbox
        </div>
      )}

      {card.id === 'illustrations' && (
        <div className="inline-flex self-start items-center gap-1.5 px-2.5 py-1 rounded-full text-[11.5px] font-semibold" style={{ background: 'var(--nf-accent-soft)', color: 'var(--nf-accent)' }}>
          <Sparkles className="w-3.5 h-3.5" /> Opt-in · Auto-offloads VRAM
        </div>
      )}
    </motion.div>
  )
}

export function FeaturesBento({ paused }: { paused: boolean }) {
  return (
    <section id="features" className="py-24 max-w-6xl mx-auto px-5">
      <div className="max-w-2xl mb-12">
        <div className="text-[12px] uppercase tracking-widest font-semibold mb-2" style={{ color: 'var(--nf-accent)' }}>
          {landingData.landing.features.eyebrow}
        </div>
        <h2 className="text-3xl sm:text-4xl font-semibold tracking-tight leading-tight" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>
          {landingData.landing.features.title}
        </h2>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {landingData.landing.features.cards.map((card) => (
          <BentoCard key={card.id} card={card} paused={paused} />
        ))}
      </div>
    </section>
  )
}

/* ---------- 6. Theme Showcase (10 REAL rendered PDF themes carousel!) ---------- */
export function ThemeShowcase({ staticMode, repoUrl }: { staticMode: boolean; repoUrl: string }) {
  const [layout, setLayout] = useState<'flowing' | '2col' | 'cheat'>('flowing')
  const railRef = useRef<HTMLDivElement | null>(null)
  const dragState = useRef({ down: false, startX: 0, scrollLeft: 0 })

  const scrollByCards = (dir: number) => {
    railRef.current?.scrollBy({ left: dir * 320, behavior: 'smooth' })
  }

  return (
    <section id="themes" className="py-24 border-y overflow-hidden" style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-surface)' }}>
      <div className="max-w-6xl mx-auto px-5">
        <div className="flex flex-wrap items-end justify-between gap-4 mb-10">
          <div className="max-w-2xl">
            <div className="text-[12px] uppercase tracking-widest font-semibold mb-2" style={{ color: 'var(--nf-accent)' }}>
              {landingData.landing.themes_section.eyebrow}
            </div>
            <h2 className="text-3xl sm:text-4xl font-semibold tracking-tight" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>
              {landingData.landing.themes_section.title}
            </h2>
            <p className="mt-2 text-[14.5px]" style={{ color: 'var(--nf-muted)' }}>
              {landingData.landing.themes_section.subtitle}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <div className="inline-flex p-1 rounded-xl border" style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }} role="tablist" aria-label="PDF Layout switcher">
              {([
                { id: 'flowing', label: 'Flowing' },
                { id: '2col', label: '2-Col' },
                { id: 'cheat', label: 'Cheat Sheet' },
              ] as const).map((l) => (
                <button
                  key={l.id}
                  role="tab"
                  aria-selected={layout === l.id}
                  onClick={() => setLayout(l.id)}
                  className="px-3 py-1 rounded-lg text-[12px] font-medium transition-colors"
                  style={{
                    background: layout === l.id ? 'var(--nf-surface)' : 'transparent',
                    color: layout === l.id ? 'var(--nf-ink)' : 'var(--nf-muted)',
                    boxShadow: layout === l.id ? 'var(--nf-shadow-sm)' : 'none',
                  }}
                >
                  {l.label}
                </button>
              ))}
            </div>
            <button aria-label="Scroll themes left" onClick={() => scrollByCards(-1)} className="p-2 rounded-lg border" style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-bg)' }}>
              <ChevronLeft className="w-4 h-4" />
            </button>
            <button aria-label="Scroll themes right" onClick={() => scrollByCards(1)} className="p-2 rounded-lg border" style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-bg)' }}>
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div
          ref={railRef}
          onMouseDown={(e) => {
            if (!railRef.current) return
            dragState.current = { down: true, startX: e.pageX - railRef.current.offsetLeft, scrollLeft: railRef.current.scrollLeft }
          }}
          onMouseMove={(e) => {
            if (!dragState.current.down || !railRef.current) return
            e.preventDefault()
            const x = e.pageX - railRef.current.offsetLeft
            railRef.current.scrollLeft = dragState.current.scrollLeft - (x - dragState.current.startX)
          }}
          onMouseUp={() => { dragState.current.down = false }}
          onMouseLeave={() => { dragState.current.down = false }}
          className="flex gap-5 overflow-x-auto pb-4 snap-x snap-mandatory cursor-grab active:cursor-grabbing"
          style={{ scrollbarWidth: 'thin' }}
        >
          {landingData.themes.map((th) => (
            <div
              key={th.id}
              className="group snap-start shrink-0 w-[265px] sm:w-[290px] rounded-2xl border overflow-hidden relative transition-shadow hover:shadow-xl"
              style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }}
            >
              <div className="relative aspect-[794/900] overflow-hidden bg-white">
                <img
                  src={`/landing/themes/${th.id}_${layout}.webp`}
                  alt={`${th.name} PDF theme rendered in ${layout} layout`}
                  loading="lazy"
                  draggable={false}
                  className="w-full h-full object-cover object-top transition-transform duration-300 group-hover:scale-[1.03]"
                />
                <div className="absolute inset-x-0 bottom-0 p-3 bg-gradient-to-t from-black/75 via-black/35 to-transparent opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center">
                  {staticMode ? (
                    <a
                      href={repoUrl.startsWith('http') ? repoUrl : '#requirements'}
                      className="px-3.5 py-1.5 rounded-full text-[12px] font-semibold bg-white text-neutral-900 shadow"
                    >
                      Try {th.name}
                    </a>
                  ) : (
                    <button
                      onClick={() => navigate('/signup')}
                      className="px-3.5 py-1.5 rounded-full text-[12px] font-semibold bg-white text-neutral-900 shadow"
                    >
                      Try {th.name}
                    </button>
                  )}
                </div>
              </div>
              <div className="p-3.5 space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-[14px]">{th.name}</span>
                  <div className="flex gap-1">
                    {th.swatch.slice(0, 3).map((hex) => (
                      <span key={hex} className="w-2.5 h-2.5 rounded-full border border-black/10" style={{ background: hex }} />
                    ))}
                  </div>
                </div>
                <p className="text-[11.5px] leading-snug line-clamp-2" style={{ color: 'var(--nf-muted)' }}>{th.tagline}</p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

/* ---------- 7. Built for Computer Science ---------- */
const CS_TABS = [
  { id: 'dsa', label: 'DSA' },
  { id: 'aiml', label: 'AI / ML' },
  { id: 'hld', label: 'System Design' },
  { id: 'core', label: 'Core CS' },
] as const

export function BuiltForCS({ paused }: { paused: boolean }) {
  const [tab, setTab] = useState<(typeof CS_TABS)[number]['id']>('dsa')

  return (
    <section className="py-24 max-w-6xl mx-auto px-5">
      <div className="flex flex-wrap items-end justify-between gap-4 mb-10">
        <div className="max-w-2xl">
          <div className="text-[12px] uppercase tracking-widest font-semibold mb-2" style={{ color: 'var(--nf-accent)' }}>
            {landingData.landing.cs_section.eyebrow}
          </div>
          <h2 className="text-3xl sm:text-4xl font-semibold tracking-tight" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>
            {landingData.landing.cs_section.title}
          </h2>
          <p className="mt-2 text-[14.5px]" style={{ color: 'var(--nf-muted)' }}>
            {landingData.landing.cs_section.subtitle}
          </p>
        </div>
        <div className="inline-flex flex-wrap gap-1 p-1 rounded-xl border" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }} role="tablist">
          {CS_TABS.map((t) => (
            <button
              key={t.id}
              role="tab"
              aria-selected={tab === t.id}
              onClick={() => setTab(t.id)}
              className="px-3.5 py-1.5 rounded-lg text-[12.5px] font-medium transition-colors"
              style={{
                background: tab === t.id ? 'var(--nf-accent)' : 'transparent',
                color: tab === t.id ? 'var(--nf-accent-ink, #fff)' : 'var(--nf-muted)',
              }}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      <div className="rounded-2xl border p-6 sm:p-8 shadow-sm min-h-[290px]" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
        <AnimatePresence mode="wait">
          <motion.div
            key={tab}
            initial={paused ? false : { opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={paused ? undefined : { opacity: 0, y: -8 }}
            transition={{ duration: 0.25 }}
          >
            {tab === 'dsa' && (
              <div className="grid md:grid-cols-2 gap-6 items-center">
                <div className="space-y-3">
                  <div className="flex flex-wrap gap-2">
                    <span className="px-2.5 py-1 rounded-full text-[11.5px] font-mono font-semibold bg-emerald-500/15 text-emerald-700">Best: O(1)</span>
                    <span className="px-2.5 py-1 rounded-full text-[11.5px] font-mono font-semibold bg-amber-500/15 text-amber-700">Worst: O(log n)</span>
                    <span className="px-2.5 py-1 rounded-full text-[11.5px] font-mono font-semibold bg-emerald-500/15 text-emerald-700">Space: O(1)</span>
                  </div>
                  <h3 className="text-xl font-semibold" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>Dry-Run Trace Table</h3>
                  <p className="text-[13.5px]" style={{ color: 'var(--nf-muted)' }}>
                    Every algorithm gets pattern-recognition clues, edge cases, Python template verification, and step-by-step trace tables highlighting modified pointers.
                  </p>
                </div>
                <table className="w-full text-[12px] border rounded-xl overflow-hidden" style={{ borderColor: 'var(--nf-line)' }}>
                  <thead>
                    <tr style={{ background: 'var(--nf-ink)', color: 'var(--nf-surface)' }}>
                      <th className="py-2 px-3 text-left">Step</th>
                      <th className="py-2 px-3 text-left">lo</th>
                      <th className="py-2 px-3 text-left">hi</th>
                      <th className="py-2 px-3 text-left">mid</th>
                      <th className="py-2 px-3 text-left">Action</th>
                    </tr>
                  </thead>
                  <tbody className="font-mono">
                    <tr className="border-t" style={{ borderColor: 'var(--nf-line)' }}><td className="py-2 px-3">1</td><td className="py-2 px-3">0</td><td className="py-2 px-3">6</td><td className="py-2 px-3">3</td><td className="py-2 px-3">hi = 3</td></tr>
                    <tr className="border-t" style={{ borderColor: 'var(--nf-line)' }}><td className="py-2 px-3">2</td><td className="py-2 px-3">0</td><td className="py-2 px-3 font-bold" style={{ background: 'var(--nf-accent-soft)' }}>3</td><td className="py-2 px-3 font-bold" style={{ background: 'var(--nf-accent-soft)' }}>1</td><td className="py-2 px-3">lo = 2</td></tr>
                    <tr className="border-t" style={{ borderColor: 'var(--nf-line)' }}><td className="py-2 px-3">3</td><td className="py-2 px-3 font-bold" style={{ background: 'var(--nf-accent-soft)' }}>2</td><td className="py-2 px-3">3</td><td className="py-2 px-3 font-bold" style={{ background: 'var(--nf-accent-soft)' }}>2</td><td className="py-2 px-3">return 2</td></tr>
                  </tbody>
                </table>
              </div>
            )}

            {tab === 'aiml' && (
              <div className="grid md:grid-cols-2 gap-6 items-center">
                <div className="space-y-3">
                  <h3 className="text-xl font-semibold" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>Intuition First, Equations Second</h3>
                  <p className="text-[13.5px]" style={{ color: 'var(--nf-muted)' }}>
                    Every math block renders with bundled KaTeX and checks that each symbol is defined in the same section alongside hyperparameter trade-offs and overfitting cues.
                  </p>
                </div>
                <div className="p-5 rounded-xl border space-y-3" style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }}>
                  <div className="text-[11px] uppercase tracking-wider font-semibold" style={{ color: 'var(--nf-accent)' }}>Binary Cross-Entropy Loss</div>
                  <div className="font-mono text-[15px] py-2 text-center border rounded-lg" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
                    L = −(1/N) Σ [ yᵢ log(pᵢ) + (1 − yᵢ) log(1 − pᵢ) ]
                  </div>
                  <div className="grid grid-cols-3 gap-2 text-[11px]" style={{ color: 'var(--nf-muted)' }}>
                    <span><strong>N</strong>: batch size</span>
                    <span><strong>yᵢ</strong>: true label</span>
                    <span><strong>pᵢ</strong>: predicted prob</span>
                  </div>
                </div>
              </div>
            )}

            {tab === 'hld' && (
              <div className="grid md:grid-cols-2 gap-6 items-center">
                <div className="space-y-3">
                  <h3 className="text-xl font-semibold" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>Capacity Math &amp; Architecture Diagrams</h3>
                  <div className="p-3.5 rounded-xl border font-mono text-[12px] space-y-1" style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }}>
                    <div>10M DAU × 5 req/day = 50M req/day</div>
                    <div>50M / 86,400 s ≈ <strong>579 RPS avg</strong></div>
                    <div>Peak (3×) ≈ <strong>1,736 RPS</strong></div>
                  </div>
                </div>
                <svg viewBox="0 0 360 120" className="w-full" aria-label="Sample high-level load balancer architecture diagram">
                  {[
                    { x: 10, y: 40, w: 68, h: 36, t: 'Clients' },
                    { x: 112, y: 40, w: 80, h: 36, t: 'L7 LB' },
                    { x: 230, y: 12, w: 110, h: 32, t: 'API Pool ×N' },
                    { x: 230, y: 74, w: 110, h: 32, t: 'Cache / DB' },
                  ].map((b) => (
                    <g key={b.t}>
                      <rect x={b.x} y={b.y} width={b.w} height={b.h} rx="8" fill="var(--nf-bg)" stroke="var(--nf-accent)" strokeWidth="1.6" />
                      <text x={b.x + b.w / 2} y={b.y + b.h / 2 + 4} textAnchor="middle" fontSize="11" fill="var(--nf-ink)" fontFamily="JetBrains Mono, monospace">{b.t}</text>
                    </g>
                  ))}
                  <path d="M78 58 H112 M192 58 L230 28 M192 58 L230 90 M285 44 V74" stroke="var(--nf-accent)" strokeWidth="1.6" fill="none" />
                </svg>
              </div>
            )}

            {tab === 'core' && (
              <div className="grid md:grid-cols-2 gap-6 items-center">
                <div className="space-y-2.5">
                  <h3 className="text-xl font-semibold" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>OS, DBMS, Networks, Compilers &amp; TOC</h3>
                  <p className="text-[13.5px]" style={{ color: 'var(--nf-muted)' }}>
                    Structured definitions, why-it-matters callouts, comparison matrices, classic viva/exam questions, and dense one-page formula sheets.
                  </p>
                </div>
                <div className="grid grid-cols-2 gap-2.5 text-[12px]">
                  {[
                    ['ACID vs BASE', 'Transaction isolation & WAL'],
                    ['Deadlocks', '4 Coffman conditions'],
                    ['TCP vs UDP', 'Congestion & flow control'],
                    ['LL vs LR', 'Shift-reduce parsing'],
                  ].map(([k, v]) => (
                    <div key={k} className="p-3 rounded-xl border" style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }}>
                      <div className="font-semibold">{k}</div>
                      <div className="text-[11px] mt-0.5" style={{ color: 'var(--nf-muted)' }}>{v}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </motion.div>
        </AnimatePresence>
      </div>
    </section>
  )
}

/* ---------- 8. Under the Hood ---------- */
export function UnderTheHood({ paused }: { paused: boolean }) {
  const realMetrics = (landingData.real_metrics ?? []) as Array<{ label: string; value: string; source: string }>
  return (
    <section id="under-the-hood" className="py-24 border-y" style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-surface)' }}>
      <div className="max-w-6xl mx-auto px-5 space-y-10">
        <div className="max-w-2xl">
          <div className="text-[12px] uppercase tracking-widest font-semibold mb-2" style={{ color: 'var(--nf-accent)' }}>
            {landingData.landing.architecture.eyebrow}
          </div>
          <h2 className="text-3xl sm:text-4xl font-semibold tracking-tight" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>
            {landingData.landing.architecture.title}
          </h2>
          <p className="mt-2 text-[14.5px]" style={{ color: 'var(--nf-muted)' }}>
            {landingData.landing.architecture.subtitle}
          </p>
        </div>

        {/* Animated Architecture Flow Diagram */}
        <div className="p-6 rounded-2xl border overflow-x-auto" style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }}>
          <svg viewBox="0 0 920 238" className="w-full min-w-[700px]" aria-label="NoteForge Pro local architecture diagram">
            {[
              { x: 16, y: 90, w: 142, h: 58, label: 'React + Vite UI', sub: 'CodeMirror · SSE' },
              { x: 204, y: 90, w: 152, h: 58, label: 'FastAPI + Auth', sub: 'CSRF · Argon2id' },
              { x: 402, y: 90, w: 160, h: 58, label: 'Agent Pipeline', sub: 'Fair GPU Queue' },
              { x: 616, y: 12, w: 288, h: 46, label: 'Ollama (qwen3.5:9b)', sub: 'Text + Vision OCR (local)' },
              { x: 616, y: 68, w: 288, h: 46, label: 'ComfyUI (FLUX.2 Klein 4B)', sub: 'Opt-in images · auto-unload' },
              { x: 616, y: 124, w: 288, h: 46, label: 'Playwright Chromium', sub: '--disable-gpu · PDF Lint' },
              { x: 616, y: 180, w: 288, h: 46, label: 'SQLite + FTS5 + Files', sub: 'data/users/<id>/ isolated' },
            ].map((node, i) => (
              <g key={node.label}>
                <motion.rect
                  x={node.x}
                  y={node.y}
                  width={node.w}
                  height={node.h}
                  rx="10"
                  fill="var(--nf-surface)"
                  stroke={i === 2 ? 'var(--nf-accent)' : 'var(--nf-line)'}
                  strokeWidth={i === 2 ? 2 : 1.4}
                  initial={paused ? false : { opacity: 0.4, scale: 0.96 }}
                  whileInView={{ opacity: 1, scale: 1 }}
                  viewport={{ once: true }}
                  transition={{ duration: 0.35, delay: i * 0.06 }}
                />
                <text
                  x={node.x + node.w / 2}
                  y={node.y + (i >= 3 ? 20 : 25)}
                  textAnchor="middle"
                  fontSize="12.5"
                  fontWeight="600"
                  fill="var(--nf-ink)"
                  fontFamily="Inter, sans-serif"
                >
                  {node.label}
                </text>
                <text
                  x={node.x + node.w / 2}
                  y={node.y + (i >= 3 ? 37 : 43)}
                  textAnchor="middle"
                  fontSize="10.2"
                  fill="var(--nf-muted)"
                  fontFamily="JetBrains Mono, monospace"
                >
                  {node.sub}
                </text>
              </g>
            ))}
            <path d="M158 119 H204 M356 119 H402 M562 119 L616 35 M562 119 L616 91 M562 119 L616 147 M562 119 L616 203" stroke="var(--nf-accent)" strokeWidth="1.8" strokeDasharray="5 4" fill="none" />
          </svg>
        </div>

        {/* Show ONLY real measured metrics if present in evals/ or benchmarks/ */}
        {realMetrics.length > 0 && (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {realMetrics.map((m) => (
              <div key={`${m.source}-${m.label}`} className="p-4 rounded-xl border" style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }}>
                <div className="text-[11px]" style={{ color: 'var(--nf-muted)' }}>{m.label}</div>
                <div className="text-xl font-semibold mt-0.5 tabular-nums">{m.value}</div>
                <div className="text-[10px] font-mono mt-1 opacity-65">{m.source}</div>
              </div>
            ))}
          </div>
        )}

        <div className="grid md:grid-cols-3 gap-4">
          {landingData.landing.architecture.cards.map((c) => (
            <div key={c.title} className="p-5 rounded-2xl border space-y-2" style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }}>
              <h3 className="text-[15px] font-semibold">{c.title}</h3>
              <p className="text-[13px] leading-relaxed" style={{ color: 'var(--nf-muted)' }}>{c.description}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

/* ---------- 9. Privacy & Security ---------- */
export function PrivacySection() {
  const icons = [Database, KeyRound, ShieldAlert, Lock]
  return (
    <section className="py-24 max-w-6xl mx-auto px-5">
      <div className="grid lg:grid-cols-[0.9fr_1.1fr] gap-10 items-center">
        <div className="space-y-4">
          <div className="text-[12px] uppercase tracking-widest font-semibold" style={{ color: 'var(--nf-accent)' }}>
            {landingData.landing.privacy.eyebrow}
          </div>
          <h2 className="text-3xl sm:text-4xl font-semibold tracking-tight leading-tight" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>
            {landingData.landing.privacy.title}
          </h2>
          <p className="text-[14.5px] leading-relaxed" style={{ color: 'var(--nf-muted)' }}>
            {landingData.landing.privacy.subtitle}
          </p>
          {/* Loopback flow diagram */}
          <div className="mt-4 p-4 rounded-2xl border flex items-center justify-between gap-2 text-[11.5px] font-mono" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
            <span className="inline-flex items-center gap-1.5 font-semibold"><HardDrive className="w-4 h-4" style={{ color: 'var(--nf-accent)' }} /> 127.0.0.1</span>
            <span className="h-px flex-1 border-t border-dashed" style={{ borderColor: 'var(--nf-accent)' }} />
            <span className="px-2.5 py-1 rounded-full bg-emerald-500/15 text-emerald-700 font-sans font-semibold inline-flex items-center gap-1">
              <Shield className="w-3.5 h-3.5" /> Local Only
            </span>
            <span className="h-px flex-1 border-t border-dashed" style={{ borderColor: 'var(--nf-line)' }} />
            <span className="opacity-45 line-through inline-flex items-center gap-1"><Server className="w-3.5 h-3.5" /> Cloud</span>
          </div>
        </div>
        <div className="grid sm:grid-cols-2 gap-4">
          {landingData.landing.privacy.items.map((it, idx) => {
            const Icon = icons[idx] ?? Lock
            return (
              <div key={it.title} className="p-5 rounded-2xl border space-y-2" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
                <Icon className="w-4 h-4" style={{ color: 'var(--nf-accent)' }} />
                <h3 className="text-[14.5px] font-semibold">{it.title}</h3>
                <p className="text-[12.5px] leading-relaxed" style={{ color: 'var(--nf-muted)' }}>{it.description}</p>
              </div>
            )
          })}
        </div>
      </div>
    </section>
  )
}

/* ---------- 10. Honest Comparison ---------- */
export function HonestComparison() {
  return (
    <section className="py-24 border-y" style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-surface)' }}>
      <div className="max-w-5xl mx-auto px-5 space-y-8">
        <div className="text-center max-w-2xl mx-auto space-y-2">
          <div className="text-[12px] uppercase tracking-widest font-semibold" style={{ color: 'var(--nf-accent)' }}>
            {landingData.landing.comparison.eyebrow}
          </div>
          <h2 className="text-3xl sm:text-4xl font-semibold tracking-tight" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>
            {landingData.landing.comparison.title}
          </h2>
          <p className="text-[14.5px]" style={{ color: 'var(--nf-muted)' }}>{landingData.landing.comparison.subtitle}</p>
        </div>

        <div className="rounded-2xl border overflow-x-auto" style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)' }}>
          <table className="w-full text-[13.5px]">
            <thead>
              <tr className="text-left border-b" style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-surface-2)' }}>
                <th className="py-3.5 px-5 font-semibold">Factor</th>
                <th className="py-3.5 px-5 font-semibold" style={{ color: 'var(--nf-accent)' }}>On your machine</th>
                <th className="py-3.5 px-5 font-semibold" style={{ color: 'var(--nf-muted)' }}>In the cloud</th>
              </tr>
            </thead>
            <tbody>
              {landingData.landing.comparison.rows.map((r) => (
                <tr key={r.metric} className="border-b last:border-0" style={{ borderColor: 'var(--nf-line)' }}>
                  <td className="py-3.5 px-5 font-semibold whitespace-nowrap">{r.metric}</td>
                  <td className="py-3.5 px-5">{r.local}</td>
                  <td className="py-3.5 px-5" style={{ color: 'var(--nf-muted)' }}>{r.cloud}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  )
}

/* ---------- 11. Requirements & 3-step install ---------- */
export function RequirementsSection() {
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null)
  const copy = (cmd: string, idx: number) => {
    navigator.clipboard?.writeText(cmd)
    setCopiedIdx(idx)
    window.setTimeout(() => setCopiedIdx(null), 1500)
  }

  return (
    <section id="requirements" className="py-24 max-w-5xl mx-auto px-5 space-y-10">
      <div className="max-w-2xl space-y-2">
        <div className="text-[12px] uppercase tracking-widest font-semibold" style={{ color: 'var(--nf-accent)' }}>
          {landingData.landing.requirements.eyebrow}
        </div>
        <h2 className="text-3xl sm:text-4xl font-semibold tracking-tight" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>
          {landingData.landing.requirements.title}
        </h2>
      </div>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {landingData.landing.requirements.specs.map((sp) => (
          <div key={sp.label} className="p-4 rounded-2xl border" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
            <div className="text-[11px] uppercase tracking-wider font-semibold" style={{ color: 'var(--nf-muted)' }}>{sp.label}</div>
            <div className="text-[14px] font-semibold mt-1">{sp.value}</div>
          </div>
        ))}
      </div>
      <div className="space-y-3">
        {landingData.landing.requirements.steps.map((st, idx) => (
          <div key={st.title} className="p-4 rounded-2xl border flex flex-col sm:flex-row sm:items-center justify-between gap-3" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
            <div>
              <div className="text-[13px] font-semibold mb-1">{st.title}</div>
              <code className="text-[12.5px] font-mono px-2.5 py-1 rounded-lg inline-block" style={{ background: 'var(--nf-bg)', color: 'var(--nf-accent)' }}>
                {st.command}
              </code>
            </div>
            <button
              onClick={() => copy(st.command, idx)}
              className="self-start sm:self-center inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-[12px] font-medium shrink-0"
              style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-bg)' }}
            >
              {copiedIdx === idx ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
              {copiedIdx === idx ? 'Copied' : 'Copy'}
            </button>
          </div>
        ))}
      </div>
    </section>
  )
}

/* ---------- 12. FAQ Accordion ---------- */
export function FaqSection({ paused }: { paused: boolean }) {
  const [openIdx, setOpenIdx] = useState<number | null>(0)
  return (
    <section id="faq" className="py-24 border-t" style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-surface)' }}>
      <div className="max-w-3xl mx-auto px-5 space-y-8">
        <div className="text-center space-y-2">
          <div className="text-[12px] uppercase tracking-widest font-semibold" style={{ color: 'var(--nf-accent)' }}>
            {landingData.landing.faq.eyebrow}
          </div>
          <h2 className="text-3xl sm:text-4xl font-semibold tracking-tight" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>
            Frequently asked questions
          </h2>
        </div>
        <div className="divide-y rounded-2xl border overflow-hidden" style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-bg)' }}>
          {landingData.landing.faq.items.map((item, i) => {
            const isOpen = openIdx === i
            return (
              <div key={item.q} style={{ borderColor: 'var(--nf-line)' }}>
                <button
                  onClick={() => setOpenIdx(isOpen ? null : i)}
                  aria-expanded={isOpen}
                  className="w-full px-5 py-4 flex items-center justify-between gap-4 text-left font-medium text-[15px]"
                >
                  <span>{item.q}</span>
                  <ChevronDown
                    className="w-4 h-4 shrink-0 transition-transform duration-200"
                    style={{ transform: isOpen ? 'rotate(180deg)' : 'rotate(0deg)', color: 'var(--nf-muted)' }}
                  />
                </button>
                <AnimatePresence initial={false}>
                  {isOpen && (
                    <motion.div
                      initial={paused ? false : { height: 0, opacity: 0 }}
                      animate={{ height: 'auto', opacity: 1 }}
                      exit={paused ? undefined : { height: 0, opacity: 0 }}
                      transition={{ duration: 0.22 }}
                      className="overflow-hidden"
                    >
                      <p className="px-5 pb-4 text-[13.5px] leading-relaxed" style={{ color: 'var(--nf-muted)' }}>
                        {item.a}
                      </p>
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>
            )
          })}
        </div>
      </div>
    </section>
  )
}

/* ---------- 13. Final CTA & 14. Footer ---------- */
export function FinalCtaAndFooter({
  staticMode,
  authed,
  skipAnim,
  onToggleSkipAnim,
}: {
  staticMode: boolean
  authed: boolean
  skipAnim: boolean
  onToggleSkipAnim: () => void
}) {
  const { site, links, landing } = landingData
  const repoHref = links.repo && links.repo.startsWith('http') ? links.repo : '#requirements'
  const linkItems = [
    { label: 'GitHub', href: links.github },
    { label: 'LinkedIn', href: links.linkedin },
    { label: 'Email', href: links.email },
    { label: 'Resume', href: links.resume },
    { label: 'Repository', href: links.repo },
  ]

  return (
    <>
      <section className="py-28 px-5 text-center relative overflow-hidden">
        <div className="max-w-3xl mx-auto space-y-6">
          <h2 className="text-4xl sm:text-5xl font-semibold tracking-tight leading-[1.1]" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>
            {landing.final_cta.headline}
          </h2>
          <p className="text-[16px] leading-relaxed max-w-xl mx-auto" style={{ color: 'var(--nf-muted)' }}>
            {landing.final_cta.subhead}
          </p>
          <div className="pt-2 flex flex-wrap justify-center gap-3">
            {staticMode ? (
              <a
                href={repoHref}
                className="inline-flex items-center gap-2 px-7 py-3.5 rounded-2xl text-[15px] font-semibold shadow-lg transition-transform hover:-translate-y-0.5"
                style={{ background: 'var(--nf-accent)', color: 'var(--nf-accent-ink, #fff)' }}
              >
                {landing.final_cta.static_cta} <ArrowRight className="w-4 h-4" />
              </a>
            ) : (
              <button
                onClick={() => navigate(authed ? '/app' : '/signup')}
                className="inline-flex items-center gap-2 px-7 py-3.5 rounded-2xl text-[15px] font-semibold shadow-lg transition-transform hover:-translate-y-0.5"
                style={{ background: 'var(--nf-accent)', color: 'var(--nf-accent-ink, #fff)' }}
              >
                {authed ? 'Open NoteForge Pro' : landing.final_cta.cta} <ArrowRight className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>
      </section>

      <footer className="border-t py-10 px-5" style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-surface)' }}>
        <div className="max-w-6xl mx-auto flex flex-col sm:flex-row items-start sm:items-center justify-between gap-6 text-[13px]">
          <div className="space-y-1">
            <div className="font-semibold" style={{ color: 'var(--nf-ink)' }}>{site.credit_line}</div>
            <div className="text-[12px]" style={{ color: 'var(--nf-muted)' }}>
              {site.name} v{site.version} · {site.license}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-x-4 gap-y-2" style={{ color: 'var(--nf-muted)' }}>
            {!staticMode && (
              <button onClick={() => navigate('/about')} className="hover:underline" style={{ color: 'var(--nf-ink)' }}>
                About
              </button>
            )}
            {linkItems.map((l) => {
              const isPlaceholder = !l.href || l.href.startsWith('PLACEHOLDER_')
              const opensNewTab = Boolean(l.href && (l.href.startsWith('http') || l.href.toLowerCase().endsWith('.pdf')))
              return isPlaceholder ? (
                <span key={l.label} title={`Configure links.${l.label.toLowerCase()} in config/site.yaml`} className="opacity-50 cursor-default">
                  {l.label}
                </span>
              ) : (
                <a
                  key={l.label}
                  href={l.href}
                  target={opensNewTab ? '_blank' : undefined}
                  rel={opensNewTab ? 'noopener noreferrer' : undefined}
                  className="hover:underline"
                  style={{ color: 'var(--nf-ink)' }}
                >
                  {l.label}
                </a>
              )
            })}
            <button
              onClick={onToggleSkipAnim}
              aria-pressed={skipAnim}
              className="px-2.5 py-1 rounded-lg border text-[11.5px] font-medium"
              style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-bg)', color: 'var(--nf-ink)' }}
            >
              {skipAnim ? 'Enable animations' : 'Skip animations'}
            </button>
            <button
              onClick={() => window.scrollTo({ top: 0, behavior: skipAnim ? 'auto' : 'smooth' })}
              className="inline-flex items-center gap-1 hover:underline"
              style={{ color: 'var(--nf-ink)' }}
            >
              <ArrowUp className="w-3.5 h-3.5" /> Back to top
            </button>
          </div>
        </div>
        <div className="max-w-6xl mx-auto mt-4 pt-4 border-t text-[11.5px] flex flex-wrap items-center justify-between gap-2" style={{ borderColor: 'var(--nf-line)', color: 'var(--nf-muted)' }}>
          <div className="flex items-center gap-1.5">
            <FileText className="w-3.5 h-3.5" />
            100% offline bundle — all fonts, icons, and theme renders are served locally with zero external requests.
          </div>
          {!staticMode && (
            <button onClick={() => navigate('/admin/login')} className="opacity-55 hover:opacity-100 hover:underline transition-opacity" style={{ color: 'var(--nf-muted)' }}>
              Admin
            </button>
          )}
        </div>
      </footer>
    </>
  )
}
