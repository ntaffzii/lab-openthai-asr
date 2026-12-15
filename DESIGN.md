---
tokens:
  colors:
    light:
      background: "#f6f5f2"
      surface: "#fbfaf8"
      surface-muted: "#ecebe7"
      text-primary: "#1c1c1f"
      text-secondary: "#4b4b53"
      text-muted: "#62626b"
      border: "#d9d8d3"
      accent: "#0e7490"
      accent-hover: "#155e75"
      accent-soft: "#e3f1f4"
      playing-bg: "#ebf3f5"
      success: "#15803d"
      warning: "#a16207"
      error: "#b91c1c"
      diff-sub: "#b45309"
      diff-del: "#b91c1c"
      diff-ins: "#1d4ed8"
    dark:
      background: "#161618"
      surface: "#1d1d20"
      surface-muted: "#26262a"
      text-primary: "#e8e8ea"
      text-secondary: "#b4b4bb"
      text-muted: "#9a9aa3"
      border: "#34343a"
      accent: "#4cc3d9"
      accent-hover: "#79d3e4"
      accent-soft: "#1b2f35"
      playing-bg: "#212b2e"
      success: "#4ade80"
      warning: "#facc15"
      error: "#f87171"
      diff-sub: "#fb923c"
      diff-del: "#f87171"
      diff-ins: "#7aa7ff"
    model:   # Okabe-Ito based; chart/chip accents only, always paired with a text label
      openthai: "#0072b2"
      typhoon-edge: "#d55e00"
      whisper-turbo: "#009e73"
      whisper-large: "#cc79a7"
      whisper-isan: "#e69f00"
      typhoon-api: "#56b4e9"
  typography:
    font-sans: "'IBM Plex Sans Thai', 'Noto Sans Thai', system-ui, sans-serif"
    font-mono: "'IBM Plex Mono', 'Cascadia Mono', monospace"
    base-size: "16px"
    reading-size: "18px"       # transcript text; user can switch 16 / 18 / 21
    line-height-ui: "1.5"
    line-height-thai: "1.85"   # tone marks and above/below vowels must never collide
    numeric: "tabular-nums"
  spacing:
    xs: "4px"
    sm: "8px"
    md: "16px"
    lg: "24px"
    xl: "40px"
  measure:
    reading-column: "42em"
    compare-column-min: "28em"
  radii:
    sm: "4px"
    md: "8px"
  breakpoints:
    mobile: "0px"
    tablet: "768px"
    desktop: "1024px"
    wide: "1440px"
  z-index:
    sticky-player: 20
    dropdown: 30
    dialog: 40
    toast: 50
---

# Design Specification — lab-openthai-asr

> **Hard Rule — NO Emoji in UI-facing files or components.**
> Use Lucide icons by name and text labels. Never encode meaning (model, diff type, state) by colour alone.

## Design Rationale

- **Tone:** a measuring instrument for one expert user. Calm, dense-enough, neutral warm-grey surfaces, one accent (`accent`) for primary actions and the "measured by us" series. No landing page; the app opens on the transcribe screen.
- **Reading first:** the viewer and compare screens are read for long sessions. Single column, 42em measure (about 60–70 Thai characters), 18 px text, `line-height-thai` 1.85, `lang="th"`, no inserted spaces between Thai words, background not pure white, text contrast target >= 7:1, secondary >= 4.5:1.
- **Signature elements:** (1) waveform with cut-point ticks aligned to the transcript pieces; (2) proof-reader diff marks: substitution = underline + `diff-sub`, deletion = strikethrough marker + `diff-del`, insertion = double underline + `diff-ins` (shape differs, not only colour).
- **Model identity:** each model has a fixed colour from `model.*` used only for chart series and a small chip next to its text name.
- **Avoid:** purple gradients, glows, glass, emoji, cards inside cards, hero blocks, looping animation, uppercase letter-spaced labels, decorative blobs.

## Component Standards

- **Library:** Basecoat (shadcn/ui in plain HTML + Tailwind v4), vendored and version-pinned; native `<dialog>` / `<details>` before adding anything else. Do not mix a second primitive library in the same surface.
- **Icons (Lucide, by name):** `Upload`, `Mic`, `Square`, `Play`, `Pause`, `SkipBack`, `SkipForward`, `Search`, `Pencil`, `Check`, `X`, `Trash2`, `Download`, `Copy`, `GitCompare`, `Clock`, `Loader2`, `AlertTriangle`, `CircleCheck`, `CircleX`, `Cloud`, `HardDrive`, `Languages`, `Gauge`, `ChevronDown`, `ListChecks`.
- **Buttons / inputs:** visible `:focus-visible` ring (2 px `accent`, 2 px offset), distinct default/hover/focus/disabled/error states, targets >= 44 px on touch, no placeholder-only labels.
- **Time stamps:** `font-mono`, `text-muted`, tabular figures, clickable (`button`), `aria-label` "jump to 00:12:05".
- **Transcript text:** per-word `<span>` placed adjacent (no whitespace nodes between Thai words); playing sentence = `playing-bg`; playing word = underline only (no colour flash); low-confidence words (optional toggle, off by default) = dotted underline.
- **Status:** queued `Clock`, running `Loader2` (spin only while visible; static under reduced motion), done `CircleCheck`, error `CircleX`, cloud model `Cloud` + text "audio leaves this machine". Each icon always has a text label.
- **Charts (Chart.js):** read colours from CSS variables; every series labelled directly or in an adjacent legend with text; tabular data available below each chart.
- **Dialogs:** native `<dialog>`, focus trapped, Esc closes, focus restored to opener; destructive actions state what is deleted and that it cannot be undone.

## Accessibility (a11y)

- WCAG 2.1 AA minimum (>= 4.5:1 text, >= 3:1 UI); reading text targets >= 7:1.
- Everything operable by keyboard: Tab order follows reading order; player shortcuts Space (play/pause), J/L (-5/+5 s), Up/Down (previous/next sentence) are disabled while a text field is focused and documented in tooltips only.
- `prefers-reduced-motion`: no smooth scroll, no spinner rotation, jump instead of animate.
- Live regions: job progress and errors use `aria-live="polite"` / `role="alert"`; progress bars expose `aria-valuenow`.
- Light and dark themes both pass the contrast targets; theme follows `prefers-color-scheme` with a manual override stored in `localStorage`.
- Thai: set `lang="th"` on transcript regions, never `word-break: break-all`, allow browser Thai line-breaking.
