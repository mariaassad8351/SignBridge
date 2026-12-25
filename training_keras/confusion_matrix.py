"""Step 5 (optional). Draw which signs the final model mixes up, on people it never saw.

    python training_keras/confusion_matrix.py
"""
from data import LABELS, ROOT, load, numbers
import model                                        # hides TensorFlow's start-up messages
import tensorflow as tf
import matplotlib.pyplot as plt
from sklearn.metrics import ConfusionMatrixDisplay

photos = load("hagrid")
photos = photos[(photos.split == "test") & photos.found]
X, y = numbers(photos)
final = tf.keras.models.load_model(f"{ROOT}/training_keras/models/trial3_run1.keras")
answers = final.predict(X, verbose=0).argmax(axis=1)

ConfusionMatrixDisplay.from_predictions(y, answers, display_labels=LABELS, cmap="Blues", xticks_rotation=45)
plt.title(f"New people, photos where a hand was found ({len(y)})")
plt.xlabel("What the model said")
plt.ylabel("The real sign")
plt.tight_layout()
plt.savefig(f"{ROOT}/training_keras/confusion_matrix.png", dpi=150)
print("saved training_keras/confusion_matrix.png")
