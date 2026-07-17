/**
 * Full-page subtle background pattern, per the design brief: bg1.jpg
 * "very light, not distracting - text must stay easily readable on top of
 * it". Rendered as a fixed, low-opacity layer BEHIND the page content
 * (not as the body's own opacity), so readability is never affected even
 * if the pattern is quite busy up close.
 *
 * If frontend/public/branding/bg1.jpg is ever missing/renamed, this
 * degrades to just the plain `bg-background` color, so the page still
 * looks intentional either way.
 */
export function PageBackground({ children }: { children: React.ReactNode }) {
  return (
    <div className="relative min-h-screen bg-background">
      <div
        aria-hidden
        className="pointer-events-none fixed inset-0 -z-10 bg-[url('/branding/bg1.jpg')] bg-repeat opacity-[0.06]"
      />
      <div className="relative z-0">{children}</div>
    </div>
  );
}
