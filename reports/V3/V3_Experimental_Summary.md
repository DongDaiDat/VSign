# VSign V3 — Experimental Results

## 1. Experimental scope

- Task: isolated Vietnamese sign language recognition.
- Model: PoseMotionNet V3, 5 classes.
- Training: 162 videos, 109 groups.
- Training evaluation: group-based out-of-fold predictions.
- Validation: 35 previously reused videos.
- Sealed Public/Private Test: not used in this audit.
- Model scores are not calibrated probabilities.
- Frozen checkpoint SHA-256: `835f601985d8f245596a4f47cb17585fdf4cf4fe0739ebe71cfd088720675757`

## 2. Overall results

| Metric | Train Group OOF | Reused Validation |
|---|---:|---:|
| Samples | 162 | 35 |
| Accuracy | 90.12% | 94.29% |
| Macro-F1 | 89.97% | 94.00% |

## 3. Per-class Validation metrics

| Class | Correct / Support | Precision | Recall | F1 |
|---|---:|---:|---:|---:|
| Nhà | 7/8 | 100.00% | 87.50% | 93.33% |
| Thức dậy | 7/7 | 100.00% | 100.00% | 100.00% |
| Chân | 7/7 | 100.00% | 100.00% | 100.00% |
| Rẽ trái | 7/7 | 87.50% | 100.00% | 93.33% |
| Mời vào | 5/6 | 83.33% | 83.33% | 83.33% |

## 4. Validation confusion matrix

Rows are true labels; columns are predicted labels.

| True / Predicted | Nhà | Thức dậy | Chân | Rẽ trái | Mời vào |
|---|---:|---:|---:|---:|---:|
| Nhà | 7 | 0 | 0 | 0 | 1 |
| Thức dậy | 0 | 7 | 0 | 0 | 0 |
| Chân | 0 | 0 | 7 | 0 | 0 |
| Rẽ trái | 0 | 0 | 0 | 7 | 0 |
| Mời vào | 0 | 0 | 0 | 1 | 5 |

## 5. Validation errors

- `Nhà/973294.mp4`: Nhà → Mời vào; score=0.78889 (uncalibrated); hand coverage=0.5; pose coverage=1.0.
- `Mời vào/173201.mp4`: Mời vào → Rẽ trái; score=0.82965 (uncalibrated); hand coverage=0.5667; pose coverage=0.6.

## 6. Integrity and limitations

- Train and Validation contain no duplicate SHA-256 hashes.
- The frozen checkpoint hash matches the Validation report.
- A SHA-256 disjointness check alone does not prove signer independence.
- The Validation set has been reused; these are descriptive results.
- Group-fold isolation requires inspection of the training split implementation.
- Webcam generalization and unknown-sign rejection are not established.
- No accuracy improvement is claimed from the demo interface changes.
