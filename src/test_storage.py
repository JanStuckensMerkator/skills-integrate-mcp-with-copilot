import json
import tempfile
import unittest
from pathlib import Path

from storage import ActivityStore


class ActivityStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp_dir.name)
        self.database_path = self.directory / "activities.sqlite3"
        self.definitions_path = self.directory / "activities.json"
        self.write_definitions(
            {
                "Chess Club": {
                    "description": "Play chess",
                    "schedule": "Friday",
                    "max_participants": 12,
                    "participants": ["seed@mergington.edu"],
                }
            }
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def write_definitions(self, definitions):
        self.definitions_path.write_text(
            json.dumps(definitions), encoding="utf-8"
        )

    def new_store(self):
        return ActivityStore(self.database_path, self.definitions_path)

    def test_activity_registrations_accounts_and_proposals_survive_restart(self):
        store = self.new_store()
        store.initialize()
        store.register("Chess Club", "new@mergington.edu")
        store.set_account_role("teacher@mergington.edu", "teacher")
        proposal_id = store.create_proposal(
            "Robotics Club",
            "Build and program robots",
            "Mondays",
            16,
            "teacher@mergington.edu",
        )

        reloaded_store = self.new_store()
        reloaded_store.initialize()

        self.assertEqual(
            reloaded_store.get_activities()["Chess Club"]["participants"],
            ["seed@mergington.edu", "new@mergington.edu"],
        )
        self.assertEqual(
            reloaded_store.get_account("teacher@mergington.edu"),
            {"email": "teacher@mergington.edu", "role": "teacher"},
        )
        self.assertEqual(
            reloaded_store.get_proposals(),
            [
                {
                    "id": proposal_id,
                    "activity_name": "Robotics Club",
                    "description": "Build and program robots",
                    "schedule": "Mondays",
                    "max_participants": 16,
                    "proposed_by": "teacher@mergington.edu",
                    "status": "pending",
                }
            ],
        )

    def test_definition_updates_preserve_existing_registrations(self):
        store = self.new_store()
        store.initialize()
        store.unregister("Chess Club", "seed@mergington.edu")
        self.write_definitions(
            {
                "Chess Club": {
                    "description": "Updated description",
                    "schedule": "Saturday",
                    "max_participants": 14,
                    "participants": ["seed@mergington.edu"],
                },
                "Robotics Club": {
                    "description": "Build robots",
                    "schedule": "Monday",
                    "max_participants": 8,
                    "participants": [],
                },
            }
        )

        reloaded_store = self.new_store()
        reloaded_store.initialize()
        activities = reloaded_store.get_activities()

        self.assertEqual(
            activities["Chess Club"],
            {
                "description": "Updated description",
                "schedule": "Saturday",
                "max_participants": 14,
                "participants": [],
            },
        )
        self.assertIn("Robotics Club", activities)

    def test_invalid_definitions_fail_clearly(self):
        self.definitions_path.write_text("{invalid", encoding="utf-8")

        with self.assertRaisesRegex(RuntimeError, "Invalid JSON"):
            self.new_store().initialize()


if __name__ == "__main__":
    unittest.main()
