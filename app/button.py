"""Doctor's push button: hold it and speak, let go and the words go to the website (like holding SPACE on the website).

Wiring: one leg of the button to GPIO26 (pin 37), the other leg to GND (pin 39). No resistor: the Pi's own pull-up is used.
Recording and sending work like speak.py: the USB microphone, then Whisper in the cloud; the website shows the text.

    /usr/bin/python3 button.py            # runs until stopped (ctl start runs it)
    /usr/bin/python3 button.py --check    # wiring test: prints every press and release for 30 s, records nothing
"""
import argparse, os, signal, subprocess, sys, threading, time
from gpiozero import Button

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cloud import send_speech

MIN_SECONDS = 0.4          # shorter presses are ignored, as on the website


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pin", type=int, default=26, help="GPIO number (not the pin number)")
    ap.add_argument("--mic", default="default", help="ALSA device; default = the microphone chosen on the desktop")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    button = Button(a.pin, pull_up=True, bounce_time=0.05)

    if a.check:
        print(f"Press the button a few times (30 s). Now: {'PRESSED' if button.is_pressed else 'released'}", flush=True)
        button.when_pressed = lambda: print(f"{time.strftime('%T')} pressed", flush=True)
        button.when_released = lambda: print(f"{time.strftime('%T')} released", flush=True)
        time.sleep(30)
        return

    state = {}

    def pressed():
        state["start"] = time.monotonic()
        state["rec"] = subprocess.Popen(["arecord", "-q", "-D", a.mic, "-f", "S16_LE", "-r", "16000", "-c", "1", "-t", "wav", "-"],
                                        stdout=subprocess.PIPE, stdin=subprocess.DEVNULL)
        state["parts"] = parts = []
        state["reader"] = threading.Thread(target=lambda: parts.append(state["rec"].stdout.read()), daemon=True)
        state["reader"].start()
        print(f"{time.strftime('%T')} button: listening", flush=True)

    def released():
        rec = state.pop("rec", None)
        if rec is None:
            return
        rec.terminate()
        state["reader"].join(timeout=3)
        seconds = time.monotonic() - state["start"]
        if seconds < MIN_SECONDS or not state["parts"]:
            print(f"button: too short ({seconds:.1f} s), not sent", flush=True)
            return
        threading.Thread(target=send, args=(state["parts"][0], seconds), daemon=True).start()   # the next press can start at once

    def send(wav, seconds):
        try:
            answer, took = send_speech(wav)
            print(f"button: {seconds:.1f} s of speech -> \"{answer['text']}\" ({took:.2f} s)", flush=True)
        except (OSError, ValueError) as error:
            print(f"button: NOT sent ({error})", flush=True)

    button.when_pressed, button.when_released = pressed, released
    print(f"button ready on GPIO{a.pin}, microphone '{a.mic}'", flush=True)
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: sys.exit(0))
    while True:
        signal.pause()


if __name__ == "__main__":
    main()
