import { ArrowRight, ShieldCheck } from 'lucide-react'
import { BrandMark } from '../components/BrandMark'
import { type AuthStatus, navigate } from '../utils/authClient'

/** Clean Phase A public entry view for '/'. Replaced by the full 14-section animated landing page in Phase B. */
export function LandingStub({ status }: { status: AuthStatus | null }) {
  const authed = Boolean(status?.authenticated)
  const needsSetup = Boolean(status?.needs_setup)

  return (
    <div className="min-h-screen flex flex-col" style={{ background: 'var(--nf-bg)', color: 'var(--nf-ink)' }}>
      <header className="px-6 py-4 flex items-center justify-between border-b" style={{ borderColor: 'var(--nf-line)' }}>
        <BrandMark size={28} />
        <div className="flex items-center gap-2.5">
          {authed ? (
            <button
              onClick={() => navigate('/app')}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-[13px] font-semibold nf-transition hover:opacity-90"
              style={{ background: 'var(--nf-accent)', color: 'var(--nf-accent-ink, #FFFFFF)' }}
            >
              Open app <ArrowRight className="w-3.5 h-3.5" />
            </button>
          ) : (
            <>
              <button
                onClick={() => navigate('/login')}
                className="px-3.5 py-2 rounded-xl text-[13px] font-medium nf-transition hover:opacity-80"
                style={{ color: 'var(--nf-ink)' }}
              >
                Sign in
              </button>
              <button
                onClick={() => navigate('/signup')}
                className="px-4 py-2 rounded-xl text-[13px] font-semibold nf-transition hover:opacity-90"
                style={{ background: 'var(--nf-accent)', color: 'var(--nf-accent-ink, #FFFFFF)' }}
              >
                {needsSetup ? 'Create admin account' : 'Create account'}
              </button>
            </>
          )}
        </div>
      </header>

      <main className="flex-1 flex flex-col items-center justify-center px-6 py-16 text-center max-w-3xl mx-auto">
        <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[12px] font-medium mb-6 border" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)', color: 'var(--nf-muted)' }}>
          <ShieldCheck className="w-3.5 h-3.5" style={{ color: 'var(--nf-accent)' }} />
          100% Local · Multi-User Isolated · Zero Cloud APIs
        </div>
        <h1 className="text-4xl sm:text-5xl font-semibold tracking-tight leading-[1.12]" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>
          Turn raw notes into beautiful study PDFs. Privately, on your own machine.
        </h1>
        <p className="mt-5 text-[16px] leading-relaxed max-w-2xl" style={{ color: 'var(--nf-muted)' }}>
          NoteForge Pro reads your PDFs, slides, screenshots, and handwriting, writes structured notes live, and exports print-ready PDFs in 10 designed themes.
        </p>
        <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
          {authed ? (
            <button
              onClick={() => navigate('/app')}
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl text-[14px] font-semibold"
              style={{ background: 'var(--nf-accent)', color: 'var(--nf-accent-ink, #FFFFFF)' }}
            >
              Open studio <ArrowRight className="w-4 h-4" />
            </button>
          ) : (
            <button
              onClick={() => navigate('/signup')}
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl text-[14px] font-semibold"
              style={{ background: 'var(--nf-accent)', color: 'var(--nf-accent-ink, #FFFFFF)' }}
            >
              {needsSetup ? 'Create admin account' : 'Get started'} <ArrowRight className="w-4 h-4" />
            </button>
          )}
          <span className="text-[12px]" style={{ color: 'var(--nf-muted)' }}>
            (Full animated marketing homepage ships in Phase B.)
          </span>
        </div>
      </main>

      <footer className="px-6 py-5 text-center text-[12px] border-t" style={{ borderColor: 'var(--nf-line)', color: 'var(--nf-muted)' }}>
        Designed and built by <strong style={{ color: 'var(--nf-ink)' }}>Akshat Awasthi</strong> · NoteForge Pro
      </footer>
    </div>
  )
}
