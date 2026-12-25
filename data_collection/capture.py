"""SignBridge: record gesture images for the dataset (laptop webcam or phone stream).

Record every gesture, one after another (recommended):
    python capture.py --person p3
Record one gesture only (an extra take, or to finish one you skipped):
    python capture.py --person p3 --label pain
Phone camera (IP Webcam app on the same Wi-Fi):
    python capture.py --person p1 --camera http://192.168.1.5:8080/video

Keys:  R or SPACE = start / pause    N = skip to the next gesture    Q or ESC = quit
(SPACE and ESC work with any keyboard language; R, N and Q need the English layout.)
--count is the TOTAL images per person per gesture. Re-running the same command continues
where it stopped. Raise --count (e.g. 300) to add more images later.
Frames are saved RAW (not mirrored); only the on-screen preview is mirrored.
"""
import argparse, glob, os, re, time
import cv2

# Class labels = folder names. EDIT THIS before sending the script to the team.
# Everyone must use exactly the same list.
GESTURES = ["yes", "no", "help", "pain", "fever", "dizzy", "arthritis", "chest", "stomach", "severe"]

# What to do during each fifth of a take. Shown on screen while recording.
PHASES = [
    "Hand in the middle, about 50 cm away. Small, slow moves.",
    "Slowly twist your wrist left and right (a little).",
    "Tilt your fingers a bit toward, then away from, the camera.",
    "Move closer (30 cm), then farther (1 m). Keep the whole hand in view.",
    "Move your hand around the screen: left, right, up, down.",
]
COUNTDOWN_S = 2.0
MAX_WIDTH = 640
WIN = "SignBridge capture"
IS_WINDOWS = os.name == "nt"


def open_camera(spec):
    """Webcam index ("0", "1", ...) or a stream URL. Returns an opened VideoCapture or None."""
    if not spec.isdigit():
        cap = cv2.VideoCapture(spec)
        return cap if cap.isOpened() else None
    # On Windows, DirectShow opens fast; Media Foundation (MSMF) is the fallback for
    # cameras DirectShow can't read. Each backend must deliver a real frame to count.
    backends = [cv2.CAP_DSHOW, cv2.CAP_MSMF] if IS_WINDOWS else [cv2.CAP_ANY]
    for backend in backends:
        cap = cv2.VideoCapture(int(spec), backend)
        if cap.isOpened():
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            for _ in range(20):
                ok, _frame = cap.read()
                if ok:
                    return cap
        cap.release()
    return None


def existing_indices(folder, person):
    pat = re.compile(rf"^{re.escape(person)}_(\d+)\.jpg$")
    out = []
    for path in glob.glob(os.path.join(folder, f"{person}_*.jpg")):
        m = pat.match(os.path.basename(path))
        if m:
            out.append(int(m.group(1)))
    return out


def shrink(frame):
    h, w = frame.shape[:2]
    if w > MAX_WIDTH:
        frame = cv2.resize(frame, (MAX_WIDTH, round(h * MAX_WIDTH / w)), interpolation=cv2.INTER_AREA)
    return frame


def put(img, text, org, scale=0.6, color=(255, 255, 255), thick=1):
    cv2.putText(img, text, org, cv2.FONT_HERSHEY_SIMPLEX, scale, color, thick, cv2.LINE_AA)


def wrap(text, width, scale=0.55):
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if cv2.getTextSize(trial, cv2.FONT_HERSHEY_SIMPLEX, scale, 1)[0][0] > width and cur:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    return lines + [cur] if cur else lines


