# Frontend Changes — Dark / Light Theme Toggle

Added a theme toggle button that lets users switch between the existing dark
theme and a new light theme. The choice is persisted across page loads.

## Files changed

### `frontend/index.html`
- Added a fixed-position **theme toggle button** (`#themeToggle`) in the
  top-right of the viewport, before `.container`.
  - Icon-based: an inline **sun** SVG (shown in dark theme) and **moon** SVG
    (shown in light theme). Only the relevant icon is visible; the other is
    faded/rotated out via CSS.
  - Accessible: native `<button>` with `aria-label` and `title`; the SVGs are
    marked `aria-hidden="true"`.
- Bumped cache-busting query strings `style.css?v=13` → `?v=14` and
  `script.js?v=13` → `?v=14`.

### `frontend/style.css`
- **Theming refactor:** the CSS custom properties are now scoped to
  `:root, :root[data-theme="dark"]` (dark stays the default) and a new
  `:root[data-theme="light"]` block provides the **light theme** palette:
  - Light background (`#ffffff`) and surfaces (`#f1f5f9` / `#e2e8f0`).
  - Dark text (`#0f172a` primary, `#475569` secondary) for strong contrast.
  - Adjusted border (`#cbd5e1`), assistant-message, welcome, shadow and
    focus-ring values.
  - New `--code-bg` variable so inline/code blocks read well in both themes.
- Replaced hardcoded `rgba(0,0,0,0.2)` code backgrounds with `var(--code-bg)`.
- Added a **smooth 0.3s transition** on background/color/border for the main
  layout surfaces so theme switches animate rather than snap.
- Added **`.theme-toggle`** styling: circular 44px button, surface background,
  border, shadow, hover lift, and `:focus-visible` focus ring for keyboard
  users. Sun/moon icons cross-fade and rotate when the theme changes.

### `frontend/script.js`
- `initTheme()` runs immediately on load, reading `localStorage.theme`
  (defaulting to `dark`) and setting `data-theme` on `<html>` to avoid a flash.
- `toggleTheme()` flips between `light`/`dark`, updates the `data-theme`
  attribute, and persists the choice to `localStorage`.
- Wired the toggle button's `click` to `toggleTheme()` in
  `setupEventListeners()`. Because it is a native `<button>`, Enter/Space
  already activate it, so it is keyboard-navigable without extra handlers.

## Behaviour
- Default theme: **dark** (unchanged original look).
- Clicking the toggle (or focusing it and pressing Enter/Space) switches themes
  with a smooth transition and swaps the sun/moon icon.
- The selected theme is remembered across reloads and new sessions.
- `data-theme` is applied to the `<html>` element (`document.documentElement`),
  driving all colors through CSS custom properties.
