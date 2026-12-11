"""Testes do parser de argumentos da CLI (integração com o Nautilus)."""

from __future__ import annotations

import unittest

from arkivo.app import _parse_args


class ParseArgsTest(unittest.TestCase):
    def test_create_with_destination_and_sources(self) -> None:
        kwargs, remaining = _parse_args(
            ["arkivo", "--create", "--destination", "/tmp/x.rar", "/tmp/a.txt", "/tmp/b"]
        )
        self.assertTrue(kwargs["create_mode"])
        self.assertEqual(kwargs["create_destination"], "/tmp/x.rar")
        self.assertEqual(kwargs["cli_files"], ["/tmp/a.txt", "/tmp/b"])
        self.assertEqual(remaining, [])

    def test_extract_here(self) -> None:
        kwargs, _ = _parse_args(["arkivo", "--extract-here", "/tmp/x.rar"])
        self.assertTrue(kwargs["extract_here"])
        self.assertFalse(kwargs["create_mode"])
        self.assertEqual(kwargs["cli_files"], ["/tmp/x.rar"])

    def test_extract_to(self) -> None:
        kwargs, _ = _parse_args(["arkivo", "--extract", "/tmp/x.rar"])
        self.assertTrue(kwargs["extract_mode"])
        self.assertEqual(kwargs["cli_files"], ["/tmp/x.rar"])

    def test_extract_to_folder(self) -> None:
        kwargs, remaining = _parse_args(["arkivo", "--extract-to-folder", "/tmp/x.rar"])
        self.assertTrue(kwargs["extract_to_folder"])
        self.assertFalse(kwargs["extract_here"])
        self.assertEqual(kwargs["cli_files"], ["/tmp/x.rar"])
        self.assertEqual(remaining, [])

    def test_normal_open(self) -> None:
        kwargs, remaining = _parse_args(["arkivo", "/tmp/x.rar"])
        self.assertFalse(kwargs["create_mode"])
        self.assertEqual(kwargs["cli_files"], ["/tmp/x.rar"])
        self.assertEqual(remaining, [])

    def test_destination_without_value_is_ignored(self) -> None:
        kwargs, _ = _parse_args(["arkivo", "--create", "--destination"])
        self.assertTrue(kwargs["create_mode"])
        self.assertIsNone(kwargs["create_destination"])


if __name__ == "__main__":
    unittest.main()
