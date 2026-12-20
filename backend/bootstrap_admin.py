import argparse
import getpass
import os
import uuid

import boto3

import app


def main(argv=None):
    parser = argparse.ArgumentParser(description="Create a Blanket Run coordinator account.")
    parser.add_argument(
        "--allow-additional",
        action="store_true",
        help="Allow creating a coordinator when an active coordinator already exists.",
    )
    args = parser.parse_args(argv)

    region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION")
    pool_id = os.environ.get("COGNITO_USER_POOL_ID")
    if not region or not pool_id or not os.environ.get("DYNAMODB_TABLE"):
        raise SystemExit("Set AWS_REGION, COGNITO_USER_POOL_ID, and DYNAMODB_TABLE from the staging stack outputs.")

    name = input("Coordinator name: ").strip()
    email = app.normalized_email(input("Coordinator email: "))
    password = getpass.getpass("Coordinator password (12-128 characters): ")
    confirmation = getpass.getpass("Confirm password: ")
    if not name or len(name) > 100:
        raise SystemExit("Enter a name of at most 100 characters.")
    if not app.valid_email(email):
        raise SystemExit("Enter a valid email address.")
    if len(password) < app.PASSWORD_MIN_LENGTH or len(password) > app.PASSWORD_MAX_LENGTH:
        raise SystemExit(f"Password must be between {app.PASSWORD_MIN_LENGTH} and {app.PASSWORD_MAX_LENGTH} characters.")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")

    cognito = boto3.client("cognito-idp", region_name=region)
    existing = app.load()
    if not args.allow_additional and any(
        user.get("role") == "coordinator" and user.get("status") == "active"
        for user in existing["users"]
    ):
        raise SystemExit("An active coordinator already exists.")
    if any(app.normalized_email(user.get("email")) == email for user in existing["users"]):
        raise SystemExit("An account with this email already exists.")

    created = cognito.admin_create_user(
        UserPoolId=pool_id,
        Username=email,
        UserAttributes=[
            {"Name": "email", "Value": email},
            {"Name": "email_verified", "Value": "true"},
            {"Name": "name", "Value": name},
        ],
        MessageAction="SUPPRESS",
    )
    try:
        cognito.admin_set_user_password(
            UserPoolId=pool_id,
            Username=email,
            Password=password,
            Permanent=True,
        )
        with app.LOCK, app.STATE_WRITE_LOCK:
            db = app.load()
            if not args.allow_additional and any(
                user.get("role") == "coordinator" and user.get("status") == "active"
                for user in db["users"]
            ):
                raise RuntimeError("An active coordinator was created by another administrator.")
            if any(app.normalized_email(user.get("email")) == email for user in db["users"]):
                raise RuntimeError("An account with this email was created by another administrator.")
            attributes = {item["Name"]: item["Value"] for item in created["User"]["Attributes"]}
            user = {
                "id": "user-" + uuid.uuid4().hex,
                "cognitoSub": attributes["sub"],
                "name": name,
                "email": email,
                "role": "coordinator",
                "status": "active",
                "createdAt": app.now(),
            }
            db["users"].append(user)
            app.save(db)
    except Exception as error:
        try:
            cognito.admin_delete_user(UserPoolId=pool_id, Username=email)
        except Exception as cleanup_error:
            raise RuntimeError(
                f"Coordinator bootstrap failed and the Cognito user could not be removed: {cleanup_error}"
            ) from error
        raise

    print(f"Coordinator account created for {email}.")


if __name__ == "__main__":
    main()
