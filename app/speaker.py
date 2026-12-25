"""Says the patient's sentences to the doctor on the device's speaker. Used by live_test.py --speak.

The sentences were spoken once by Piper, a pretrained neural voice (speech/make_audio.py), and saved as audio/<sign>.wav.
Here they are only played, so speaking needs no internet and no computing time on the Raspberry Pi.

    python speaker.py               # test the speaker: says every sentence
    python speaker.py chest+pain    # says one sentence
"""
import json, os, queue, shutil, subprocess, sys, threading
from sentences import PAIRS, PHRASES

AUDIO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "audio")
PLAYERS = (["pw-play"], ["aplay", "-q"])        # pw-play uses the sound output chosen on the desktop


class Speaker:
    """Plays sentences one after the other in a background thread, so the camera never waits for the sound."""
    def __init__(self):
        sentences = {**PHRASES, **PAIRS}
        try:
            spoken = json.load(open(os.path.join(AUDIO, "sentences.json"), encoding="utf-8"))
        except FileNotFoundError:
            spoken = {}
        wrong = [sign for sign, text in sentences.items() if spoken.get(sign) != text or not os.path.exists(self.file(sign))]
        if wrong:           # otherwise the doctor could hear an older sentence than the one on the website
            raise SystemExit(f"The audio does not fit the sentences of {wrong}: run speech/make_audio.py")
        self.player = next((p for p in PLAYERS if shutil.which(p[0])), None)
        if not self.player:
            raise SystemExit("No audio player found (pw-play or aplay).")
        self.queue = queue.Queue()
        threading.Thread(target=self._work, daemon=True).start()

    @staticmethod
    def file(sign):
        return os.path.join(AUDIO, f"{sign}.wav")

    def say(self, sign):
        self.queue.put(sign)

    def _work(self):
        while True:
            sign = self.queue.get()
            played = subprocess.run(self.player + [self.file(sign)], stdin=subprocess.DEVNULL, capture_output=True, text=True)
            if played.returncode:
                print(f"speaker: \"{sign}\" was NOT played ({played.stderr.strip()})")
            self.queue.task_done()


if __name__ == "__main__":
    speaker = Speaker()
    for sign in sys.argv[1:] or [*PHRASES, *PAIRS]:
        if sign not in PHRASES and sign not in PAIRS:
            raise SystemExit(f"No sentence called {sign}.")
        print(sign)
        speaker.say(sign)
    speaker.queue.join()
