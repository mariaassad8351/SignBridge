"""Hand distance from the palm's size in the picture (pinhole camera: distance = k / palm_px), and the too close / too far warning.

k is measured with a tape measure (live_test.py --calibrate -> calibration.json). Until that is done, a ROUGH ESTIMATE is used for
the Raspberry Pi Camera Module 2, from its data sheet: lens 3.04 mm, sensor 3.68 mm wide, whole sensor shrunk to 640 px.
"""
PALM_CM = 9.6                                    # wrist to base of the middle finger, measured with a ruler on one hand
K_ESTIMATE = 3.04 / 3.68 * 640 * PALM_CM         # = 5075 cm x px, calculated, NOT measured
NEAR_CM, FAR_CM = 30, 100                        # the range tested by the team
WAIT_SECONDS = 1.0                               # the distance must be wrong this long, so the warning does not flicker


class DistanceWarning:
    def __init__(self):
        self.side, self.since = None, 0.0

    def update(self, cm, now):
        """cm = None when no hand is seen. -> the text to show, or None"""
        side = None if cm is None else "near" if cm < NEAR_CM else "far" if cm > FAR_CM else None
        if side != self.side:
            self.side, self.since = side, now
        if side is None or now - self.since < WAIT_SECONDS:
            return None
        return "Too close: move your hand back" if side == "near" else "Too far: move your hand closer"
