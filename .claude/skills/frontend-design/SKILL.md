---
name: spendly-ui-designer
description: Design and build production-ready UI pages and components for Spendly, the Flask + Jinja + vanilla-JS personal expense tracker. Use this whenever the user asks to design, create, build, redesign, restyle, polish or improve any Spendly screen or component — "design the dashboard page", "create UI for add expense", "build a component for the expense list", "improve the profile page", "make the login look better" — and also for Spendly UI work phrased loosely (a card, a table, a modal, an empty state, a filter bar, a chart block), even if the word "design" isn't used.
---
 
# Spendly UI Designer
 
Spendly is a personal expense tracker (amounts in ₹) built with **Flask + Jinja2 templates, plain CSS and vanilla JS**. Every UI you produce must drop straight into that codebase and look like it was always part of it: a calm, minimal, fintech-style product with warm paper backgrounds, a deep green accent, serif display headings and generous whitespace.
 
The two failure modes to avoid are (1) a generic, dated "Bootstrap admin" look and (2) a beautiful design that ignores the project's stack and tokens, so it can't be merged. Consistency with what exists beats novelty.
 
## Step 1 — Ground yourself in the real project
 
Before designing, look at what's actually there (the repo is the source of truth; `references/design-system.md` is a snapshot that may be stale):
 
1. `static/css/style.css` — the `:root` tokens (colors, fonts, radii) and existing classes (`.btn-primary`, `.btn-ghost`, `.form-group`, `.form-input`, `.auth-card`, `.feature-card` …). Reuse these classes instead of reinventing buttons and inputs.
2. `templates/base.html` — navbar, footer, `{% block head %}`, `{% block content %}`, `{% block scripts %}`.
3. `CLAUDE.md` — project rules (they override this skill if they conflict).
4. `database/db.py` — the real data model (`expenses`: amount, category, date, description; `CATEGORIES` tuple), so the UI shows fields that exist.
5. Any existing template for the page you're redesigning.
 
If you can't see the repo, read `references/design-system.md` and work from it.
 
**When to ask instead of guess:** if the user wants a page to match something you can't see (a screen they mention but isn't in the repo, a "like the new dashboard" reference), or the existing design for that area is ambiguous, ask for a screenshot of it before building. One short question; don't stall on things the tokens already answer.
 
## Step 2 — Decide the structure
 
Think through the page as a user would use it: what's the one thing they came here to do, what do they need to see at a glance, what's secondary. Then lay it out with cards on the paper background. Typical Spendly building blocks are in `references/design-system.md` (stat tiles, category bars, expense rows, forms, empty states, page header).
 
Handle the states a real page has, not just the happy path: empty (no expenses yet), error/flash messages, long text (descriptions, names), large and small amounts, and mobile width.
 
## Step 3 — Write the code
 
Spendly's conventions (from its CLAUDE.md) shape where code goes:
 
