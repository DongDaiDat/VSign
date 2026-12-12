# VSign V3 PoseMotionNet

VSign V3 là prototype nghiên cứu nhận diện ngôn ngữ ký hiệu Việt Nam đơn lẻ
(isolated sign recognition). Phiên bản này biểu diễn video bằng các điểm đặc
trưng bàn tay và tư thế, sau đó dùng PoseMotionNet để phân loại một trong năm
ký hiệu đã được huấn luyện.

> Đây là kết quả pilot cho nghiên cứu, không phải hệ thống dịch câu liên tục
> hoặc bộ kiểm thử độc lập đã được nghiệm thu. Các điểm mô hình hiện chưa được
> hiệu chuẩn thành xác suất.

## Phạm vi hiện tại

V3 nhận diện năm lớp ký hiệu:

1. Nhà
2. Thức dậy
3. Chân
4. Rẽ trái
5. Mời vào

Quy trình hiện tại:

```text
Video
  -> MediaPipe Hand Landmarker + Pose Landmarker Lite
  -> chuẩn hóa tọa độ và sai phân chuyển động
  -> ma trận đặc trưng 64 x 309
  -> PoseMotionNet V3
  -> nhãn ký hiệu và điểm mô hình
```

Mỗi khung hình gồm 51 điểm 3D: 42 điểm bàn tay và 9 điểm tư thế. Vector đầu
vào gồm tọa độ, sai phân theo thời gian và ba chỉ báo hiện diện. Mô hình sử
dụng Temporal CNN với dilation tăng dần, kết hợp Attention Pooling, Mean
Pooling và Max Pooling.

## Kết quả pilot

| Chỉ tiêu | Group OOF trên Training | Validation dùng lại |
|---|---:|---:|
| Số video | 162 | 35 |
| Accuracy | 90,12% | 94,29% |
| Macro-F1 | 89,97% | 94,00% |

Training được đánh giá bằng `StratifiedGroupKFold` 5 fold trên 109 nhóm. Tập
Validation đã được sử dụng lại từ giai đoạn trước, vì vậy chỉ nên đọc như kết
quả mô tả; nó không phải blind test mới. Các số liệu chi tiết nằm trong
[`reports/V3/V3_Experimental_Summary.md`](reports/V3/V3_Experimental_Summary.md).

## Yêu cầu môi trường

- Ubuntu hoặc môi trường Linux tương đương để dùng trực tiếp script hỗ trợ.
- Python 3.10 trở lên.
- PyTorch, OpenCV, MediaPipe, NumPy, scikit-learn và Gradio.
- FFmpeg nếu muốn xem preview video H.264 trong giao diện demo.
- CPU được hỗ trợ; CUDA có thể được dùng nếu PyTorch đã cài bản tương thích.

## Cài đặt

```bash
git clone https://github.com/DongDaiDat/VSign.git
cd VSign

python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Nếu chỉ cần chạy giao diện demo trên một môi trường đã có các dependency xử lý
dữ liệu và mô hình, có thể cài thêm:

```bash
python -m pip install -r requirements-demo.txt
```

## Chạy kiểm tra môi trường

```bash
./run_v3_ubuntu.sh preflight
```

Lệnh này kiểm tra manifest, số lượng mẫu, model MediaPipe, PyTorch và trạng
thái CUDA. Nó không quét thư mục Test và không mở dữ liệu Test.

## Chạy demo Gradio

Checkpoint và hai model MediaPipe đã được lưu trong repository. Trước khi chạy,
có thể kiểm tra checksum checkpoint:

```bash
sha256sum -c outputs/V3_Frozen_Checkpoint_SHA256.txt
./run_v3_ubuntu.sh demo --port 8783
```

Mở `http://127.0.0.1:8783`, tải video hoặc ghi một đoạn webcam. Demo chỉ nhận
diện năm lớp đã huấn luyện, hiển thị cảnh báo khi tín hiệu tay/tư thế thấp hoặc
khi hai lớp đứng đầu có điểm gần nhau. Video xem trước được chuyển mã riêng;
video gốc mới được đưa vào pipeline nhận diện.

## Huấn luyện và đánh giá

Repository không chứa video gốc. Hai file trong `refs/` chỉ là manifest có mã
SHA-256, nhãn, nhóm và đường dẫn tương đối. Khi có dataset được cấp quyền, cấu
trúc thư mục nguồn cần tương ứng với các nhãn trong manifest.

