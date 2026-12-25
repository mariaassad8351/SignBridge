"""Step 4. Convert the final model to TensorFlow Lite for the Raspberry Pi, and check the small file.

    python training_keras/convert.py
"""
import json, os
from data import LABELS, ROOT, load, numbers        # also lets us import the files in app/
from gesture_common import GestureClassifier        # the code that runs the model on the Raspberry Pi
import model                                        # hides TensorFlow's start-up messages
import tensorflow as tf

HERE = f"{ROOT}/training_keras"
OUT = f"{HERE}/pi_model"
os.makedirs(OUT, exist_ok=True)

# 1. Keras model -> small TensorFlow Lite file (weights stored as 8-bit numbers)
final = tf.keras.models.load_model(f"{HERE}/models/trial3_run1.keras")
converter = tf.lite.TFLiteConverter.from_keras_model(final)
converter.optimizations = [tf.lite.Optimize.DEFAULT]
small = converter.convert()
open(f"{OUT}/gesture_mlp.tflite", "wb").write(small)
json.dump(LABELS, open(f"{OUT}/labels.json", "w"))

# 2. Does the small file give the same answers? Try both on people the model never saw.
photos = load("hagrid")
photos = photos[(photos.split == "test") & photos.found]
X, y = numbers(photos)
big_answers = final.predict(X, verbose=0).argmax(axis=1)
pi = GestureClassifier(OUT)
small_answers = [LABELS.index(pi.predict_features(x)[0]) for x in X]

final.summary()
print(f"file size: {len(small) / 1024:.1f} KB")
print(f"same answer as the Keras model: {(big_answers == small_answers).sum()} of {len(X)} photos")
print(f"right sign, where a hand was found: Keras {(big_answers == y).mean():.1%}, small file {(small_answers == y).mean():.1%}")
