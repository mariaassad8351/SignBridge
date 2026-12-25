"""Talks to the SignBridge backend (the cloud/ folder). Used by live_test.py (the patient's sentences) and speak.py (the doctor's speech).

The address and the access code are in cloud.json next to this file (not in git):
    {"url": "https://signbridge.<name>.workers.dev", "code": "<access code>"}
"""
import json, os, queue, threading, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "cloud.json")


def post(path, body, content_type):
    """-> (answer of the backend, seconds it took)"""
    config = json.load(open(CONFIG, encoding="utf-8"))
    request = urllib.request.Request(config["url"].rstrip("/") + path, data=body, method="POST", headers={
        "content-type": content_type, "x-access-code": config["code"], "user-agent": "signbridge-device"})
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=20) as answer:
            return json.load(answer), time.perf_counter() - start
    except urllib.error.HTTPError as error:
        raise OSError(f"the backend refused: {error.code} {error.read(200).decode(errors='replace')}")


def send_speech(wav):
    return post("/api/speech", wav, "audio/wav")


class SentenceSender:
    """Sends sentences from a background thread, so a slow connection never slows the camera down."""
    def __init__(self):
        self.queue = queue.Queue()
        threading.Thread(target=self._work, daemon=True).start()

    def send(self, sentence):
        self.queue.put(sentence)

    def _work(self):
        while True:
            sentence = self.queue.get()
            try:
                _, seconds = post("/api/sign", json.dumps(sentence).encode(), "application/json")
                print(f"cloud: \"{sentence['text']}\" saved in {seconds:.2f} s")
            except (OSError, ValueError) as error:
                print(f"cloud: \"{sentence['text']}\" was NOT saved ({error})")
