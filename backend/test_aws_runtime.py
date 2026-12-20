import copy
import json
import unittest
from unittest.mock import patch

import app
import aws_runtime
import presignup


def event(method, path, body=None, headers=None):
    return {
        "requestContext": {"http": {"method": method, "sourceIp": "127.0.0.1"}},
        "rawPath": path,
        "headers": headers or {},
        "body": None if body is None else json.dumps(body),
    }


class AwsRuntimeTest(unittest.TestCase):
    def test_health_returns_lambda_proxy_response(self):
        response = aws_runtime.lambda_handler(event("GET", "/api/health"), None)
        self.assertEqual(response["statusCode"], 200)
        self.assertEqual(json.loads(response["body"]), {"ok": True, "mode": "aws-staging"})

    def test_cors_allows_configured_frontend_origin_and_authorization_header(self):
        origin = "https://review.example.test"
        with patch.dict("os.environ", {"BLANKET_ALLOWED_ORIGINS": origin}):
            response = aws_runtime.lambda_handler(
                event("OPTIONS", "/inventory", headers={"origin": origin}), None
            )
        self.assertEqual(response["statusCode"], 204)
        self.assertEqual(response["headers"]["Access-Control-Allow-Origin"], origin)
        self.assertIn("Authorization", response["headers"]["Access-Control-Allow-Headers"])

    def test_api_gateway_health_route_does_not_require_a_cognito_token(self):
        response = aws_runtime.lambda_handler(event("GET", "/api/health"), None)
        self.assertEqual(response["statusCode"], 200)

    def test_protected_route_rejects_missing_authorization_header(self):
        with patch.object(app, "load", return_value=copy.deepcopy(app.SEED)):
            response = aws_runtime.lambda_handler(event("GET", "/api/auth/me"), None)
        self.assertEqual(response["statusCode"], 401)

    def test_only_the_configured_github_pages_origin_is_allowed(self):
        with patch.dict("os.environ", {
            "AWS_LAMBDA_FUNCTION_NAME": "staging-api",
            "BLANKET_ALLOWED_ORIGINS": "https://suchir7.github.io",
        }):
            valid = app.valid_origin("https://suchir7.github.io")
            invalid = app.valid_origin("https://preview.example.net")
        self.assertTrue(valid)
        self.assertFalse(invalid)

    def test_volunteer_signup_uses_verified_cognito_identity(self):
        claims = {
            "sub": "cognito-volunteer",
            "email": "volunteer@example.org",
            "name": "New Volunteer",
            "token_use": "id",
        }
        state = copy.deepcopy(app.SEED)
        with patch.object(app, "load", return_value=state), \
                patch.object(app, "save") as save, \
                patch.object(aws_runtime, "verify_cognito_id_token", return_value=claims):
            response = aws_runtime.lambda_handler(
                event(
                    "POST",
                    "/auth/signup",
                    {"accountType": "volunteer", "name": "Untrusted browser value"},
                    {"authorization": "Bearer verified-token"},
                ),
                None,
            )
        self.assertEqual(response["statusCode"], 201)
        user = json.loads(response["body"])["user"]
        self.assertEqual(user["name"], "New Volunteer")
        self.assertEqual(user["role"], "volunteer")
        self.assertNotIn("cognitoSub", user)
        saved = save.call_args.args[0]
        self.assertEqual(saved["users"][0]["cognitoSub"], "cognito-volunteer")

    def test_pending_shelter_cannot_start_an_authenticated_session(self):
        state = copy.deepcopy(app.SEED)
        state["users"].append({
            "id": "shelter-pending",
            "cognitoSub": "cognito-shelter",
            "name": "Pending Shelter",
            "email": "shelter@example.org",
            "role": "shelter",
            "status": "pending_approval",
        })
        claims = {"sub": "cognito-shelter", "token_use": "id"}
        with patch.object(app, "load", return_value=state), \
                patch.object(aws_runtime, "verify_cognito_id_token", return_value=claims):
            response = aws_runtime.lambda_handler(
                event("GET", "/auth/me", headers={"authorization": "Bearer verified-token"}),
                None,
            )
        self.assertEqual(response["statusCode"], 403)
        self.assertIn("approval", json.loads(response["body"])["error"])

    def test_unsupported_method_and_oversized_body_are_rejected(self):
        unsupported = aws_runtime.lambda_handler(event("DELETE", "/inventory"), None)
        oversized = aws_runtime.lambda_handler(
            {**event("POST", "/auth/signup"), "body": "x" * 65537}, None
        )
        self.assertEqual(unsupported["statusCode"], 405)
        self.assertEqual(oversized["statusCode"], 413)

    def test_dynamodb_state_round_trips_as_one_document(self):
        class FakeTable:
            item = None

            def get_item(self, **kwargs):
                return {"Item": self.item} if self.item else {}

            def put_item(self, **kwargs):
                self.item = kwargs["Item"]

        table = FakeTable()
        state = copy.deepcopy(app.SEED)
        with patch.object(app, "dynamodb_table", return_value=table):
            app.save(state)
            loaded = app.load()
        self.assertEqual(json.loads(table.item["payload"]), state)
        self.assertEqual(loaded, state)

    def test_dynamodb_write_lock_release_aliases_owner_attribute(self):
        class FakeTable:
            delete_kwargs = None

            def delete_item(self, **kwargs):
                self.delete_kwargs = kwargs

        table = FakeTable()
        lock = app.DynamoWriteLock()
        lock.table = table
        lock.owner = "lock-owner"

        lock.__exit__(None, None, None)

        self.assertEqual(table.delete_kwargs["ConditionExpression"], "#owner = :owner")
        self.assertEqual(table.delete_kwargs["ExpressionAttributeNames"], {"#owner": "owner"})
        self.assertEqual(table.delete_kwargs["ExpressionAttributeValues"], {":owner": "lock-owner"})

    def test_presignup_auto_confirms_without_verifying_email(self):
        payload = {"response": {}}
        result = presignup.lambda_handler(payload, None)
        self.assertTrue(result["response"]["autoConfirmUser"])
        self.assertNotIn("autoVerifyEmail", result["response"])


if __name__ == "__main__":
    unittest.main()
