from collections import defaultdict
from unittest import TestCase
from unittest.mock import patch

from pynicotine.transfers import Transfer
from pynicotine.transfers import Transfers
from pynicotine.transfers import TransferStatus


class ActiveTransferAttemptTest(TestCase):
    def setUp(self):
        self.manager = object.__new__(Transfers)
        self.manager._name = "downloads"
        self.manager.active_users = defaultdict(dict)
        self.manager.total_bandwidth = 50
        self.transfer = Transfer("alice", "track", "")
        self.scheduler = self.patch_dependency("events")
        self.scheduler.schedule.return_value = 31
        self.core = self.patch_dependency("core")

    def patch_dependency(self, name):
        patcher = patch(f"pynicotine.transfers.{name}")
        self.addCleanup(patcher.stop)
        return patcher.start()

    def test_activation_registers_token_and_schedules_one_timeout(self):
        """Проверяет регистрацию токена и одного таймера."""
        self.manager._activate_transfer(self.transfer, token=17)

        self.assertIs(self.transfer, self.manager.active_users["alice"][17])
        self.assertEqual(TransferStatus.GETTING_STATUS, self.transfer.status)
        self.assertEqual(17, self.transfer.token)
        self.assertEqual(31, self.transfer.request_timer_id)
        self.assertIsNone(self.transfer.sock)
        self.core.users.watch_user.assert_called_once_with("alice", context="downloads")
        self.scheduler.schedule.assert_called_once_with(
            delay=45, callback=self.manager._transfer_timeout, callback_args=(self.transfer,))

    def test_deactivation_cancels_timer_once_and_discards_connection_state(self):
        """Проверяет однократную отмену таймера и сброс соединения."""
        self.manager._activate_transfer(self.transfer, token=17)
        self.transfer.sock = object()
        self.transfer.speed = 40
        self.transfer.avg_speed = 15

        self.assertTrue(self.manager._deactivate_transfer(self.transfer))
        self.assertFalse(self.manager._deactivate_transfer(self.transfer))

        self.assertNotIn("alice", self.manager.active_users)
        self.scheduler.cancel_scheduled.assert_called_once_with(31)
        self.assertIsNone(self.transfer.token)
        self.assertIsNone(self.transfer.sock)
        self.assertIsNone(self.transfer.request_timer_id)
        self.assertEqual(10, self.manager.total_bandwidth)
        self.assertEqual(15, self.transfer.speed)

    def test_next_attempt_owns_its_own_timer_and_token(self):
        """Проверяет отдельный таймер и токен следующей попытки."""
        self.manager._activate_transfer(self.transfer, token=17)
        self.manager._deactivate_transfer(self.transfer)
        self.scheduler.schedule.return_value = 53

        self.manager._activate_transfer(self.transfer, token=23)

        self.assertEqual({23}, set(self.manager.active_users["alice"]))
        self.assertEqual(23, self.transfer.token)
        self.assertEqual(53, self.transfer.request_timer_id)
        self.scheduler.cancel_scheduled.assert_called_once_with(31)
