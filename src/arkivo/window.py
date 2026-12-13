"""Janela principal do Arkivo — layout inspirado no WinRAR."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Pango", "1.0")
gi.require_version("Adw", "1")
gi.require_version("Notify", "0.7")

from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Notify  # noqa: E402

from . import backend, prefs  # noqa: E402
from .archive_info_dialog import ArchiveInfoDialog  # noqa: E402
from .extract_dialog import ExtractDialog  # noqa: E402
from .i18n import _  # noqa: E402
from .task_queue import Task, TaskQueue  # noqa: E402
from .viewer import ViewSession  # noqa: E402
from .window_commands import CommandsMixin  # noqa: E402
from .window_common import _NestedLevel  # noqa: E402
from .window_dnd import TransferMixin  # noqa: E402
from .window_extract import ExtractMixin  # noqa: E402
from .window_layout import LayoutMixin  # noqa: E402
from .window_list import ListMixin  # noqa: E402
from .window_navigation import NavigationMixin  # noqa: E402
from .window_open import OpenMixin  # noqa: E402
from .window_options import OptionsMixin  # noqa: E402
from .window_tasks import TasksMixin  # noqa: E402
from .window_views import ViewsMixin  # noqa: E402

log = logging.getLogger(__name__)


def _launch_default_app(path: Path) -> None:
    """Abre ``path`` no aplicativo padrão (via GIO, sem ``subprocess``)."""
    Gio.AppInfo.launch_default_for_uri(Gio.File.new_for_path(str(path)).get_uri(), None)


CSS = b"""
.toolbar-button { padding: 5px 10px; border-radius: 6px; }
.toolbar-button label { font-size: 11px; }
.toolbar-bar { padding: 3px 6px; }
.toolbar-bar separator { margin: 4px 2px; }
.statusbar { padding: 4px 10px; }
.address-entry { min-height: 30px; }
.data-table row { padding-top: 1px; padding-bottom: 1px; }
.task-pending { background-color: alpha(@theme_bg_color, 0.5); }
.task-running { background-color: alpha(@accent_bg_color, 0.1); }
.task-done { background-color: alpha(@success_color, 0.1); }
.task-error { background-color: alpha(@error_color, 0.1); }
.task-cancelled { background-color: alpha(@theme_bg_color, 0.3); }
"""

# Ações que só existem a partir de fases futuras ficam registradas e desabilitadas,
# para que menus e toolbar mostrem o item (cinza) em vez de sumir.
FUTURE_ACTIONS = {
    "wizard": _("Assistente"),
    "compare": _("Comparar arquivos"),
    "favorites": _("Favoritos"),
}


# Rótulos dos formatos no "Converter" (Alt+Q).


class ArkivoWindow(
    LayoutMixin,
    ListMixin,
    TasksMixin,
    OpenMixin,
    NavigationMixin,
    ViewsMixin,
    CommandsMixin,
    TransferMixin,
    ExtractMixin,
    OptionsMixin,
    Adw.ApplicationWindow,
):
    __gtype_name__ = "ArkivoWindow"

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.set_default_icon_name("io.github.arkivo")
        self._prefs = prefs.load()
        self._large_icons = self._prefs.get("large_icons", True)
        # Set reasonable default size with maximum constraints
        width = self._prefs.get("window_width", 1000)
        height = self._prefs.get("window_height", 660)
        # Apply maximum size constraints for compatibility with various screen sizes
        max_width = min(width, 1200)
        max_height = min(height, 800)
        self.set_default_size(max(600, max_width // 2), max(400, max_height // 2))
        # Remove set_window_position - Gtk 4 handles positioning differently
        self._archive: Path | None = None
        # Itens "Extrair para “nome/”" dos menus, atualizados a cada arquivo.
        self._folder_items: list[tuple[Gio.Menu, int]] = []
        self._folder_label = ""
        # Cópias abertas com "Ver" (F16-4).
        self._views = ViewSession()
        # Arquivos externos, do mais de fora para o mais de dentro (F16-5), e o
        # caminho exibido do arquivo atual ("externo.zip › sub/interno.zip").
        self._nested: list[_NestedLevel] = []
        self._display = ""
        self._asking_views = False
        self._closing_confirmed = False
        self._entries: list[backend.Entry] = []
        # Senhas digitadas nesta sessão, por arquivo (o externo e um aninhado
        # podem ter senhas diferentes). Nunca vão para disco.
        self._passwords: dict[Path, str] = {}
        # Abertura em andamento (F11-5): a listagem roda numa thread; um
        # resultado cujo marcador não é mais este foi superado e é descartado.
        self._loading: object | None = None
        self._archive_root: list[backend.Entry] = []  # all entries from archive
        self._current_archive_path: str = ""  # current folder within archive
        self._busy = False
        self._tools = backend.detect_tools()
        # Modo navegador (F16-12): sem arquivo aberto, a lista mostra esta
        # pasta do disco, como no WinRAR. A listagem roda numa thread; um
        # resultado cujo marcador não é mais este é descartado.
        self._browse_dir = Path.home()
        self._show_hidden = bool(self._prefs.get("show_hidden", False))
        self._browse_token: object | None = None
        self._browse_listed = False

        # Initialize notifications
        Notify.init("Arkivo")

        # Task queue
        self._task_queue = TaskQueue()
        self._task_store = Gio.ListStore(item_type=Task)
        self._task_queue.on("task_added", self._on_task_added)
        self._task_queue.on("task_changed", self._on_task_changed)
        self._task_queue.on("queue_finished", self._on_queue_finished)

        self._build_actions()
        self._build_ui()
        self._install_accels()
        self._refresh_state()
        self._browse(self._browse_dir)
        self.connect("close-request", self._on_close_request)
        # Ao voltar para a janela (ex.: depois de salvar no editor), oferece
        # gravar as edições no arquivo, como o WinRAR.
        self.connect("notify::is-active", self._on_active_changed)
        # Ao destruir a janela (o sinal "destroy" não chega ao Python no GTK4,
        # mas "unrealize" sim; esconder a janela não o dispara).
        self.connect("unrealize", lambda *_a: self._views.cleanup())

    # ------------------------------------------------------------- ações
    def _build_actions(self) -> None:
        self._add_action("open", self._choose_archive)
        self._add_action("new", self._new_archive)
        self._add_action("add", self._add_items)
        self._add_action("extract", self._choose_destination)
        self._add_action("extract-here", self._extract_here)
        self._add_action("extract-to-folder", self._extract_to_folder)
        self._add_action("test", self._test_archive)
        self._add_action("repair", self._repair_archive)
        self._add_action("comment", self._show_comment)
        self._add_action("delete", self._delete_selected)
        self._add_action("rename", self._rename_selected)
        self._add_action("sfx", self._create_sfx)
        self._add_action("close", self._close_archive)
        # Sair fecha a janela (único ponto que pergunta sobre edições em itens
        # vistos); com a última janela fechada, o app encerra sozinho.
        self._add_action("quit", self.close)
        self._add_action("select-all", self._select_all)
        self._add_action("refresh", self._reload)
        self._add_action("shortcuts", self._show_shortcuts)
        self._add_action("about", self._show_about)
        self._add_action("toggle-icons", self._toggle_icons)
        self._add_action("prefs", self._show_preferences)
        # Recebe o id da coluna ("win.show-column::crc"); sem o tipo do
        # parâmetro, o GTK desativava os itens "Coluna: …" do menu.
        show_column = Gio.SimpleAction.new("show-column", GLib.VariantType.new("s"))
        show_column.connect("activate", self._on_show_column)
        self.add_action(show_column)
        self._add_action("find", self._show_find)
        self._add_action("view", self._view_selected)
        self._add_action("info", self._show_info)
        self._add_action("archive-info", self._show_archive_info)
        self._add_action("protect", self._protect_archive)
        self._add_action("lock", self._lock_archive)
        self._add_action("convert", self._convert_archive)

        for name in FUTURE_ACTIONS:
            # Nunca substituir uma ação real por um placeholder desabilitado.
            if self.lookup_action(name) is None:
                self._add_action(name, None)

    def _add_action(self, name: str, callback) -> None:
        action = Gio.SimpleAction.new(name, None)
        if callback is None:
            action.set_enabled(False)
        else:
            action.connect("activate", lambda *_args: callback())
        self.add_action(action)

    def _install_accels(self) -> None:
        app = self.get_application()
        if app is None:
            return
        accels = {
            "win.open": ["<Control>o"],
            "win.new": ["<Control>n"],
            "win.close": ["<Control>w"],
            "win.quit": ["<Control>q"],
            "win.extract": ["<Alt>e", "<Control>e"],
            "win.add": ["<Alt>a"],
            "win.test": ["<Alt>t"],
            "win.view": ["<Alt>v"],
            "win.delete": ["Delete"],
            "win.rename": ["F2"],
            "win.archive-info": ["<Alt>i"],
            "win.find": ["<Control>f", "<Alt>f"],
            "win.prefs": ["<Control>comma"],
            "win.protect": ["<Alt>p"],
            "win.lock": ["<Alt>l"],
            "win.convert": ["<Alt>q"],
            "win.wizard": ["<Alt>w"],
            "win.select-all": ["<Control>a"],
            "win.refresh": ["F5"],
            "win.shortcuts": ["F1"],
            "win.repair": ["<Alt>r"],
            "win.comment": ["<Alt>c"],
            "win.sfx": ["<Alt>s"],
        }
        for action, values in accels.items():
            app.set_accels_for_action(action, values)

    # ---------------------------------------------------------------- UI
    def _build_ui(self) -> None:
        self._install_css()

        self._title = Adw.WindowTitle()
        header = Adw.HeaderBar()
        header.set_title_widget(self._title)

        # Main content area
        main_content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        main_content.append(self._build_menubar())
        main_content.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        main_content.append(self._build_toolbar())
        main_content.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        main_content.append(self._build_addressbar())
        main_content.append(self._build_list_area())
        main_content.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        main_content.append(self._build_statusbar())

        # Task panel (initially hidden)
        self._task_panel = self._build_task_panel()
        self._task_revealer = Gtk.Revealer()
        self._task_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_UP)
        self._task_revealer.set_transition_duration(250)
        self._task_revealer.set_reveal_child(False)
        self._task_revealer.set_child(self._task_panel)

        # Combine main content + task panel
        content_with_tasks = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        content_with_tasks.append(main_content)
        content_with_tasks.append(self._task_revealer)

        toolbar_view = Adw.ToolbarView()
        toolbar_view.add_top_bar(header)
        toolbar_view.set_content(content_with_tasks)

        self._toasts = Adw.ToastOverlay()
        self._toasts.set_child(toolbar_view)
        self.set_content(self._toasts)

        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect("accept", self._on_drop_accept)
        drop.connect("drop", self._on_drop)
        self.add_controller(drop)

    def _install_css(self) -> None:
        display = Gdk.Display.get_default()
        if display is None:
            return
        provider = Gtk.CssProvider()
        provider.load_from_string(CSS.decode("utf-8"))
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

    # ------------------------------------------------------------ estado
    def _refresh_state(self) -> None:
        archive = self._archive
        has_archive = archive is not None
        # Check if any task is running
        tasks = self._task_queue.get_tasks()
        has_active_task = any(t.status == "running" for t in tasks)
        can_work = has_archive and not has_active_task
        is_rar = archive is not None and backend.is_rar(archive)
        browsing = not has_archive
        selection = self._selection.get_selection()
        has_selection = has_archive and selection is not None and selection.get_size() > 0
        has_single_selection = has_archive and selection is not None and selection.get_size() == 1

        enabled = {
            "open": not has_active_task,
            "extract": can_work and self._tools.can_extract,
            "extract-here": can_work and self._tools.can_extract,
            "extract-to-folder": can_work and self._tools.can_extract,
            "test": can_work and self._tools.can_extract,
            "repair": can_work and is_rar and self._tools.rar is not None,
            "comment": can_work and is_rar and bool(self._tools.rar or self._tools.unrar),
            "delete": can_work
            and has_selection
            and archive is not None
            and not self._nested
            and backend.can_remove_from(archive, self._tools),
            "sfx": not has_active_task and self._tools.rar is not None,
            "close": can_work,
            "refresh": can_work or (browsing and not has_active_task),
            "select-all": can_work or browsing,
            "info": can_work and has_single_selection,
            "archive-info": has_archive and self._loading is None,
            "protect": can_work and is_rar and not self._nested and self._tools.rar is not None,
            "lock": can_work and is_rar and not self._nested and self._tools.rar is not None,
            "convert": can_work
            and not self._nested
            and bool(self._tools.can_extract)
            and bool(self._convert_formats()),
            "rename": can_work
            and has_single_selection
            and archive is not None
            and not self._nested
            and backend.can_remove_from(archive, self._tools),
            # Sem arquivo aberto, "Adicionar" cria um novo; com arquivo aberto,
            # adiciona a ele (se o formato e as ferramentas permitirem).
            "add": not has_active_task
            and (archive is None or backend.can_add_to(archive, self._tools)),
            "find": True,
            "view": can_work and has_single_selection,
            # Preferências de exibição valem com ou sem arquivo aberto.
            "toggle-icons": True,
            "show-column": True,
            "prefs": True,
            "quit": True,
            "about": True,
            "shortcuts": True,
        }
        for name in FUTURE_ACTIONS:
            enabled.setdefault(name, False)
        for name, value in enabled.items():
            action = self.lookup_action(name)
            if action is not None:
                action.set_enabled(bool(value))

        self._update_folder_items()
        self._stack.set_visible_child_name(
            "list" if has_archive or self._browse_listed else "empty"
        )
        if archive is not None:
            total = sum(e.size for e in self._entries if not e.is_dir)
            files = sum(1 for e in self._entries if not e.is_dir)
            packed = sum(e.packed_size or 0 for e in self._entries if not e.is_dir)
            self._title.set_title(archive.name)
            self._title.set_subtitle(
                f"{files} {_('arquivo') if files == 1 else _('arquivos')} · {backend.format_size(total)}"
            )
            self._address.set_text(self._display or str(archive))
            self._status_items.set_text(
                f"{len(self._entries)} {_('item') if len(self._entries) == 1 else _('itens')}, "
                f"{backend.format_size(total)}"
            )
            if total and packed:
                self._status_message.set_text(
                    _("Taxa: {percent:.0%}").format(percent=packed / total)
                )
            else:
                self._status_message.set_text("")
            self._update_selection_label()
        else:
            self._title.set_title("Arkivo")
            if self._browse_listed:
                count = self._filter.get_n_items()
                self._title.set_subtitle(str(self._browse_dir))
                self._address.set_text(str(self._browse_dir))
                self._status_items.set_text(f"{count} {_('item') if count == 1 else _('itens')}")
                self._update_selection_label()
            else:
                self._title.set_subtitle(_("Nenhum arquivo aberto"))
                self._address.set_text(_("Nenhum arquivo aberto"))
                self._status_items.set_text(_("Nenhum arquivo aberto"))
                self._status_selection.set_text("")

    def _update_selection_label(self) -> None:
        selection = self._selection.get_selection()
        count = selection.get_size() if selection is not None else 0
        if not count:
            self._status_selection.set_text("")
            return

        total = 0
        # As posições da seleção são as da lista filtrada (pasta/busca).
        for index in range(self._selection.get_n_items()):
            if not selection.contains(index):
                continue
            item = self._selection.get_item(index)
            if item is not None and not item.is_dir:
                total += item.size
        self._status_selection.set_text(
            _("{count} selecionado(s), {size}").format(count=count, size=backend.format_size(total))
        )

    def _on_selection_changed(self, *_args) -> None:
        # Ver, Excluir e Propriedades dependem da seleção.
        self._refresh_state()

    def _on_view_ready(self, path: Path) -> bool:
        self._status_message.set_text("")
        try:
            _launch_default_app(path)
        except GLib.Error as exc:
            self._show_error(_("Erro ao abrir: {error}").format(error=exc))
        return False

    def _show_archive_info(self) -> None:
        """``Alt+I``: informações do arquivo compactado inteiro (não do item).

        Roda o ``unrar``/``7z`` numa thread; num arquivo aninhado, mostra o
        interno (a cópia temporária).
        """
        archive = self._archive
        if archive is None:
            return
        entries = list(self._entries)
        password = self._password_for(archive)
        self._status_message.set_text(_("Lendo informações…"))

        def worker() -> None:
            try:
                info = backend.archive_info(archive, entries, password=password)
            except backend.ArchiveError as exc:
                GLib.idle_add(done, None, str(exc))
            else:
                GLib.idle_add(done, info, None)

        def done(info: backend.ArchiveInfo | None, error: str | None) -> bool:
            self._status_message.set_text("")
            if self._archive != archive:
                return False  # fechado ou trocado enquanto lia
            if info is None:
                self._show_error(error or _("Não foi possível ler as informações."))
            else:
                if self._nested:
                    info = replace(info, path=Path(self._display.rsplit(" › ", 1)[-1]))
                ArchiveInfoDialog(info).present(self)
            return False

        threading.Thread(target=worker, daemon=True).start()

    # ------------------------------------------------------------- extrair
    def _choose_destination(self, on_done: Callable[[], None] | None = None) -> None:
        """``Alt+E``: diálogo "Caminho e opções de extração".

        ``on_done`` (vale para as três formas de extrair) é chamado quando o
        pedido termina: extração na fila, ou desistência/erro no caminho.
        """
        if self._archive is None or self._busy:
            if on_done is not None:
                on_done()
            return
        # Captura o estado agora: o diálogo é assíncrono e outro arquivo pode
        # ser aberto antes da resposta (ex.: CLI com vários arquivos).
        archive, members, entries = self._archive, self._selected_members(), self._entries
        dialog = ExtractDialog(
            self,
            archive,
            selected=len(members),
            default_dest=self._extract_base() / backend.default_extract_dir(archive).name,
        )

        def on_response(_dialog: ExtractDialog, response: str) -> None:
            config = dialog.get_config() if response == "extract" else None
            if config is None:
                if on_done is not None:
                    on_done()
                return
            self._request_extract(
                config["dest"],
                config["overwrite"],
                archive=archive,
                members=members,
                entries=entries,
                on_done=on_done,
            )

        dialog.connect("response", on_response)
        dialog.present(self)

    # -------------------------------------------------------------- extras
    def _toast(self, message: str) -> None:
        self._toasts.add_toast(Adw.Toast.new(message))

    def _notify(self, summary: str, body: str = "") -> None:
        """Envia notificação do sistema (libnotify)."""
        try:
            notification = Notify.Notification.new(summary, body, "io.github.arkivo")
            notification.show()
        except Exception:
            pass  # Silently ignore notification failures

    def _show_error(self, message: str) -> None:
        dialog = Adw.AlertDialog(heading=_("Não foi possível concluir"))
        dialog.set_body(message)
        dialog.add_response("ok", _("OK"))
        dialog.set_default_response("ok")
        dialog.present(self)

    def _on_close_request(self, *_args) -> bool:
        if self._nested and not self._closing_confirmed:
            # Sai de cada nível (perguntando sobre edições) e fecha de novo.
            self._leave_nested(self.close)
            return True
        if (
            not self._closing_confirmed
            and self._archive is not None
            and self._views.modified(self._archive)
        ):

            def close_now() -> None:
                self._closing_confirmed = True
                self.close()

            self._check_views(close_now, closing=True)
            return True  # segura o fechamento até a resposta
        self._views.cleanup()
        self._prefs["window_width"] = self.get_default_size()[0]
        self._prefs["window_height"] = self.get_default_size()[1]
        prefs.save(self._prefs)
        return False  # propagate
