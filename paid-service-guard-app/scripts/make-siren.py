#!/usr/bin/env python3
"""'유료 부가서비스 경보' 경보음(siren.wav)을 만든다.

성근 님 요청(2026-12-11): 웹 AudioContext 의 '뾱뾱' 소리가 너무 작으니
**'삐-뽀-삐-뽀' 큰 사이렌 소리**로 바꿔 달라.

· 16-bit PCM 모노 44100Hz WAV
· 약 960Hz(삐) ↔ 720Hz(뽀) 2음 교차, 2쌍 = 한 루프 약 1.38초
· 8ms 어택 / 30ms 릴리즈로 시작·끝이 '틱' 하지 않게
· 배음(2·3차)을 더해 작은 스피커에서도 또렷하게 들리도록
· 피크 0.92 (깨짐 없이 최대한 큼)

결과: scripts/android/res/raw/siren.wav
patch-android.py 가 android/app/src/main/res/raw/ 로 복사한다.
"""
from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "scripts" / "android" / "res" / "raw" / "siren.wav"

RATE = 44100
HI = 960.0          # 삐
LO = 720.0          # 뽀
TONE = 0.30         # 한 음 길이
GAP = 0.045         # 음 사이 쉼
PAIRS = 2           # 삐-뽀 두 번
ATTACK = 0.008
RELEASE = 0.030
PEAK = 0.92

# 배음 비율 (기본음, 2차, 3차) — 작은 스피커에서도 잘 들리는 밝은 경보음
HARMONICS = ((1.0, 1.00), (2.0, 0.34), (3.0, 0.16))


def env(t: float, dur: float) -> float:
    """부드러운 어택/릴리즈 포락선."""
    if t < ATTACK:
        return t / ATTACK
    if t > dur - RELEASE:
        x = max(0.0, (dur - t) / RELEASE)
        return x * x * (3 - 2 * x)          # smoothstep
    return 1.0


def tone(freq: float, dur: float) -> list[float]:
    n = int(RATE * dur)
    out = []
    norm = sum(w for _, w in HARMONICS)
    for i in range(n):
        t = i / RATE
        s = 0.0
        for mult, w in HARMONICS:
            if freq * mult < RATE / 2:
                s += w * math.sin(2 * math.pi * freq * mult * t)
        out.append((s / norm) * env(t, dur))
    return out


def build() -> list[float]:
    samples: list[float] = []
    for _ in range(PAIRS):
        for f in (HI, LO):
            samples.extend(tone(f, TONE))
            samples.extend([0.0] * int(RATE * GAP))
    return samples


def main() -> int:
    data = build()

    # 아주 짧은 페이드로 파일 처음·끝의 클릭 제거
    fade = int(RATE * 0.004)
    for i in range(min(fade, len(data))):
        data[i] *= i / fade
        data[-1 - i] *= i / fade

    peak = max(abs(v) for v in data) or 1.0
    scale = PEAK / peak
    frames = bytearray()
    for v in data:
        x = v * scale
        frames += struct.pack("<h", max(-32768, min(32767, int(round(x * 32767)))))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(OUT), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(bytes(frames))

    rms = math.sqrt(sum(v * v for v in data) / len(data)) * scale
    print(f"siren.wav: {OUT}")
    print(f"  길이 {len(data) / RATE:.3f}초 · {RATE}Hz 모노 16bit · {OUT.stat().st_size} bytes")
    print(f"  피크 {PEAK:.2f} · RMS {rms:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
