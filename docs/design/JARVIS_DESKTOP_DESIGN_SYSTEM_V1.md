# JARVIS Desktop — Design System V1

Visual direction: dark monochrome "command center" (per JARVICE reference).
Serious intelligent system — not an AI-SaaS dashboard.

## Tokens (`lib/app/theme/`)

### Colors (`AppTheme`)

| Token | Value | Usage |
|---|---|---|
| background | #111111 | app background |
| backgroundSecondary | #171717 | sidebar, context panel |
| surface | #1D1D1D | panels, cards |
| surfaceSecondary | #252525 | elevated surface, hover/selected nav |
| border | #383838 | primary borders |
| borderSecondary / divider | #303030 | hairline separators |
| textPrimary | #F2F2F2 | primary text |
| textSecondary | #A0A0A0 | secondary text |
| textMuted | #707070 | hints, metadata |
| accent | #E5E5E5 | restrained monochrome accent |
| onAccent | #111111 | text on accent fills |
| success | #7BA05B | muted green — status only |
| warning | #C9A227 | muted amber — status only |
| error | #C96A6A | muted red — status only |

### Typography

System font stack; scale via `ThemeData.textTheme`:
display 32/28 → headline 24/20 → title 18/16 → body 16/14 → label 14/12/11.
Section labels: 11px, w600, letterSpacing 0.8, uppercase (`JarvisSectionLabel`).

### Spacing / Radius / Motion / Layout (`design_tokens.dart`)

- `JarvisSpace`: xs 4 · sm 8 · md 12 · lg 16 · xl 24 · xxl 32 (4pt grid)
- `JarvisRadius`: sm 6 · md 8 · lg 12
- `JarvisIconSize`: sm 16 · md 20 · lg 24
- `JarvisMotion`: fast 120ms · normal 200ms — restrained
- `JarvisLayout`: sidebar 248 · context panel 300

## Forbidden

Bright gradients, neon/acid accents, glass panels, heavy shadows,
decorative orbs, gratuitous animation, oversized charts, color noise.
Semantic colors are muted and used for status only.

## Components (`lib/shared/components/`)

- `JarvisPanel` — bordered surface card
- `JarvisSectionLabel` — uppercase group label
- `JarvisNavItem` — sidebar entry (selected/hover/planned states)
- `JarvisStatusDot` — colored dot + label
- `JarvisKeyValue` — label/value row
- `JarvisEmptyState` / `JarvisLoadingView` / `JarvisErrorView`
- `JarvisPlannedPage` — honest "in development" section placeholder
- `JarvisPageFrame` (`page_frame.dart`) — page header + body scaffold

Existing chat widgets (`Composer`, `MessageBubble`) are reused inside the
Assistant section and restyled via theme tokens.
