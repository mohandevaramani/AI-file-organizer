# Production hardening checklist

- [ ] Connect `src/services/http.ts` to all React view actions and remove mock fallbacks deliberately.
- [ ] Add a user-granted directory selection flow and persist consent per folder.
- [ ] Add PDF/Office text extraction and image OCR behind file-size/time limits.
- [ ] Add an explicit LLM consent screen, local Ollama adapter, prompt-injection defenses, strict JSON schema validation and folder allow-list.
- [ ] Add durable transactional journal with crash recovery and collision-safe undo.
- [ ] Add file watcher with debounce, pause controls, ignored folders and battery/resource limits.
- [ ] Add duplicate review with hashes and never auto-delete.
- [ ] Add malware scanning and archive-bomb protections before opening/extracting content.
- [ ] Add unit/integration tests for symlinks, junctions, permission errors, collisions, large files and partial failures.
- [ ] Package Electron with signed installers, auto-update policy, CSP, dependency audit and OS-specific permissions.
- [ ] Add accessibility testing, keyboard navigation and screen-reader labels.
