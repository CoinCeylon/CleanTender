# Apex — 3D homepage enhancement

Apply this small frontend patch over an existing Apex installation. It does not replace the API, authentication, procurement rules, database, wallets, or blockchain files.

## Install on Windows

1. Stop the frontend. Back up your modified homepage and root layout if you customized them.
2. Extract the archive into `D:\Workspace\CleanTender` (replace matching files).
3. In PowerShell:

```powershell
cd D:\Workspace\CleanTender\frontend
npm install --save-exact three@0.180.0
npm install --save-dev --save-exact @types/three@0.180.0
npm run build
node --test tests/*.test.cjs
npm run dev
```

These npm commands are required; the patch intentionally does not replace your existing `package.json` or `package-lock.json`, because the registry was unavailable during patch creation. The commands update both manifests locally. Commit both together with the patch if using Git/CI. Install development dependencies before running a production build. The normal launcher remains compatible after installation.

## Design

The editorial homepage keeps the original SVG in its markup. When the viewport is at least 900 CSS pixels wide, reduced motion is off, and WebGL initializes successfully, a lazily imported Three.js scene replaces the decorative SVG visually. The scene shows three beveled ledger panels, a shield/check, orbiting geometry and particles, with a restrained floating motion and pointer parallax. The hero is intentionally dark in both appearance modes, matching the existing Apex design. The artwork is decorative and does not represent live transaction data. No third-party assets or CDN requests are used. The live marketplace and links are unchanged.

A pause/resume button appears after the first rendered frame. Rendering is suspended when the scene is outside the viewport or the document is hidden. The canvas is resized with its container; device pixel ratio is capped. Geometry, materials, renderer, event listeners and observers are released on unmount. Initialization failure and WebGL context loss return to the original SVG.

Customize scene colors, geometry layer positions and the desktop threshold in `frontend/content/ledgerScene.ts`. Change its background, positioning and pause button in `frontend/app/ledger-3d.css`. If changing the width threshold, keep the CSS media query aligned with the config.

To disable the 3D artwork for the demo, add the following to the environment used by your frontend build/start:

```env
NEXT_PUBLIC_ENABLE_3D=false
```

Restart development or rebuild production after changing this public variable. The dependencies still need to be installed because the scene is part of the build.

## Acceptance checks before the hackathon

- Run the production build. Run the homepage in a hardware-accelerated desktop browser and confirm the artwork is visible, buttons work, and the scene is not clipped.
- Switch light/dark/system appearance and verify the text and canvas remain legible.
- Move the mouse across the hero, pause and resume, and navigate to another route and back.
- Scroll the canvas out of view and switch browser tabs. Confirm no continuing animation while hidden.
- Resize below 900 pixels and test the OS reduced-motion preference. Confirm the SVG remains, the pause button is hidden, and no horizontal overflow appears.
- Test WebGL disabled and/or set `NEXT_PUBLIC_ENABLE_3D=false`; the homepage must remain usable with the original artwork.
- Run your normal demo workflow unchanged. No migration or blockchain restart is required.

## Verification performed

20 frontend Node regression tests passed (17 existing and three new camera/config and source-level integration checks). Five modified/new TypeScript files transpiled without syntax errors. The checks do not execute WebGL. The npm registry could not be reached (DNS failure), so Three.js could not be installed here, and actual rendering, full type checking, Next.js build and browser acceptance are unverified. Use the steps above before relying on the enhancement in the hackathon.

References: https://threejs.org/manual/pages/installation.html and https://threejs.org/docs/pages/WebGLRenderer.html