def draw(view, label, person, step, total, have, count, state, countdown_left):
    h, w = view.shape[:2]
    shade = view.copy()
    cv2.rectangle(shade, (0, 0), (w, 44), (0, 0, 0), -1)
    cv2.rectangle(shade, (0, h - 64), (w, h), (0, 0, 0), -1)
    cv2.addWeighted(shade, 0.55, view, 0.45, 0, dst=view)

    put(view, f"{step}/{total}  {label.upper()}   person {person}   {have}/{count}", (10, 22), 0.6)
    badge = {"rec": ("REC", (60, 60, 255)), "countdown": ("GET READY", (0, 200, 255)),
             "paused": ("PAUSED", (0, 200, 255)), "ready": ("READY", (0, 220, 0))}[state]
    tw = cv2.getTextSize(badge[0], cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)[0][0]
    put(view, badge[0], (w - tw - 10, 22), 0.6, badge[1], 2)
    cv2.rectangle(view, (10, 32), (w - 10, 38), (90, 90, 90), -1)
    cv2.rectangle(view, (10, 32), (10 + int((w - 20) * min(have / count, 1.0)), 38), (0, 220, 0), -1)

    if state == "rec":
        msg = PHASES[min(int(have / count * len(PHASES)), len(PHASES) - 1)]
    elif state == "countdown":
        msg = "Hold the gesture..."
        n = str(int(countdown_left) + 1)
        (nw, nh), _ = cv2.getTextSize(n, cv2.FONT_HERSHEY_SIMPLEX, 3, 6)
        cv2.circle(view, (w // 2, h // 2), 60, (0, 0, 0), -1, cv2.LINE_AA)
        put(view, n, ((w - nw) // 2, (h + nh) // 2), 3, (0, 200, 255), 6)
    else:
        msg = f"Make the {label.upper()} gesture with your RIGHT hand, then press SPACE."
    for i, line in enumerate(wrap(msg, w - 20)[:2]):
        put(view, line, (10, h - 42 + i * 20), 0.55, (255, 255, 255))
    put(view, "SPACE start/pause   N next gesture   ESC quit", (10, h - 6), 0.45, (180, 180, 180))


def record(cap, label, a, step, total):
    """Returns "done", "next" or "quit"."""
    folder = os.path.join(a.out, label)
    os.makedirs(folder, exist_ok=True)
    idx_list = existing_indices(folder, a.person)
    have, idx = len(idx_list), max(idx_list, default=0)
    if have >= a.count:
        print(f"[{step}/{total}] {label}: already has {have} images, skipping.")
        return "done"
    print(f"[{step}/{total}] {label}: {have}/{a.count} images. Press SPACE to start.")

    state, rec_at, last, fails = "ready", 0.0, 0.0, 0
    while have < a.count:
        ok, frame = cap.read()
        if not ok:
            fails += 1
            if fails > 30:
                print("The camera stopped sending frames.")
                return "quit"
            continue
        fails = 0
        frame = shrink(frame)
        now = time.time()
        if state == "countdown" and now >= rec_at:
            state = "rec"
        if state == "rec" and now - last >= 1.0 / a.fps:
            idx += 1
            have += 1
            last = now
            cv2.imwrite(os.path.join(folder, f"{a.person}_{idx:04d}.jpg"), frame)

        view = cv2.flip(frame, 1)
        draw(view, label, a.person, step, total, have, a.count, state, rec_at - now)
        cv2.imshow(WIN, view)
        k = cv2.waitKey(1) & 0xFF
        if k in (ord("r"), ord("R"), ord(" ")):
            if state in ("ready", "paused"):
                state, rec_at = "countdown", now + COUNTDOWN_S
            else:
                state = "paused"
        elif k in (ord("n"), ord("N")):
            print(f"  skipped {label} at {have}/{a.count}")
            return "next"
        elif k in (ord("q"), ord("Q"), 27):
            return "quit"
        try:
            if cv2.getWindowProperty(WIN, cv2.WND_PROP_VISIBLE) < 1:
                return "quit"
        except cv2.error:
            return "quit"
    print(f"  done: {have} images in {folder}")
    return "done"


def main():
    ap = argparse.ArgumentParser(description="Record gesture images. Keys: SPACE start/pause, N next, ESC quit.")
    ap.add_argument("--person", required=True, help="your id from the team list, e.g. p3 (letters/numbers only)")
    ap.add_argument("--label", help="record only this gesture (default: all gestures in order)")
    ap.add_argument("--count", type=int, default=200, help="total images per person per gesture")
    ap.add_argument("--camera", default="0", help="webcam index (0, 1, ...) or a stream URL")
    ap.add_argument("--out", default="dataset")
    ap.add_argument("--fps", type=float, default=4.0, help="images saved per second while recording")
    a = ap.parse_args()

    a.person = a.person.strip().lower()
    if not re.fullmatch(r"[a-z0-9]+", a.person):
        raise SystemExit("--person must be letters and numbers only, e.g. p3 (no spaces or underscores).")
    if a.label is not None:
        a.label = a.label.strip().lower()
        if a.label not in GESTURES:
            raise SystemExit(f"Unknown gesture '{a.label}'. Choose one of: {', '.join(GESTURES)}")
    labels = [a.label] if a.label else GESTURES

    cap = open_camera(a.camera)
    if cap is None:
        hint = "Close other apps using the camera (Zoom, Teams, Camera), or try --camera 1"
        raise SystemExit(f"Cannot open camera '{a.camera}'. {hint}")
    ok, frame = cap.read()
    if ok:
        print(f"Camera opened: {frame.shape[1]}x{frame.shape[0]}. Click the video window before pressing keys.")
    cv2.namedWindow(WIN, cv2.WINDOW_AUTOSIZE)

    try:
        for i, label in enumerate(labels, 1):
            if record(cap, label, a, i, len(labels)) == "quit":
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()

    print(f"\nImages for person {a.person}:")
    missing = []
    for label in GESTURES:
        n = len(existing_indices(os.path.join(a.out, label), a.person))
        unfinished = label in labels and n < a.count
        print(f"  {label:<12}{n:>5}{'   <- not finished' if unfinished else ''}")
        if unfinished:
            missing.append(label)
    if missing:
        print("Run the same command again to finish the missing gestures.")
    else:
        print(f"All done. Zip the '{a.out}' folder and send it.")


if __name__ == "__main__":
    main()
