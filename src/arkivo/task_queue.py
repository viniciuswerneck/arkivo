"""Modelo de tarefa para a fila de operações."""

from __future__ import annotations

import gi

gi.require_version("GObject", "2.0")

from gi.repository import GObject  # noqa: E402


class Task(GObject.Object):
    """Uma tarefa na fila (extrair, criar, testar, etc.)."""

    __gtype_name__ = "ArkivoTask"

    # Propriedades GObject para binding na UI
    id = GObject.Property(type=str, default="")
    type = GObject.Property(type=str, default="")  # "extract", "create", "test"
    status = GObject.Property(type=str, default="pending")  # pending, running, done, error, cancelled
    progress = GObject.Property(type=float, default=0.0)
    message = GObject.Property(type=str, default="")
    source = GObject.Property(type=str, default="")  # arquivo fonte
    destination = GObject.Property(type=str, default="")  # destino
    error_message = GObject.Property(type=str, default="")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

    @classmethod
    def new_extract(cls, task_id: str, archive: str, destination: str) -> "Task":
        task = cls()
        task.id = task_id
        task.type = "extract"
        task.status = "pending"
        task.source = archive
        task.destination = destination
        task.message = f"Extraindo {archive} → {destination}"
        return task

    @classmethod
    def new_create(cls, task_id: str, archive: str, sources: list[str]) -> "Task":
        task = cls()
        task.id = task_id
        task.type = "create"
        task.status = "pending"
        task.destination = archive
        task.source = ", ".join(sources[:3]) + ("..." if len(sources) > 3 else "")
        task.message = f"Criando {archive} com {len(sources)} itens"
        return task

    @classmethod
    def new_test(cls, task_id: str, archive: str) -> "Task":
        task = cls()
        task.id = task_id
        task.type = "test"
        task.status = "pending"
        task.source = archive
        task.message = f"Testando integridade de {archive}"
        return task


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

    def add_task(self, task: Task) -> None:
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
        task = self._find_task(task_id)
        if task:
            task.progress = progress
            if message:
                task.message = message
            self._emit("task_changed", task)

    def finish_task(self, task_id: str, error: str | None = None) -> None:
        task = self._find_task(task_id)
        if task:
            if error:
                task.status = "error"
                task.error_message = error
                task.message = f"Erro: {error}"
            else:
                task.status = "done"
                task.progress = 1.0
                task.message = "Concluído"
            self._emit("task_changed", task)
            self._current_task = None
            self._process_next()

    def cancel_task(self, task_id: str) -> bool:
        task = self._find_task(task_id)
        if task and task.status in ("pending", "running"):
            task.status = "cancelled"
            task.message = "Cancelado"
            self._emit("task_changed", task)
            if task == self._current_task:
                self._current_task = None
                self._process_next()
            return True
        return False

    def cancel_all(self) -> None:
        for task in self._tasks:
            if task.status in ("pending", "running"):
                task.status = "cancelled"
                task.message = "Cancelado"
                self._emit("task_changed", task)
        self._current_task = None
        self._running = False

    def get_tasks(self) -> list[Task]:
        return self._tasks.copy()

    def clear_finished(self) -> None:
        self._tasks = [t for t in self._tasks if t.status not in ("done", "error", "cancelled")]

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