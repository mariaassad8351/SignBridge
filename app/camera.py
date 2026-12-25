"""Camera helpers for live_test.py. data_collection/capture.py has its own copy on purpose: it is sent around as one single file."""
import os, shutil, subprocess, threading
import cv2
import numpy as np

MAX_WIDTH = 640
IS_WINDOWS = os.name == "nt"


class NewestFrame:
    """A background thread calls put(); read() always returns the newest frame, so a slow computer never falls behind."""
    def __init__(self):
        self.frame, self.done, self.new = None, False, threading.Condition()

    def put(self, frame):                        # None = the camera stopped
        with self.new:
            if frame is None:
                self.done = True
            else:
                self.frame = frame
            self.new.notify()

    def read(self):
        with self.new:
            self.new.wait_for(lambda: self.frame is not None or self.done, timeout=10)
            frame, self.frame = self.frame, None
        return frame is not None, frame


class StreamCamera(NewestFrame):
    """Phone camera over Wi-Fi."""
    def __init__(self, url):
        super().__init__()
        self.cap = cv2.VideoCapture(url)
        self.thread = threading.Thread(target=self._receive, daemon=True)
        self.thread.start()

    def _receive(self):
        while not self.done:
            ok, frame = self.cap.read()
            self.put(frame if ok else None)

    def release(self):
        self.done = True
        self.thread.join(timeout=3)
        self.cap.release()


class PiCamera(NewestFrame):
    """Raspberry Pi ribbon camera: raw frames from rpicam-vid (part of Raspberry Pi OS)."""
    W, H = 640, 480

    def __init__(self):
        super().__init__()
        exe = shutil.which("rpicam-vid") or shutil.which("libcamera-vid")
        self.done, self.proc = exe is None, None
        if exe:
            self.proc = subprocess.Popen([exe, "-t", "0", "-n", "--codec", "yuv420", "--mode", "1640:1232",      # Camera Module 2: whole view, not a cut-out of the middle
                                          "--width", str(self.W), "--height", str(self.H), "--framerate", "30", "--flush", "-o", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            threading.Thread(target=self._receive, daemon=True).start()

    def _receive(self):
        size = self.W * self.H * 3 // 2
        while True:
            data = self.proc.stdout.read(size)
            if len(data) < size:
                return self.put(None)
            self.put(data)

    def read(self):
        ok, data = super().read()
        if not ok:
            return False, None
        return True, cv2.cvtColor(np.frombuffer(data, np.uint8).reshape(self.H * 3 // 2, self.W), cv2.COLOR_YUV2BGR_I420)

    def release(self):
        if self.proc:
            self.proc.terminate()
            self.proc.wait()


def open_camera(spec):
    """Webcam index ("0", "1", ...), a stream URL, or "picam" (Raspberry Pi ribbon camera). Returns an opened camera or None."""
    if spec == "picam":
        cap = PiCamera()
        if cap.read()[0]:
            return cap
        cap.release()
        return None
    if not spec.isdigit():
        cap = StreamCamera(spec)
        return cap if cap.cap.isOpened() else None
    # On Windows, DirectShow opens fast; Media Foundation (MSMF) is the fallback for
    # cameras DirectShow can't read. Each backend must deliver a real frame to count.
    backends = [cv2.CAP_DSHOW, cv2.CAP_MSMF] if IS_WINDOWS else [cv2.CAP_ANY]
    for backend in backends:
        cap = cv2.VideoCapture(int(spec), backend)
        if cap.isOpened():
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            if not IS_WINDOWS:
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)      # newest frame, no delay when the computer is slower than the camera
            for _ in range(20):
                ok, _frame = cap.read()
                if ok:
                    return cap
        cap.release()
    return None


def shrink(frame):
    h, w = frame.shape[:2]
    if w > MAX_WIDTH:
        frame = cv2.resize(frame, (MAX_WIDTH, round(h * MAX_WIDTH / w)), interpolation=cv2.INTER_AREA)
    return frame


def put(img, text, org, scale=0.6, color=(255, 255, 255), thick=1):
    cv2.putText(img, text, org, cv2.FONT_HERSHEY_SIMPLEX, scale, color, thick, cv2.LINE_AA)
