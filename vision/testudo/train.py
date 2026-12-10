"""Fine-tune YOLO11 Nano on the original Testudo v1 splits."""

import argparse
import json
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", default="cpu", help="Ultralytics device, e.g. cpu, mps, or 0")
    parser.add_argument("--epochs", type=int, default=40)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--seed-weights", default=str(ROOT / "yolo11n.pt"))
    args = parser.parse_args()

    os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    from ultralytics import YOLO

    dataset = ROOT / "dataset/data.yaml"
    model = YOLO(args.seed_weights)
    model.train(
        data=str(dataset),
        device=args.device,
        epochs=args.epochs,
        patience=10,
        imgsz=416,
        batch=args.batch,
        workers=0,
        project=str(ROOT / "runs"),
        name="testudo_v1",
        seed=408,
        plots=True,
        degrees=15,
        translate=0.1,
        scale=0.3,
        fliplr=0.5,
        mosaic=0.5,
        close_mosaic=8,
        cache=False,
    )
    best = Path(model.trainer.best)
    run_dir = best.parent.parent
    metrics = YOLO(str(best)).val(
        data=str(dataset),
        split="test",
        device=args.device,
        imgsz=416,
        plots=True,
        project=str(run_dir),
        name="test-evaluation",
    )
    (run_dir / "test-metrics.json").write_text(json.dumps(metrics.results_dict, indent=2) + "\n")
    print(f"Retrained weights: {best}")


if __name__ == "__main__":
    main()
