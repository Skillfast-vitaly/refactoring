from unittest import TestCase
from unittest.mock import patch

from pynicotine.transfers import Transfer
from pynicotine.transfers import Transfers
from pynicotine.transfers import TransferStatus


class TransferProgressTest(TestCase):
    def setUp(self):
        self.manager = object.__new__(Transfers)
        self.transfer = Transfer("alice", "track", "", size=1000)
        self.transfer.start_time = 100
        self.transfer.last_byte_offset = 100
        self.transfer.transferred_bytes_total = 100
        self.transfer.sock = object()

        core_patch = patch("pynicotine.transfers.core")
        self.core = core_patch.start()
        self.addCleanup(core_patch.stop)

        time_patch = patch("pynicotine.transfers.time")
        clock = time_patch.start()
        clock.monotonic.return_value = 110
        self.addCleanup(time_patch.stop)

    def update_progress(self, current_byte_offset=None, speed=None):
        self.manager._update_transfer_progress(
            self.transfer, self.transfer.sock, "test-bytes", current_byte_offset, speed)

    def test_records_progress_before_publishing_bytes_and_updates_speed_afterwards(self):
        """Проверяет порядок записи прогресса, статистики и расчёта скорости."""
        transfer = self.transfer

        def verify_fields_during_update(stat_id, fragment_size):
            self.assertEqual(("test-bytes", 200), (stat_id, fragment_size))
            self.assertEqual(TransferStatus.TRANSFERRING, transfer.status)
            self.assertEqual(300, transfer.transferred_bytes_total)
            self.assertEqual(0, transfer.avg_speed)
            transfer.size = 5000  # The estimate uses the original size for this update.

        self.core.statistics.append_stat_value.side_effect = verify_fields_during_update
        self.update_progress(current_byte_offset=300, speed=70)

        self.core.statistics.append_stat_value.assert_called_once_with("test-bytes", 200)
        self.assertEqual(300, transfer.current_byte_offset)
        self.assertEqual(300, transfer.last_byte_offset)
        self.assertEqual(10, transfer.time_elapsed)
        self.assertEqual(30, transfer.avg_speed)
        self.assertEqual(70, transfer.speed)
        self.assertEqual(10, transfer.time_left)

    def test_same_offset_uses_average_when_current_speed_is_zero(self):
        """Проверяет среднюю скорость при нулевой текущей."""
        self.update_progress(current_byte_offset=100, speed=0)

        self.core.statistics.append_stat_value.assert_not_called()
        self.assertEqual(100, self.transfer.transferred_bytes_total)
        self.assertEqual(10, self.transfer.speed)
        self.assertEqual(90, self.transfer.time_left)

    def test_missing_offset_keeps_existing_speed_and_clears_time_left(self):
        """Проверяет сохранение скорости и сброс остатка без смещения."""
        self.transfer.speed = 77
        self.transfer.time_left = 42
        self.transfer.retry_attempt = True

        self.update_progress()

        self.core.statistics.append_stat_value.assert_not_called()
        self.assertIsNone(self.transfer.current_byte_offset)
        self.assertEqual(77, self.transfer.speed)
        self.assertEqual(10, self.transfer.time_elapsed)
        self.assertEqual(0, self.transfer.time_left)
        self.assertFalse(self.transfer.retry_attempt)
