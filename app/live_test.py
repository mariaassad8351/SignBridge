"""SignBridge: live test that also produces the measured numbers for the report.

    python live_test.py                  # live predictions; every frame logged to results/live/live_log.csv
    python live_test.py --trials 10      # 10 guided trials per gesture -> live accuracy + response time
    python live_test.py --calibrate      # camera distance calibration (hand size in px vs ruler distance)
    python live_test.py --trials 2 --condition distance=100    # same guided trials at 100 cm; results are ADDED to conditions.csv
    python live_test.py --trials 2 --condition light=50        # same at 50 lux (phone light-meter app next to the hand)
    python live_test.py --idle 60        # 60 s of hands that are NOT signing -> how often a sign is announced by mistake
    add --camera 1, --camera http://<phone-ip>:8080/video, or --camera picam (Raspberry Pi ribbon camera) to use another camera
    add --cloud to send the patient's sentences to the website (see sentences.py and cloud.py)
    add --speak to say the patient's sentences on the speaker (see speaker.py)
    add --touch on a touch screen: full screen, tap = SPACE, tap the top bar = quit
    add --window x,y,width,height to place the camera picture yourself, for example next to the website (not full screen)

A hand counts as a sign only if the model's probability is at least --min-conf AND the fingers fit that sign
(--no-shape-check turns the second rule off). Otherwise the screen shows "no sign".

Keys: SPACE = start a trial / record a calibration point.  ESC or Q = quit.
Times are processing times on THIS machine (frame received -> prediction). Re-run on the Pi and report both.
"""
import argparse, csv, json, os, platform, signal, statistics, sys, time, urllib.request
import cv2
import numpy as np
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from camera import open_camera, shrink, put
from distance import K_ESTIMATE, DistanceWarning
from gesture_common import GestureClassifier, landmarks_to_array
from sentences import WAIT, SentenceBuilder
from gesture_rules import verdicts             # finger check: rejects a hand that is not making the predicted sign

MODEL_URL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
MODEL_PATH = os.path.join(HERE, "hand_landmarker.task")
WIN = "SignBridge live test"
CON = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11), (11, 12),
       (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17)]


class Stabilizer:
    """A sign is confirmed once the same label wins `frames` frames in a row with confidence >= `conf`."""
    def __init__(self, frames, conf):
        self.frames, self.conf = frames, conf
        self.reset()

    def reset(self):
        self.label, self.count = None, 0

    def update(self, label, conf):
        if label is None or conf < self.conf:
            self.reset()
            return None
        self.count = self.count + 1 if label == self.label else 1
        self.label = label
        return label if self.count >= self.frames else None


class PiOptions(mp_python.BaseOptions):
    """MediaPipe 0.10 uses one processor core on Linux. Three cores on the Raspberry Pi 4: 95 -> 53 ms per frame, same answers."""
    def to_pb2(self):
        from mediapipe.calculators.tensor.inference_calculator_pb2 import InferenceCalculatorOptions
        from mediapipe.tasks.cc.core.proto.acceleration_pb2 import Acceleration
        pb = super().to_pb2()
        pb.acceleration.CopyFrom(Acceleration(xnnpack=InferenceCalculatorOptions.Delegate.Xnnpack(num_threads=3)))
        return pb


class Pipeline:
    def __init__(self, model_dir, shape_check=True):
        self.shape_check = shape_check
        if not os.path.exists(MODEL_PATH):
            urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
        base = PiOptions if platform.machine() == "aarch64" else mp_python.BaseOptions
        self.det = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
            base_options=base(model_asset_buffer=open(MODEL_PATH, "rb").read()),   # bytes: works in folders with Arabic names
            running_mode=vision.RunningMode.VIDEO, num_hands=1))
        self.clf = GestureClassifier(model_dir)
        self.last_ts = 0

    def __call__(self, frame):
        """-> dict(label, conf, shape_ok, lms, palm_px, ms_landmarks, ms_model)"""
        ts = max(int(time.monotonic() * 1000), self.last_ts + 1)
        self.last_ts = ts
        h, w = frame.shape[:2]
        t0 = time.perf_counter()
        res = self.det.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,
                                                 data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)), ts)
        t1 = time.perf_counter()
        out = dict(label=None, conf=0.0, shape_ok=False, lms=None, palm_px=None, ms_landmarks=(t1 - t0) * 1000, ms_model=0.0)
        if res.hand_landmarks:
            lms = res.hand_landmarks[0]
            arr = landmarks_to_array(lms, w, h)
            label, conf, _ = self.clf.predict(arr)
            shape_ok = not self.shape_check or verdicts(arr[None], label)[0] != "wrong"
            out.update(label=label, conf=float(conf), shape_ok=bool(shape_ok), lms=lms,
                       palm_px=float(np.linalg.norm(arr[9, :2] - arr[0, :2])),
                       ms_model=(time.perf_counter() - t1) * 1000)
        return out


