from pathlib import Path
import csv
import json
import hashlib

ROOT = Path.cwd()
OUT = ROOT / "outputs"
REPORT = ROOT / "reports" / "V3" / "V3_Experimental_Summary.md"
LABELS = ["Nhà", "Thức dậy", "Chân", "Rẽ trái", "Mời vào"]

def read_json(name):
    return json.loads((OUT / name).read_text(encoding="utf-8"))

def read_csv(name):
    with (OUT / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

train = read_csv("V3_Train_OOF.csv")
val = read_csv("V3_Val_Predictions.csv")
train_summary = read_json("V3_OOF_Summary.json")
val_summary = read_json("V3_Val_Summary.json")
diagnostics = read_json("V3_val_diagnostics.json")

assert len(train) == 162
assert len(val) == 35

tr_sha = {r["sha256"] for r in train}
vl_sha = {r["sha256"] for r in val}
assert len(tr_sha) == 162
assert len(vl_sha) == 35
assert tr_sha.isdisjoint(vl_sha)

checkpoint = OUT / "V3_PoseMotionNet_Train162.pt"
checkpoint_sha = hashlib.sha256(checkpoint.read_bytes()).hexdigest()
assert checkpoint_sha == val_summary["model_sha256"]

def metrics(rows):
    mat = [
        [
            sum(
                r["true_label"] == true and r["pred_label"] == pred
                for r in rows
            )
            for pred in LABELS
        ]
        for true in LABELS
    ]

    per_class = []
    for i, label in enumerate(LABELS):
        tp = mat[i][i]
        support = sum(mat[i])
        predicted = sum(row[i] for row in mat)
        precision = tp / predicted if predicted else 0.0
        recall = tp / support if support else 0.0
        f1 = (
            2 * precision * recall / (precision + recall)
            if precision + recall else 0.0
        )
        per_class.append((label, support, tp, precision, recall, f1))

    accuracy = sum(mat[i][i] for i in range(5)) / len(rows)
    macro_f1 = sum(r[-1] for r in per_class) / 5
    return mat, accuracy, macro_f1, per_class

tr_mat, tr_acc, tr_f1, tr_classes = metrics(train)
vl_mat, vl_acc, vl_f1, vl_classes = metrics(val)

for mat, acc, f1, summary in [
    (tr_mat, tr_acc, tr_f1, train_summary),
    (vl_mat, vl_acc, vl_f1, val_summary),
]:
    assert mat == summary["confusion"]
    assert abs(acc - summary["accuracy"]) < 1e-9
    assert abs(f1 - summary["macro_f1"]) < 1e-9

by_sha = {d["sha256"]: d for d in diagnostics}
assert len(by_sha) == 35
assert set(by_sha) == vl_sha

lines = [
    "# VSign V3 — Experimental Results",
    "",
    "## 1. Experimental scope",
    "",
    "- Task: isolated Vietnamese sign language recognition.",
    "- Model: PoseMotionNet V3, 5 classes.",
    "- Training: 162 videos, 109 groups.",
    "- Training evaluation: group-based out-of-fold predictions.",
    "- Validation: 35 previously reused videos.",
    "- Sealed Public/Private Test: not used in this audit.",
    "- Model scores are not calibrated probabilities.",
    f"- Frozen checkpoint SHA-256: `{checkpoint_sha}`",
    "",
    "## 2. Overall results",
    "",
    "| Metric | Train Group OOF | Reused Validation |",
    "|---|---:|---:|",
    f"| Samples | {len(train)} | {len(val)} |",
    f"| Accuracy | {tr_acc:.2%} | {vl_acc:.2%} |",
    f"| Macro-F1 | {tr_f1:.2%} | {vl_f1:.2%} |",
    "",
    "## 3. Per-class Validation metrics",
    "",
    "| Class | Correct / Support | Precision | Recall | F1 |",
    "|---|---:|---:|---:|---:|",
]

for label, support, tp, precision, recall, f1 in vl_classes:
    lines.append(
        f"| {label} | {tp}/{support} | "
        f"{precision:.2%} | {recall:.2%} | {f1:.2%} |"
    )

lines += [
    "",
    "## 4. Validation confusion matrix",
    "",
    "Rows are true labels; columns are predicted labels.",
    "",
    "| True / Predicted | " + " | ".join(LABELS) + " |",
    "|---|" + "---:|" * 5,
]

for label, row in zip(LABELS, vl_mat):
    lines.append("| " + label + " | " + " | ".join(map(str, row)) + " |")

lines += ["", "## 5. Validation errors", ""]

errors = 0
for r in val:
    if r["true_label"] == r["pred_label"]:
        continue
    errors += 1
    d = by_sha[r["sha256"]]
    lines.append(
        f"- `{d['path']}`: {r['true_label']} → {r['pred_label']}; "
        f"score={r['score_uncalibrated']} (uncalibrated); "
        f"hand coverage={d['hand_coverage']}; "
        f"pose coverage={d['pose_coverage']}."
    )

lines += [
    "",
    "## 6. Integrity and limitations",
    "",
    "- Train and Validation contain no duplicate SHA-256 hashes.",
    "- The frozen checkpoint hash matches the Validation report.",
    "- A SHA-256 disjointness check alone does not prove signer independence.",
    "- The Validation set has been reused; these are descriptive results.",
    "- Group-fold isolation requires inspection of the training split implementation.",
    "- Webcam generalization and unknown-sign rejection are not established.",
    "- No accuracy improvement is claimed from the demo interface changes.",
]

REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("PASS: Training and Validation metrics verified")
print("PASS: SHA-256 checks")
print(f"Validation errors: {errors}")
print("Report:", REPORT)
