/** Original geometric NoteForge Pro logo mark (zero third-party assets). */

export function BrandMark({ size = 28, showWordmark = true }: { size?: number; showWordmark?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2.5 select-none">
      <svg
        width={size}
        height={size}
        viewBox="0 0 36 36"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
        className="shrink-0"
      >
        <rect x="2" y="2" width="32" height="32" rx="9" fill="var(--nf-accent, #C2532D)" />
        <path
          d="M11 10.5C11 9.67 11.67 9 12.5 9H19L25 15V25.5C25 26.33 24.33 27 23.5 27H12.5C11.67 27 11 26.33 11 25.5V10.5Z"
          fill="#FFFFFF"
          fillOpacity="0.96"
        />
        <path d="M19 9V14C19 14.55 19.45 15 20 15H25L19 9Z" fill="#FFFFFF" fillOpacity="0.55" />
        <rect x="14" y="18" width="8" height="1.8" rx="0.9" fill="var(--nf-accent, #C2532D)" />
        <rect x="14" y="21.5" width="5.5" height="1.8" rx="0.9" fill="var(--nf-accent, #C2532D)" fillOpacity="0.7" />
      </svg>
      {showWordmark && (
        <span
          className="font-semibold tracking-tight leading-none"
          style={{
            fontFamily: "'Fraunces', 'Source Serif 4', Georgia, serif",
            fontSize: size >= 32 ? '1.25rem' : '1.08rem',
            color: 'var(--nf-ink)',
          }}
        >
          NoteForge <span style={{ color: 'var(--nf-accent)', fontWeight: 600 }}>Pro</span>
        </span>
      )}
    </span>
  )
}
