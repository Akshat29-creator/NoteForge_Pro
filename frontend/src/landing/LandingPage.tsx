/** Full 14-section animated marketing homepage (code-split from studio bundle).
 *  Supports both live NoteForge Pro mode AND static portfolio export mode (no backend). */

import { useEffect, useRef, useState } from 'react'
import { MotionConfig, motion, useScroll, useSpring } from 'framer-motion'
import Lenis from 'lenis'
import { ArrowRight, Menu, Moon, Sun, X } from 'lucide-react'
import { BrandMark } from '../components/BrandMark'
import landingData from '../data/landingContent.json'
import { type AuthStatus, navigate } from '../utils/authClient'
import { GradientMeshCanvas } from './GradientMeshCanvas'
import { HeroDemo } from './HeroDemo'
import {
  BuiltForCS,
  FaqSection,
  FeaturesBento,
  FinalCtaAndFooter,
  HonestComparison,
  HowItWorks,
  PrivacySection,
  RequirementsSection,
  ThemeShowcase,
  TrustStrip,
  UnderTheHood,
} from './LandingSections'

function MagneticButton({
  children,
  onClick,
  href,
  paused,
  className,
}: {
  children: React.ReactNode
  onClick?: () => void
  href?: string
  paused: boolean
  className?: string
}) {
  const [off, setOff] = useState({ x: 0, y: 0 })
  const commonProps = {
    onMouseMove: (e: React.MouseEvent<HTMLElement>) => {
      if (paused) return
      const r = e.currentTarget.getBoundingClientRect()
      setOff({ x: (e.clientX - (r.left + r.width / 2)) * 0.14, y: (e.clientY - (r.top + r.height / 2)) * 0.14 })
    },
    onMouseLeave: () => setOff({ x: 0, y: 0 }),
    style: {
      background: 'var(--nf-accent)',
      color: 'var(--nf-accent-ink, #FFFFFF)',
      transform: `translate(${off.x}px, ${off.y}px)`,
      transition: 'transform 160ms ease',
    },
    className: className ?? 'inline-flex items-center gap-1.5 px-3.5 sm:px-4 py-2 rounded-xl text-[12px] sm:text-[13px] font-semibold shadow-sm whitespace-nowrap shrink-0',
  }
  return href ? (
    <a href={href} {...commonProps}>{children}</a>
  ) : (
    <button onClick={onClick} {...commonProps}>{children}</button>
  )
}

