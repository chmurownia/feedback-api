# Using the Feedback API from JavaScript

Your teacher will give you the API URL. In the examples it is called `API_URL`
(for example `https://abc123.execute-api.eu-central-1.amazonaws.com`, with no
trailing slash).

Your teacher will also give you the API key. Send it in the `x-api-key`
header on every `/feedback` request. Without it the API answers `401`.

You can try every request first in the interactive docs at `API_URL/docs`.
Open the page, click **Authorize** and paste the key, pick an endpoint, click **Try it out**, then **Execute**.

Everyone with the key can read what you send, so do not submit passwords or
personal data. Do not publish the key (for example in a public repository).

## Where your code runs

- **Node.js 18 or newer** (run `node app.mjs`): works without extra setup.
- **A web page in the browser**: the browser only allows the call if your
  page's origin was added to the API's allowed origins. An origin is the
  scheme, host and port, for example `http://localhost:5500` or
  `https://yourname.github.io`. If you see a `CORS` error in the browser
  console, ask your teacher to add your origin.

## Send feedback (POST /feedback)

Fields:

| Field      | Type    | Required | Rule                         |
|------------|---------|----------|------------------------------|
| `grade`    | integer | yes      | from 1 to 6                  |
| `feedback` | string  | yes      | 1 to 5000 characters         |
| `name`     | string  | no       | up to 100 characters         |

```js
const API_URL = "https://YOUR-API-URL";
const API_KEY = "YOUR-API-KEY";

async function sendFeedback({ name, grade, feedback }) {
  const response = await fetch(`${API_URL}/feedback`, {
    method: "POST",
    headers: { "content-type": "application/json", "x-api-key": API_KEY },
    body: JSON.stringify({ name, grade, feedback }),
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error); // for example "Grade must be an integer from 1 to 6"
  }
  return data; // { id, grade, feedback, name, created_at }
}

sendFeedback({ name: "Alex", grade: 5, feedback: "Helpful class" })
  .then((item) => console.log("Saved:", item))
  .catch((error) => console.error("Failed:", error.message));
```

Use a number for `grade` (`5`, not `"5"`). The API returns status `201` when
the feedback is saved and `400` with `{ "error": "..." }` when the data is
invalid.

## Read feedback (GET /feedback)

The API returns at most 100 items per request, in no particular order. If
`next_token` in the answer is not `null`, there is more data: send the same
request again with `?next_token=...`.

```js
async function getAllFeedback() {
  const items = [];
  let nextToken = null;

  do {
    const url = new URL(`${API_URL}/feedback`);
    if (nextToken) url.searchParams.set("next_token", nextToken);

    const response = await fetch(url, { headers: { "x-api-key": API_KEY } });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error);

    items.push(...data.items);
    nextToken = data.next_token;
  } while (nextToken);

  return items;
}

getAllFeedback().then((items) => console.log(`Got ${items.length} items`, items));
```

## Small browser example

```html
<form id="form">
  <input name="name" placeholder="Name (optional)">
  <input name="grade" type="number" min="1" max="6" required>
  <textarea name="feedback" required></textarea>
  <button>Send</button>
</form>
<p id="result"></p>

<script>
  const API_URL = "https://YOUR-API-URL";
const API_KEY = "YOUR-API-KEY";

  document.getElementById("form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = new FormData(event.target);
    const response = await fetch(`${API_URL}/feedback`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-api-key": API_KEY },
      body: JSON.stringify({
        name: form.get("name"),
        grade: Number(form.get("grade")),
        feedback: form.get("feedback"),
      }),
    });
    const data = await response.json();
    document.getElementById("result").textContent = response.ok
      ? "Thank you!"
      : `Error: ${data.error}`;
  });
</script>
```

## Troubleshooting

| Symptom                              | Cause and fix                                              |
|--------------------------------------|------------------------------------------------------------|
| `CORS` error in the browser console  | Your page origin is not allowed. Ask your teacher.         |
| `400` "Grade must be an integer..."  | Send `grade` as a number from 1 to 6, not a string.        |
| `401` "Missing or invalid API key"   | Send the `x-api-key` header with the key from your teacher.|
| `400` "Invalid JSON body"            | Use `JSON.stringify` and the `content-type` header.        |
| `429 Too Many Requests`              | Too many requests at once. Wait a moment and retry.        |
