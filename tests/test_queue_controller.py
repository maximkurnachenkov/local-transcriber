import unittest

from src.queue_controller import QueueController


class QueueControllerTests(unittest.TestCase):
    def test_check_now_restarts_a_queue_that_was_stopped(self):
        controller = QueueController()
        controller.queue = type("StoppedQueue", (), {"is_running": False})()
        started = []
        controller.start = lambda: started.append(True)  # type: ignore[method-assign]

        self.assertTrue(controller.check_now())
        self.assertEqual(started, [True])

    def test_check_now_wakes_a_waiting_queue(self):
        controller = QueueController()
        triggered = []
        controller.queue = type(
            "WaitingQueue",
            (),
            {"is_running": True, "trigger_now": lambda _self: triggered.append(True) or True},
        )()

        self.assertTrue(controller.check_now())
        self.assertEqual(triggered, [True])
