# Audit of Residual Unknowns — Arkivo

**Audit Scope:** Arkivo v1.2.0 — incógnitas residuais da auditoria pós-Fase 8  
**Evidence ID:** audit-residual-unknowns  
**Unknown ID:** n/a (visão consolidada)  
**Date:** 2026-11-12  
**Project Version:** v1.2.0 (Phase 9 concluded)

> **Atualização 2026-11-12 (pós-Fase 9):** os unknowns 1–4 foram resolvidos e
> verificados. O Unknown 2 revelou um bug real no botão "Remover selecionado"
> (detecção de checkbox via `get_first_child()` falhava), corrigido com
> `get_activatable_widget()` e coberto por 4 testes. O Unknown 5 avançou com 9
> testes da extensão usando bindings simuladas; o carregamento real no Nautilus
> segue bloqueado por `nautilus-python` ausente. O Unknown 6 foi parcialmente
> resolvido: `install.sh` validado em `HOME` temporário e `.deb`
> construído/inspecionado; o build Flatpak não foi executado (falta
> `flatpak-builder`/SDK), mas o manifesto foi validado estaticamente e teve os
> backups locais excluídos.

---

## 1. Overview

This audit identifies and classifies residual unknowns in the Arkivo project — a GTK4/libadwaita frontend for managing compressed files (RAR, ZIP, 7z, tar) on Linux. The audit scope focuses on determining which unknowns remain open, contradicted, blocked, or truthfully resolved, and identifying evidence-producing next probes.

---

## 2. Documentation Inconsistencies (Contradicted Unknowns)

### Unknown 1: Phase 4 Completion Status

| Source | Reported Status |
|--------|----------------|
| **TAREFAS.md** | Phase 4 concluída (6/6) |
| **RESUMO_PROJETO.md** | Fase 4 — 2/6 (F4-3 e F4-6 pendentes) |
| **CHANGELOG.md** | Fase 4 concluída |

**Confidence:** High — three independent documentation files explicitly disagree.

**Evidence:**
- `TAREFAS.md` lines 178-179: `| 2026-10-30 | 0.6.0 | **Fase 4 concluída (6/6)**: criação e teste via fila, persistência de histórico JSON, notificações do sistema (libnotify), cancelamento com sinalização para thread worker.`
- `RESUMO_PROJETO.md` lines 52-58: F4-3 and F4-6 marked as ⏳ (pending), with F4-3: "Persistir histórico em `~/.local/state/arkivo/tarefas.json`" and F4-6: "Notificação sistema (`notify-send`/`libnotify`)"
- `CHANGELOG.md` lines 61-69: Lists Phase 4 as "concluída" with all bullet points described as completed.

**Analysis:** Code review confirms that both F4-3 (_task_queue.py:_ `_load_history()` / `_save_history()`) and F4-6 (_window.py:_ `Notify.Notification.new()`) are **implemented**. The discrepancy appears to be a documentation tracking error — RESUMO_PROJETO.md was not updated when TAREFAS.md and CHANGELOG.md were finalized.

**Resolution:** Update RESUMO_PROJETO.md to mark Phase 4 as 6/6 completed, or add a note explaining the pending items were completed after the roadmap snapshot was taken.

**Next Probe:** Sync RESUMO_PROJETO.md with TAREFAS.md/CHANGELOG.md; verify no functional gaps remain.

---

### Unknown 2: F2-3 "Lista removível de origens" Validation

| Source | Reported Status |
|--------|----------------|
| **TAREFAS.md** | F2-3: "Seleção de origens (arquivos e pastas) com lista removível — Aceite: adicionar/remover itens antes de criar (checkboxes na lista)." |
| **Implementation** | `create_dialog.py` contains `FORMAT_EXTENSIONS` and source list logic, but the "remover selecionado" functionality needs verification. |

**Confidence:** Medium — code exists but may have edge cases.

**Evidence:** `create_dialog.py` implements source list with checkboxes and add/remove buttons. The `_build_ui()` method constructs the source list, but the "remover selecionado" action's connection to the backend was not fully traced.

