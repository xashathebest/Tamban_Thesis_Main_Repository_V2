"""Index the expert part annotations. Never auto-fill endpoint labels or identities."""
import csv, hashlib, json, sys
from pathlib import Path
from collections import Counter, defaultdict
import cv2

out = Path(__file__).resolve().parent
sys.path.insert(0, str(out.parents[1]/"Thesis/sardinella-lemuru-ml"))
from src.evaluation.endpoint_validation import FIELDS

root = Path(sys.argv[1])
manifest = root.parent/"reports/splits_and_conversion/splits/split_manifest.csv"
groups = {int(row["image_id"]):row for row in csv.DictReader(manifest.open(encoding="utf-8-sig"))}
pending = out/"endpoint_reviews.template.csv"
with pending.open("w", newline="") as f:
    csv.writer(f).writerow(FIELDS)
predictions = out/"predictions.template.json"
predictions.write_text("[]")
samples = out/"review_samples"
samples.mkdir(exist_ok=True)
index = []
for split in ("train", "val", "test"):
    data = json.loads((out/f"{split}.anatomy.coco.json").read_bytes())
    annotation = defaultdict(list)
    for a in data["annotations"]:
        annotation[a["image_id"]].append(a)
    selected = Counter()
    with (out/f"{split}.parts.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["image_id","source_id","capture_group","file_name","annotation_id","region","original_label","bbox_xywh"])
        for image in data["images"]:
            source = image.get("source_image_id",image["id"])
            group = groups[source]
            assert group["split"] == split
            for a in annotation[image["id"]]:
                region = ("","Head","Body","Tail")[a["category_id"]]
                assert region == a["source_class_name"].rsplit("_",1)[-1]
                w.writerow([image["id"],source,group["group_id"],image["file_name"],a["id"],region,a["source_class_name"],a["bbox"]])
            if split != "train" or not image["file_name"].endswith("view0.png"):
                continue
            # Sample one source per group per class, plus Body context for review.
            for a in annotation[image["id"]]:
                key = a["source_class_name"]
                if selected[key] >= 3 or any(i["class"]==key and i["group"]==group["group_id"] for i in index):
                    continue
                path = root/image["file_name"]
                frame = cv2.imread(str(path))
                x,y,wid,height = map(int,a["bbox"])
                margin = max(wid,height)//2
                bounds = [max(0,x-margin),max(0,y-margin),min(x+wid+margin,image["width"]),min(y+height+margin,image["height"])]
                l,t,r,b = bounds
                name = f'{image["id"]}_{a["id"]}.png'
                assert cv2.imwrite(str(samples/name), frame[t:b,l:r])
                index.append(dict(file=name, image_id=image["id"], annotation_id=a["id"], source_image_id=source,
                     group=group["group_id"], image_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                     source_file=image["file_name"], source_crop_xyxy=bounds, endpoint_subtype=None,
                     **{"class":key}))
                selected[key] += 1
(samples/"index.json").write_text(json.dumps(index,indent=2))
print("Review crops",len(index), "Original training labels",dict(Counter(row["class"] for row in index)))

