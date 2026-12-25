import { request, holdToTalk, memory } from "./api.js";

const $ = id => document.getElementById(id);
const clock = iso => new Date(iso).toLocaleTimeString("en-GB");
let lastId = Number(memory.get("signbridge-visit")) || 0;       // "New visit" hides older lines, it never deletes them

$("date").textContent = new Date().toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" });

function show(message) {
  const line = document.createElement("li");
  line.className = message.side;
  const time = document.createElement("time"), who = document.createElement("span"), text = document.createElement("p");
  time.textContent = clock(message.created_at);
  who.textContent = message.side === "doctor" ? "Doctor" : "Patient";
  text.textContent = message.text;
  line.append(time, who, text);
  if (message.sign) {
    const detail = document.createElement("small");
    detail.textContent = `sign: ${message.sign}` + (message.confidence ? `, ${Math.round(message.confidence * 100)}% sure` : "")
                       + (message.distance_cm ? `, ${Math.round(message.distance_cm)} cm away` : "");
    line.append(detail);
  }
  $("lines").append(line);
  $("lines").scrollTop = $("lines").scrollHeight;

  if (message.side === "doctor") $("words").textContent = message.text;
  if (message.sign?.split("+").includes("help") && Date.now() - new Date(message.created_at) < 120000) {      // not for old lines after a reload
    $("help").hidden = false;
    $("help").firstElementChild.textContent = `The patient asked for help at ${clock(message.created_at)}`;
  }
}

let busy = false;
async function refresh() {
  if (busy || document.hidden) return;                          // a hidden tab asks for nothing
  busy = true;
  try {
    for (const message of await request(`/api/messages?after=${lastId}`)) { lastId = message.id; show(message); }
    $("link").textContent = "connected";
    $("link").className = "";
  } catch {
    $("link").textContent = "no connection, trying again";
    $("link").className = "lost";
  }
  busy = false;
}
refresh();
setInterval(refresh, 1000);

holdToTalk($("talk"), {
  onStart() { $("note").textContent = "Listening"; },
  async onAudio(audio) {
    $("note").textContent = "Writing";
    try {
      await request("/api/speech", { method: "POST", body: audio });
      $("note").textContent = "";
      refresh();
    } catch (error) { $("note").textContent = error.message; }
  },
  onError(error) { $("note").textContent = error.message; },
});

$("help").querySelector("button").onclick = () => { $("help").hidden = true; };
$("fresh").onclick = () => {
  memory.set("signbridge-visit", lastId);
  $("lines").replaceChildren();
  $("words").textContent = " ";
  $("help").hidden = true;
};