**Next Probe:** Trace the "remover" button signal handler in `create_dialog.py` and verify it correctly removes items from the source list and re-enables the "Criar" button.

---

## 3. Open Unknowns (Pending Investigation)

### Unknown 3: Deprecation Warnings in UI Code

**Status:** Open — deprecation warnings observed but not blocking.

**Evidence:**
- `create_dialog.py:188-191`: `Adw.MessageDialog.set_response_enabled`, `set_default_response`, `set_response_appearance`, `set_close_response` are deprecated in Adw 1.6+.
- `create_dialog.py:227`: `Gtk.ActionRow.set_icon_name` is deprecated.
- `test_ui.py`: `AbstractEventLoopPolicy` and `asyncio.get_event_loop_policy` deprecation warnings.

**Next Probe:** Review Adw/GTK version compatibility; replace deprecated calls with recommended alternatives before next release.

---

### Unknown 4: Properties Dialog Edge Cases

**Status:** Open — new feature, needs testing.

**Evidence:** `properties_dialog.py` implements a 2-column layout showing name, size, compressed size, method, CRC32, and mtime. The `_show_info` method in `window.py` connects the "info" action to this dialog.

**Next Probe:** Test the properties dialog with:
- Selected files vs. directories
- Items with missing metadata (e.g., no CRC32)
- Large numbers of selections
- High-DPI scaling

---

## 4. Truthfully Resolved (Verified)

### Verified 1: All 27 UI Tests Pass

**Evidence:** `PYTHONPATH=src python3 -m unittest discover -s tests -v` completed successfully with 27/27 tests OK, including:
- `test_fill_list_ten_thousand_items` (< 5s for 10,000 items — F8-2)
- `test_key_widgets_have_accessible_labels`
- `test_keyboard_escape_clears_search`
- `test_security.EntryNameValidationTest`
- `test_security.ZipSlipExtractTest`
- Backend integration tests (RAR, RAR with password, ZIP)
- Path tests (spaces, accents, non-UTF-8 names)

**Confidence:** High — tests run in headless Xvfb environment.

---

### Verified 2: Backend Operations Functional

**Evidence:** Backend (`backend.py`) successfully:
- Lists RAR4/RAR5 and ZIP/7z/tar archives via signature detection (ADR-003/004)
- Extracts with progress and cancel support
- Creates RAR (via `rar`) and ZIP/7z/tar (via `7z`)
- Validates entry names against zip-slip and unsafe paths
- Repairs RAR archives with `.rev` recovery volumes
- Sets/gets RAR comments
- Adds/removes items from existing RAR archives
- Creates SFX archives

**Confidence:** High — tested with real binaries (`unrar`, `rar`, `7z`).

---

### Verified 3: GTK4/UI Parity with WinRAR

**Evidence:** UI matches WinRAR layout:
- Menus: Arquivo, Comandos, Ferramentas, Favoritos, Opções, Ajuda
- Toolbar: Adicionar, Extrair para, Testar, Ver, Excluir, Localizar, Assistente
- ColumnView with 6 ordenable columns: Nome, Tamanho, Compactado, Modificado, CRC32, Método
- Status bar with item count, selection, size, rate, progress
- Context menu with 9 actions
- WinRAR shortcuts: Alt+A/E/T/V/W, Del, Ctrl+F, F5, Ctrl+O/N/W/Q, Backspace, Enter
- Preferences persistence (large icons, visible columns, geometry)

**Confidence:** High — documented in `DESIGN.md` and verified through UI inspection.

---

## 5. Blocked Unknowns

### Unknown 5: Nautilus Extension Integration

**Status:** Partially resolved — menu/command logic is covered by 9 tests with mocked Nautilus bindings (`tests/test_nautilus.py`); runtime loading still blocked.

**Evidence:** `data/arkivo-nautilus.py` exists as a reference extension with actions:
- "Compactar com Arkivo"
- "Extrair aqui com Arkivo"
- "Extrair para… com Arkivo"
- "Abrir com Arkivo"

