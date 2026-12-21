"use client";

import { motion } from "framer-motion";

/** Three softly breathing dots — used while an agent call is in flight. */
export function ThinkingIndicator({ label = "Thinking", className = "" }: { label?: string; className?: string }) {
  return (
    <span className={`inline-flex items-center gap-2 text-amber ${className}`} role="status" aria-live="polite">
      <span className="inline-flex items-center gap-[3px]" aria-hidden>
        {[0, 1, 2].map((i) => (
          <motion.span
            key={i}
            className="block h-[5px] w-[5px] rounded-full bg-amber"
            animate={{ opacity: [0.25, 1, 0.25], scale: [0.8, 1, 0.8] }}
            transition={{ duration: 1.2, repeat: Infinity, ease: "easeInOut", delay: i * 0.18 }}
          />
        ))}
      </span>
      <span className="text-xs font-medium tracking-wide">{label}</span>
    </span>
  );
}
