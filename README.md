# SignBridge

A small device that helps deaf patients and doctors talk to each other. It runs on a Raspberry Pi 4.

- **Patient → doctor:** the patient makes a hand sign, and the device says a sentence.
- **Doctor → patient:** the doctor speaks, and the words appear on the screen.

![The 10 signs](docs/gesture_reference.png)

## How it works

1. MediaPipe finds 21 points on the hand.
2. Our neural network (Keras, 63 → 128 → 64 → 10) decides which of the 10 signs it is.
3. The sign counts only if the model is at least 90% sure, the fingers fit the sign, and it stays the same for 5 pictures.
4. The speaker says the sentence. Two signs can make one sentence: chest + pain = "I have chest pain."
5. The doctor's speech goes to Whisper in the cloud and comes back as text.

The video never leaves the Raspberry Pi. The website saves only text.

## Folders

| Folder | What is in it |
|---|---|
| `app/` | The program on the Raspberry Pi, the trained model and the voice files |
| `training_keras/` | The neural network, training, testing and conversion to TensorFlow Lite |
| `training/` | Turns photos into hand points |
| `data_collection/` | The program that takes the training photos |
| `cloud/` | The website, the database and speech to text ([how to set it up](cloud/README.md)) |

## Run it

**Windows:** install Python 3.12, then double-click `app/run_windows.bat`.

**Raspberry Pi (64-bit):**

```bash
bash app/run_pi.sh
```

The signs and the distance warning work without the website. For the website, set up `cloud/` first, write its address in the `SITE=` line of `app/run_pi.sh`, and create `app/cloud.json` with the address and your access code. Never upload `cloud.json`.

## Train it

Our training data is private, so it is not here. To train with your own photos:

1. Take the photos with `data_collection/capture.py`. The training code expects three people: p1, p2 and p3.
2. Download the [HaGRID sample](https://huggingface.co/datasets/cj-mills/hagrid-sample-30k-384p).
3. Turn both into hand points with `training/extract_landmarks.py`.
4. Follow [training_keras/README.md](training_keras/README.md).

## Limits

- 10 hand shapes chosen for this project. It is not official Egyptian Sign Language.
- Still signs only, with the right hand, 30 to 100 cm from the camera.
- Speech to text needs the internet.
- It helps with simple communication. It does not diagnose, and it does not replace an interpreter.

## Thanks to

- [HaGRID](https://github.com/hukenovs/hagrid) (CC BY-SA 4.0): training photos and the example pictures above
- [MediaPipe](https://github.com/google-ai-edge/mediapipe): hand points
- [Whisper](https://github.com/openai/whisper): speech to text
- [Piper](https://github.com/OHF-Voice/piper1-gpl): the voice
