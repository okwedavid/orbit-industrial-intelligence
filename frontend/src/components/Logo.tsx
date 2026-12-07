export function Logo({ size = 26, wordmark = true }: { size?: number; wordmark?: boolean }) {
  return (
    <span className="flex items-center gap-2">
      <svg width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden>
        <circle cx="16" cy="16" r="13.5" stroke="#19B7A5" strokeWidth="1.6" opacity="0.85" />
        <circle cx="16" cy="16" r="5" fill="#19B7A5" />
        <ellipse cx="16" cy="16" rx="13.5" ry="5.4" stroke="#B7D84B" strokeWidth="1.3" transform="rotate(-28 16 16)" opacity="0.9" />
        <circle cx="27.2" cy="9.4" r="2" fill="#B7D84B" />
      </svg>
      {wordmark && (
        <span className="text-[15px] font-semibold tracking-[0.22em] text-warm">
          ORBIT
        </span>
      )}
    </span>
  );
}
