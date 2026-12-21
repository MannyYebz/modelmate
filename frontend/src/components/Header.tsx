import Link from "next/link";
import type { ReactNode } from "react";

export function Wordmark() {
  return (
    <Link href="/" className="group flex items-baseline gap-2.5">
      <span className="relative top-[1px] text-[20px] leading-none text-amber" aria-hidden>
        ♞
      </span>
      <span className="font-serif text-[23px] font-[460] leading-none tracking-[-0.015em] text-ink">
        Model<span className="italic text-ink-2">Mate</span>
      </span>
    </Link>
  );
}

export function Header({ children, active }: { children?: ReactNode; active: "arena" | "analytics" }) {
  const link = (href: string, label: string, key: "arena" | "analytics") => (
    <Link
      href={href}
      className={`rounded-md px-2.5 py-1.5 text-[13px] transition-colors ${
        active === key ? "text-ink" : "text-ink-3 hover:text-ink"
      }`}
    >
      {label}
    </Link>
  );
  return (
    <header className="sticky top-0 z-30 bg-canvas/85 backdrop-blur-md">
      <div className="mx-auto flex h-14 max-w-[1480px] items-center gap-4 px-3 sm:px-6 lg:h-16">
        <Wordmark />
        <div className="hidden min-w-0 flex-1 items-center justify-center md:flex">{children}</div>
        <nav className="ml-auto flex items-center gap-0.5 md:ml-0">
          {link("/", "Arena", "arena")}
          {link("/analytics", "Analytics", "analytics")}
        </nav>
      </div>
      <div className="flex items-center justify-center px-3 pb-2 md:hidden">{children}</div>
    </header>
  );
}
