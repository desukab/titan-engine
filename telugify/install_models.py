#!/usr/bin/env python3
"""Install telugify models. Run in background with nohup for big ASR pulls.

    python3 -m telugify.install_models face             # cascade (~550 KiB)
    python3 -m telugify.install_models asr-whisper-base  # ~150 MiB
    python3 -m telugify.install_models diarize          # ~92 MiB
    python3 -m telugify.install_models all              # everything
"""
import sys

from . import config, models


def main():
    args = set(sys.argv[1:]) or {"all"}
    want_all = "all" in args
    if want_all or "face" in args:
        print("[*] ensuring face cascade")
        models.ensure_face_cascade()
    if want_all or any(a.startswith("asr-") for a in args):
        chosen = {a.removeprefix("asr-") for a in args
                  if a.startswith("asr-")} or {"whisper-base"}
        for name in sorted(chosen):
            print(f"[*] ensuring ASR model {name}")
            path = models.ensure_asr(name)
            print(f"  [✓] {name} ready: {path}")
    if want_all or "diarize" in args:
        print("[*] ensuring diarization embedding model")
        models.ensure_diarize()
    print(f"[✓] models staged under {config.MODEL_DIR}")


if __name__ == "__main__":
    main()