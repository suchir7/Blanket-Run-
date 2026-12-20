import copy
import os
import sys
import unittest
from contextlib import nullcontext
from unittest.mock import patch

import bootstrap_admin


class BootstrapAdminTests(unittest.TestCase):
    def setUp(self):
        self.active_coordinator = {
            "id": "coordinator-1",
            "cognitoSub": "sub-1",
            "name": "Existing Coordinator",
            "email": "existing@example.org",
            "role": "coordinator",
            "status": "active",
        }
        self.initial_state = {"users": [self.active_coordinator], "sessions": []}
        self.updated_state = copy.deepcopy(self.initial_state)

    def configure_mocks(self, app, boto3):
        app.normalized_email.side_effect = lambda value: value.strip().lower()
        app.valid_email.return_value = True
        app.PASSWORD_MIN_LENGTH = 12
        app.PASSWORD_MAX_LENGTH = 128
        app.LOCK = nullcontext()
        app.STATE_WRITE_LOCK = nullcontext()
        app.load.side_effect = [self.initial_state, self.updated_state]
        app.now.return_value = "2026-12-20T00:00:00+00:00"
        boto3.client.return_value.admin_create_user.return_value = {
            "User": {"Attributes": [{"Name": "sub", "Value": "sub-2"}]}
        }

    @patch("builtins.input", side_effect=["Second Coordinator", "second@example.org"])
    @patch("bootstrap_admin.getpass.getpass", side_effect=["long-enough-password", "long-enough-password"])
    @patch.dict(os.environ, {
        "AWS_REGION": "ap-south-2",
        "COGNITO_USER_POOL_ID": "pool-id",
        "DYNAMODB_TABLE": "table-name",
    })
    def test_allow_additional_creates_coordinator_when_one_exists(self, _passwords, _inputs):
        with patch.object(bootstrap_admin, "app") as app, patch.object(bootstrap_admin, "boto3") as boto3:
            self.configure_mocks(app, boto3)

            bootstrap_admin.main(["--allow-additional"])

            boto3.client.return_value.admin_create_user.assert_called_once()
            app.save.assert_called_once()
            users = app.save.call_args.args[0]["users"]
            self.assertEqual(len(users), 2)
            self.assertEqual(users[1]["cognitoSub"], "sub-2")
            self.assertEqual(users[1]["role"], "coordinator")
            self.assertEqual(users[1]["status"], "active")

    @patch("builtins.input", side_effect=["Second Coordinator", "second@example.org"])
    @patch("bootstrap_admin.getpass.getpass", side_effect=["long-enough-password", "long-enough-password"])
    @patch.dict(os.environ, {
        "AWS_REGION": "ap-south-2",
        "COGNITO_USER_POOL_ID": "pool-id",
        "DYNAMODB_TABLE": "table-name",
    })
    def test_default_bootstrap_still_rejects_second_coordinator(self, _passwords, _inputs):
        with patch.object(bootstrap_admin, "app") as app, patch.object(bootstrap_admin, "boto3") as boto3:
            self.configure_mocks(app, boto3)

            with self.assertRaisesRegex(SystemExit, "An active coordinator already exists"):
                bootstrap_admin.main([])

            boto3.client.return_value.admin_create_user.assert_not_called()
            app.save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
