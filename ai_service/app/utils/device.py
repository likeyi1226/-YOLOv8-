from __future__ import annotations


def resolve_device(device: str | None):
    """auto -> CUDA 可用时用 GPU 0，否则 CPU；数字字符串转为 GPU 编号。"""
    if device in (None, "", "auto"):
        try:
            import torch

            if torch.cuda.is_available():
                return 0
        except Exception:
            pass
        return "cpu"
    text = str(device)
    if text.isdigit():
        return int(text)
    if text.startswith("cuda:"):
        tail = text.split(":", 1)[1]
        return int(tail) if tail.isdigit() else text
    return text
