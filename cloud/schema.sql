-- Every line of the conversation, from both sides. Text only: no audio and no video is stored.
CREATE TABLE IF NOT EXISTS messages (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  side        TEXT NOT NULL CHECK (side IN ('patient', 'doctor')),
  text        TEXT NOT NULL,
  sign        TEXT,       -- patient only: the recognized sign
  confidence  REAL,       -- patient only: the model's probability
  distance_cm REAL,       -- patient only: hand to camera, if the camera is calibrated
  whisper_ms  INTEGER     -- doctor only: how long Whisper took
);
