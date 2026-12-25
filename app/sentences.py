"""Turns recognized signs into sentences.

phrases.json: one sentence per sign.   pairs.json: one sentence per pair of signs, in either order ("chest+pain").

A sign that is in some pair waits up to WAIT seconds for a second sign. A known pair becomes one sentence at once;
otherwise each sign becomes its own sentence. Signs that are in no pair (yes, no) never wait.
"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
PHRASES = json.load(open(os.path.join(HERE, "phrases.json"), encoding="utf-8"))
PAIRS = json.load(open(os.path.join(HERE, "pairs.json"), encoding="utf-8"))
CAN_PAIR = {sign for key in PAIRS for sign in key.split("+")}

WAIT = 2.0              # seconds to wait for a second sign
REPEAT_AFTER = 3.0      # a sign that is held, or lost for less than this, counts once


class SentenceBuilder:
    def __init__(self, labels):
        unknown = [key for key in PAIRS if key != "+".join(sorted(key.split("+"))) or not set(key.split("+")) <= set(labels)]
        if unknown or set(labels) - set(PHRASES):
            raise SystemExit(f"phrases.json / pairs.json do not fit the signs: {unknown or set(labels) - set(PHRASES)}")
        self.waiting, self.waiting_since = None, 0.0
        self.last_sign, self.last_seen = None, 0.0

    def update(self, sign, confidence, now):
        """Call for every frame (sign = None when nothing is confirmed) -> list of finished sentences."""
        done = []
        if sign:
            is_new = sign != self.last_sign or now - self.last_seen > REPEAT_AFTER
            self.last_sign, self.last_seen = sign, now
            if is_new:
                done += self._add(dict(sign=sign, text=PHRASES[sign], confidence=round(confidence, 3)), now)
        if self.waiting and now - self.waiting_since >= WAIT:
            done.append(self.waiting)
            self.waiting = None
        return done

    def _add(self, new, now):
        first, self.waiting = self.waiting, None
        if first:
            key = "+".join(sorted((first["sign"], new["sign"])))
            if key in PAIRS:
                return [dict(sign=key, text=PAIRS[key], confidence=min(first["confidence"], new["confidence"]))]
        done = [first] if first else []
        if new["sign"] in CAN_PAIR:
            self.waiting, self.waiting_since = new, now
        else:
            done.append(new)
        return done
