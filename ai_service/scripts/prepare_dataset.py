# -*- coding: utf-8 -*-
"""清理旧文件 -> 下载三个压缩包 -> 按 train/valid/test 分目录解压 -> 删除压缩包"""
import os
import subprocess
import zipfile

BASE = os.environ.get("LAB_SAFETY_DATASET_DIR") or os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dataset")
)
os.makedirs(BASE, exist_ok=True)
os.chdir(BASE)

# 1. 根目录旧文件暂不删除（沙箱批量删除需确认），跳过清理，旧文件不影响训练

# 2. 下载
for name in ["train", "valid", "test"]:
    url = f"https://hf-mirror.com/datasets/keremberke/protective-equipment-detection/resolve/main/data/{name}.zip"
    print(f"下载 {name}.zip ...")
    subprocess.run(["curl", "-sSL", "--retry", "3", "-C", "-", "-o", f"{name}.zip", url], check=True)
    print(f"DONE {name}.zip")

# 3. 分目录解压并删除压缩包
for name in ["train", "valid", "test"]:
    os.makedirs(name, exist_ok=True)
    with zipfile.ZipFile(f"{name}.zip") as z:
        z.extractall(name)
    os.remove(f"{name}.zip")
    print(f"{name} 解压完成")

# 4. 统计
for name in ["train", "valid", "test"]:
    files = os.listdir(name)
    jpg = sum(1 for f in files if f.endswith(".jpg"))
    js = sum(1 for f in files if f.endswith(".json"))
    print(f"[{name}] jpg={jpg} json={js}")
print("全部完成")
