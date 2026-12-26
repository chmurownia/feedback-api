# feedback-api

A public feedback API using API Gateway, Python Lambda and DynamoDB.

## API

`POST /feedback` accepts JSON with an integer `grade` from 1 to 6 and a
non-blank `feedback` string of up to 5,000 characters. The optional `name`
is a string of up to 100 characters; blank names are omitted. The response is
HTTP 201 with the saved item, including its generated `id` and `created_at`.
Invalid requests return HTTP 400.

```sh
curl -X POST "$API_URL/feedback" -H 'content-type: application/json' \
  -H "x-api-key: $API_KEY" \
  -d '{"name":"Alex","grade":5,"feedback":"Helpful class"}'
```

`GET /feedback` returns `{"items": [...], "next_token": ...}`. Results are
unordered and eventually consistent. To fetch all feedback, repeat the request
with `?next_token=<next_token>` until `next_token` is null. Each page contains
at most 100 items (and can contain fewer).

## Documentation

- Interactive Swagger UI: `GET $API_URL/docs`. Students can try requests
  directly from this page. It loads Swagger UI from the jsDelivr CDN.
- OpenAPI 3 spec: `GET $API_URL/openapi.json`.
- JavaScript guide for students: [docs/javascript.md](docs/javascript.md).

`/feedback` requests need the shared class key in an `x-api-key` header;
otherwise the API returns HTTP 401. `/docs` and `/openapi.json` are open. In
Swagger UI, click **Authorize** and paste the key. The key is shared, and any
key used in browser JavaScript is visible to whoever opens the page, so it
only keeps out people who do not have it. Feedback and names are visible to
every key holder, so do not submit sensitive information. CORS only limits
browser access; it is not authentication. Rate limits and Lambda concurrency
limits reduce, but do not prevent, abuse or AWS charges. Use per-user
authentication before storing anything private.

## Deployment

1. Create an S3 bucket for Terraform state in the target AWS region; enable
   versioning and restrict access. Terraform uses an S3 lock file in the same
   bucket. The bucket must exist before deployment and is not managed here.
2. Configure GitHub's AWS OIDC identity provider and an IAM deployment role
   that trusts this repository's `main` branch (subject
   `repo:chmurownia/feedback-api:ref:refs/heads/main`, audience
   `sts.amazonaws.com`). Grant the role permissions to manage the Terraform
   resources, pass the Lambda role, and read/write the state and lock objects
   and list the state bucket. Restrict its permissions to this deployment.
3. Set these GitHub Actions repository variables:
   - `AWS_REGION`: target region, also used for the state bucket.
   - `AWS_ROLE_ARN`: deployment role ARN assumed through OIDC.
   - `TF_STATE_BUCKET`: existing state bucket name.
   - `FEEDBACK_ALLOWED_ORIGIN`: exact website origin, e.g.
     `https://feedback.example.com`, without a trailing slash. Use a
     comma-separated list for several origins, e.g.
     `http://localhost:5500,https://students.example.com`. The Swagger page
     is served from the API itself, so it does not need an entry.
4. Set the GitHub Actions repository **secret** `FEEDBACK_API_KEY` to a random
   string of at least 16 characters (for example `openssl rand -hex 24`).
   Give it to students. To rotate it, change the secret and redeploy.
5. Push to `main` or run the **Deploy feedback API** workflow on `main`.
   Terraform stores state at `feedback-api/terraform.tfstate` and outputs
   `api_url` in the workflow log. Use that URL as `API_URL` above.

This configuration manages one deployment per AWS account/region and state
key. DynamoDB is on-demand with point-in-time recovery enabled. Removing
resources with Terraform can delete feedback; back up data before doing so.

## Local checks

```sh
python -m unittest discover -s tests -v
terraform -chdir=terraform fmt -check
terraform -chdir=terraform init -backend=false
terraform -chdir=terraform validate
```
