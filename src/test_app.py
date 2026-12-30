import unittest
from unittest.mock import patch

from fastapi import HTTPException

import app
from storage import PersistenceError


class ActivityApiTests(unittest.TestCase):
    def test_signup_does_not_report_success_when_persistence_fails(self):
        with patch.object(app, "store") as store:
            store.register.side_effect = PersistenceError("database is read-only")

            with self.assertRaises(HTTPException) as raised:
                app.signup_for_activity("Chess Club", "student@mergington.edu")

        self.assertEqual(raised.exception.status_code, 503)
        self.assertEqual(
            raised.exception.detail,
            "Activity registration could not be saved",
        )


if __name__ == "__main__":
    unittest.main()
