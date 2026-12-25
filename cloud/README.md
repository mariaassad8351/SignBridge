# SignBridge cloud

Both sides of the conversation meet here. Everything runs on Cloudflare's free plan, and only while a request is being answered.

| Part | Where | File |
|---|---|---|
| Website | Cloudflare static files | `public/` |
| Backend | Cloudflare Worker | `src/worker.js` |
| Database | Cloudflare D1 (SQLite), text only | `schema.sql` |
| Speech to text | Whisper large-v3-turbo on Workers AI | called in `src/worker.js` |

## What happens

1. **Patient:** `app/live_test.py --cloud` recognizes a sign on the Raspberry Pi and sends its sentence (`POST /api/sign`). Video never leaves the Pi.
2. **Doctor:** holds the button on the website, or uses `app/speak.py` on the Pi with a USB microphone. The recording goes to `POST /api/speech`, Whisper returns the text, and the recording is not stored.
3. **Website:** asks `GET /api/messages?after=<last line>` once a second and shows the new lines. The sign `help` raises a red alert.

Every request carries an access code, so only the team can use it.

## Run it

```bash
cd cloud
npm install
npx wrangler login                                              # once, opens the browser
npx wrangler d1 create signbridge                               # once: copy the database_id into wrangler.jsonc
npx wrangler d1 execute signbridge --remote --file schema.sql   # once
npx wrangler secret put ACCESS_CODE                             # once: type the access code
npx wrangler deploy                                             # prints the address
```

On the device, create `app/cloud.json`: `{"url": "<address>", "code": "<access code>"}`.

