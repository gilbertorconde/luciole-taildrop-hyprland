import os
import tempfile
import unittest
import zipfile
from pathlib import Path

from luciole_taildrop import Cancelled, monitor, online_devices, prepared_file, run_step, send


class DeviceTests(unittest.TestCase):
    def test_only_online_targets_keep_their_picker_order_and_cli_address(self):
        targets = (
            "100.64.0.8\tphone\toffline\n"
            "fd7a:115c:a1e0::9\tstudio\n"
            "100.64.0.10\tstudio\n"
        )
        self.assertEqual(
            [(d.name, d.destination) for d in online_devices(targets)],
            [("studio", "[fd7a:115c:a1e0::9]:"), ("studio", "100.64.0.10:")],
        )


class SelectionTests(unittest.TestCase):
    def test_zip_keeps_the_folder_and_hidden_files_and_is_removed_on_cancel(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryFile("w+") as progress:
            folder = Path(root) / "-photos & notes"
            folder.mkdir()
            (folder / ".private").write_bytes(b"notes")
            (folder / "empty").mkdir()
            with self.assertRaises(Cancelled):
                with prepared_file(folder, "", progress) as archive:
                    self.assertEqual(archive.name, "-photos & notes.zip")
                    with zipfile.ZipFile(archive) as zipped:
                        entries = {Path(info.filename): info for info in zipped.infolist()}
                        self.assertEqual(zipped.read(entries[Path(folder.name, '.private')]), b"notes")
                        self.assertTrue(entries[Path(folder.name, 'empty')].is_dir())
                    raise Cancelled
            self.assertFalse(archive.exists())
            self.assertEqual((folder / ".private").read_bytes(), b"notes")

    def test_symlink_cannot_send_a_file_outside_the_selection(self):
        with tempfile.TemporaryDirectory() as root:
            target = Path(root) / "private"
            target.touch()
            link = Path(root) / "link"
            link.symlink_to(target)
            with self.assertRaisesRegex(RuntimeError, "regular file or folder"):
                send([link])


class ProgressTests(unittest.TestCase):
    def test_final_byte_count_does_not_close_a_multi_file_dialog(self):
        read_fd, write_fd = os.pipe()
        with os.fdopen(read_fd, "rb") as stream, tempfile.TemporaryFile("w+") as progress:
            with os.fdopen(write_fd, "wb") as writer:
                writer.write(b"\r\x1b[Kfile.txt    100.00%    ETA 00:00:00")
            monitor(stream.fileno(), progress)
            progress.seek(0)
            self.assertEqual(progress.read().splitlines(), ["99"])

    def test_closing_the_dialog_interrupts_a_quiet_transfer(self):
        read_fd, write_fd = os.pipe()
        os.close(read_fd)
        with os.fdopen(write_fd, "w") as progress, tempfile.TemporaryFile() as stream:
            with self.assertRaises(Cancelled):
                monitor(stream.fileno(), progress)

    def test_failed_compression_reports_the_error_instead_of_sending_a_partial_zip(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryFile("w+") as progress:
            with self.assertRaisesRegex(RuntimeError, "missing"):
                run_step(["bsdtar", "-tf", Path(root) / "missing.zip"], "Reading ZIP", progress)
