import os
import unittest
from unittest.mock import patch

import disk_manager


class LoadConfigurationTests(unittest.TestCase):
    def test_requires_all_disk_identifiers(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, "USB_DRIVE_FRIENDLY_NAME"):
                disk_manager.load_configuration()

    def test_rejects_invalid_drive_letter(self):
        environment = {
            "USB_DRIVE_FRIENDLY_NAME": "Example Disk",
            "USB_DRIVE_SERIAL": "example-serial",
            "USB_DRIVE_UNIQUE_ID": "example-id",
            "USB_DRIVE_LETTER": "D:",
        }
        with patch.dict(os.environ, environment, clear=True):
            with self.assertRaisesRegex(ValueError, "single letter"):
                disk_manager.load_configuration()

    def test_loads_identifiers_and_normalizes_drive_letter(self):
        environment = {
            "USB_DRIVE_FRIENDLY_NAME": " Example Disk ",
            "USB_DRIVE_SERIAL": " example-serial ",
            "USB_DRIVE_UNIQUE_ID": " example-id ",
            "USB_DRIVE_LETTER": "d",
        }
        with patch.dict(os.environ, environment, clear=True):
            configuration = disk_manager.load_configuration()

        self.assertEqual(configuration.friendly_name, "Example Disk")
        self.assertEqual(configuration.serial_number, "example-serial")
        self.assertEqual(configuration.unique_id, "example-id")
        self.assertEqual(configuration.drive_letter, "D")


if __name__ == "__main__":
    unittest.main()
