"""Shared by training, laptop tests and the Raspberry Pi.
Keeping preprocessing + inference in ONE file guarantees train/deploy consistency.
Pi needs only: numpy + (tflite_runtime OR ai_edge_litert) + mediapipe + opencv.
"""
import json
import os
import numpy as np

NUM_LANDMARKS = 21


def landmarks_to_array(hand_landmarks, width, height):
    """MediaPipe landmarks (normalized 0..1) -> (21,3) array in pixel units (aspect-ratio safe)."""
    return np.array([[p.x * width, p.y * height, p.z * width] for p in hand_landmarks],
                    dtype=np.float32)


def normalize_landmarks(lm):
    """(21,3) -> (63,) float32. Wrist becomes origin; divided by hand size (max wrist distance).
    Result is independent of where the hand is in the frame and how close it is."""
    lm = np.asarray(lm, dtype=np.float32).reshape(NUM_LANDMARKS, 3)
    lm = lm - lm[0]
    scale = float(np.linalg.norm(lm[:, :2], axis=1).max())
    if scale < 1e-6:
        scale = 1.0
    return (lm / scale).reshape(-1).astype(np.float32)


def _load_interpreter_class():
    try:
        from tflite_runtime.interpreter import Interpreter  # Raspberry Pi
        return Interpreter
    except ImportError:
        pass
    try:
        from ai_edge_litert.interpreter import Interpreter  # newer LiteRT package
        return Interpreter
    except ImportError:
        pass
    import tensorflow as tf  # laptop / Colab
    return tf.lite.Interpreter


class GestureClassifier:
    def __init__(self, model_dir):
        with open(os.path.join(model_dir, "labels.json"), encoding="utf-8") as f:
            self.labels = json.load(f)
        Interpreter = _load_interpreter_class()
        with open(os.path.join(model_dir, "gesture_mlp.tflite"), "rb") as f:
            self.interp = Interpreter(model_content=f.read())
        self.interp.allocate_tensors()
        self.inp = self.interp.get_input_details()[0]
        self.out = self.interp.get_output_details()[0]

    def predict_features(self, feats):
        x = np.asarray(feats, dtype=np.float32).reshape(1, -1)
        self.interp.set_tensor(self.inp["index"], x)
        self.interp.invoke()
        probs = self.interp.get_tensor(self.out["index"])[0]
        i = int(probs.argmax())
        return self.labels[i], float(probs[i]), probs

    def predict(self, landmarks_array):
        """landmarks_array: (21,3) from landmarks_to_array()."""
        return self.predict_features(normalize_landmarks(landmarks_array))