### Trích xuất đặc trưng

```bash
./run_v3_ubuntu.sh extract \
  --split train \
  --source-root /path/to/dataset/train
```

Validation đã được sử dụng lại. Chỉ chạy khi hiểu rõ giới hạn này:

```bash
./run_v3_ubuntu.sh extract \
  --split val \
  --source-root /path/to/dataset/val \
  --i-understand-val-is-reused
```

### Huấn luyện checkpoint

```bash
./run_v3_ubuntu.sh train --epochs 45 --device cpu
```

Có thể thay `cpu` bằng `cuda` khi môi trường PyTorch hỗ trợ GPU. Kết quả và
checkpoint được ghi vào `outputs/`.

### Đánh giá Validation mô tả

```bash
./run_v3_ubuntu.sh validate \
  --device cpu \
  --i-understand-val-is-reused
```

### Dự đoán một video

```bash
./run_v3_ubuntu.sh predict \
  --video /path/to/video.mp4 \
  --device cpu
```

Kết quả JSON luôn ghi rõ trạng thái dự đoán, lớp đứng thứ hai, điểm chưa hiệu
chuẩn, độ phân cách giữa hai lớp đầu và chất lượng tín hiệu đầu vào.

## Chạy trực tiếp bằng Python

Các lệnh tương đương khi không dùng script Ubuntu:

```bash
python -m vsign_v3.cli preflight
python -m vsign_v3.cli extract --split train --source-root /path/to/dataset/train
python -m vsign_v3.cli train --epochs 45 --device cpu
python -m vsign_v3.cli validate --device cpu --i-understand-val-is-reused
python -m vsign_v3.demo --port 8783
```

## Cấu trúc repository

```text
VSign/
├── models/                     # Model MediaPipe cố định
├── outputs/                    # Checkpoint, chẩn đoán và kết quả đã xuất
├── refs/                       # Manifest pilot có kiểm tra SHA-256
├── reports/V3/                 # Báo cáo thực nghiệm được sinh từ outputs/
├── tests/                      # Kiểm tra giao thức, đặc trưng và mô hình
├── vsign_v3/                   # Pipeline trích xuất, huấn luyện và demo
├── V3_build_report.py          # Sinh lại báo cáo thực nghiệm
├── requirements.txt            # Dependency đầy đủ cho pipeline
├── requirements-demo.txt       # Dependency riêng cho Gradio
└── run_v3_ubuntu.sh            # Wrapper chạy trên Ubuntu/Linux
```

## Giao thức an toàn dữ liệu

- Chỉ có hai split pilot `train` và `val`; giao thức hiện tại chặn `test`.
- Manifest được kiểm tra checksum trước khi sử dụng.
- Train và Validation không được trùng SHA-256 hoặc `group_id` trong manifest.
- Không đưa video gốc, dữ liệu Test hoặc dữ liệu riêng tư vào repository.
- Không diễn giải điểm softmax là xác suất đã hiệu chuẩn.
- Mã nhóm hiện chưa đủ để chứng minh signer-independence nếu chưa ánh xạ với
  danh tính người thực hiện.

## Giới hạn và hướng phát triển

Các kết quả hiện tại chưa chứng minh:

- khả năng tổng quát hóa sang người thực hiện chưa xuất hiện trong huấn luyện;
- độ chính xác trên dữ liệu đã được chuyên gia xác minh;
- khả năng từ chối ký hiệu ngoài năm lớp;
- độ trễ end-to-end trong điều kiện triển khai thực tế;
- lợi ích riêng của từng thành phần qua baseline và ablation;
- nhận diện chuỗi ký hiệu liên tục hoặc dịch sang ngôn ngữ khác.

Ưu tiên tiếp theo là xác minh nhãn và danh tính người thực hiện, bổ sung tập
Test độc lập, xây dựng baseline/ablation, đo latency và hoàn thiện đánh giá
ngoài tập đóng.

## Tác giả

- **Ngô Nhật Quang** — 23010134, KTPM_EL1
- **Giảng viên hướng dẫn:** TS. Trần Đình Tân
- **Phenikaa University**

## License

Chưa công bố license. Vui lòng liên hệ tác giả trước khi sử dụng lại dữ liệu,
checkpoint hoặc mã nguồn cho mục đích khác.
