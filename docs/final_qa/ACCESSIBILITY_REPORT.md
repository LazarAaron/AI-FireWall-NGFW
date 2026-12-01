# Aurora Command — Accessibility Report (`Phase 3D.6`)

## Target Standard
WCAG 2.2 Level AA (`wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa`, `wcag22aa`).

## Automated Audit (`axe-core` in Headless Chrome at `1440x900`)
- **Issue Found & Fixed During Audit:** `#csv-upload-input` in `PolicyAuditorPage.jsx` lacked an explicit label (`axe` rule `label`, critical). Added `aria-label="Upload UCI firewall CSV file"` and re-ran `axe-core` to confirm resolution.
- **Final `axe-core` Results (0 violations across all 6 pages):**
  - `/` (Overview): `0` violations, `20` passes
  - `/live-monitor`: `0` violations, `25` passes
  - `/investigation`: `0` violations, `24` passes
  - `/manual-tester`: `0` violations, `24` passes
  - `/policy-auditor`: `0` violations, `24` passes
  - `/model-analytics`: `0` violations, `29` passes

## Structural & Keyboard Enhancements Applied
- **Focus Trapping & Restoration:** Added `Tab` / `Shift+Tab` focus trapping, `Escape` closing, and focus restoration to the triggering control in both `IncidentDetailDrawer.jsx` and the mobile navigation drawer in `Layout.jsx`.
- **Landmarks & Live Regions:** Skip-to-content link (`#main-content`), semantic `<nav>`, `<main>`, `<table>` with `<caption>` and `scope="col"`, and `aria-live="polite"` / `role="alert"` status announcements.
- **Reduced Motion:** Global `@media (prefers-reduced-motion: reduce)` rule in `frontend/src/index.css` and `isAnimationActive={false}` on live Recharts bar charts.

## Remaining Manual Checks
Automated `axe-core` does not prove full WCAG 2.2 AA compliance; manual screen-reader walkthroughs (NVDA/VoiceOver) and 200% browser zoom checks remain recommended for final grading.
