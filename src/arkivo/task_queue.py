"""Modelo de tarefa para a fila de operações."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import gi

gi.require_version("GObject", "2.0")

from gi.repository import GObject  # noqa: E402

from .i18n import _  # noqa: E402

HISTORY_FILE = Path.home() / ".local" / "state" / "arkivo" / "tarefas.json"
MAX_HISTORY = 100


class Task(GObject.Object):
    """Uma tarefa na fila (extrair, criar, testar, etc.)."""

    __gtype_name__ = "ArkivoTask"

    # Propriedades GObject para binding na UI
    id = GObject.Property(type=str, default="")
    type = GObject.Property(type=str, default="")  # "extract", "create", "test"
    status = GObject.Property(
        type=str, default="pending"
    )  # pending, running, done, error, cancelled
    progress = GObject.Property(type=float, default=0.0)
    message = GObject.Property(type=str, default="")
    source = GObject.Property(type=str, default="")  # arquivo fonte
    destination = GObject.Property(type=str, default="")  # destino
    error_message = GObject.Property(type=str, default="")
    timestamp = GObject.Property(type=str, default="")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._cancel_event: threading.Event | None = None

    @classmethod
    def new_extract(cls, task_id: str, archive: str, destination: str) -> Task:
        task = cls()
        task.id = task_id
        task.type = "extract"
        task.status = "pending"
        task.source = archive
        task.destination = destination
        task.message = _("Extraindo {archive} → {destination}").format(
            archive=archive, destination=destination
        )
        task.timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        return task

    @classmethod
    def new_create(cls, task_id: str, archive: str, sources: list[str]) -> Task:
        task = cls()
        task.id = task_id
        task.type = "create"
        task.status = "pending"
        task.destination = archive
        task.source = ", ".join(sources[:3]) + ("..." if len(sources) > 3 else "")
        task.message = _("Criando {archive} com {count} itens").format(
            archive=archive, count=len(sources)
        )
        task.timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        return task

    @classmethod
    def new_add(cls, task_id: str, archive: str, sources: list[str]) -> Task:
        task = cls()
        task.id = task_id
        task.type = "add"
        task.status = "pending"
        task.destination = archive
        task.source = ", ".join(sources[:3]) + ("..." if len(sources) > 3 else "")
        task.message = _("Adicionando {count} itens a {archive}").format(
            archive=archive, count=len(sources)
        )
        task.timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        return task

    @classmethod
    def new_test(cls, task_id: str, archive: str) -> Task:
        task = cls()
        task.id = task_id
        task.type = "test"
        task.status = "pending"
        task.source = archive
        task.message = _("Testando integridade de {archive}").format(archive=archive)
        task.timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        return task

    def to_dict(self) -> dict:
        """Serializa a tarefa para JSON."""
        return {
            "id": self.id,
            "type": self.type,
            "status": self.status,
            "progress": self.progress,
            "message": self.message,
            "source": self.source,
            "destination": self.destination,
            "error_message": self.error_message,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Task:
        """Desserializa a tarefa de JSON."""
        task = cls()
        task.id = data.get("id", "")
        task.type = data.get("type", "")
        task.status = data.get("status", "pending")
        task.progress = data.get("progress", 0.0)
        task.message = data.get("message", "")
        task.source = data.get("source", "")
        task.destination = data.get("destination", "")
        task.error_message = data.get("error_message", "")
        task.timestamp = data.get("timestamp", "")
        return task

    def set_cancel_event(self, event: threading.Event) -> None:
        self._cancel_event = event

    def get_cancel_event(self) -> threading.Event | None:
        return self._cancel_event

    def cancel(self) -> None:
        """Sinaliza cancelamento para a thread worker."""
        if self._cancel_event:
            self._cancel_event.set()


class TaskQueue:
    """Gerencia fila de tarefas com execução sequencial."""

    def __init__(self, max_concurrent: int = 1):
        self._tasks: list[Task] = []
        self._running = False
        self._max_concurrent = max_concurrent
        self._current_task: Task | None = None
        self._callbacks: dict[str, list] = {
            "task_added": [],
            "task_changed": [],
            "queue_finished": [],
        }
        # Reentrante: callbacks (ex.: _on_task_changed) consultam a fila
        # enquanto add_task/finish_task ainda estão dentro do lock.
        self._lock = threading.RLock()
        self._load_history()

    def add_task(self, task: Task) -> None:
        with self._lock:
            self._tasks.append(task)
            self._emit("task_added", task)
            if not self._running:
                self._process_next()

    def _process_next(self) -> None:
        # Find next pending task
        pending = [t for t in self._tasks if t.status == "pending"]
        if not pending:
            self._running = False
            self._emit("queue_finished")
            return

        self._running = True
        self._current_task = pending[0]
        self._current_task.status = "running"
        self._emit("task_changed", self._current_task)

    def update_progress(self, task_id: str, progress: float, message: str = "") -> None:
        with self._lock:
            task = self._find_task(task_id)
            if task:
                task.progress = progress
                if message:
                    task.message = message
                self._emit("task_changed", task)

    def finish_task(self, task_id: str, error: str | None = None) -> None:
        """Chamado quando o worker termina (com ou sem erro).

        É o único ponto que libera a fila: mesmo uma tarefa cancelada só
        cede a vez quando o worker dela realmente acaba, para que nunca haja
        dois processos rodando com limite 1.
        """
        with self._lock:
            task = self._find_task(task_id)
            if task is None:
                return
            if task.status == "cancelled":
                # O worker reporta "Operação cancelada." como erro; o estado
                # que o usuário escolheu prevalece.
                pass
            elif task.status != "running":
                # Aviso repetido ou atrasado de uma tarefa já encerrada.
                return
            elif error:
                task.status = "error"
                task.error_message = error
                task.message = _("Erro: {error}").format(error=error)
            else:
                task.status = "done"
                task.progress = 1.0
                task.message = _("Concluído")
            self._emit("task_changed", task)
            self._save_history()
            if task is self._current_task:
                self._current_task = None
                self._process_next()

    def cancel_task(self, task_id: str) -> bool:
        """Cancela uma tarefa pendente ou sinaliza a que está em execução.

        A próxima tarefa só começa quando o worker cancelado chamar
        :meth:`finish_task`.
        """
        with self._lock:
            task = self._find_task(task_id)
            if task is None or task.status not in ("pending", "running"):
                return False
            task.status = "cancelled"
            task.message = _("Cancelado")
            task.cancel()  # sinaliza a thread worker
            self._emit("task_changed", task)
            self._save_history()
            return True

    def cancel_all(self) -> None:
        with self._lock:
            for task in self._tasks:
                if task.status in ("pending", "running"):
                    task.status = "cancelled"
                    task.message = _("Cancelado")
                    task.cancel()
                    self._emit("task_changed", task)
            self._save_history()

    def get_tasks(self) -> list[Task]:
        with self._lock:
            return self._tasks.copy()

    def clear_finished(self) -> None:
        with self._lock:
            self._tasks = [t for t in self._tasks if t.status not in ("done", "error", "cancelled")]
            self._save_history()

    def _find_task(self, task_id: str) -> Task | None:
        for task in self._tasks:
            if task.id == task_id:
                return task
        return None

    def on(self, event: str, callback) -> None:
        if event in self._callbacks:
            self._callbacks[event].append(callback)

    def _emit(self, event: str, *args) -> None:
        for cb in self._callbacks.get(event, []):
            cb(*args)

    def _load_history(self) -> None:
        """Carrega histórico de tarefas do arquivo JSON."""
        try:
            if HISTORY_FILE.is_file():
                data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    for item in data[-MAX_HISTORY:]:
                        task = Task.from_dict(item)
                        # Only load finished/cancelled/error tasks as history
                        if task.status in ("done", "error", "cancelled"):
                            self._tasks.append(task)
        except (json.JSONDecodeError, OSError):
            pass

    def _save_history(self) -> None:
        """Salva histórico de tarefas no arquivo JSON."""
        try:
            HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
            # Keep only finished tasks in history, limit to MAX_HISTORY
            history = [
                t.to_dict() for t in self._tasks if t.status in ("done", "error", "cancelled")
            ][-MAX_HISTORY:]
            HISTORY_FILE.write_text(
                json.dumps(history, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        except OSError:
            pass
