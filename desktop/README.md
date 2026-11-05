# SortWise Desktop shell

This Electron wrapper provides a native folder picker and a desktop window. It does not bypass the backend's allowed-root safety boundary.

```bash
cd desktop
npm install
npm run dev
```
Run the FastAPI service separately (see `../backend/README.md`). For a packaged production build, add an electron-builder/electron-forge pipeline and configure signing for your OS.
