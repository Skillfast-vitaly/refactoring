import json
from os.path import normpath
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from pynicotine.slskmessages import FileAttribute
from pynicotine.transfers import Transfer
from pynicotine.transfers import Transfers
from pynicotine.transfers import TransferStatus


class TransferRowCompatibilityTest(TestCase):
    def setUp(self):
        temp_directory = TemporaryDirectory()
        self.addCleanup(temp_directory.cleanup)
        self.transfer_path = Path(temp_directory.name) / "transfers.json"
        self.manager = object.__new__(Transfers)

    def read_rows(self, rows, **options):
        self.transfer_path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        return list(self.manager._get_stored_transfers(
            str(self.transfer_path), self.manager._load_transfers_file, **options))

    def test_reads_recent_and_legacy_rows(self):
        """Проверяет чтение текущих и прежних записей."""
        current, legacy, missing_options = self.read_rows([
            ["ann", "track", "music/../files", TransferStatus.FINISHED, 24, 24, {"0": 320}],
            ["ben", "old track", "", "Aborted", 40.75, 12.75, "192 (vbr)", "01:02"],
            ["cyd", "old path", ""],
        ])

        self.assertEqual(normpath("music/../files"), current.folder_path)
        self.assertEqual({FileAttribute.BITRATE: 320}, current.file_attributes)
        self.assertEqual(TransferStatus.PAUSED, legacy.status)
        self.assertEqual(40, legacy.size)
        self.assertEqual(12, legacy.current_byte_offset)
        self.assertEqual({
            FileAttribute.BITRATE: 192, FileAttribute.VBR: 1, FileAttribute.DURATION: 62,
        }, legacy.file_attributes)
        self.assertEqual(TransferStatus.USER_LOGGED_OFF, missing_options.status)
        self.assertEqual(0, missing_options.size)
        self.assertIsNone(missing_options.current_byte_offset)

    def test_skips_short_and_mistyped_rows_and_can_filter_finished(self):
        """Проверяет пропуск неверных строк и выбор завершённых передач."""
        transfer, = self.read_rows([
            ["ann", "missing destination"],
            [23, "mistyped username", ""],
            ["ann", "paused track", "", TransferStatus.PAUSED],
            ["ann", "finished track", "", TransferStatus.FINISHED],
        ], load_only_finished=True)

        self.assertEqual("finished track", transfer.virtual_path)

    def test_writes_current_list_shape_and_reads_it_back(self):
        """Проверяет обратимость записи в текущем формате."""
        transfer = Transfer(
            "участник", "файл", "", size=30, file_attributes={FileAttribute.BITRATE: 128},
            status=TransferStatus.PAUSED, current_byte_offset=17)
        self.manager.transfers = {"first": transfer}

        with self.transfer_path.open("w", encoding="utf-8") as file_handle:
            self.manager._save_transfers_callback(file_handle)

        self.assertEqual([
            ["участник", "файл", "", TransferStatus.PAUSED, 30, 17, {"0": 128}],
        ], json.loads(self.transfer_path.read_text(encoding="utf-8")))
        restored, = self.manager._get_stored_transfers(str(self.transfer_path), self.manager._load_transfers_file)
        self.assertEqual(transfer.current_byte_offset, restored.current_byte_offset)
        self.assertEqual(transfer.file_attributes, restored.file_attributes)
