/** /about page — full builder profile, projects, skills, leadership, achievements, and downloadable resume PDF. */

import { ArrowLeft, ArrowUpRight, Award, Download, FileText, GraduationCap, Mail, MapPin, Shield, Users } from 'lucide-react'
import { BrandMark } from '../components/BrandMark'
import landingData from '../data/landingContent.json'
import { navigate } from '../utils/authClient'

interface CreatorProject {
  name: string
  url: string
  meta?: string
  period?: string
  bullets: string[]
}

interface SkillGroup {
  label: string
  items: string[]
}

interface LeadershipItem {
  title: string
  role: string
  period: string
  summary: string
}

interface CreatorProfile {
  name?: string
  role?: string
  location?: string
  education_school?: string
  education_degree?: string
  education_period?: string
  education_cgpa?: string
  bio?: string
  skill_groups?: SkillGroup[]
  projects?: CreatorProject[]
  leadership?: LeadershipItem[]
  achievements?: string[]
}

export default function AboutPage() {
  const { site, links, landing } = landingData
  const profile = ((landingData as { creator_profile?: CreatorProfile }).creator_profile ?? {}) as CreatorProfile
  const resumeHref = links.resume && !links.resume.startsWith('PLACEHOLDER_') ? links.resume : ''
  const linkItems = [
    { label: 'GitHub', href: links.github },
    { label: 'LinkedIn', href: links.linkedin },
    { label: 'Email', href: links.email },
    { label: 'Repository', href: links.repo },
  ]

  return (
    <div className="min-h-screen flex flex-col" style={{ background: 'var(--nf-bg)', color: 'var(--nf-ink)' }}>
      <header className="px-6 py-4 border-b flex items-center justify-between" style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-surface)' }}>
        <div className="flex items-center gap-4">
          <button onClick={() => navigate('/')} className="inline-flex items-center gap-1.5 text-[13px] font-medium hover:opacity-80" style={{ color: 'var(--nf-muted)' }}>
            <ArrowLeft className="w-4 h-4" /> Home
          </button>
          <BrandMark size={24} />
        </div>
        <div className="flex items-center gap-2">
          {resumeHref && (
            <a
              href={resumeHref}
              target="_blank"
              rel="noopener noreferrer"
              className="hidden sm:inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl border text-[13px] font-medium hover:opacity-85"
              style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-bg)', color: 'var(--nf-ink)' }}
            >
              <FileText className="w-3.5 h-3.5" style={{ color: 'var(--nf-accent)' }} /> Resume
            </a>
          )}
          <button
            onClick={() => navigate('/signup')}
            className="px-4 py-1.5 rounded-xl text-[13px] font-semibold"
            style={{ background: 'var(--nf-accent)', color: 'var(--nf-accent-ink, #fff)' }}
          >
            Get started
          </button>
        </div>
      </header>

      <main className="flex-1 max-w-4xl mx-auto px-6 py-14 space-y-10 w-full">
        {/* Intro */}
        <div className="space-y-4">
          <div className="inline-flex items-center gap-1.5 text-[12px] uppercase tracking-widest font-semibold" style={{ color: 'var(--nf-accent)' }}>
            <Shield className="w-3.5 h-3.5" /> {landing.about.eyebrow}
          </div>
          <h1 className="text-4xl sm:text-5xl font-semibold tracking-tight leading-tight" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>
            {landing.about.title}
          </h1>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-[13.5px]" style={{ color: 'var(--nf-muted)' }}>
            {profile.role && <span className="font-medium" style={{ color: 'var(--nf-ink)' }}>{profile.role}</span>}
            {profile.location && (
              <span className="inline-flex items-center gap-1">
                <MapPin className="w-3.5 h-3.5" style={{ color: 'var(--nf-accent)' }} /> {profile.location}
              </span>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-2 pt-1">
            {linkItems.map((l) => {
              const isPlaceholder = !l.href || l.href.startsWith('PLACEHOLDER_')
              const isHttp = l.href?.startsWith('http')
              if (isPlaceholder) {
                return (
                  <span
                    key={l.label}
                    title={`Set links.${l.label.toLowerCase()} in config/site.yaml`}
                    className="px-3 py-1.5 rounded-xl border text-[12.5px] opacity-45 cursor-default"
                    style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-surface)' }}
                  >
                    {l.label}
                  </span>
                )
              }
              return (
                <a
                  key={l.label}
                  href={l.href}
                  target={isHttp ? '_blank' : undefined}
                  rel={isHttp ? 'noopener noreferrer' : undefined}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border text-[12.5px] font-medium transition-colors hover:opacity-85"
                  style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-surface)', color: 'var(--nf-ink)' }}
                >
                  {l.label === 'Email' && <Mail className="w-3.5 h-3.5" style={{ color: 'var(--nf-accent)' }} />}
                  {l.label}
                  {isHttp && <ArrowUpRight className="w-3.5 h-3.5 opacity-60" />}
                </a>
              )
            })}
            {resumeHref && (
              <>
                <a
                  href={resumeHref}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-[12.5px] font-semibold transition-opacity hover:opacity-90"
                  style={{ background: 'var(--nf-accent)', color: 'var(--nf-accent-ink, #fff)' }}
                >
                  <FileText className="w-3.5 h-3.5" /> View Resume (PDF)
                </a>
                <a
                  href={resumeHref}
                  download="Akshat_Awasthi_Resume.pdf"
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border text-[12.5px] font-medium transition-colors hover:opacity-85"
                  style={{ borderColor: 'var(--nf-line)', background: 'var(--nf-surface)', color: 'var(--nf-ink)' }}
                >
                  <Download className="w-3.5 h-3.5" style={{ color: 'var(--nf-accent)' }} /> Download
                </a>
              </>
            )}
          </div>
        </div>

        {/* Summary */}
        <div className="space-y-4 text-[15.5px] leading-relaxed">
          {landing.about.paragraphs.map((p, i) => (
            <p key={i} style={{ color: i === 0 ? 'var(--nf-ink)' : 'var(--nf-muted)' }}>{p}</p>
          ))}
        </div>

        {/* Principles */}
        <div className="grid sm:grid-cols-3 gap-4">
          {landing.about.principles.map((pr) => (
            <div key={pr.title} className="p-5 rounded-2xl border space-y-1.5" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
              <h2 className="font-semibold text-[14.5px]">{pr.title}</h2>
              <p className="text-[12.5px] leading-relaxed" style={{ color: 'var(--nf-muted)' }}>{pr.text}</p>
            </div>
          ))}
        </div>

        {/* Projects */}
        {profile.projects && profile.projects.length > 0 && (
          <section className="space-y-4 pt-2">
            <h2 className="text-2xl font-semibold tracking-tight" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>
              Projects
            </h2>
            <div className="grid gap-4">
              {profile.projects.map((proj) => (
                <article key={proj.name} className="p-6 rounded-2xl border space-y-3" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="space-y-0.5">
                      <a
                        href={proj.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1.5 text-[16px] font-semibold hover:underline"
                        style={{ color: 'var(--nf-ink)' }}
                      >
                        {proj.name}
                        <ArrowUpRight className="w-4 h-4 shrink-0" style={{ color: 'var(--nf-accent)' }} />
                      </a>
                      {proj.meta && <div className="text-[12px] font-mono" style={{ color: 'var(--nf-muted)' }}>{proj.meta}</div>}
                    </div>
                    {proj.period && <span className="text-[12px] font-mono shrink-0" style={{ color: 'var(--nf-muted)' }}>{proj.period}</span>}
                  </div>
                  <ul className="space-y-1.5 text-[13.5px] leading-relaxed list-disc pl-5" style={{ color: 'var(--nf-muted)' }}>
                    {proj.bullets.map((b, i) => (
                      <li key={i}>{b}</li>
                    ))}
                  </ul>
                </article>
              ))}
            </div>
          </section>
        )}

        {/* Technical Skills */}
        {profile.skill_groups && profile.skill_groups.length > 0 && (
          <section className="space-y-4 pt-2">
            <h2 className="text-2xl font-semibold tracking-tight" style={{ fontFamily: "'Fraunces', Georgia, serif" }}>
              Technical Skills
            </h2>
            <div className="p-6 rounded-2xl border space-y-4" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
              {profile.skill_groups.map((grp) => (
                <div key={grp.label} className="grid sm:grid-cols-[175px_1fr] gap-2 items-start">
                  <div className="text-[12.5px] font-semibold pt-0.5" style={{ color: 'var(--nf-accent)' }}>{grp.label}</div>
                  <div className="flex flex-wrap gap-1.5">
                    {grp.items.map((item) => (
                      <span
                        key={item}
                        className="px-2.5 py-0.5 rounded-md border text-[12px]"
                        style={{ background: 'var(--nf-bg)', borderColor: 'var(--nf-line)', color: 'var(--nf-ink)' }}
                      >
                        {item}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </section>
        )}

        {/* Education, Leadership & Achievements */}
        <div className="grid sm:grid-cols-2 gap-4 pt-2">
          {profile.education_school && (
            <div className="p-5 rounded-2xl border space-y-2" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
              <div className="inline-flex items-center gap-1.5 text-[12px] uppercase tracking-wider font-semibold" style={{ color: 'var(--nf-accent)' }}>
                <GraduationCap className="w-4 h-4" /> Education
              </div>
              <div className="text-[15px] font-semibold leading-snug">{profile.education_school}</div>
              {profile.education_degree && (
                <div className="text-[13px] leading-relaxed" style={{ color: 'var(--nf-muted)' }}>{profile.education_degree}</div>
              )}
              <div className="flex flex-wrap items-center gap-3 text-[12px] font-mono pt-1" style={{ color: 'var(--nf-muted)' }}>
                {profile.education_period && <span>{profile.education_period}</span>}
                {profile.education_cgpa && <span className="font-semibold" style={{ color: 'var(--nf-ink)' }}>CGPA: {profile.education_cgpa}</span>}
              </div>
            </div>
          )}

          {profile.leadership && profile.leadership.length > 0 && (
            <div className="p-5 rounded-2xl border space-y-2" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
              <div className="inline-flex items-center gap-1.5 text-[12px] uppercase tracking-wider font-semibold" style={{ color: 'var(--nf-accent)' }}>
                <Users className="w-4 h-4" /> Leadership
              </div>
              {profile.leadership.map((item) => (
                <div key={item.title} className="space-y-1">
                  <div className="text-[14.5px] font-semibold leading-snug">{item.title}</div>
                  <div className="text-[12px] font-mono" style={{ color: 'var(--nf-muted)' }}>
                    {item.role} · {item.period}
                  </div>
                  <p className="text-[13px] leading-relaxed pt-0.5" style={{ color: 'var(--nf-muted)' }}>{item.summary}</p>
                </div>
              ))}
            </div>
          )}
        </div>

        {profile.achievements && profile.achievements.length > 0 && (
          <section className="p-6 rounded-2xl border space-y-3" style={{ background: 'var(--nf-surface)', borderColor: 'var(--nf-line)' }}>
            <div className="inline-flex items-center gap-1.5 text-[12px] uppercase tracking-wider font-semibold" style={{ color: 'var(--nf-accent)' }}>
              <Award className="w-4 h-4" /> Achievements
            </div>
            <ul className="space-y-2 text-[14px] list-disc pl-5" style={{ color: 'var(--nf-ink)' }}>
              {profile.achievements.map((a) => (
                <li key={a}>{a}</li>
              ))}
            </ul>
          </section>
        )}
      </main>

      <footer className="px-6 py-5 text-center text-[12px] border-t" style={{ borderColor: 'var(--nf-line)', color: 'var(--nf-muted)' }}>
        {site.credit_line}
      </footer>
    </div>
  )
}
