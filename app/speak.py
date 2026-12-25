"""Doctor's side on the Raspberry Pi: record the USB microphone and send it to the backend, where Whisper writes the text.

    python speak.py                 # ENTER = start, ENTER = stop; the text appears here and on the website
    python speak.py --mic plughw:1  # another microphone (list them with: arecord -l)
"""
import argparse, subprocess, threading
from cloud import send_speech

parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("--mic", default="default")
mic = parser.parse_args().mic

while input("\nENTER to speak (Q to quit): ").strip().lower() != "q":
    recorder = subprocess.Popen(["arecord", "-q", "-D", mic, "-f", "S16_LE", "-r", "16000", "-c", "1", "-t", "wav", "-"],
                                stdout=subprocess.PIPE, stdin=subprocess.DEVNULL)
    parts = []
    reader = threading.Thread(target=lambda: parts.append(recorder.stdout.read()))
    reader.start()
    input("Speak now, then ENTER: ")
    recorder.terminate()
    reader.join()
    try:
        answer, seconds = send_speech(parts[0])
        print(f"{answer['text']}   ({seconds:.2f} s)")
    except OSError as error:
        print("Not sent:", error)
