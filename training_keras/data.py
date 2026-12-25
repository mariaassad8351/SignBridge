"""Step 1. Get the training data ready.

Each row of our tables is one photo: the 21 hand points MediaPipe found (x, y, z = 63 numbers) and the sign.
"""
import os, sys
import numpy as np
import pandas as pd
from scipy.spatial.transform import Rotation

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, f"{ROOT}/app")
from gesture_common import normalize_landmarks      # the same function the Raspberry Pi uses
from gesture_rules import verdicts                  # the finger check: does this hand really show the sign?

LABELS = ["arthritis", "chest", "dizzy", "fever", "help", "no", "pain", "severe", "stomach", "yes"]
STUDENTS = ["p1", "p2", "p3"]
POINTS = [f"r{i}" for i in range(63)]


def load(name):
    """Read one table: "own" (our photos) or "hagrid" (a public dataset, photos of many people)."""
    table = pd.read_csv(f"{ROOT}/training/data/{name}_landmarks.csv", dtype={"key": str, "person": str})
    if name == "hagrid":
        table = table[table.label.isin(LABELS)].reset_index(drop=True)
        left = table.hand == "Left"                 # our signs use the right hand, so mirror the left hands
        table.loc[left, POINTS[0::3]] *= -1         # every third number is an x
    table["good"] = False                           # good = a hand was found and its fingers fit the sign
    for sign in LABELS:
        rows = table.index[(table.label == sign) & table.found]
        table.loc[rows, "good"] = verdicts(table.loc[rows, POINTS].values, sign) != "wrong"
    return table


def numbers(table):
    """Table -> X (63 numbers per photo, wrist at zero, divided by the hand size) and y (the sign as 0 to 9)."""
    X = np.array([normalize_landmarks(hand) for hand in table[POINTS].values])
    y = np.array([LABELS.index(sign) for sign in table.label])
    return X, y


def add_turned_copies(X, y, copies, turn, tilt):
    """Augmentation: copies of every hand, turned and tilted by a random angle, so the model learns turned hands too."""
    all_X, all_y = [X], [y]
    for _ in range(copies):
        angles = np.random.uniform([-tilt, -tilt, -turn], [tilt, tilt, turn], (len(X), 3))
        rotation = Rotation.from_euler("xyz", np.repeat(angles, 21, axis=0), degrees=True)
        turned = rotation.apply(X.reshape(-1, 3)).reshape(-1, 21, 3)
        turned *= np.random.uniform(0.92, 1.08, (len(X), 1, 3))           # a little wider or longer
        all_X.append(np.array([normalize_landmarks(hand) for hand in turned]))
        all_y.append(y)
    return np.concatenate(all_X), np.concatenate(all_y)
