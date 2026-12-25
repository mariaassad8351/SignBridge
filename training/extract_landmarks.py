"""Step 1. Photos -> hand landmarks (MediaPipe). Writes training/data/own_landmarks.csv and hagrid_landmarks.csv.

    python training/extract_landmarks.py own    <first recording folder> <second recording folder>
    python training/extract_landmarks.py hagrid <folder of cj-mills/hagrid-sample-30k-384p>

Every photo gets a row, also when MediaPipe finds no hand in it (found = False), so nothing is hidden.
"""
import collections, csv, glob, hashlib, json, os, random, sys
import cv2
import numpy as np
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
R = [f"r{i}" for i in range(63)]

# HaGRID gesture -> our sign. Only gestures with the same hand shape as one of our 10 signs are used.
HAGRID_TO_SIGN = dict(like="yes", dislike="no", palm="help", fist="pain", peace="fever", four="dizzy",
                      three2="arthritis", call="chest", rock="stomach", one="severe")
# Hands that show none of our signs. Never trained on: only used to test the probability threshold.
OTHER_HANDS = ["ok", "mute", "three", "peace_inverted", "two_up_inverted", "stop_inverted"]
PHOTOS_PER_SIGN, PHOTOS_PER_PERSON = 650, 2


def make_detector():
    return vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=os.path.join(ROOT, "app", "hand_landmarker.task")),
        running_mode=vision.RunningMode.IMAGE, num_hands=1, min_hand_detection_confidence=0.5))


def landmarks(detector, image):
    """BGR image -> dict with found, hand and the 63 numbers (21 points x, y, z in pixels)."""
    h, w = image.shape[:2]
    res = detector.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(image, cv2.COLOR_BGR2RGB)))
    if not res.hand_landmarks:
        return dict(found=False)
    points = np.array([[p.x * w, p.y * h, p.z * w] for p in res.hand_landmarks[0]], np.float32).reshape(-1)
    return dict(found=True, hand=res.handedness[0][0].category_name, **{f"r{i}": round(float(x), 3) for i, x in enumerate(points)})


def write(path, columns, jobs):
    detector = make_detector()
    with open(path, "w", newline="") as f:
        out = csv.DictWriter(f, columns)
        out.writeheader()
        for meta, load in jobs:
            image = load()
            if image is not None:
                out.writerow({**meta, **landmarks(detector, image)})
    print("saved", path)


def own_jobs(first, second):
    """Photos that are identical in both recordings are kept once, as recording 1."""
    seen = set()
    for recording, folder in ((1, first), (2, second)):
        for path in sorted(glob.glob(f"{folder}/*/*.jpg")):
            label, name = os.path.basename(os.path.dirname(path)), os.path.basename(path)[:-4]
            key = hashlib.md5(open(path, "rb").read()).hexdigest()
            if label not in HAGRID_TO_SIGN.values() or key in seen:
                continue
            seen.add(key)
            person, idx = name.split("_")
            yield dict(key=key, recording=recording, label=label, person=person, idx=int(idx)), lambda p=path: cv2.imread(p)


def split_of(user_id):
    """60% of the HaGRID people train, 15% dev, 25% test. A person is never in two groups."""
    x = int(hashlib.md5(user_id.encode()).hexdigest(), 16) % 100
    return "train" if x < 60 else "dev" if x < 75 else "test"


def crop_hand(path, box):
    """Square cut-out around the labelled hand (2.2 x its size), enlarged to at least 320 px."""
    image = cv2.imread(path)
    if image is None:
        return None
    h, w = image.shape[:2]
    x, y, bw, bh = box[0] * w, box[1] * h, box[2] * w, box[3] * h
    side, cx, cy = max(bw, bh) * 2.2, x + bw / 2, y + bh / 2
    x0, y0, x1, y1 = [int(round(q)) for q in (max(0, cx - side / 2), max(0, cy - side / 2), min(w, cx + side / 2), min(h, cy + side / 2))]
    cut = image[y0:y1, x0:x1]
    if not cut.size:
        return None
    zoom = max(1.0, 320 / max(cut.shape[:2]))
    return cv2.resize(cut, None, fx=zoom, fy=zoom, interpolation=cv2.INTER_CUBIC)


def hagrid_jobs(folder):
    files = {os.path.basename(p)[:-4]: p for p in glob.glob(f"{folder}/**/*.jp*g", recursive=True)}
    signs, others = [], []
    for ann in sorted(glob.glob(f"{folder}/**/ann_train_val/*.json", recursive=True)):
        gesture, data = os.path.basename(ann)[:-5], json.load(open(ann))
        limit = PHOTOS_PER_SIGN if gesture in HAGRID_TO_SIGN else 170 if gesture in OTHER_HANDS else 0
        taken, per_person = 0, collections.Counter()
        for i in sorted(data, key=lambda s: hashlib.md5(s.encode()).hexdigest()):      # fixed shuffle
            if i not in files:
                continue
            a = data[i]
            for n, (box, label) in enumerate(zip(a["bboxes"], a["labels"])):
                if min(box[2] * 512, box[3] * 384) < 32:                               # hand too small
                    continue
                meta = dict(key=f"{i}_{n}", person=a["user_id"][:16], split=split_of(a["user_id"]), hagrid_gesture=label)
                load = lambda p=files[i], b=box: crop_hand(p, b)
                if label == gesture and taken < limit and per_person[a["user_id"]] < PHOTOS_PER_PERSON:
                    per_person[a["user_id"]] += 1
                    taken += 1
                    signs.append((dict(meta, label=HAGRID_TO_SIGN.get(gesture, "other")), load))
                elif label == "no_gesture":
                    others.append((dict(meta, label="other"), load))
    random.Random(0).shuffle(others)
    return signs + others[:1800]


if __name__ == "__main__":
    os.makedirs(os.path.join(HERE, "data"), exist_ok=True)
    if sys.argv[1] == "own":
        write(f"{HERE}/data/own_landmarks.csv", ["key", "recording", "label", "person", "idx", "found", "hand"] + R, own_jobs(*sys.argv[2:4]))
    else:
        write(f"{HERE}/data/hagrid_landmarks.csv", ["key", "label", "person", "split", "hagrid_gesture", "found", "hand"] + R, hagrid_jobs(sys.argv[2]))
