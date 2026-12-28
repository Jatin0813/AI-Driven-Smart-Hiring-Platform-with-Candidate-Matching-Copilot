"use client";
import { useEffect, useState, useRef } from "react";
import dynamic from "next/dynamic";
import {
  motion,
  useMotionValue,
  useReducedMotion,
  useSpring,
  AnimatePresence,
} from "motion/react";
import {
  ArrowDown,
  ArrowRight,
  ArrowUpRight,
  BadgeCheck,
  BriefcaseBusiness,
  Check,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  FileText,
  GraduationCap,
  MapPin,
  MessageCircleQuestion,
  ShieldCheck,
} from "lucide-react";
import { Auth, AuthMode, roles } from "./auth";
import { Brand } from "./ui";
import { Row } from "./api";
const Scene = dynamic(() => import("./scene"), { ssr: false });
const copy = [
  {
    title: "Your next role,",
    accent: "within reach.",
    sub: "Turn your resume into a profile, discover verified jobs and prepare for interviews with AI.",
    cta: "Find your next role",
    pitch: "Build a profile, discover roles and track every application.",
  },
  {
    title: "Meet the talent",
    accent: "behind the resume.",
    sub: "Publish an opening, compare applicants and run structured interviews in one hiring workspace.",
    cta: "Start hiring",
    pitch: "Post jobs, compare applicants and run interviews.",
  },
  {
    title: "Every decision,",
    accent: "carefully reviewed.",
    sub: "Verify job postings, check profile details and review interview evidence before the next step.",
    cta: "Open review queue",
    pitch: "Verify postings, review profiles and record decisions.",
  },
];
const gallery = [
  {
    title: "Resume profile",
    icon: FileText,
    head: "A profile you can edit.",
    text: "Upload a PDF or Word document. Review the extracted skills and education, then choose the right profile for each application.",
  },
  {
    title: "Job matching",
    icon: BriefcaseBusiness,
    head: "See why a role fits.",
    text: "Compare skills against the job requirements and spot what to learn next. The profile you select is the one employers see.",
  },
  {
    title: "AI interview",
    icon: MessageCircleQuestion,
    head: "One question at a time.",
    text: "Work through role-specific questions. Your answers are saved before evaluation so you can retry an interrupted session.",
  },
  {
    title: "Interview report",
    icon: ClipboardCheck,
    head: "Evidence for a human review.",
    text: "Review each answer alongside the feedback. Save a separate human assessment or download the report as a PDF.",
  },
];

