# -*- coding: utf-8 -*-
"""
COCO -> YOLO 格式转换脚本
输入: dataset/<split>/_annotations.coco.json + 同目录下的 jpg 图片
输出: dataset/<split>/images/*.jpg, dataset/<split>/labels/*.txt, 以及 dataset/data.yaml
"""
import json
import os
import shutil

BASE = os.environ.get("LAB_SAFETY_DATASET_DIR") or os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dataset")
)
SPLITS = ["train", "valid", "test"]

all_names = None

for split in SPLITS:
    split_dir = os.path.join(BASE, split)
    ann_path = os.path.join(split_dir, "_annotations.coco.json")
    with open(ann_path, "r", encoding="utf-8") as f:
        coco = json.load(f)

    # 类别映射: 按 COCO category id 排序 -> 连续的 0..n-1
    cats = sorted(coco["categories"], key=lambda c: c["id"])
    cat_id_to_yolo = {c["id"]: i for i, c in enumerate(cats)}
    names = [c["name"] for c in cats]
    if all_names is None:
        all_names = names
    assert all_names == names, f"{split} 的类别顺序与其他集合不一致: {names}"

    images_dir = os.path.join(split_dir, "images")
    labels_dir = os.path.join(split_dir, "labels")
    os.makedirs(images_dir, exist_ok=True)
    os.makedirs(labels_dir, exist_ok=True)

    # 图片信息索引
    img_info = {img["id"]: img for img in coco["images"]}
    # 按图片聚合标注
    anns_by_img = {}
    for ann in coco["annotations"]:
        anns_by_img.setdefault(ann["image_id"], []).append(ann)

    n_img, n_lbl = 0, 0
    for img_id, img in img_info.items():
        file_name = img["file_name"]
        src = os.path.join(split_dir, file_name)
        if not os.path.exists(src):
            continue
        # 移动图片到 images/
        shutil.move(src, os.path.join(images_dir, file_name))
        n_img += 1

        w, h = img["width"], img["height"]
        lines = []
        for ann in anns_by_img.get(img_id, []):
            x, y, bw, bh = ann["bbox"]  # COCO: 左上角 + 宽高(像素)
            cx = (x + bw / 2) / w
            cy = (y + bh / 2) / h
            nw = bw / w
            nh = bh / h
            cls = cat_id_to_yolo[ann["category_id"]]
            lines.append(f"{cls} {cx:.6f} {cy:.6f} {nw:.6f} {nh:.6f}")

        label_name = os.path.splitext(file_name)[0] + ".txt"
        with open(os.path.join(labels_dir, label_name), "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        n_lbl += 1

    # 删除原始 COCO 标注文件
    os.remove(ann_path)
    print(f"[{split}] 图片 {n_img} 张, 标签 {n_lbl} 个")

# 生成 data.yaml
yaml_path = os.path.join(BASE, "data.yaml")
with open(yaml_path, "w", encoding="utf-8") as f:
    f.write("# YOLOv8 数据集配置\n")
    f.write(f"path: {BASE.replace(os.sep, '/')}\n")
    f.write("train: train/images\n")
    f.write("val: valid/images\n")
    f.write("test: test/images\n\n")
    f.write(f"nc: {len(all_names)}\n")
    f.write("names:\n")
    for name in all_names:
        f.write(f"  - {name}\n")

print(f"\ndata.yaml 已生成, 共 {len(all_names)} 类: {all_names}")
