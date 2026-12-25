"""SignBridge: checks with plain geometry whether a hand really shows a sign (finger bends and directions, no AI).

Used twice: to clean the training photos (trials 2 and 3) and in live_test.py to refuse a hand that does not fit the
predicted sign. It never asks the classifier, so cleaning cannot leak the model's opinion into the data.
"""
import numpy as np

F = {"index": (5, 6, 7, 8), "middle": (9, 10, 11, 12), "ring": (13, 14, 15, 16), "pinky": (17, 18, 19, 20)}
# fingers that must be straight; every other finger must be folded. Thumb: True / False / None (does not matter)
SIGNS = {"yes": ("", True), "no": ("", True), "pain": ("", None), "help": ("index middle ring pinky", True), "fever": ("index middle", False),
         "dizzy": ("index middle ring pinky", False), "arthritis": ("index middle", True), "chest": ("pinky", True),
         "stomach": ("index pinky", None), "severe": ("index", None)}
STRAIGHT, FOLDED = 50.0, 75.0      # bend in degrees: clearly straight below, clearly folded above, unclear between


def _ang(a, b):
    return np.degrees(np.arccos(np.clip(np.sum(a * b, -1) / (np.linalg.norm(a, axis=-1) * np.linalg.norm(b, axis=-1) + 1e-6), -1, 1)))


def measure(L):
    """L: (n,21,3) pixel landmarks -> dict of (n,) arrays."""
    L = np.asarray(L, np.float32).reshape(-1, 21, 3)
    palm = np.linalg.norm(L[:, 9, :2] - L[:, 0, :2], axis=1) + 1e-6
    m = {}
    for k, (a, b, c, d) in F.items():
        m[k] = _ang(L[:, b] - L[:, a], L[:, d] - L[:, b])                    # bend between the first bone and the rest of the finger
    m["thumb_out"] = np.linalg.norm(L[:, 4, :2] - L[:, 5, :2], axis=1) / palm   # thumb tip to index knuckle
    m["thumb_bend"] = _ang(L[:, 3] - L[:, 2], L[:, 4] - L[:, 3])
    t = L[:, 4, :2] - L[:, 2, :2]
    m["thumb_dir"] = np.degrees(np.arctan2(-t[:, 1], t[:, 0]))                # 90 = up, -90 = down
    v = L[:, 9, :2] - L[:, 0, :2]
    m["palm_dir"] = np.degrees(np.arctan2(-v[:, 1], v[:, 0]))                 # 90 = fingers point up
    a, b = L[:, 5, :2] - L[:, 0, :2], L[:, 17, :2] - L[:, 0, :2]
    m["facing"] = (a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) / palm ** 2          # sign: palm or back of the hand toward the camera
    return m


def _wrap(a):
    return np.abs((a + 180) % 360 - 180)


def verdicts(L, sign):
    """'ok' (clearly this sign), 'wrong' (contradicts it) or 'unclear', for every hand in L."""
    L = np.asarray(L, np.float32).reshape(-1, 21, 3); m = measure(L)
    straight, thumb = SIGNS[sign]; straight = straight.split()
    wrong = np.zeros(len(L), bool); ok = np.ones(len(L), bool)
    for f in F:
        b = m[f]
        if f in straight: wrong |= b > FOLDED; ok &= b < STRAIGHT
        else: wrong |= b < STRAIGHT; ok &= b > FOLDED
    reach = np.linalg.norm(L[:, 4, :2] - L[:, 17, :2], axis=1) / (np.linalg.norm(L[:, 5, :2] - L[:, 17, :2], axis=1) + 1e-6)
    if thumb is True and sign in ("help", "arthritis"): ok &= reach > 1.25; wrong |= reach < 1.0
    if thumb is False: ok &= reach < 1.25; wrong |= reach > 1.6
    if sign in ("yes", "chest", "no"):
        off = _wrap(m["thumb_dir"] - (-90 if sign == "no" else 90))
        ok &= (off < 60) & (m["thumb_out"] > 0.4); wrong |= off > 90
    else:
        off = _wrap(m["palm_dir"] - 90); ok &= (off < 40) & (m["facing"] < 0); wrong |= off > 70
    return np.where(wrong, "wrong", np.where(ok, "ok", "unclear"))