function PreviewCard({ slide }: { slide: number }) {
  const Icon = gallery[slide].icon;
  return (
    <div className="sample-card">
      <div className="between sample-top">
        <span>
          <Icon size={16} />
          {gallery[slide].title}
        </span>
        <span className="sample-flag">Sample</span>
      </div>
      <div className="sample-person">
        <span className="monogram">
          {slide === 1 ? <BriefcaseBusiness /> : "AR"}
        </span>
        <div>
          <strong>{slide === 1 ? "Backend developer" : "Anika Rao"}</strong>
          <span>
            {slide === 1 ? "Orbit Labs · Hybrid" : "Python developer"}
          </span>
        </div>
      </div>
      {slide === 0 ? (
        <>
          <div className="sample-location">
            <MapPin size={14} /> Pune, India<span>·</span>
            <GraduationCap size={16} /> B.Tech
          </div>
          <div className="sample-skills">
            <span>Python</span>
            <span>SQL</span>
            <span>Django</span>
          </div>
        </>
      ) : slide === 1 ? (
        <>
          <div className="row sample-fit">
            <Check size={15} />3 of 4 required skills matched
          </div>
          <div className="sample-skills">
            <span>Python</span>
            <span>SQL</span>
            <span>Django</span>
            <span>+ Docker</span>
          </div>
        </>
      ) : slide === 2 ? (
        <>
          <p className="sample-answer">
            How would you test a slow API and verify your fix?
          </p>
          <div className="sample-bars">
            {[0, 1, 2, 3, 4].map((i) => (
              <i key={i} data-filled={i < 2} />
            ))}
          </div>
        </>
      ) : (
        <>
          <p className="sample-answer">
            “I compared query times before and after adding an index.”
          </p>
          <div className="sample-fit">Follow up on test conditions</div>
        </>
      )}
      <div className="sample-bottom">
        <span>
          {
            [
              "Profile details",
              "Role requirements",
              "Question 3 of 5",
              "Evidence reviewed",
            ][slide]
          }
        </span>
        <strong>
          {
            [
              "Ready for review",
              "Verified job",
              "2 answers saved",
              "5 answers",
            ][slide]
          }
        </strong>
      </div>
    </div>
  );
}
function Deck({ slide }: { slide: number }) {
  const reduced = useReducedMotion(),
    dx = useMotionValue(0),
    dy = useMotionValue(0);
  const rotateX = useSpring(dx, { stiffness: 125, damping: 22 }),
    rotateY = useSpring(dy, { stiffness: 125, damping: 22 });
  return (
    <div
      className="deck-stage"
      onPointerMove={(e) => {
        if (reduced || e.pointerType === "touch") return;
        const r = e.currentTarget.getBoundingClientRect();
        dy.set(((e.clientX - r.x) / r.width) * 16 - 8);
        dx.set(6 - ((e.clientY - r.y) / r.height) * 12);
      }}
      onPointerLeave={() => {
        dx.set(0);
        dy.set(0);
      }}
    >
      <div className="deck-orbit" aria-hidden="true">
        <i />
        <i />
        <i />
      </div>
      <motion.div className="sample-deck" style={{ rotateX, rotateY }}>
        <div className="back-card cobalt" />
        <div className="back-card brass" />
        <motion.div
          key={slide}
          className="front-card"
          initial={{ opacity: 0.6, y: 12, rotateZ: 0 }}
          animate={{ opacity: 1, y: 0, rotateZ: 3 }}
          transition={{ duration: 0.4, ease: "easeOut" }}
        >
          <PreviewCard slide={slide} />
        </motion.div>
        <motion.div
          key={"status" + slide}
          className="deck-note"
          initial={{ opacity: 0, y: 9 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.13, duration: 0.35 }}
        >
          <span>
            <BadgeCheck size={19} />
          </span>
          {
            [
              "Resume parsed",
              "Skills compared",
              "Progress saved",
              "Report ready",
            ][slide]
          }
        </motion.div>
      </motion.div>
    </div>
  );
}
export default function Welcome({
  login,
  message,
  demo,
  publicDemo,
  explore,
}: {
  login: (r: Row) => void;
  message: string;
  demo: boolean;
  publicDemo: boolean;
  explore?: (role: number) => void;
}) {
  const [role, setRole] = useState(0),
    [auth, setAuth] = useState<AuthMode | null>(null),
    [scrolled, setScrolled] = useState(false);
  const [slide, setSlide] = useState(0),
    [hero, setHero] = useState(0);
  const galleryRef = useRef<HTMLElement>(null);
  const reduced = useReducedMotion();
  useEffect(() => {
    const scroll = () => setScrolled(scrollY > 18);
    scroll();
    window.addEventListener("scroll", scroll, { passive: true });
    return () => window.removeEventListener("scroll", scroll);
  }, []);
  const choose = (i: number) => {
    setRole(i);
    setHero([0, 3, 1][i]);
  };
  const c = copy[role];
  const open = (mode: AuthMode, i = role) => {
    if (explore) return explore(i);
    choose(i);
    setAuth(mode);
  };
  return (
    <div className="welcome">
      <header className={"welcome-header" + (scrolled ? " solid" : "")}>
        <div className="wrap">
          <a href="#home" aria-label="Recruitment Copilot home">
            <Brand />
          </a>
          <nav aria-label="Workspaces">
            {["Candidates", "Recruiters", "Moderators"].map((label, i) => (
              <button
                aria-pressed={role === i}
                key={label}
                onClick={() => {
                  choose(i);
                  window.scrollTo({
                    top: 0,
                    behavior: reduced ? "instant" : "smooth",
                  });
                }}
              >
                {label}
              </button>
            ))}
          </nav>
          <div className="welcome-actions">
            <button className="sign-link" onClick={() => open("login")}>
              {explore ? "Explore" : "Sign in"}
            </button>
            {publicDemo && explore ? (
              <button className="join" onClick={() => explore(3)}>
                Try resume parsing
              </button>
            ) : explore ? (
              <a
                className="join"
                href="http://127.0.0.1:8501/"
                target="_blank"
                rel="noreferrer"
                title="Requires the desktop launcher on this computer"
              >
                Open local app
              </a>
            ) : (
              <button className="join" onClick={() => open("register")}>
                Create account
                <ArrowUpRight size={16} />
              </button>
            )}
          </div>
        </div>
      </header>
      <div className="hero" id="home">
        <div className="three-backdrop">
          <Scene />
          <svg
            className="wave-fallback"
            viewBox="0 0 1440 610"
            preserveAspectRatio="none"
            aria-hidden="true"
          >
            {Array.from({ length: 23 }, (_, i) => (
              <path
                key={i}
                d={
                  "M-100 " +
                  (445 + i * 5) +
                  " C 340 260,640 " +
                  (785 - i * 6) +
                  ",980 " +
                  (460 + i * 4) +
                  " S1300 320,1570 " +
                  (125 + i * 9)
                }
                fill="none"
                stroke={i < 7 ? "#e2bd77" : "#74a9de"}
                strokeOpacity=".19"
              />
            ))}
          </svg>
        </div>
        <div className="wrap hero-grid">
          <div>
            <motion.div
              key={role}
              initial={{ opacity: 0.3, y: 11 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.38 }}
            >
              <div className="hero-label">
                {demo ? "Demo · " : ""}
                {["Candidate", "Recruiter", "Moderator"][role]} workspace
              </div>
              <h1>
                {c.title} <em>{c.accent}</em>
              </h1>
              <p>{c.sub}</p>
            </motion.div>
            <div className="hero-actions">
              <button className="btn gold" onClick={() => open("login")}>
                {explore
                  ? [
                      "Explore learning plans",
                      "View hiring analytics",
                      "Review applications",
                    ][role]
                  : c.cta}
                <ArrowRight size={19} />
              </button>
              <button
                className="tour-link"
                onClick={() =>
                  galleryRef.current?.scrollIntoView({
                    behavior: reduced ? "instant" : "smooth",
                  })
                }
              >
                Explore features <ArrowDown size={16} />
              </button>
            </div>
            {message && (
              <div className="welcome-msg" role="alert">
                {message}
              </div>
            )}
          </div>
          <div className="preview-area">
            <Deck slide={hero} />
            <div
              className="sample-control"
              role="group"
              aria-label="Sample cards"
            >
              {gallery.map((g, i) => (
                <button
                  key={g.title}
                  aria-label={g.title}
                  aria-pressed={hero === i}
                  onClick={() => setHero(i)}
                >
                  <span />
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
      <motion.section
        className="wrap workspaces"
        initial={{ opacity: 0.75, y: 10 }}
        whileInView={{ opacity: 1, y: 0 }}
        viewport={{ once: true }}
        transition={{ duration: 0.4 }}
      >
        <div className="work-title">
          <h2>Choose your workspace</h2>
          <span>
            {explore
              ? "Explore all three workspaces with fictional records. No account required."
              : "Already registered? Use your existing account."}
          </span>
        </div>
        <div className="role-grid">
          {roles.map(({ key, icon: Icon }, i) => (
            <button
              key={key}
              className={"role-card role-" + i}
              onClick={() => open("login", i)}
            >
              <span className="role-symbol">
                <Icon size={23} strokeWidth={1.8} />
              </span>
              <span className="role-text">
                <b>
                  {
                    [
                      "Candidate",
                      "Institute / company",
                      "Evaluator / moderator",
                    ][i]
                  }
                </b>
                <span>{copy[i].pitch}</span>
              </span>
              <ArrowUpRight size={19} />
            </button>
          ))}
        </div>
      </motion.section>
      <section className="tour" ref={galleryRef} aria-label="Product gallery">
        <motion.div
          className="wrap tour-grid"
          initial={{ opacity: 0.65, y: 15 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, amount: 0.18 }}
          transition={{ duration: 0.45 }}
        >
          <div>
            <div className="eyebrow">Product gallery</div>
            <h2>Inside Recruitment Copilot</h2>
            <div className="gallery-choices">
              {gallery.map(({ title, icon: Icon }, i) => (
                <button
                  key={title}
                  onClick={() => setSlide(i)}
                  aria-pressed={slide === i}
                >
                  <Icon size={18} />
                  {title}
                </button>
              ))}
            </div>
            <div aria-live="polite">
              <h3>{gallery[slide].head}</h3>
              <p>{gallery[slide].text}</p>
            </div>
            <div className="row">
              <button
                className="icon-btn"
                aria-label="Previous example"
                onClick={() => setSlide((slide + 3) % 4)}
              >
                <ChevronLeft />
              </button>
              <span>{slide + 1} / 4</span>
              <button
                className="icon-btn"
                aria-label="Next example"
                onClick={() => setSlide((slide + 1) % 4)}
              >
                <ChevronRight />
              </button>
            </div>
          </div>
          <div className="tour-example">
            <AnimatePresence mode="wait">
              <motion.div
                key={slide}
                initial={{ opacity: 0, x: 8 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: -8 }}
                transition={{ duration: 0.17 }}
              >
                <PreviewCard slide={slide} />
              </motion.div>
            </AnimatePresence>
          </div>
        </motion.div>
      </section>
      <footer>
        <div className="wrap between">
          <Brand />
          <span className="row">
            <ShieldCheck size={17} />
            {demo ? "Demo · Fictional data" : "My project · Local workspace"}
          </span>
        </div>
      </footer>
      {auth && (
        <Auth
          initial={auth}
          roleIndex={role}
          login={login}
          onClose={() => setAuth(null)}
        />
      )}
    </div>
  );
}
