import base64
import importlib
import json
import os
import sys
import types
import unittest
from decimal import Decimal
from unittest.mock import MagicMock, patch


sys.modules.setdefault("boto3", types.ModuleType("boto3"))
app = importlib.import_module("lambda_function")


class FeedbackTests(unittest.TestCase):
    def setUp(self):
        self.table = MagicMock()
        self.resource = MagicMock()
        self.resource.Table.return_value = self.table
        self.env = patch.dict(os.environ, {"TABLE_NAME": "feedback", "API_KEY": "secret-key"})
        self.env.start()
        self.boto = patch.object(app.boto3, "resource", return_value=self.resource, create=True)
        self.boto.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(self.boto.stop)

    def invoke(self, route, **kwargs):
        kwargs.setdefault("headers", {"X-Api-Key": "secret-key"})
        result = app.handler({"routeKey": route, **kwargs}, None)
        return result["statusCode"], json.loads(result["body"])

    def test_submit_with_and_without_name(self):
        for name in (None, "  Ada  "):
            with self.subTest(name=name):
                body = {"grade": 6, "feedback": "Very helpful", "name": name}
                status, item = self.invoke("POST /feedback", body=json.dumps(body))
                self.assertEqual(status, 201)
                self.assertEqual(item["grade"], 6)
                self.assertEqual(item["feedback"], "Very helpful")
                self.assertEqual(item.get("name"), "Ada" if name else None)
                self.assertIn("id", item)
                self.assertIn("created_at", item)
                self.table.put_item.assert_called_with(Item=item)

    def test_encoded_body(self):
        body = base64.b64encode(b'{"grade":1,"feedback":"Good"}').decode()
        status, _ = self.invoke("POST /feedback", body=body, isBase64Encoded=True)
        self.assertEqual(status, 201)

    def test_reject_invalid_submissions(self):
        bodies = [
            "not json", "[]", "null", '{"grade": true, "feedback": "ok"}',
            '{"grade": 0, "feedback": "ok"}', '{"grade": 7, "feedback": "ok"}',
            '{"grade": 1.0, "feedback": "ok"}', '{"grade": 1, "feedback": " "}',
            '{"grade": 1, "feedback": 5}', '{"grade": 1, "feedback": "ok", "name": 3}',
            json.dumps({"grade": 1, "feedback": "x" * 5001}),
            json.dumps({"grade": 1, "feedback": "ok", "name": "x" * 101}),
            " " * 16001,
        ]
        for body in bodies:
            with self.subTest(body=body[:80]):
                status, _ = self.invoke("POST /feedback", body=body)
                self.assertEqual(status, 400)
        self.table.put_item.assert_not_called()
        status, _ = self.invoke("POST /feedback", body="!", isBase64Encoded=True)
        self.assertEqual(status, 400)

    def test_list_feedback_and_paginate(self):
        token = "b9ac3a1c-5f78-40f3-b176-7d2700601834"
        self.table.scan.return_value = {
            "Items": [{"id": token, "grade": Decimal("3"), "feedback": "Good"}],
            "LastEvaluatedKey": {"id": token},
        }
        status, body = self.invoke("GET /feedback")
        self.assertEqual(status, 200)
        self.assertEqual(body["items"][0]["grade"], 3)
        self.assertEqual(body["next_token"], token)
        self.table.scan.assert_called_with(Limit=100)
        self.table.scan.return_value = {"Items": []}
        status, body = self.invoke("GET /feedback", queryStringParameters={"next_token": token})
        self.assertEqual((status, body), (200, {"items": [], "next_token": None}))
        self.table.scan.assert_called_with(Limit=100, ExclusiveStartKey={"id": token})

    def test_reject_invalid_cursor_and_unknown_route(self):
        status, _ = self.invoke("GET /feedback", queryStringParameters={"next_token": "bad"})
        self.assertEqual(status, 400)
        self.table.scan.assert_not_called()
        status, _ = self.invoke("DELETE /feedback")
        self.assertEqual(status, 404)

    def test_docs_and_spec(self):
        result = app.handler({"routeKey": "GET /docs"}, None)
        self.assertEqual(result["statusCode"], 200)
        self.assertIn("text/html", result["headers"]["content-type"])
        self.assertIn("openapi.json", result["body"])
        status, spec = self.invoke("GET /openapi.json")
        self.assertEqual(status, 200)
        self.assertEqual(set(spec["paths"]["/feedback"]), {"get", "post"})

    def test_api_key_required(self):
        for headers in ({}, {"x-api-key": "wrong"}):
            for route in ("POST /feedback", "GET /feedback"):
                with self.subTest(route=route, headers=headers):
                    status, _ = self.invoke(route, headers=headers, body="{}")
                    self.assertEqual(status, 401)
        self.table.put_item.assert_not_called()
        self.table.scan.assert_not_called()
        with patch.dict(os.environ, {"API_KEY": ""}):
            status, _ = self.invoke("GET /feedback", headers={"x-api-key": ""})
            self.assertEqual(status, 401)
        result = app.handler({"routeKey": "GET /docs"}, None)
        self.assertEqual(result["statusCode"], 200)


if __name__ == "__main__":
    unittest.main()
