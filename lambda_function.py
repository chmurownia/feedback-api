import base64
import binascii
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


def handler(event, context):
    route = event.get("routeKey")
    if route == "POST /feedback":
        return create_feedback(event)
    if route == "GET /feedback":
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
