"""Train a shadow anatomical decoder on prepared V3 COCO views, keeping source partitions."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
import torch
from torch.nn import functional as F

from src.inference.anatomy_segmenter import CLASSES, SIZE, network, normalize


def convert(root, output):
    splits, seen, audit = {}, {}, {}
    for split in ("train", "val", "test"):
        path = root / f"{split}.coco.json"
        data = json.loads(path.read_bytes())
        names = {c["id"]: c["name"] for c in data["categories"]}
        mapping = {key: CLASSES.index(name.rsplit("_", 1)[-1]) for key, name in names.items()}
        counts = Counter()
        for annotation in data["annotations"]:
            key = annotation["category_id"]
            counts[names[key]] += 1
            annotation["category_id"] = mapping[key]
        data["categories"] = [{"id": i, "name": name} for i, name in enumerate(CLASSES) if i]
        sources = set()
        for image in data["images"]:
            identity = image.get("source_image_id", image["id"])
            if seen.setdefault(identity, split) != split:
                raise ValueError("Source image reused across partitions")
            sources.add(identity)
            if not (root / image["file_name"]).is_file():
                raise FileNotFoundError(image["file_name"])
        audit[split] = dict(images=len(data["images"]), source_images=len(sources),
                            original_counts=counts, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                            anatomical_counts=Counter(CLASSES[a["category_id"]] for a in data["annotations"]))
        (output / f"{split}.anatomy.coco.json").write_text(json.dumps(data, separators=(",", ":")))
        splits[split] = data
    (output / "conversion.json").write_text(json.dumps(audit, indent=2))
    return splits


def batches(root, data, batch_size=16):
    from pycocotools import mask as coco
    by_image = defaultdict(list)
    for a in data["annotations"]:
        by_image[a["image_id"]].append(a)

    def read(image):
        frame = cv2.imread(str(root / image["file_name"]))
        if frame is None or frame.shape[:2] != (image["height"], image["width"]):
            raise ValueError(image["file_name"])
        # Downsample each binary mask separately. Conflicting pixels have no single class.
        labels = np.zeros(SIZE[::-1], np.uint8)
        for row in by_image[image["id"]]:
            pixels = cv2.resize(coco.decode(row["segmentation"]), SIZE, interpolation=cv2.INTER_NEAREST) != 0
            label = row["category_id"]
            conflict = pixels & (labels != 0) & (labels != label)
            labels[pixels] = label
            labels[conflict] = 255
        return cv2.resize(frame, SIZE, interpolation=cv2.INTER_AREA), labels

    with ThreadPoolExecutor(max_workers=4) as pool:
        images = data["images"]
        jobs = pool.map(read, images)
        for start in range(0, len(images), batch_size):
            rows = [next(jobs) for _ in images[start:start + batch_size]]
            x, y = zip(*rows)
            yield np.stack(x), torch.from_numpy(np.stack(y))


def upsample(values):
    return F.interpolate(values, SIZE[::-1], mode="bilinear", align_corners=False)


def score(decoder, x, y, device):
    matrix = np.zeros((4, 4), np.int64)
    with torch.no_grad():
        decoder.eval()
        for features, target in zip(x.split(16), y.split(16)):
            pred = upsample(decoder(features.to(device).float())).argmax(1).cpu().numpy()
            truth = target.numpy()
            valid = truth != 255
            matrix += np.bincount(truth[valid] * 4 + pred[valid], minlength=16).reshape(4, 4)
    union = matrix.sum(0) + matrix.sum(1) - matrix.diagonal()
    iou = {label: float(matrix[i, i] / union[i]) if union[i] else None for i, label in enumerate(CLASSES)}
    return dict(confusion=matrix.tolist(), iou=iou, foreground_miou=np.mean([iou[c] for c in CLASSES[1:]]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--epochs", type=int, default=6)
    parser.add_argument("--weights", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    cv2.setNumThreads(1)
    torch.manual_seed(42)
    torch.set_num_threads(4)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    data = convert(args.root, args.output)
    print("Converted", device, flush=True)
    model = network()
    encoder, decoder = model
    pretrained = torch.load(args.weights, map_location="cpu", weights_only=True)
    encoder.load_state_dict({k: pretrained["features." + k] for k in encoder.state_dict()})
    encoder.requires_grad_(False).eval()
    model.to(device)

    def embed(split):
        xs, ys = [], []
        for index, (images, target) in enumerate(batches(args.root, data[split])):
            xs.append(encoder(normalize(images, device)).half().cpu())
            ys.append(target)
            if index % 10 == 0:
                print(split, index, flush=True)
        return torch.cat(xs), torch.cat(ys)

    train_x, train_y = embed("train")
    val = embed("val")
    weights = torch.bincount(train_y.flatten().long(), minlength=256)[:4].float().rsqrt().to(device)
    optimizer = torch.optim.AdamW(decoder.parameters(), lr=.002)
    history = []
    best = -1.
    path = args.output / "anatomy_shadow.pt"
    for epoch in range(args.epochs):
        decoder.train()
        for idx in torch.randperm(len(train_y)).split(24):
            optimizer.zero_grad(set_to_none=True)
            out = upsample(decoder(train_x[idx].to(device).float()))
            loss = F.cross_entropy(out, train_y[idx].to(device).long(), weight=weights, ignore_index=255)
            loss.backward()
            optimizer.step()
        metrics = score(decoder, *val, device)
        history.append(metrics)
        print(epoch + 1, metrics["iou"], flush=True)
        if metrics["foreground_miou"] > best:
            best, selected = metrics["foreground_miou"], epoch + 1
            snapshot = {name: value.detach().cpu().clone() for name, value in model.state_dict().items()}
    torch.save(dict(version=1, classes=CLASSES, weights=snapshot), path)
    model.load_state_dict(torch.load(path, weights_only=True)["weights"])
    test = score(decoder, *embed("test"), device)
    from src.inference.anatomy_segmenter import AnatomySegmenter
    verifier = AnatomySegmenter(path, device)
    timings = []
    for row in data["test"]["images"][:31]:
        image = cv2.imread(str(args.root / row["file_name"]))
        start = perf_counter()
        verifier.predict(image)
        timings.append(1000 * (perf_counter() - start))
    report = dict(validation=history, selected_epoch=selected, test=test, parameters=sum(p.numel() for p in model.parameters()),
                  pretrained_sha256=hashlib.sha256(args.weights.read_bytes()).hexdigest(),
                  checkpoint_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                  device=device, latency_ms=timings[1:], median_ms=np.median(timings[1:]), p95_ms=np.percentile(timings[1:], 95),
                  specimen_separation_verified=False, runtime_activation=False)
    (args.output / "segmentation.json").write_text(json.dumps(report, indent=2))
    print(test, flush=True)


if __name__ == "__main__":
    main()

