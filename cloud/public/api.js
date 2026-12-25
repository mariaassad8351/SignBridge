// Shared by both pages: the access code, requests to the backend, and the microphone.

const codeKey = "signbridge-code";
const memory = {                                   // private windows may block localStorage
  get(key) { try { return localStorage.getItem(key); } catch { return null; } },
  set(key, value) { try { localStorage.setItem(key, value); } catch { /* not remembered, still works */ } },
};
let code = memory.get(codeKey) ?? "";

export { memory };

export async function request(path, options = {}) {
  const response = await fetch(path, { ...options, headers: { ...options.headers, "x-access-code": code } });
  if (response.status === 401) { await askForCode(); return request(path, options); }
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}

let asking = null;
function askForCode() {                            // one dialog, even if several requests fail together
  asking ??= new Promise(resolve => {
    const dialog = document.getElementById("code");
    dialog.querySelector("p").textContent = code ? "That code is not right. Try again." : "Type the access code of this device.";
    dialog.showModal();
    dialog.addEventListener("cancel", e => e.preventDefault());
    dialog.querySelector("form").onsubmit = () => {
      code = dialog.querySelector("input").value.trim();
      memory.set(codeKey, code);
      asking = null;
      resolve();
    };
  });
  return asking;
}

// Hold the button (or SPACE) and speak; releasing it calls onAudio(recording).
export function holdToTalk(button, { onStart, onAudio, onError }) {
  let stream = null, recorder = null, wanted = false, started = 0;

  async function start() {
    if (wanted || button.disabled) return;
    wanted = true;
    try {
      if (!navigator.mediaDevices) throw new Error("This browser gives no microphone here. Open the page in Chrome or Safari, not inside another app.");
      const firstTime = !stream;
      stream ??= await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1 } });   // stays open: the next press starts at once
      if (!wanted) return firstTime && onError(new Error("The microphone is ready. Now hold the button and speak."));   // let go while the browser was asking
      const parts = [];
      recorder = new MediaRecorder(stream);
      recorder.ondataavailable = e => parts.push(e.data);
      recorder.onstop = () => performance.now() - started < 400
        ? onError(new Error("Too short. Hold the button while you speak."))
        : onAudio(new Blob(parts, { type: recorder.mimeType }));
      recorder.start();
      started = performance.now();
      button.classList.add("recording");
      onStart();
    } catch (error) {
      wanted = false;
      const reasons = { NotAllowedError: "The microphone is blocked. Allow it for this site in the browser settings, then reload.",
                        NotFoundError: "No microphone was found on this device.", NotReadableError: "Another app is using the microphone." };
      onError(new Error(reasons[error.name] ?? error.message));
    }
  }

  function stop() {
    wanted = false;
    if (recorder?.state === "recording") { recorder.stop(); button.classList.remove("recording"); }
  }

  button.addEventListener("pointerdown", e => { if (e.button === 0) { button.setPointerCapture(e.pointerId); start(); } });
  button.addEventListener("pointerup", stop);
  button.addEventListener("pointercancel", stop);
  button.addEventListener("contextmenu", e => e.preventDefault());
  const isSpace = e => e.code === "Space" && !/INPUT|SELECT|TEXTAREA/.test(e.target.tagName) && !document.querySelector("dialog[open]");
  addEventListener("keydown", e => { if (isSpace(e)) { e.preventDefault(); if (!e.repeat) start(); } });
  addEventListener("keyup", e => { if (isSpace(e)) { e.preventDefault(); stop(); } });
  addEventListener("blur", stop);
}
