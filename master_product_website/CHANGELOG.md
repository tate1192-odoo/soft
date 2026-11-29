# Changelog — master_product_website

## 19.0.1.2.0 (2026-11-29)

### Cleanup
- Removed the unused `website_catalog` product-template field and its backend view.

## 19.0.1.1.0 (2026-06-19)

### Cleanup
- Removed unused `static/src/scss/price.css` (hacky CSS hiding price/availability — never loaded).
- Removed empty static folders (`img/`, `xls/`, `src/js/`, `src/xml/`, `src/scss/`, `src/`).
- Replaced Bootstrap-4 `text-left` with Bootstrap-5 `text-start` (4 places).
- Removed redundant `active="True"` on the inherited template.
- Improved `summary` and added `description` in manifest.

### Features
- **Machine-only visibility**: feature cards now only render when
  `product.product_kind == 'machine'`. Other product kinds (part, opt,
  service, consu) no longer show the cards.
- New `master_product_features` SCSS bundle:
  - Neutralizes legacy inline `<font color>` / `<font background>` styles
    copied from the old rich-text editor (so cards use the theme palette).
  - Resets `.o_small-fs` to inherit card body sizing.
  - Normalizes spacing between legacy `<div>` lines inside Html fields.
  - Forces the `t-field` span to `display: block` for proper nested layout.

### Styling
- Redesigned product page cards:
  - `bg-primary text-white` header (follows theme primary color).
  - `rounded-4 shadow` body, `bg-light` content area.
  - Bold heading with icon (`fa-list-check` / `fa-gauge-high`).
  - `feature-content` wrapper for consistent content rendering.
  - Empty-state message styled with `text-muted fst-italic`.

### Manifest
- Added `assets` block (`web.assets_frontend` → SCSS bundle).
- Bumped version to `19.0.1.1.0`.

## 19.0.1.0.0 (initial v19 port)

- Original module ported to v19.
