# VSign V3 - PoseMotionNet

Vietnamese Sign Language Recognition Research Project.

## Author
- Ngo Nhat Quang
- Student ID: 23010134
- Class: KTPM_EL1
- Supervisor: Dr. Tran Dinh Tan
- Phenikaa University

## Project Description
VSign is a Vietnamese Sign Language recognition research project.

This release focuses on isolated sign recognition using
MediaPipe Hands, Pose Landmarker, Temporal CNN and Attention Pooling.

## Supported Signs
1. Nha
2. Thuc day
3. Chan
4. Re trai
5. Moi vao

## Model
- PoseMotionNet V3
- Input: 64 x 309 features
- Parameters: 228336
- Framework: PyTorch
- Interface: Gradio

## Experimental Results
- Train Group OOF: 90.12% accuracy
- Reused Validation: 94.29% accuracy
- Validation samples: 35

The reused Validation results do not establish
signer-independent or real-world accuracy.

## Run Demo
Run the following commands on Ubuntu:

./run_v3_ubuntu.sh preflight
sha256sum -c outputs/V3_Frozen_Checkpoint_SHA256.txt
./run_v3_ubuntu.sh demo --port 8783

Open http://127.0.0.1:8783

## Important Notes
- Five-class closed-set recognition.
- Model scores are not calibrated.
- Raw training videos are not included.
- Public/private test datasets are not included.
