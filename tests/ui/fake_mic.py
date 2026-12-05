"""Write the walkthroughs' fake microphone (SPYHOP_FAKE_MIC): 2 s of a tone, then 6 s of near quiet, 16 kHz mono."""
import math
import random
import struct
import sys
import wave

path = sys.argv[1] if len(sys.argv) > 1 else "/tmp/spyhop_fake_mic.wav"
rate = 16000
frames = []
for i in range(rate * 8):
    if i < rate * 2:
        v = 0.3 * math.sin(2 * math.pi * 440 * i / rate)
    else:
        v = random.uniform(-0.002, 0.002)
    frames.append(struct.pack("<h", int(v * 32767)))
with wave.open(path, "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(rate)
    w.writeframes(b"".join(frames))
