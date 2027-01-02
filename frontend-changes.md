# Front-end changes

## Theme toggle button

A round sun/moon button in the top-right corner switches between the existing dark theme and a new light theme. Dark remains the default. The choice is saved in `localStorage` under `theme`.

### `frontend/index.html`

- Added the `#themeToggle` button with inline SVG icons, in the same style as the send icon.
- Added a small script in `<head>` that applies a saved light theme before the first paint, so the page doesn't flash dark.
- Raised the `style.css` and `script.js` version numbers so browsers load the new files.

### `frontend/script.js`

- `toggleTheme()` switches `data-theme` on the `<html>` element and saves the choice.
- `updateThemeToggleLabel()` keeps the button's accessible name and tooltip in line with what a click does.

### `frontend/style.css`

- Added a light palette, `:root[data-theme="light"]`, that overrides the existing color variables: light backgrounds and surfaces, dark text, and a darker primary blue (`#1d4ed8`) for contrast.
- Moved hard-coded colors for links, code backgrounds, the welcome shadow, and error and success messages into variables, so they can differ per theme.
- Fixed the blockquote border, which used an undefined variable (`--primary`) and so never showed.
- Added the `.theme-toggle` styles. The icons rotate and fade into each other, and the large surfaces fade between themes.
- At widths of 1280px and below, the chat area has extra space at the top so messages don't scroll under the button.

### Accessibility

- It is a native `<button>`, so Tab, Enter and Space work, and it has a visible focus outline.
- The label names the action, for example "Switch to light theme". The icons are hidden from screen readers.
- The theme transitions are turned off when the user prefers reduced motion.

### Verification

Checked in a browser with mocked API responses: mouse and keyboard toggling, labels, focus outline, persistence after a reload, reduced motion, and no overlap with the chat column at widths from 375px to 1440px.

Measured the text contrast of the visible elements in both themes. In the light theme, all of it meets WCAG AA (at least 4.5:1); the lowest is 5.4:1. The dark theme's colors are unchanged, and its course count is below AA at 3.45:1.
