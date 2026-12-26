import base64
import binascii
import hmac
import json
import os
import uuid
from datetime import datetime, timezone

import boto3


def response(status, body):
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json"},
        "body": json.dumps(body),
    }


SWAGGER_UI_VERSION = "5.17.14"

DOCS_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Feedback API docs</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@%(v)s/swagger-ui.css">
</head>
<body>
  <div id="swagger-ui"></div>
  <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@%(v)s/swagger-ui-bundle.js"></script>
  <script>
    SwaggerUIBundle({ url: "openapi.json", dom_id: "#swagger-ui" });
  </script>
</body>
</html>
""" % {"v": SWAGGER_UI_VERSION}

FEEDBACK_ITEM = {
    "type": "object",
    "required": ["id", "grade", "feedback", "created_at"],
    "properties": {
        "id": {"type": "string", "format": "uuid"},
        "grade": {"type": "integer", "minimum": 1, "maximum": 6},
        "feedback": {"type": "string"},
        "name": {"type": "string"},
        "created_at": {"type": "string", "format": "date-time"},
    },
}


def error_response(description):
    return {
        "description": description,
        "content": {
            "application/json": {"schema": {"$ref": "#/components/schemas/Error"}}
        },
    }


OPENAPI_SPEC = {
    "openapi": "3.0.3",
    "info": {
        "title": "Feedback API",
        "version": "1.0.0",
        "description": (
            "Public API for submitting and reading class feedback. "
            "All data is public: do not submit sensitive information."
        ),
    },
    "servers": [{"url": "/"}],
    "security": [{"ApiKey": []}],
    "paths": {
        "/feedback": {
            "post": {
                "summary": "Submit feedback",
                "operationId": "createFeedback",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["grade", "feedback"],
                                "properties": {
                                    "grade": {"type": "integer", "minimum": 1, "maximum": 6},
                                    "feedback": {
                                        "type": "string",
                                        "minLength": 1,
                                        "maxLength": 5000,
                                    },
                                    "name": {"type": "string", "maxLength": 100},
                                },
                            },
                            "example": {
                                "name": "Alex",
                                "grade": 5,
                                "feedback": "Helpful class",
                            },
                        }
                    },
                },
                "responses": {
                    "201": {
                        "description": "Feedback saved",
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/FeedbackItem"}
                            }
                        },
                    },
                    "400": error_response("Invalid request"),
                    "401": error_response("Missing or invalid API key"),
                },
            },
            "get": {
                "summary": "List feedback",
                "description": (
                    "Returns up to 100 items, unordered. Repeat the request with "
                    "next_token until it is null to read everything."
                ),
                "operationId": "listFeedback",
                "parameters": [
                    {
                        "name": "next_token",
                        "in": "query",
                        "required": False,
                        "schema": {"type": "string", "format": "uuid"},
                    }
                ],
                "responses": {
                    "200": {
                        "description": "A page of feedback",
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "properties": {
                                        "items": {
                                            "type": "array",
                                            "items": {"$ref": "#/components/schemas/FeedbackItem"},
                                        },
                                        "next_token": {"type": "string", "nullable": True},
                                    },
                                }
                            }
                        },
                    },
                    "400": error_response("Invalid next_token"),
                    "401": error_response("Missing or invalid API key"),
                },
            },
        }
    },
    "components": {
        "securitySchemes": {
            "ApiKey": {"type": "apiKey", "in": "header", "name": "x-api-key"}
        },
        "schemas": {
            "FeedbackItem": FEEDBACK_ITEM,
            "Error": {
                "type": "object",
                "properties": {"error": {"type": "string"}},
            },
        }
    },
}


def api_key_valid(event):
    expected = os.environ.get("API_KEY", "")
    headers = event.get("headers") or {}
    provided = next(
        (v for k, v in headers.items() if k.lower() == "x-api-key"), ""
    )
    return bool(expected) and hmac.compare_digest(
        provided.encode("utf-8"), expected.encode("utf-8")
    )


def handler(event, context):
    route = event.get("routeKey")
    if route == "GET /docs":
        return {
            "statusCode": 200,
            "headers": {"content-type": "text/html; charset=utf-8"},
            "body": DOCS_HTML,
        }
    if route == "GET /openapi.json":
        return response(200, OPENAPI_SPEC)
    if route in ("POST /feedback", "GET /feedback"):
        if not api_key_valid(event):
            return response(401, {"error": "Missing or invalid API key"})
        if route == "POST /feedback":
            return create_feedback(event)
        return list_feedback(event)
    return response(404, {"error": "Not found"})


def create_feedback(event):
    try:
        body = event.get("body") or ""
        if event.get("isBase64Encoded"):
            body = base64.b64decode(body, validate=True).decode("utf-8")
        if len(body) > 16000:
            return response(400, {"error": "Request body is too large"})
        data = json.loads(body)
    except (ValueError, TypeError, UnicodeDecodeError, binascii.Error):
        return response(400, {"error": "Invalid JSON body"})

    if not isinstance(data, dict):
        return response(400, {"error": "Expected a JSON object"})
    grade = data.get("grade")
    feedback = data.get("feedback")
    name = data.get("name")
    if type(grade) is not int or not 1 <= grade <= 6:
        return response(400, {"error": "Grade must be an integer from 1 to 6"})
    if not isinstance(feedback, str) or not feedback.strip() or len(feedback) > 5000:
        return response(400, {"error": "Feedback must be 1 to 5000 characters"})
    if name is not None and (not isinstance(name, str) or len(name) > 100):
        return response(400, {"error": "Name must be at most 100 characters"})

    item = {
        "id": str(uuid.uuid4()),
        "grade": grade,
        "feedback": feedback,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    if name is not None and name.strip():
        item["name"] = name.strip()
    boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"]).put_item(Item=item)
    return response(201, item)


def list_feedback(event):
    token = (event.get("queryStringParameters") or {}).get("next_token")
    scan_args = {"Limit": 100}
    if token is not None:
        try:
            if str(uuid.UUID(token)) != token:
                raise ValueError
        except (ValueError, AttributeError, TypeError):
            return response(400, {"error": "Invalid next_token"})
        scan_args["ExclusiveStartKey"] = {"id": token}

    result = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"]).scan(**scan_args)
    items = result.get("Items", [])
    for item in items:
        item["grade"] = int(item["grade"])
    return response(
        200,
        {
            "items": items,
            "next_token": result.get("LastEvaluatedKey", {}).get("id"),
        },
    )
