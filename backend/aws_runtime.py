import base64
import io
import json
import os
import uuid
from email.message import Message
from urllib.parse import urlparse

import app


_JWKS_CLIENT = None


class InvalidCognitoToken(Exception):
    pass


def verify_cognito_id_token(token):
    global _JWKS_CLIENT
    import jwt
    from jwt import PyJWKClient

    region = os.environ["COGNITO_REGION"]
    pool_id = os.environ["COGNITO_USER_POOL_ID"]
    client_id = os.environ["COGNITO_CLIENT_ID"]
    issuer = f"https://cognito-idp.{region}.amazonaws.com/{pool_id}"
    if _JWKS_CLIENT is None:
        _JWKS_CLIENT = PyJWKClient(f"{issuer}/.well-known/jwks.json", cache_jwk_set=True)
    try:
        key = _JWKS_CLIENT.get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            key.key,
            algorithms=["RS256"],
            audience=client_id,
            issuer=issuer,
            options={"require": ["exp", "iat", "sub", "token_use"]},
        )
        if claims.get("token_use") != "id":
            raise jwt.InvalidTokenError("Expected a Cognito ID token")
        return claims
    except jwt.InvalidTokenError as error:
        raise InvalidCognitoToken("Cognito ID token is invalid") from error


class LambdaAPI(app.API):
    def __init__(self, event):
        self._lambda_response = True
        self._claims = None
        self._claims_checked = False
        self.headers = Message()
        for name, value in (event.get("headers") or {}).items():
            self.headers[name] = value
        cookies = event.get("cookies") or []
        if cookies and not self.headers.get("Cookie"):
            self.headers["Cookie"] = "; ".join(cookies)

        request = event.get("requestContext", {}).get("http", {})
        self.command = str(request.get("method", "GET")).upper()
        self.path = event.get("rawPath", "/")
        if self.path == "/api":
            self.path = "/"
        elif self.path.startswith("/api/"):
            self.path = self.path[4:]
        query = event.get("rawQueryString", "")
        if query:
            self.path += "?" + query
        body = event.get("body") or ""
        encoded = body.encode("utf-8")
        if event.get("isBase64Encoded"):
            encoded = base64.b64decode(encoded, validate=True)
        if not self.headers.get("Content-Length"):
            self.headers["Content-Length"] = str(len(encoded))
        self.rfile = io.BytesIO(encoded)
        self.client_address = (request.get("sourceIp", "unknown"), 0)

    def send(self, status, obj=None, headers=None):
        response_headers = {
            "Content-Type": "application/json",
            "Cache-Control": "no-store",
        }
        origin = self.headers.get("Origin")
        if origin and app.valid_origin(origin):
            response_headers.update({
                "Access-Control-Allow-Origin": origin,
                "Access-Control-Allow-Headers": "Content-Type,Authorization",
                "Access-Control-Allow-Methods": "GET,POST,PATCH,OPTIONS",
                "Vary": "Origin",
            })
        for name, value in headers or []:
            response_headers[name] = value
        return {
            "statusCode": status,
            "headers": response_headers,
            "body": "" if obj is None else json.dumps(obj),
        }

    def claims(self):
        if self._claims_checked:
            return self._claims
        self._claims_checked = True
        authorization = self.headers.get("Authorization", "")
        scheme, separator, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not separator or not token:
            return None
        try:
            self._claims = verify_cognito_id_token(token)
        except InvalidCognitoToken:
            return None
        return self._claims

    def actor(self, db):
        claims = self.claims()
        if not claims:
            return None
        user = next(
            (item for item in db["users"] if item.get("cognitoSub") == claims["sub"]),
            None,
        )
        if not user:
            return None
        if user.get("status") != "active" and urlparse(self.path).path != "/auth/me":
            return None
        return user

    def signup(self, db, data):
        claims = self.claims()
        if not claims:
            return self.send(401, {"error": "Authentication required"})
        account_type = data.get("accountType")
        if account_type not in ("volunteer", "shelter"):
            return self.send(422, {"error": "Choose volunteer or shelter account type"})
        name = str(claims.get("name", "")).strip()
        email = app.normalized_email(claims.get("email"))
        if not name or len(name) > 100:
            return self.send(422, {"error": "Enter a name of at most 100 characters"})
        if not app.valid_email(email):
            return self.send(422, {"error": "Cognito account must include a valid email address"})
        if any(user.get("cognitoSub") == claims["sub"] for user in db["users"]):
            return self.send(409, {"error": "This Cognito account already has a Blanket Run profile"})
        if any(app.normalized_email(user.get("email")) == email for user in db["users"]):
            return self.send(409, {"error": "An account with this email already exists"})

        user = {
            "id": "user-" + uuid.uuid4().hex,
            "cognitoSub": claims["sub"],
            "name": name,
            "email": email,
            "role": account_type,
            "status": "active" if account_type == "volunteer" else "pending_approval",
            "createdAt": app.now(),
        }
        db["users"].append(user)
        if account_type == "volunteer":
            self.event(db, "VOLUNTEER_ACCOUNT_CREATED", user["id"])
            app.save(db)
            return self.send(201, {"user": app.public_user(user)})
        self.event(db, "SHELTER_ACCESS_REQUESTED", user["id"], meta={"email": email})
        app.save(db)
        return self.send(202, {
            "user": app.public_user(user),
            "message": "Shelter access is pending coordinator approval",
        })

    def do_GET(self):
        if not app.valid_origin(self.headers.get("Origin")):
            return self.send(403, {"error": "Origin is not allowed"})
        path = urlparse(self.path).path
        if path == "/health":
            return self.send(200, {"ok": True, "mode": "aws-staging"})
        if path == "/auth/me":
            with app.LOCK:
                db = app.load()
                actor = self.actor(db)
                if not actor:
                    return self.send(401, {"error": "Authentication required"})
                if actor.get("status") == "pending_approval":
                    return self.send(403, {"error": "Shelter access is awaiting coordinator approval"})
                if actor.get("status") != "active":
                    return self.send(403, {"error": "This account is not active"})
                return self.send(200, {"user": app.public_user(actor)})
        return super().do_GET()


def lambda_handler(event, context):
    method = str(event.get("requestContext", {}).get("http", {}).get("method", "GET")).upper()
    if method not in ("GET", "POST", "PATCH", "OPTIONS"):
        return LambdaAPI(event).send(405, {"error": "Method not allowed"})
    body = event.get("body") or ""
    if len(body) > 65536:
        return LambdaAPI(event).send(413, {"error": "Request body is too large"})
    handler = LambdaAPI(event)
    return getattr(handler, "do_" + method)()
