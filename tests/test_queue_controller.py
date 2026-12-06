import unittest

from src.queue_controller import QueueController


class QueueControllerTests(unittest.TestCase):
    def test_sessions_are_optional_in_the_standard_edition(self):
        folders = {
            "queue_input_dir": "in",
            "queue_sessions_dir": "",
            "queue_output_dir": "out",
            "queue_processed_dir": "processed",
            "queue_errors_dir": "errors",
        }
        self.assertTrue(QueueController(sessions_enabled=False).is_configured(folders))
        self.assertFalse(QueueController().is_configured(folders))

    def test_check_now_restarts_a_queue_that_was_stopped(self):
        controller = QueueController()
        controller.queue = type("StoppedQueue", (), {"is_running": False})()
        started = []
        controller.start = lambda *, force=False: started.append(force)  # type: ignore[method-assign]

        self.assertTrue(controller.check_now())
        self.assertEqual(started, [True])

    def test_check_now_wakes_a_waiting_queue(self):
        controller = QueueController()
        triggered = []
        controller.queue = type(
            "WaitingQueue",
            (),
            {"is_running": True, "trigger_now": lambda _self, force=False: triggered.append(force) or True},
        )()

        self.assertTrue(controller.check_now())
        self.assertEqual(triggered, [True])

    def test_start_does_not_repeat_a_check_for_an_running_queue(self):
        controller = QueueController()
        triggered = []
        controller.queue = type(
            "RunningQueue",
            (),
            {"is_running": True, "trigger_now": lambda _self: triggered.append(True)},
        )()
        controller.settings = lambda: {  # type: ignore[method-assign]
            "queue_input_dir": "in",
            "queue_sessions_dir": "sessions",
            "queue_output_dir": "out",
            "queue_processed_dir": "processed",
            "queue_errors_dir": "errors",
        }

        controller.start()

        self.assertEqual(triggered, [])
