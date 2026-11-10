"""Optional one-model Gradio demo, strictly local. No SVM / VideoMAE inference."""
from __future__ import annotations
import argparse, json, os
from pathlib import Path
import numpy as np
import torch
from .features import extract_video
from .learning import model_from_checkpoint,probabilities
from .protocol import LABELS
from .cli import output_dir,default_hand,default_pose

def launch(checkpoint,hand,pose,port=8782):
    os.environ['GRADIO_ANALYTICS_ENABLED']='False'
    import gradio as gr
    device='cuda' if torch.cuda.is_available() else 'cpu'
    net,mu,sd=model_from_checkpoint(checkpoint,device)
    def predict(path):
        if not path:
            return "Chưa chọn video.", {}, "Hãy tải lên một video có sẵn."

        try:
            clip = Path(path).expanduser().resolve(strict=True)

            if not clip.is_file() or clip.stat().st_size == 0:
                return "Video không hợp lệ.", {}, "Tệp không tồn tại hoặc rỗng."

            x, q = extract_video(
                clip, hand, pose, max_samples=96
            )

            hand_cov = float(q.get("hand_coverage", 0))
            pose_cov = float(q.get("pose_coverage", 0))
            decoded = int(q.get("decoded_frames", 0))

            note = {
                "model": "PoseMotionNet V3",
                "decoded_frames": decoded,
                "hand_coverage": hand_cov,
                "pose_coverage": pose_cov,
                "scope": "Chỉ nhận diện 5 ký hiệu đã huấn luyện",
                "evaluation": "Không phải phép thử độc lập mới"
            }

            if decoded == 0 or hand_cov == 0:
                note["status"] = "Không đủ tín hiệu bàn tay"
                return (
                    "Không đủ dữ liệu để hiển thị nhãn đáng tin cậy.",
                    {},
                    json.dumps(note, ensure_ascii=False, indent=2)
                )

            p = probabilities(
                net, x[None], mu, sd, device=device
            )[0]

            if not np.isfinite(p).all():
                raise ValueError("Mô hình trả về điểm số không hợp lệ")

            order = np.argsort(p)[::-1]
            top = int(order[0])
            second = int(order[1])
            margin = float(p[top] - p[second])

            warnings = []

            if margin < 0.15:
                warnings.append("Hai lớp đứng đầu khó phân biệt")

            if hand_cov < 0.50:
                warnings.append("Phát hiện bàn tay thấp")

            if pose_cov < 0.50:
                warnings.append("Phát hiện tư thế thấp")

            headline = (
                f"Nhận diện thử nghiệm: {LABELS[top]} "
                f"| Điểm mô hình: {p[top]:.3f}"
            )

            if warnings:
                headline += " | CẢNH BÁO: " + "; ".join(warnings)

            note.update({
                "predicted_label": LABELS[top],
                "runner_up": LABELS[second],
                "margin_uncalibrated": round(margin, 4),
                "warnings": warnings,
                "important": (
                    "Điểm mô hình chưa hiệu chuẩn, "
                    "không phải xác suất dự đoán đúng. "
                    "Đây là bộ phân loại closed-set 5 ký hiệu."
                )
            })

            scores = {
                LABELS[i]: float(p[i])
                for i in range(len(LABELS))
            }

            return (
                headline,
                scores,
                json.dumps(note, ensure_ascii=False, indent=2)
            )

        except Exception as exc:
            return (
                "Không xử lý được video.",
                {},
                f"{type(exc).__name__}: {exc}"
            )

    def make_compatible_preview(path):
        """Transcode *only for browser preview*, never for model inference."""
        if not path:
            return None, "Chưa chọn video."
        import shutil
        import subprocess
        import tempfile

        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg is None:
            return None, "Chưa có FFmpeg. Cài bằng: sudo apt install ffmpeg"

        try:
            clip = Path(path).expanduser().resolve(strict=True)
            if not clip.is_file() or clip.stat().st_size == 0:
                return None, "Video trống hoặc không tồn tại."

            out_dir = Path(tempfile.mkdtemp(prefix="vsign_preview_"))
            out_file = out_dir / "video_h264.mp4"
            cmd = [
                ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(clip), "-map", "0:v:0", "-an",
                "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,setsar=1",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                str(out_file),
            ]
            completed = subprocess.run(
                cmd, capture_output=True, text=True, timeout=120, check=False
            )
            if completed.returncode != 0 or not out_file.is_file():
                detail = (completed.stderr or "FFmpeg không thể giải mã video")[-350:]
                return None, "Lỗi tạo video xem trước: " + detail

            return str(out_file), "Đã tạo bản xem trước H.264 tương thích trình duyệt."
        except subprocess.TimeoutExpired:
            return None, "Video quá lâu để chuyển mã (giới hạn 120 giây)."
        except Exception as exc:
            return None, f"Không thể tạo preview: {type(exc).__name__}: {exc}"

    def predict_with_preview(upload_path, webcam_path):
        # Uploaded source takes priority; otherwise allow webcam recording.
        source = upload_path or webcam_path
        preview_path, preview_status = make_compatible_preview(source)
        headline, scores, detail = predict(source)
        return preview_path, preview_status, headline, scores, detail

    with gr.Blocks(title="VSign V3 — PoseMotionNet") as demo:
        gr.Markdown(
            "# VSign V3 — PoseMotionNet\n"
            "MediaPipe Hands + Pose → Temporal Conv + Attention Pooling → 5 ký hiệu VSL."
        )
        gr.Markdown(
            "Tải MP4/MOV/AVI/MKV/WEBM có sẵn hoặc ghi webcam tùy chọn. "
            "Video gốc dùng để nhận diện; video hiển thị được chuyển riêng sang H.264. "
            "Video không được thêm vào tập huấn luyện."
        )
        with gr.Row():
            with gr.Column():
                upload = gr.File(
                    file_types=[".mp4", ".mov", ".avi", ".mkv", ".webm"],
                    type="filepath",
                    label="1. Tải video có sẵn (không phụ thuộc codec trình duyệt)",
                )
                webcam = gr.Video(
                    sources=["webcam"], format="mp4",
                    label="Hoặc quay bằng webcam (tùy chọn)",
                )
            with gr.Column():
                preview = gr.Video(
                    label="Video xem trước — H.264 (Chrome tương thích)",
                    format="mp4", interactive=False, autoplay=False,
                )
                preview_status = gr.Textbox(
                    label="Trạng thái video xem trước", interactive=False,
                )
        button = gr.Button("Nhận diện bằng V3", variant="primary")
        headline = gr.Textbox(label="Kết quả")
        scores = gr.Label(num_top_classes=5, label="5 điểm mô hình (chưa hiệu chuẩn)")
        detail = gr.Textbox(label="Kiểm tra chất lượng", lines=9)

        # Show browser-compatible preview immediately after uploading a file.
        upload.change(
            fn=make_compatible_preview,
            inputs=[upload],
            outputs=[preview, preview_status],
        )
        webcam.change(
            fn=make_compatible_preview,
            inputs=[webcam],
            outputs=[preview, preview_status],
        )
        button.click(
            fn=predict_with_preview,
            inputs=[upload, webcam],
            outputs=[preview, preview_status, headline, scores, detail],
        )
    demo.launch(server_name='127.0.0.1',server_port=port,share=False,show_error=True)

def main():
    a=argparse.ArgumentParser();a.add_argument('--checkpoint',type=Path,default=output_dir()/'V3_PoseMotionNet_Train162.pt')
    a.add_argument('--hand-task',type=Path,default=default_hand());a.add_argument('--pose-task',type=Path,default=default_pose())
    a.add_argument('--port',type=int,default=8782);args=a.parse_args()
    launch(args.checkpoint,args.hand_task,args.pose_task,args.port)
if __name__=='__main__':main()