The tests validate item construction for archive/non-archive selections, background menu, URL decoding, and the exact CLI flags (`--create --destination`, `--extract-here`, `--extract`).

**Blocker:** The extension depends on `nautilus-python`, which is not installed in the audit environment. No live Nautilus lifecycle test.

**Next Probe:** Install `nautilus-python` and test extension loading; or document that extension is a separate distro package.

---

### Unknown 6: Flatpak/AppImage Distribution Completeness

**Status:** Blocked — distribution packaging not yet verified on clean systems.

**Evidence:** `io.github.arkivo.yml` Flatpak manifest and `scripts/build-deb.sh` exist, but no smoke test on a fresh install.

**Next Probe:** Run `./install.sh` on a minimal system or in a container to verify all bits (desktop file, MIME registration, icon, wrapper script) function correctly.

---

## 6. Evidence-Producing Next Probes

| Priority | Probe | Expected Output | Status |
|----------|-------|----------------|--------|
| P0 | **Sync RESUMO_PROJETO.md with TAREFAS.md** — update Phase 4 completion from 2/6 to 6/6, with note about F4-3/F4-6 being completed post-roadmap snapshot. | Updated RESUMO_PROJETO.md reflecting current state; no more contradicted unknowns for Phase 4. | ✅ Done |
| P0 | **Verify "remover selecionado" in create_dialog.py** — trace signal handler, confirm source list cleanup, test create archive after removal. | Confirmation that source list removal works end-to-end; no stale items in archive creation. | ✅ Done — bug fixed, 4 tests |
| P1 | **Fix deprecation warnings** — replace deprecated Adw/API calls with current equivalents. | Zero deprecation warnings in test output; cleaner CI logs. | ✅ Done |
| P1 | **Test properties dialog edge cases** — directories, missing metadata, multi-selection. | Properties dialog renders correctly for all entry types; no crashes or missing fields. | ✅ Done — 5 tests |
| P2 | **Install and test Nautilus extension** — `pip install nautilus-python` + restart Nautilus. | Extension appears in Nautilus right-click menu; all four actions function. | ◐ Partially — 9 mocked tests; live load blocked (`nautilus-python` missing) |
| P2 | **Run install.sh on clean environment** — verify `.desktop`, MIME, icon, and wrapper script integration. | Fresh installation produces functional Arkivo entry in application menu; file associations work. | ✅ Done (temp `HOME`) |
| P3 | **Review Flatpak manifest** — ensure `io.github.arkivo.yml` has correct references and permissions. | Flatpak build definitions are valid and complete; no missing assets or permissions. | ✅ Static review + `.deb` built; ⛔ Flatpak build not run |

---

## 7. Summary

Status after Phase 9 (2026-11-12):

- **Total unknowns identified:** 6
- **Contradicted:** 0 (Phase 4 docs synced)
- **Open:** 0 (deprecations fixed; properties dialog covered by tests)
- **Blocked:** 0 (Nautilus runtime is now partially resolved)
- **Partially resolved:** 2 (Nautilus runtime: logic tested with mocks, live load blocked; distribution: `install.sh` + `.deb` verified, Flatpak build not run)
- **Truthfully resolved:** 4 (docs, source-list removal, deprecations, properties dialog)

Unknown 1 was resolved by syncing `RESUMO_PROJETO.md` with `TAREFAS.md` and
`CHANGELOG.md` (now Fases 0–9, 61/61). Unknown 2 uncovered a real defect:
`_remove_selected()` used `row.get_first_child()` (the prefix `Gtk.Box`), so
checkbox selection was never detected and the fallback always removed the last
item. It now uses `get_activatable_widget()` and is covered by
`CreateArchiveDialogSourceTest` (4 tests). Unknowns 3 and 4 were closed by the
`Adw.AlertDialog` migration and the `PropertiesDialogTest` suite. Unknown 5
remains blocked by the missing Nautilus Python bindings. Unknown 6 was advanced
by validating `install.sh` in a temporary `HOME`, building and inspecting the
`.deb`, and statically validating the Flatpak manifest, `.desktop`, AppStream
metadata and translation catalogs.

---
*End of Audit*