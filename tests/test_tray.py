import queue
import unittest

from PIL import Image

from src.tray import TrayController


class TrayControllerTests(unittest.TestCase):
    def test_icon_receives_image_and_title_in_correct_fields(self):
        controller = TrayController(queue.SimpleQueue())

        self.assertIsInstance(controller.icon.icon, Image.Image)
        self.assertEqual(controller.icon.title, "Локальный транскрибатор")

    def test_menu_command_is_sent_without_using_tkinter(self):
        commands = queue.SimpleQueue()
        controller = TrayController(commands)

        controller._command("open_settings")

        self.assertEqual(commands.get_nowait(), "open_settings")

    def test_single_click_default_action_opens_settings(self):
        controller = TrayController(queue.SimpleQueue())
        first_item = next(iter(controller.icon.menu))

        self.assertTrue(first_item.default)
