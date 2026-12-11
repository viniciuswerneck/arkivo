"""Testes da fila de tarefas (sem display: só GObject)."""

from __future__ import annotations

import shutil
import tempfile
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


if __name__ == "__main__":
    unittest.main()
