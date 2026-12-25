// SignBridge backend. Cloudflare runs it only while it answers a request, so there is no server to keep on.
//
//   POST /api/sign        the Pi sends a recognized sign (JSON)          -> saved
//   POST /api/speech      the doctor's voice (audio file)                -> Whisper -> saved
//   POST /api/transcribe  the same, for the accuracy test                -> Whisper -> NOT saved
//   GET  /api/messages    the website asks for lines newer than ?after=ID
//
// Every other path is a file of the website (public/). Every /api request must carry the access code in the x-access-code header.
import { Buffer } from "node:buffer";

const WHISPER = "@cf/openai/whisper-large-v3-turbo";
const MAX_AUDIO_BYTES = 2_000_000;      // about one minute of 16 kHz WAV

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.protocol === "http:" && url.hostname.endsWith(".workers.dev")) {     // browsers allow the microphone only on https
      url.protocol = "https:";
      return Response.redirect(url, 308);
    }
    if (!url.pathname.startsWith("/api/")) return env.ASSETS.fetch(request);     // the website

    if (!env.ACCESS_CODE || request.headers.get("x-access-code") !== env.ACCESS_CODE) {
      return reply({ error: "Wrong access code" }, 401);
    }
    try {
      switch (`${request.method} ${url.pathname}`) {
        case "POST /api/sign":       return reply(await saveSign(await request.json().catch(() => ({})), env));
        case "POST /api/speech":     return reply(await saveSpeech(await transcribe(request, env), env));
        case "POST /api/transcribe": return reply(await transcribe(request, env));
        case "GET /api/messages":    return reply(await newMessages(Number(url.searchParams.get("after")) || 0, env));
        default:                     return reply({ error: "Not found" }, 404);
      }
    } catch (error) {
      console.error(error);
      return error.status ? reply({ error: error.message }, error.status)
                          : reply({ error: "Whisper or the database did not answer" }, 500);
    }
  },
};

async function transcribe(request, env) {
  const audio = await request.arrayBuffer();
  if (audio.byteLength === 0) throw problem(400, "The recording is empty");
  if (audio.byteLength > MAX_AUDIO_BYTES) throw problem(413, "The recording is too long");

  const start = Date.now();
  const result = await env.AI.run(WHISPER, {
    audio: Buffer.from(audio).toString("base64"),
    language: "en",
    vad_filter: true,                   // skips silence, where Whisper tends to invent words
  });
  return { text: (result.text ?? "").trim(), whisper_ms: Date.now() - start };
}

async function saveSpeech({ text, whisper_ms }, env) {
  if (!text) throw problem(422, "No speech was heard");
  return insert(env, { side: "doctor", text, whisper_ms });
}

async function saveSign({ sign, text, confidence, distance_cm }, env) {
  if (typeof sign !== "string" || typeof text !== "string" || !sign || !text || text.length > 200) {
    throw problem(400, "A sign and its sentence are needed");
  }
  return insert(env, { side: "patient", text, sign: sign.slice(0, 30), confidence, distance_cm });
}

function insert(env, m) {
  return env.DB
    .prepare("INSERT INTO messages (side, text, sign, confidence, distance_cm, whisper_ms) VALUES (?, ?, ?, ?, ?, ?) RETURNING *")
    .bind(m.side, m.text, m.sign ?? null, Number(m.confidence) || null, Number(m.distance_cm) || null, m.whisper_ms ?? null)
    .first();
}

async function newMessages(after, env) {
  const { results } = await env.DB
    .prepare("SELECT * FROM (SELECT * FROM messages WHERE id > ? ORDER BY id DESC LIMIT 100) ORDER BY id")
    .bind(after)
    .all();
  return results;
}

function problem(status, message) {
  return Object.assign(new Error(message), { status });
}

function reply(data, status = 200) {
  return Response.json(data, { status, headers: { "cache-control": "no-store" } });
}
