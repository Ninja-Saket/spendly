# Spendly design system snapshot
 
Snapshot of the project as of Dec 2026. Use it only when you can't read the repo; if `static/css/style.css` differs, the repo wins.
 
## Contents
1. Tokens
2. Existing reusable classes
3. Category mapping
4. Component patterns (stat tile, category bars, expense row, form card, page header, empty state)
 
## 1. Tokens (`:root` in static/css/style.css)
 
```css
--ink: #0f0f0f;        --ink-soft: #2d2d2d;   --ink-muted: #6b6b6b;  --ink-faint: #a0a0a0;
--paper: #f7f6f3;      --paper-warm: #f0ede6; --paper-card: #ffffff;
--accent: #1a472a;     --accent-light: #e8f0eb;   /* deep green: primary / positive */
--accent-2: #c17f24;   --accent-2-light: #fdf3e3; /* amber: secondary highlight */
--danger: #c0392b;     --danger-light: #fdecea;
--border: #e4e1da;     --border-soft: #eeebe4;
--font-display: 'DM Serif Display', Georgia, serif;   /* titles, big numbers */
--font-body: 'DM Sans', system-ui, sans-serif;        /* everything else, 300–600 */
--max-width: 1200px;   --auth-width: 440px;
--radius-sm: 6px;      --radius-md: 12px;     --radius-lg: 20px;
```
 
Extra chart colors already used in the landing mock: `#5b7fa6` (slate blue), `#8b5e83` (plum). The landing hero also scopes a brighter green `#3f9a6e`. Breakpoints: 900px (collapse grids), 600px (tighten padding, hide non-CTA nav links). Navbar height 60px, sticky, `--paper` background.
 
## 2. Existing reusable classes
 
| Class | Use |
|---|---|
| `.btn-primary` | Primary action: ink background, turns `--accent` on hover |
| `.btn-ghost` | Secondary action: transparent with a `--border` outline |
| `.btn-submit` | Full-width form submit |
| `.form-group` + `label` + `.form-input` | Form fields: paper input, green focus border |
| `.auth-card` | White bordered card, 2rem padding, `--radius-md` |
| `.auth-error` / `.auth-success` | Flash/alert boxes |
| `.feature-card` | Bordered white card used on marketing sections |
| `.hero-badge` | Pill label: accent-light background, uppercase |
 
## 3. Category mapping
 
`database/db.py` → `CATEGORIES = ("Food", "Transport", "Bills", "Health", "Entertainment", "Shopping", "Other")`
 
| Category | Icon (macro name) | Color |
|---|---|---|
| Food | `utensils` | `--accent` #1a472a |
| Transport | `car` | #5b7fa6 |
| Bills | `zap` | `--accent-2` #c17f24 |
| Health | `heart` | #b5525c |
| Entertainment | `film` | #8b5e83 |
| Shopping | `shopping-bag` | #3f9a6e |
| Other | `more-horizontal` | `--ink-muted` |
 
Show category as a 32–36px rounded-square chip: a tinted background (the color at ~12% opacity, or a `-light` token) with the icon in the full color.
 
## 4. Component patterns
 
### Page header
```html
<header class="page-head">
  <div>
    <h1 class="page-title">Expenses</h1>
    <p class="page-sub">December 2026 · 34 transactions</p>
  </div>
  <a href="{{ url_for('add_expense') }}" class="btn-primary">{{ icon("plus", 16) }} Add expense</a>
</header>
```
Title in `--font-display` at ~2rem; subtitle 0.9rem `--ink-muted`; flex with space-between, wraps on mobile. Section padding `3rem 2rem`, container `max-width: var(--max-width); margin: 0 auto`.
 
### Stat tile
White card, 1.5rem padding. Small muted label (0.8rem, uppercase, 0.06em tracking), value in `--font-display` 1.75–2rem, an optional meta line (0.8rem) in `--accent` for good news or `--ink-muted` for neutral. Put 3 or 4 in a CSS grid (`repeat(auto-fit, minmax(220px, 1fr))`, gap 1.5rem).
 
### Category breakdown bars
The grid row is `label | track | amount`, with `grid-template-columns: 96px 1fr 80px` and gap 0.75rem. The track is 6–8px high, `--border-soft`, radius 999px. The fill uses the category color, with its width set inline from data (`style="width: {{ pct }}%"`).
 
### Expense row (list)
Flex row with 1rem gap and 1rem 1.5rem padding, separated by a `--border-soft` bottom border inside a card. The row runs: category chip, then description (500 weight, truncates with ellipsis) over category and date (0.8rem muted), then the amount on the right (600 weight, tabular-nums), then icon-only edit and delete actions (`.icon-btn`, 32px, ghost, visible on hover/focus on desktop and always on touch). On mobile, keep the chip, text and amount and move the actions to a second line or a `⋯` menu.
 
### Form card
`.auth-card`-style container (max-width ~520px for single-entry forms). Fields use `.form-group` / `.form-input`. Put the amount first with a ₹ prefix inside the input wrapper. Category is a `<select>` or a radio-chip group built from `CATEGORIES`, and date is `<input type="date">` defaulting to today. Actions go at the bottom right: `.btn-ghost` Cancel and `.btn-primary` Save.
 
### Empty state
Centered inside the card with 3rem padding: a 40px icon in `--ink-faint` (e.g. `inbox` or `receipt`), a one-line title in `--font-display`, one muted sentence, and the primary action.
 
### Formatting money in Jinja
`₹{{ "{:,.2f}".format(amount) }}`. Drop decimals in big summary numbers: `₹{{ "{:,.0f}".format(total) }}`.
 