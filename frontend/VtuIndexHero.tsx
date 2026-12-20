import { motion, useInView } from "framer-motion";
import { ArrowUpRight, Search, Sparkles } from "lucide-react";
import { useRef, useState } from "react";

/* ---------------- PullUpText (reusable word-by-word reveal) ---------------- */
interface PullUpTextProps {
  text: string;
  className?: string;
  badge?: string;
}

export const PullUpText = ({ text, className = "", badge }: PullUpTextProps) => {
  const ref = useRef<HTMLDivElement>(null);
  const isInView = useInView(ref, { once: true });
  const words = text.split(" ");

  return (
    <div ref={ref} className={`inline-flex flex-wrap items-baseline ${className}`}>
      {words.map((word, i) => {
        const isLast = i === words.length - 1;
        return (
          <motion.span
            key={i}
            initial={{ y: 28, opacity: 0 }}
            animate={isInView ? { y: 0, opacity: 1 } : {}}
            transition={{ duration: 0.65, delay: i * 0.08, ease: [0.16, 1, 0.3, 1] }}
            className="relative inline-block"
            style={{ marginRight: isLast ? 0 : "0.22em" }}
          >
            {word}
            {badge && isLast && (
              <span className="ml-1 align-super text-[0.14em] font-semibold tracking-wider text-sky-400">
                {badge}
              </span>
            )}
          </motion.span>
        );
      })}
    </div>
  );
};

/* ---------------- VtuIndexHero ---------------- */
const navItems = [
  { label: "Search", href: "#search" },
  { label: "Ask AI", href: "#ask" },
  { label: "Sources", href: "#sources" },
  { label: "Eval", href: "#eval" },
  { label: "Metrics", href: "#metrics" },
];

interface VtuIndexHeroProps {
  onSearch?: (query: string) => void;
  indexedCount?: number;
  sourceCount?: number;
}

export const VtuIndexHero = ({
  onSearch,
  indexedCount = 252,
  sourceCount = 6,
}: VtuIndexHeroProps) => {
  const [query, setQuery] = useState("");

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    onSearch?.(query.trim());
    document.getElementById("search")?.scrollIntoView({ behavior: "smooth" });
  };

  return (
    <section className="h-screen w-full p-2 sm:p-3 md:p-4">
      <div className="relative h-full w-full overflow-hidden rounded-2xl bg-[#070A10] md:rounded-[2rem]">
        {/* Atmospheric animated gradient backdrop (self-contained, no third-party video) */}
        <div
          className="pointer-events-none absolute inset-0"
          style={{
            background:
              "radial-gradient(60% 55% at 18% 22%, rgba(56,189,248,0.22), transparent 65%), " +
              "radial-gradient(55% 60% at 82% 30%, rgba(99,102,241,0.22), transparent 65%), " +
              "radial-gradient(50% 50% at 50% 90%, rgba(16,185,129,0.14), transparent 70%), " +
              "#070A10",
          }}
        />

        {/* Subtle grain overlay */}
        <div
          className="pointer-events-none absolute inset-0 opacity-[0.06]"
          style={{
            backgroundImage:
              "radial-gradient(rgba(255,255,255,0.6) 0.5px, transparent 0.5px)",
            backgroundSize: "14px 14px",
          }}
        />

        {/* Floating top-center notched navbar */}
        <nav className="absolute left-1/2 top-0 z-20 -translate-x-1/2">
          <div className="flex items-center gap-4 rounded-b-2xl border-x border-b border-white/10 bg-[#05070B]/90 px-5 py-2.5 backdrop-blur-md sm:gap-7 md:gap-10 md:rounded-b-3xl md:px-9">
            {navItems.map((item) => (
              <a
                key={item.label}
                href={item.href}
                className="text-[11px] font-medium text-slate-300/80 transition-colors hover:text-sky-300 sm:text-xs md:text-sm"
              >
                {item.label}
              </a>
            ))}
          </div>
        </nav>

        {/* Bottom hero content */}
        <div className="absolute bottom-0 left-0 right-0 px-5 pb-4 sm:px-8 md:px-12 md:pb-8">
          <div className="grid grid-cols-12 items-end gap-6">
            {/* Left: oversized animated wordmark */}
            <div className="col-span-12 lg:col-span-7">
              <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-1 text-[11px] text-slate-300 backdrop-blur-sm">
                <Sparkles className="h-3.5 w-3.5 text-sky-400" />
                <span>{indexedCount} verified resources · {sourceCount} VTU sources · hybrid RRF</span>
              </div>
              <h1 className="font-semibold leading-[0.86] tracking-[-0.06em] text-slate-100 text-[18vw] sm:text-[15vw] md:text-[13vw] lg:text-[10.5vw]">
                <PullUpText text="VtuIndex" badge="v1" />
              </h1>
            </div>

            {/* Right: value prop + inline search CTA */}
            <div className="col-span-12 flex flex-col gap-4 pb-2 lg:col-span-5 lg:pb-4">
              <motion.p
                initial={{ y: 18, opacity: 0 }}
                animate={{ y: 0, opacity: 1 }}
                transition={{ duration: 0.7, delay: 0.35, ease: [0.16, 1, 0.3, 1] }}
                className="text-xs leading-relaxed text-slate-300/85 sm:text-sm md:text-[15px]"
              >
                One unified academic search engine across six VTU portals — combining
                polite crawling, metadata classification, cross-source deduplication,
                and hybrid keyword + semantic RRF retrieval.
              </motion.p>

              <motion.form
                onSubmit={handleSubmit}
                initial={{ y: 18, opacity: 0 }}
                animate={{ y: 0, opacity: 1 }}
                transition={{ duration: 0.7, delay: 0.5, ease: [0.16, 1, 0.3, 1] }}
                className="flex items-center gap-2 rounded-full border border-white/15 bg-white/10 p-1.5 pl-4 backdrop-blur-md"
              >
                <Search className="h-4 w-4 shrink-0 text-slate-300" />
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Try BIS703, 2022 scheme, DBMS..."
                  className="w-full bg-transparent text-sm text-slate-100 placeholder:text-slate-400 focus:outline-none"
                />
                <button
                  type="submit"
                  className="group inline-flex shrink-0 items-center gap-1.5 rounded-full bg-slate-100 px-4 py-2 text-xs font-semibold text-slate-950 transition-all hover:bg-sky-300 sm:text-sm"
                >
                  Search
                  <ArrowUpRight className="h-4 w-4 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5" />
                </button>
              </motion.form>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
};
