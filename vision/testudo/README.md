# Testudo detector v1

[Download the trained YOLO11 Nano checkpoint](models/best.pt?raw=true).
The model detects one class, `testudo` (class ID 0), using the visible statue
and pedestal as the bounding box.

## Run on saved images

From the team repository root, on a machine with Python 3.9 or later:

```sh
cd vision/testudo
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
yolo predict model=models/best.pt source=dataset/images/test device=cpu imgsz=640 conf=0.40 save=True save_txt=True save_conf=True project="$PWD/runs" name=testudo-predict
```

Open the annotated JPEGs in `runs/testudo-predict/`. Repeated runs create a
numbered directory. A negative image has no detection label file.

## Use in the vision system

Load the checkpoint once. Pass each captured frame as an OpenCV-style BGR
NumPy array. If the capture code produces RGB, convert the channel order first.

```python
from ultralytics import YOLO

model = YOLO("models/best.pt")  # Resolve relative to your application if needed.


def detect_testudo(frame_bgr):
    result = model.predict(frame_bgr, imgsz=640, conf=0.40, device="cpu", verbose=False)[0]
    return [
        {"xyxy": coordinates, "confidence": score}
        for coordinates, score in zip(result.boxes.xyxy.tolist(), result.boxes.conf.tolist())
    ]
```

Boxes are `[left, top, right, bottom]` in input-frame pixels. The function
returns an empty list when there are no detections. Camera capture is supplied
by the caller. Inference has been checked on a Mac CPU with saved images.
Onboard camera capture and inference performance on the Pi are still unverified.

## Dataset and training

The dataset includes all 426 original 1280 × 720 JPEGs with YOLO labels. The
[split manifest](dataset/split-manifest.json) records 310 training, 40 validation,
26 test, and 50 buffer frames. The buffer frames keep the original separation
between nearby sequences and are excluded by [data.yaml](dataset/data.yaml).
An empty label represents the one frame without a Testudo target.
[Pixel-coordinate annotations](dataset/annotations.json) are also included.

To retrain from Ultralytics' COCO-pretrained `yolo11n.pt`, run
`python train.py --device cpu` from this directory. Use `--device mps` on
supported Macs or `--device 0` for a CUDA GPU. The initial weights download on
first use. Retraining writes a fresh checkpoint and metrics under `runs/`.

The published model's best validation checkpoint was epoch 21. At the inference
settings above it detected Testudo in all 25 positive test frames and returned
zero boxes for the one empty frame. Test mAP50 was 0.995 and mAP50–95 was 0.841
at the original 416-pixel evaluation size. All splits came from one recording
session, and the test set contains a single negative. New scenes and the final
onboard camera setup need independent evaluation.
[Metrics](evaluation/test-metrics.json) · [Predictions](evaluation/phone-runtime-predictions.jpg)

The checkpoint is derived from [Ultralytics YOLO11](https://github.com/ultralytics/ultralytics)
and distributed under the [GNU AGPL-3.0](LICENSE). Its SHA-256 is
`e90a7422ae7a0e3302d59bebdd918d986c573431e2921a3e46ff9e0bce6f4b6d`.