export default function LandingPage({
  status,
  staticMode = false,
}: {
  status?: AuthStatus | null
  staticMode?: boolean
}) {
  const [dark, setDark] = useState(() => {
    const saved = localStorage.getItem('nf_ui_theme')
    return saved === 'dark'
  })
  const [skipAnim, setSkipAnim] = useState(() => localStorage.getItem('nf_skip_anim') === '1')
  const [prefersReduced, setPrefersReduced] = useState(
    () => typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches,
  )
  const [mobileMenu, setMobileMenu] = useState(false)
  const [spotlight, setSpotlight] = useState<{ x: number; y: number } | null>(null)
  const heroRef = useRef<HTMLElement | null>(null)

  const paused = skipAnim || prefersReduced
  const authed = Boolean(!staticMode && status?.authenticated)
  const repoHref = landingData.links.repo && landingData.links.repo.startsWith('http') ? landingData.links.repo : '#requirements'

  const { scrollYProgress } = useScroll()
  const scaleX = useSpring(scrollYProgress, { stiffness: 180, damping: 28, restDelta: 0.001 })

  // Sync dark/light theme token across both attribute conventions
  useEffect(() => {
    const next = dark ? 'dark' : 'light'
    document.documentElement.dataset.theme = next
    document.documentElement.dataset.uiTheme = next
    localStorage.setItem('nf_ui_theme', next)
  }, [dark])

  // Watch prefers-reduced-motion
  useEffect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)')
    const onCh = () => setPrefersReduced(mq.matches)
    mq.addEventListener('change', onCh)
    return () => mq.removeEventListener('change', onCh)
  }, [])

  // Lenis smooth scroll (disabled when paused / reduced motion / hidden)
  useEffect(() => {
    if (paused) return
    const lenis = new Lenis({ duration: 1.05, smoothWheel: true })
    let raf = 0
    const loop = (time: number) => {
      if (!document.hidden) lenis.raf(time)
      raf = window.requestAnimationFrame(loop)
    }
    raf = window.requestAnimationFrame(loop)
    return () => {
      window.cancelAnimationFrame(raf)
      lenis.destroy()
    }
  }, [paused])

  const toggleSkip = () => {
    setSkipAnim((prev) => {
      const next = !prev
      localStorage.setItem('nf_skip_anim', next ? '1' : '0')
      return next
    })
  }

  return (
    <MotionConfig reducedMotion={skipAnim ? 'always' : 'user'}>
      <div className="min-h-screen overflow-x-clip" style={{ background: 'var(--nf-bg)', color: 'var(--nf-ink)' }}>
        {/* 1. Sticky glass navbar + scroll progress bar */}
        <header
          className="sticky top-0 z-40 border-b backdrop-blur-md"
          style={{
            background: dark ? 'rgba(28, 27, 25, 0.84)' : 'rgba(250, 249, 245, 0.86)',
            borderColor: 'var(--nf-line)',
          }}
        >
          <motion.div
            style={{ scaleX: paused ? scrollYProgress : scaleX, transformOrigin: '0% 50%', background: 'var(--nf-accent)' }}
            className="h-[2.5px] w-full"
          />
          <nav className="max-w-6xl mx-auto px-5 h-16 flex items-center justify-between gap-4" aria-label="Primary navigation">
            <a href="#top" className="shrink-0">
              <BrandMark size={26} />
            </a>

            <div className="hidden md:flex items-center gap-6 text-[13px] font-medium" style={{ color: 'var(--nf-muted)' }}>
              {landingData.landing.nav.links.map((lk) => (
                <a key={lk.href} href={lk.href} className="hover:opacity-100 transition-opacity hover:text-[var(--nf-ink)]">
                  {lk.label}
                </a>
              ))}
            </div>

            <div className="flex items-center gap-2">
              <button
                aria-label={dark ? 'Switch to light theme' : 'Switch to dark theme'}
                onClick={() => setDark((d) => !d)}
                className="p-2 rounded-xl border transition-colors"
                style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-surface)', color: 'var(--nf-ink)' }}
              >
                {dark ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
              </button>

              {staticMode ? (
                <MagneticButton paused={paused} href={repoHref}>
                  View repo <ArrowRight className="w-3.5 h-3.5" />
                </MagneticButton>
              ) : authed ? (
                <MagneticButton paused={paused} onClick={() => navigate('/app')}>
                  Open app <ArrowRight className="w-3.5 h-3.5" />
                </MagneticButton>
              ) : (
                <>
                  <button
                    onClick={() => navigate('/login')}
                    className="hidden sm:inline-flex px-3 py-2 rounded-xl text-[13px] font-medium hover:opacity-80"
                  >
                    Sign in
                  </button>
                  <MagneticButton paused={paused} onClick={() => navigate('/signup')}>
                    Get started
                  </MagneticButton>
                </>
              )}

              <button
                aria-label="Toggle navigation menu"
                onClick={() => setMobileMenu((m) => !m)}
                className="md:hidden p-2 rounded-xl border"
                style={{ borderColor: 'var(--nf-line)' }}
              >
                {mobileMenu ? <X className="w-4 h-4" /> : <Menu className="w-4 h-4" />}
              </button>
            </div>
          </nav>
          {mobileMenu && (
            <div className="md:hidden px-5 pb-4 pt-1 flex flex-col gap-2.5 border-t text-[14px]" style={{ borderColor: 'var(--nf-line)' }}>
              {landingData.landing.nav.links.map((lk) => (
                <a key={lk.href} href={lk.href} onClick={() => setMobileMenu(false)} style={{ color: 'var(--nf-ink)' }}>
                  {lk.label}
                </a>
              ))}
              {!staticMode && !authed && (
                <button onClick={() => { setMobileMenu(false); navigate('/login') }} className="text-left font-medium" style={{ color: 'var(--nf-accent)' }}>
                  Sign in
                </button>
              )}
            </div>
          )}
        </header>

        <main id="top">
          {/* 2. HERO */}
          <section
            ref={heroRef}
            onMouseMove={(e) => {
              if (paused || !heroRef.current) return
              const r = heroRef.current.getBoundingClientRect()
              setSpotlight({ x: e.clientX - r.left, y: e.clientY - r.top })
            }}
            onMouseLeave={() => setSpotlight(null)}
            className="relative overflow-hidden py-16 sm:py-24"
          >
            <GradientMeshCanvas dark={dark} paused={paused} />
            {spotlight && !paused && (
              <div
                aria-hidden="true"
                className="pointer-events-none absolute inset-0"
                style={{
                  background: `radial-gradient(420px circle at ${spotlight.x}px ${spotlight.y}px, ${dark ? 'rgba(224,122,85,0.09)' : 'rgba(194,83,45,0.07)'}, transparent 70%)`,
                }}
              />
            )}

            <div className="relative z-10 max-w-6xl mx-auto px-5 grid lg:grid-cols-[0.98fr_1.02fr] gap-12 items-center">
              <div className="space-y-6">
                <div
                  className="inline-flex items-center gap-2 px-3 py-1 rounded-full text-[12px] font-medium border"
                  style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)', color: 'var(--nf-muted)' }}
                >
                  <span className="w-2 h-2 rounded-full bg-emerald-500" />
                  {landingData.landing.hero.badge}
                </div>

                <h1
                  className="text-4xl sm:text-5xl lg:text-[54px] font-semibold tracking-tight leading-[1.08]"
                  style={{ fontFamily: "'Fraunces', Georgia, serif" }}
                >
                  {landingData.landing.hero.headline}
                </h1>

                <p className="text-[16px] sm:text-[17px] leading-relaxed max-w-xl" style={{ color: 'var(--nf-muted)' }}>
                  {landingData.landing.hero.subhead}
                </p>

                <div className="flex flex-wrap items-center gap-3 pt-1">
                  {staticMode ? (
                    <>
                      <a
                        href={repoHref}
                        className="inline-flex items-center gap-2 px-6 py-3 rounded-2xl text-[14.5px] font-semibold shadow-md transition-transform hover:-translate-y-0.5"
                        style={{ background: 'var(--nf-accent)', color: 'var(--nf-accent-ink, #fff)' }}
                      >
                        {landingData.landing.hero.static_primary_cta} <ArrowRight className="w-4 h-4" />
                      </a>
                      <a
                        href="#requirements"
                        className="inline-flex items-center gap-2 px-6 py-3 rounded-2xl text-[14.5px] font-medium border"
                        style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)', color: 'var(--nf-ink)' }}
                      >
                        {landingData.landing.hero.static_secondary_cta}
                      </a>
                    </>
                  ) : (
                    <>
                      <button
                        onClick={() => navigate(authed ? '/app' : '/signup')}
                        className="inline-flex items-center gap-2 px-6 py-3 rounded-2xl text-[14.5px] font-semibold shadow-md transition-transform hover:-translate-y-0.5"
                        style={{ background: 'var(--nf-accent)', color: 'var(--nf-accent-ink, #fff)' }}
                      >
                        {authed ? 'Open app' : landingData.landing.hero.primary_cta}
                        <ArrowRight className="w-4 h-4" />
                      </button>
                      <a
                        href="#how-it-works"
                        className="inline-flex items-center gap-2 px-6 py-3 rounded-2xl text-[14.5px] font-medium border"
                        style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)', color: 'var(--nf-ink)' }}
                      >
                        {landingData.landing.hero.secondary_cta}
                      </a>
                    </>
                  )}
                </div>

                {staticMode && (
                  <p className="text-[12px]" style={{ color: 'var(--nf-muted)' }}>
                    Want to watch the full demo walkthrough?{' '}
                    <a href="./demo.webm" className="underline font-medium" style={{ color: 'var(--nf-accent)' }}>
                      Play recorded demo video
                    </a>
                  </p>
                )}
              </div>

              <div>
                <HeroDemo paused={paused} />
              </div>
            </div>
          </section>

          <TrustStrip paused={paused} />
          <HowItWorks paused={paused} />
          <FeaturesBento paused={paused} />
          <ThemeShowcase staticMode={staticMode} repoUrl={landingData.links.repo} />
          <BuiltForCS paused={paused} />
          <UnderTheHood paused={paused} />
          <PrivacySection />
          <HonestComparison />
          <RequirementsSection />
          <FaqSection paused={paused} />
          <FinalCtaAndFooter staticMode={staticMode} authed={authed} skipAnim={skipAnim} onToggleSkipAnim={toggleSkip} />
        </main>
      </div>
    </MotionConfig>
  )
}