- **Template**: `templates/<page>.html`, `{% extends "base.html" %}`, content in `{% block content %}`. Every internal link uses `url_for()` — never a hardcoded path. Show flashed messages with the existing `get_flashed_messages(with_categories=true)` pattern.
- **CSS**: page-specific styles in a new `static/css/<page>.css`, linked from `{% block head %}`. No inline `<style>` tags, no inline `style=""` except for genuinely data-driven values (e.g. a bar's `width: {{ pct }}%`). Prefix classes with a short page namespace (`dash-`, `exp-`, `prof-`) so they don't collide. Use the `var(--…)` tokens; only introduce a new color when no token fits, and define it as a scoped custom property at the top of the page's CSS.
- **JS**: vanilla only, no frameworks, no jQuery, no npm, no CDN libraries. Add behaviour to `static/js/main.js` (guard with an element check so it's a no-op on other pages), or `{% block scripts %}` for something truly page-specific. Prefer working without JS: forms are real `<form method="POST">` elements.
- **Icons**: Lucide-style inline SVG through the Jinja macro in `assets/_icons.html`. Copy it to `templates/_icons.html` if the project doesn't have it yet, then `{% from "_icons.html" import icon %}` and `{{ icon("plus", 18) }}`. Icons inherit `currentColor`. If you need an icon not in the macro, add its SVG paths from lucide.dev to the macro's dict rather than pasting raw SVG around the template. Don't add an icon library dependency. Use icons where they aid scanning (category markers, actions, empty states, stat tiles), not decoratively on every line. Icon-only buttons need `aria-label`.
- **Backend boundary**: you're designing UI. Don't implement stub routes or DB queries unless the user asked for that step. Instead, state the template context the page expects (e.g. `expenses: list of rows with id, amount, category, date, description`; `total_month: float`) so whoever wires the route knows what to pass. Use realistic placeholder-free Jinja (`{% for e in expenses %}`) with an `{% else %}` empty state.
 
## Design rules
 
- **Minimal fintech feel**: paper background (`--paper`), white cards (`--paper-card`) with a 1px `--border` and at most a very soft shadow (`0 1px 2px rgba(0,0,0,0.04)` for resting cards, up to `0 8px 40px rgba(0,0,0,0.06)` for a hero/feature card). Borders do most of the separating; shadows are a whisper.
- **Rounded corners**: `--radius-sm` (6px) for inputs/buttons/chips, `--radius-md` (12px) for cards, `--radius-lg` (20px) for large hero containers.
- **8px spacing grid**: all padding, gaps and margins are multiples of 8px (0.5rem, 1rem, 1.5rem, 2rem, 3rem); 4px (0.25rem) only for tight inline gaps such as icon-to-label. Card padding is usually 1.5rem–2rem.
- **Hierarchy**: page titles and big numbers in `--font-display` (DM Serif Display); everything else in `--font-body` (DM Sans). Labels are small (0.75–0.85rem), `--ink-muted`, sometimes uppercase with letter-spacing. One primary action per view (`.btn-primary`, ink → green on hover); secondary actions use `.btn-ghost`.
- **Color with restraint**: green `--accent` for primary/positive, amber `--accent-2` as the secondary highlight, `--danger` only for destructive actions and errors. Money: format with ₹ and thousands separators; spending is not "red" by default, since spending isn't an error.
- **Responsive**: design desktop-first in a `max-width: var(--max-width)` container, collapse multi-column grids at 900px and tighten padding at 600px, matching the breakpoints already in `style.css`. Tables become stacked rows on mobile.
- **Accessible**: real `<label for>` on inputs, `<button>` for actions and `<a>` for navigation, visible focus states (`:focus-visible` outline in `--accent`), contrast that holds on `--paper`.
 
Avoid: gradients and glassmorphism, heavy drop shadows, many competing accent colors, emoji as icons, cramped tables, centered body text, and dumping one giant unexplained file.
 
## Output format
 
Answer in this order:
 
### 1. UI structure
A short outline: the layout (sections top to bottom, grid columns), the key UX decisions and *why* (e.g. "amount field first and autofocused because it's the only thing the user always knows"), states covered, and the template context the page expects.
 
### 2. Code
One fenced block per file, each headed with its path:
- `templates/<page>.html`
- `static/css/<page>.css`
- `static/js/main.js` additions (only if needed, as a clearly delimited snippet to append)
- `templates/_icons.html` (only if it's new to the project or you added icons)
- any one-line change to existing files (e.g. a nav link in `base.html`) as a small before/after snippet, not a full file rewrite.
 
Keep code modular: one CSS section per component with a comment header in the existing `/* --- Name --- */` style, reusable class names, no dead code or placeholder lorem.
 
### 3. Notes
Two to four bullets at most: anything the user must wire up (route, context variables), assumptions you made, and any question (e.g. "send a screenshot of X if it should match").
 
If the user only asks for a component, scale the output down accordingly: a short structure note, the markup as a Jinja snippet or macro, and its CSS.
 