def draw_hand(view, lms):
    h, w = view.shape[:2]
    pts = [(int((1 - p.x) * w), int(p.y * h)) for p in lms]   # preview is mirrored
    for a, b in CON:
        cv2.line(view, pts[a], pts[b], (0, 220, 0), 2)


def overlay(view, top, bottom, big=None, big_color=(0, 220, 0)):
    h, w = view.shape[:2]
    shade = view.copy()
    cv2.rectangle(shade, (0, 0), (w, 34), (0, 0, 0), -1)
    cv2.rectangle(shade, (0, h - 34), (w, h), (0, 0, 0), -1)
    cv2.addWeighted(shade, 0.55, view, 0.45, 0, dst=view)
    put(view, top, (10, 23), 0.6)
    put(view, bottom, (10, h - 12), 0.55)
    if big:
        (tw, th), _ = cv2.getTextSize(big, cv2.FONT_HERSHEY_SIMPLEX, 1.6, 4)
        cv2.rectangle(view, ((w - tw) // 2 - 12, 48), ((w + tw) // 2 + 12, 60 + th + 10), (0, 0, 0), -1)
        put(view, big, ((w - tw) // 2, 60 + th), 1.6, big_color, 4)


def summarize(values):
    v = sorted(values)
    return dict(n=len(v), mean=round(statistics.mean(v), 1), median=round(statistics.median(v), 1),
                p95=round(v[min(len(v) - 1, int(0.95 * len(v)))], 1)) if v else {}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--camera", default="0")
    ap.add_argument("--no-shape-check", action="store_true", help="announce the model's guess for any hand")
    ap.add_argument("--model", default=os.path.join(HERE, "model"), help="folder with gesture_mlp.tflite and labels.json")
    ap.add_argument("--out", default=os.path.join("results", "live"))
    ap.add_argument("--trials", type=int, default=0, help="guided trials per gesture (0 = free live mode)")
    ap.add_argument("--condition", help="name=value of what you changed, for example distance=100 or light=50 (needs --trials)")
    ap.add_argument("--idle", type=float, default=0, help="seconds of hands that are not signing")
    ap.add_argument("--calibrate", action="store_true")
    ap.add_argument("--cloud", action="store_true", help="send the patient's sentences to the website")
    ap.add_argument("--speak", action="store_true", help="say the patient's sentences on the speaker")
    ap.add_argument("--touch", action="store_true", help="full screen; tap (or click) = SPACE, tap the top bar = quit")
    ap.add_argument("--window", help="x,y,width,height of the camera window in screen pixels")
    ap.add_argument("--distances", default="30,40,50,60,70,80,90,100", help="calibration distances in cm")
    ap.add_argument("--stable-frames", type=int, default=5, help="frames in a row needed to confirm a sign")
    ap.add_argument("--min-conf", type=float, default=0.9, help="smallest probability that counts as a sign")
    ap.add_argument("--timeout", type=float, default=5.0, help="seconds per trial before it counts as failed")
    a = ap.parse_args()
    if a.condition:
        name, _, value = a.condition.partition("=")
        if not name or not value or not a.trials:
            ap.error("--condition needs name=value and --trials, for example --trials 2 --condition distance=100")
    os.makedirs(a.out, exist_ok=True)

    pipe = Pipeline(a.model, not a.no_shape_check)
    stab = Stabilizer(a.stable_frames, a.min_conf)
    cap = open_camera(a.camera)
    if cap is None:
        raise SystemExit(f"Cannot open camera '{a.camera}'.")
    cal_path = os.path.join(a.out, "calibration.json")
    k_cm = json.load(open(cal_path))["k"] if os.path.exists(cal_path) and not a.calibrate else None

    k_rough = K_ESTIMATE if k_cm is None and a.camera == "picam" else None     # only shown and used for the warning, never saved or sent
    distance_warning = DistanceWarning()

    sender = None
    if a.cloud:
        from cloud import SentenceSender
        sender = SentenceSender()
    speaker = None
    if a.speak:
        from speaker import Speaker
        speaker = Speaker()
    builder = SentenceBuilder(pipe.clf.labels)
    sentence, sentence_time = "", 0.0
    gestures = pipe.clf.labels
    trials = [g for g in gestures for _ in range(a.trials)]
    distances = [float(d) for d in a.distances.split(",")]
    log_rows, trial_rows, cal_rows, idle_rows = [], [], [], []
    idle_hand, idle_last, idle_frames, idle_seconds = 0, None, 0, 0.0
    state, t_start, msg, samples = "wait", 0.0, "", []
    fps, t_prev = 0.0, time.perf_counter()
    cv2.namedWindow(WIN, cv2.WINDOW_NORMAL | cv2.WINDOW_GUI_NORMAL if a.touch or a.window else cv2.WINDOW_AUTOSIZE)   # GUI_NORMAL: no toolbar
    tapped = []
    if a.window:
        x, y, w, h = map(int, a.window.split(","))
        cv2.moveWindow(WIN, x, y)
        cv2.resizeWindow(WIN, w, h)
    elif a.touch:
        cv2.setWindowProperty(WIN, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
    if a.touch:
        cv2.setMouseCallback(WIN, lambda event, x, y, *_: tapped.append(27 if y < 34 else 32) if event == cv2.EVENT_LBUTTONDOWN else None)

    stop_asked = []                  # `kill <pid>` or Ctrl+C ends like ESC, so the results are still saved
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop_asked.append(1))

    try:
        while not stop_asked:
            ok, frame = cap.read()
            if not ok:
                print("Camera stopped sending frames.")
                break
            frame = shrink(frame)
            r = pipe(frame)
            confirmed = stab.update(r["label"] if r["shape_ok"] else None, r["conf"])
            now = time.perf_counter()
            fps = 0.9 * fps + 0.1 / max(now - t_prev, 1e-6) if fps else 1 / max(now - t_prev, 1e-6)
            t_prev = now
            ms_total = r["ms_landmarks"] + r["ms_model"]
            dist = k_cm / r["palm_px"] if k_cm and r["palm_px"] else None
            rough = k_rough / r["palm_px"] if k_rough and r["palm_px"] else None
            view = cv2.flip(frame, 1)
            if r["lms"] is not None:
                draw_hand(view, r["lms"])
            stats = f"{fps:4.1f} FPS | landmarks {r['ms_landmarks']:.0f} ms + model {r['ms_model']:.1f} ms"
            is_sign = r["shape_ok"] and r["conf"] >= a.min_conf
            pred = "no hand" if not r["label"] else f"{r['label']} {r['conf']:.2f}" if is_sign else "no sign"

            if a.calibrate:
                d = distances[len(cal_rows)] if len(cal_rows) < len(distances) else None
                if d is None:
                    break
                if state == "collect" and r["palm_px"]:
                    samples.append(r["palm_px"])
                    if len(samples) >= 15:
                        cal_rows.append(dict(distance_cm=d, palm_px=statistics.mean(samples), palm_px_sd=statistics.stdev(samples)))
                        state, samples = "wait", []
                if state == "wait":
                    hint = f"Open palm facing camera at {d:.0f} cm (use a ruler), then SPACE"
                elif r["palm_px"]:
                    hint = f"Hold still... {len(samples)}/15"
                else:
                    hint = "No hand found: keep the open palm in view, improve the light"
                overlay(view, f"CALIBRATION {len(cal_rows) + 1}/{len(distances)} | {stats}", hint, f"{d:.0f} cm")
            elif a.idle:
                if state == "run":
                    if now - t_start >= a.idle:
                        break
                    idle_hand += r["lms"] is not None
                    idle_frames += 1
                    idle_seconds = now - t_start          # the real length, also when ESC ends it early
                    if confirmed and confirmed != idle_last:
                        idle_rows.append(dict(t=round(now - t_start, 2), announced=confirmed))
                    idle_last = confirmed
                    hint = f"{a.idle - (now - t_start):.0f} s left: move, rest, hold a pen. NO sign.  announced: {len(idle_rows)}"
                else:
                    hint = "Hands in view but NOT signing. SPACE to start"
                overlay(view, f"IDLE TEST | {pred} | {stats}", hint, confirmed.upper() if confirmed and state == "run" else None, (0, 0, 255))
            elif trials:
                if len(trial_rows) >= len(trials):
                    break
                target = trials[len(trial_rows)]
                if state == "run":
                    elapsed = now - t_start
                    if confirmed or elapsed > a.timeout:
                        trial_rows.append(dict(target=target, predicted=confirmed or "timeout", correct=int(confirmed == target),
                                               response_ms=round(elapsed * 1000, 1) if confirmed else "",
                                               brightness=round(float(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).mean()), 1),
                                               palm_px=round(r["palm_px"], 1) if r["palm_px"] else ""))
                        msg = f"last: {'OK' if confirmed == target else 'WRONG'} ({confirmed or 'timeout'})"
                        state = "wait"
                overlay(view, f"TRIAL {len(trial_rows) + 1}/{len(trials)} | {stats}",
                        f"Make {target.upper()}, then press SPACE   {msg}" if state == "wait" else f"reading... {pred}",
                        target.upper(), (0, 200, 255))
            else:
                finished = builder.update(confirmed, r["conf"], now)
                for s in finished:
                    sentence, sentence_time = s["text"], now
                    print(f"{s['sign']}: {s['text']}")
                    if speaker:
                        speaker.say(s["sign"])
                    if sender:
                        sender.send(dict(s, distance_cm=round(dist, 1) if dist else None))
                log_rows.append(dict(t=round(time.time(), 3), fps=round(fps, 1), hand=int(r["label"] is not None),
                                     label=r["label"] or "", conf=round(r["conf"], 3), shape_ok=int(r["shape_ok"]), confirmed=confirmed or "",
                                     ms_landmarks=round(r["ms_landmarks"], 2), ms_model=round(r["ms_model"], 3),
                                     ms_total=round(ms_total, 2), palm_px=round(r["palm_px"], 1) if r["palm_px"] else "",
                                     distance_cm=round(dist, 1) if dist else "", sentence=" / ".join(s["sign"] for s in finished)))
                if builder.waiting:
                    hint = f"{builder.waiting['sign']} + ?   {max(WAIT - (now - builder.waiting_since), 0):.1f} s"
                else:
                    hint = sentence if now - sentence_time < 5 else "ESC to quit"
                overlay(view, (f"{dist:.0f} cm | " if dist else f"~{rough:.0f} cm (est.) | " if rough else "") + f"{pred} | {stats}",
                        hint, confirmed.upper() if confirmed else None)
                warning = distance_warning.update(dist or rough, now)
                if warning:
                    h, w = view.shape[:2]
                    cv2.rectangle(view, (0, h - 84), (w, h - 34), (0, 110, 255), -1)
                    put(view, warning, (14, h - 50), 0.95, (255, 255, 255), 2)

            cv2.imshow(WIN, view)
            k = cv2.waitKey(1) & 0xFF
            if tapped:
                k = tapped.pop()
                tapped.clear()
            if k in (27, ord("q"), ord("Q")):
                break
            if k == ord(" ") and state == "wait":
                state, t_start, samples = ("collect" if a.calibrate else "run"), time.perf_counter(), []
                stab.reset()
            try:
                if cv2.getWindowProperty(WIN, cv2.WND_PROP_VISIBLE) < 1:
                    break
            except cv2.error:
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()

    if idle_frames:
        save_csv(os.path.join(a.out, "idle.csv"), idle_rows or [dict(t="", announced="")])
        report(os.path.join(a.out, "idle_summary.json"), dict(
            seconds=round(idle_seconds, 1), hand_in_view_share=round(idle_hand / idle_frames, 3), wrong_announcements=len(idle_rows),
            wrong_announcements_per_minute=round(len(idle_rows) / max(idle_seconds, 1) * 60, 2), min_conf=a.min_conf, stable_frames=a.stable_frames))
    if trial_rows and a.condition:
        add_csv(os.path.join(a.out, "conditions.csv"), [dict(condition=name, value=value, **x) for x in trial_rows])
        ok = statistics.mean(x["correct"] for x in trial_rows)
        print(f"{name} = {value}: {ok:.0%} correct in {len(trial_rows)} tries (added to conditions.csv)")
        return
    if log_rows:
        save_csv(os.path.join(a.out, "live_log.csv"), log_rows)
        hand = [x for x in log_rows if x["hand"]]
        s = dict(frames=len(log_rows), hand_found_rate=round(len(hand) / len(log_rows), 3),
                 fps=summarize([x["fps"] for x in log_rows[10:]]),
                 ms_landmarks=summarize([x["ms_landmarks"] for x in log_rows]),
                 ms_model=summarize([x["ms_model"] for x in hand]),
                 ms_total=summarize([x["ms_total"] for x in hand]))
        report(os.path.join(a.out, "live_summary.json"), s)
    if trial_rows:
        save_csv(os.path.join(a.out, "trials.csv"), trial_rows)
        per = {g: round(statistics.mean(x["correct"] for x in trial_rows if x["target"] == g), 3)
               for g in gestures if any(x["target"] == g for x in trial_rows)}
        s = dict(trials=len(trial_rows), live_accuracy=round(statistics.mean(x["correct"] for x in trial_rows), 3),
                 per_gesture_accuracy=per, stable_frames=a.stable_frames, min_conf=a.min_conf,
                 response_ms=summarize([x["response_ms"] for x in trial_rows if x["correct"]]))
        report(os.path.join(a.out, "trials_summary.json"), s)
    if len(cal_rows) >= 3:
        calibrate_report(cal_rows, a.out)


def calibrate_report(rows, out):
    """distance = k / palm_px (pinhole camera). Fit k by least squares; error from leave-one-out."""
    D = np.array([r["distance_cm"] for r in rows]); s = np.array([r["palm_px"] for r in rows])
    fit = lambda D, s: float(np.sum(D / s) / np.sum(1 / s ** 2))
    k = fit(D, s)
    for i, r in enumerate(rows):
        m = np.arange(len(rows)) != i
        r["estimate_loo_cm"] = round(fit(D[m], s[m]) / s[i], 1)
        r["error_cm"] = round(r["estimate_loo_cm"] - r["distance_cm"], 1)
    save_csv(os.path.join(out, "calibration.csv"), rows)
    errs = [abs(r["error_cm"]) for r in rows]
    report(os.path.join(out, "calibration.json"), dict(k=round(k, 2), formula="distance_cm = k / palm_px",
           mean_abs_error_cm=round(statistics.mean(errs), 1), max_abs_error_cm=round(max(errs), 1), points=len(rows)))


def when_closed(path, action):
    """Windows does not let us write a file that is open in Excel or WPS: ask to close it, so no measurement is lost."""
    while True:
        try:
            return action()
        except PermissionError:
            input(f"{path} is open in another program. Close it there WITHOUT saving, then press Enter here: ")


def keep_old(path):
    """An earlier run is never overwritten: its file is renamed to <name>_before_<time>.<ext>."""
    if os.path.exists(path):
        base, ext = os.path.splitext(path)
        when_closed(path, lambda: os.replace(path, f"{base}_before_{time.strftime('%Y%m%d_%H%M%S')}{ext}"))


def save_csv(path, rows):
    keep_old(path)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    print("saved", path)


def add_csv(path, rows):
    new = not os.path.exists(path)
    with when_closed(path, lambda: open(path, "a", newline="", encoding="utf-8")) as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        if new:
            w.writeheader()
        w.writerows(rows)
    print("added to", path)


def report(path, data):
    keep_old(path)
    json.dump(data, open(path, "w"), indent=2)
    print(json.dumps(data, indent=2))
    print("saved", path)


if __name__ == "__main__":
    main()
