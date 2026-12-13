"""Testes da fila de tarefas (sem display: só GObject)."""

from __future__ import annotations

import json
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from arkivo import task_queue
from arkivo.task_queue import Task, TaskQueue


class TaskQueueCancelTest(unittest.TestCase):
    """F11-10: cancelar não pode deixar duas tarefas rodando nem trocar o estado."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-queue-"))
        patcher = mock.patch.object(task_queue, "HISTORY_FILE", self.tmp / "tarefas.json")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.queue = TaskQueue()
        self.finished: list[bool] = []
        self.queue.on("queue_finished", lambda: self.finished.append(True))

    def _add(self, name: str) -> Task:
        task = Task.new_test(name, f"/tmp/{name}.zip")
        self.queue.add_task(task)
        return task

    def _running(self) -> list[str]:
        return [t.id for t in self.queue.get_tasks() if t.status == "running"]

    def test_cancel_waits_for_worker_before_starting_next(self) -> None:
        first, second = self._add("a"), self._add("b")
        self.assertEqual(self._running(), ["a"])

        self.assertTrue(self.queue.cancel_task("a"))
        self.assertEqual(first.status, "cancelled")
        # O processo de "a" ainda pode estar vivo: "b" não pode começar já.
        self.assertEqual(second.status, "pending")

        # O worker de "a" percebe o cancelamento e reporta erro.
        self.queue.finish_task("a", "Operação cancelada.")
        self.assertEqual(first.status, "cancelled")
        self.assertEqual(self._running(), ["b"])

    def test_late_finish_never_runs_two_tasks(self) -> None:
        self._add("a")
        self._add("b")
        self._add("c")
        self.queue.cancel_task("a")
        self.queue.finish_task("a", "Operação cancelada.")
        self.assertEqual(self._running(), ["b"])
        # Um finish repetido/atrasado de "a" não pode puxar "c" junto com "b".
        self.queue.finish_task("a", "Operação cancelada.")
        self.assertEqual(self._running(), ["b"])

    def test_cancel_all_starts_nothing_afterwards(self) -> None:
        tasks = [self._add(name) for name in ("a", "b", "c")]
        self.queue.cancel_all()
        self.assertTrue(all(t.status == "cancelled" for t in tasks))
        self.assertEqual(self.finished, [])

        self.queue.finish_task("a", "Operação cancelada.")
        self.assertEqual(self._running(), [])
        self.assertTrue(all(t.status == "cancelled" for t in tasks))
        self.assertEqual(self.finished, [True])

        # A fila volta a funcionar normalmente depois.
        self._add("d")
        self.assertEqual(self._running(), ["d"])

    def test_cancel_pending_task_keeps_current_running(self) -> None:
        self._add("a")
        second = self._add("b")
        self.queue.cancel_task("b")
        self.assertEqual(second.status, "cancelled")
        self.assertEqual(self._running(), ["a"])
        self.queue.finish_task("a", None)
        self.assertEqual(self._running(), [])
        self.assertEqual(self.finished, [True])


class _QueueFixture:
    tmp: Path
    queue: TaskQueue

    def _make(self, limit: int = 1) -> TaskQueue:
        self.tmp = Path(tempfile.mkdtemp(prefix="arkivo-queue-"))
        self.history = self.tmp / "estado" / "tarefas.json"
        patcher = mock.patch.object(task_queue, "HISTORY_FILE", self.history)
        patcher.start()
        self.addCleanup(patcher.stop)  # type: ignore[attr-defined]
        self.addCleanup(shutil.rmtree, self.tmp, True)  # type: ignore[attr-defined]
        return TaskQueue(max_concurrent=limit)

    def _add(self, name: str) -> Task:
        task = Task.new_test(name, f"/tmp/{name}.zip")
        self.queue.add_task(task)
        return task

    def _status(self) -> dict[str, str]:
        return {t.id: t.status for t in self.queue.get_tasks()}


class TaskQueueOrderTest(_QueueFixture, unittest.TestCase):
    """F13-1: ordem, sinais e histórico."""

    def setUp(self) -> None:
        self.queue = self._make()
        self.events: list[tuple[str, str]] = []
        self.queue.on("task_added", lambda t: self.events.append(("added", t.id)))
        self.queue.on(
            "task_changed", lambda t: self.events.append(("changed", f"{t.id}:{t.status}"))
        )
        self.queue.on("queue_finished", lambda: self.events.append(("finished", "")))

    def test_runs_in_arrival_order_and_signals(self) -> None:
        for name in ("a", "b", "c"):
            self._add(name)
        self.assertEqual(self._status(), {"a": "running", "b": "pending", "c": "pending"})
        self.queue.finish_task("a", None)
        self.queue.finish_task("b", "quebrou")
        self.queue.finish_task("c", None)
        self.assertEqual(self._status(), {"a": "done", "b": "error", "c": "done"})
        self.assertEqual(self.queue.get_task("b").error_message, "quebrou")
        self.assertEqual(self.queue.get_task("a").progress, 1.0)
        self.assertEqual(
            self.events,
            [
                ("added", "a"),
                ("changed", "a:running"),
                ("added", "b"),
                ("added", "c"),
                ("changed", "a:done"),
                ("changed", "b:running"),
                ("changed", "b:error"),
                ("changed", "c:running"),
                ("changed", "c:done"),
                ("finished", ""),
            ],
        )

    def test_progress_updates_message(self) -> None:
        self._add("a")
        self.queue.update_progress("a", 0.5, "metade")
        task = self.queue.get_task("a")
        self.assertEqual((task.progress, task.message), (0.5, "metade"))
        self.queue.update_progress("inexistente", 0.1)  # ignorado
        self.assertIsNone(self.queue.get_task("inexistente"))

    def test_invalid_limit(self) -> None:
        with self.assertRaises(ValueError):
            TaskQueue(max_concurrent=0)

    def test_history_round_trip_keeps_only_finished(self) -> None:
        self._add("a")
        self._add("b")
        self.queue.finish_task("a", None)  # "b" fica rodando
        saved = json.loads(self.history.read_text(encoding="utf-8"))
        self.assertEqual([item["id"] for item in saved], ["a"])
        reloaded = TaskQueue()
        self.assertEqual([t.id for t in reloaded.get_tasks()], ["a"])
        self.assertEqual(reloaded.get_task("a").status, "done")
        leftovers = [p.name for p in self.history.parent.iterdir() if p.name != "tarefas.json"]
        self.assertEqual(leftovers, [])

    def test_history_is_capped(self) -> None:
        for index in range(task_queue.MAX_HISTORY + 5):
            self._add(f"t{index}")
            self.queue.finish_task(f"t{index}", None)
        saved = json.loads(self.history.read_text(encoding="utf-8"))
        self.assertEqual(len(saved), task_queue.MAX_HISTORY)
        self.assertEqual(saved[-1]["id"], f"t{task_queue.MAX_HISTORY + 4}")

    def test_broken_history_is_ignored(self) -> None:
        self.history.parent.mkdir(parents=True, exist_ok=True)
        for text in ("{", '{"a": 1}', "[1, 2]", '[{"progress": "x", "id": 3}]', "\xff\xfe"):
            with self.subTest(text=text):
                self.history.write_bytes(text.encode("latin-1"))
                try:
                    tasks = TaskQueue().get_tasks()
                except Exception as exc:  # pragma: no cover - é o que se testa
                    self.fail(f"histórico {text!r} derrubou a fila: {exc!r}")
                self.assertEqual(tasks, [])

    def test_clear_finished(self) -> None:
        self._add("a")
        self._add("b")
        self.queue.finish_task("a", None)
        self.queue.clear_finished()
        self.assertEqual(list(self._status()), ["b"])


class TaskQueueConcurrencyTest(_QueueFixture, unittest.TestCase):
    """F12-3: o limite de concorrência vale de verdade."""

    def setUp(self) -> None:
        self.queue = self._make(limit=2)

    def test_three_tasks_with_limit_two(self) -> None:
        for name in ("a", "b", "c"):
            self._add(name)
        self.assertEqual(self._status(), {"a": "running", "b": "running", "c": "pending"})
        self.queue.finish_task("b", None)
        self.assertEqual(self._status(), {"a": "running", "b": "done", "c": "running"})

    def test_cancelling_one_does_not_affect_the_others(self) -> None:
        for name in ("a", "b", "c"):
            self._add(name)
        self.queue.cancel_task("a")
        # "a" ainda ocupa a vaga até o worker dela terminar.
        self.assertEqual(self._status(), {"a": "cancelled", "b": "running", "c": "pending"})
        self.queue.finish_task("a", "Operação cancelada.")
        self.assertEqual(self._status(), {"a": "cancelled", "b": "running", "c": "running"})
        self.queue.finish_task("b", None)
        self.queue.finish_task("c", None)
        self.assertEqual(self._status(), {"a": "cancelled", "b": "done", "c": "done"})
        saved = json.loads(self.history.read_text(encoding="utf-8"))
        self.assertEqual(sorted(item["id"] for item in saved), ["a", "b", "c"])

    def test_workers_really_run_in_parallel(self) -> None:
        """Dois workers em threads ficam ativos ao mesmo tempo; o terceiro espera."""
        both_running = threading.Barrier(2, timeout=5)
        started: list[str] = []
        lock = threading.Lock()

        def run(task: Task) -> None:
            with lock:
                started.append(task.id)
            if task.id in ("a", "b"):
                both_running.wait()  # só passa se "a" e "b" estiverem juntas
            self.queue.finish_task(task.id, None)

        def on_changed(task: Task) -> None:
            if task.status == "running":
                threading.Thread(target=run, args=(task,), daemon=True).start()

        self.queue.on("task_changed", on_changed)
        for name in ("a", "b", "c"):
            self._add(name)
        deadline = threading.Event()
        for _attempt in range(100):
            if all(status == "done" for status in self._status().values()):
                break
            deadline.wait(0.05)
        self.assertEqual(self._status(), {"a": "done", "b": "done", "c": "done"})
        self.assertEqual(started.index("c"), 2)
        json.loads(self.history.read_text(encoding="utf-8"))  # histórico válido


if __name__ == "__main__":
    unittest.main()
