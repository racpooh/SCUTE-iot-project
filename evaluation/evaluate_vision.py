"""
Part 2 Evaluation Script (Criteria 9.1 & 9.2)
  - 9.1 Quantitative Evaluation: Computes FPS, Inference Latency (ms), QR Accuracy, and OCR Keyword Accuracy.
  - 9.2 Qualitative Evaluation: Saves annotated images into output/success/ and output/failure/ for presentation slides.

Usage:
  1. Quick test with synthetic dataset:
       python evaluation/evaluate_vision.py --generate-synthetic
  2. Evaluate on your real Pi Camera 3 photos:
       Put images in evaluation/dataset/ and fill evaluation/dataset/ground_truth.csv, then run:
       python evaluation/evaluate_vision.py --dataset evaluation/dataset
"""

import argparse
import csv
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np

# Reuse the exact vision preprocessing & detector from gateway/pi5
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "gateway" / "pi5"))
from vision import LockerVisionPipeline  # noqa: E402


def generate_synthetic_dataset(dataset_dir: Path) -> None:
    """Generates a small labeled dataset (good lighting, dim lighting, blurred, tilted) for testing."""
    dataset_dir.mkdir(parents=True, exist_ok=True)
    rows = []

    samples = [
        ("SLK-2026-0001", "KERRY EXPRESS FRAGILE", "normal"),
        ("SLK-2026-0002", "FLASH EXPRESS PERISHABLE", "normal"),
        ("PARCEL-001", "THAIPOST EMS", "normal"),
        ("DROP-OFF-01", "SHOPEE EXPRESS", "dim_with_led"),
        ("SLK-2026-0001", "KERRY EXPRESS FRAGILE", "dim_no_led"),
        ("SLK-2026-0002", "FLASH EXPRESS", "motion_blur"),
        ("PARCEL-001", "THAIPOST EMS", "tilted_25deg"),
        ("SLK-2026-0001", "DHL EXPRESS", "extreme_dark"),
    ]

    for idx, (code, label_text, condition) in enumerate(samples, start=1):
        img = np.full((480, 640, 3), 240, dtype=np.uint8)
        cv2.rectangle(img, (40, 40), (600, 440), (40, 40, 40), 3)
        cv2.putText(img, label_text, (70, 120), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 20, 20), 2)
        cv2.putText(img, f"TRACKING: {code}", (70, 180), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (20, 20, 20), 2)
        cv2.putText(img, "SMART LOCKER 2110575", (70, 240), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (60, 60, 60), 2)

        # Apply condition degradations
        if condition == "dim_with_led":
            img = (img * 0.65).astype(np.uint8)
        elif condition == "dim_no_led":
            img = (img * 0.25).astype(np.uint8)
        elif condition == "extreme_dark":
            img = (img * 0.08).astype(np.uint8)
        elif condition == "motion_blur":
            kernel = np.zeros((15, 15))
            kernel[7, :] = np.ones(15) / 15.0
            img = cv2.filter2D(img, -1, kernel)
        elif condition == "tilted_25deg":
            M = cv2.getRotationMatrix2D((320, 240), 25, 0.85)
            img = cv2.warpAffine(img, M, (640, 480), borderValue=(200, 200, 200))

        fname = f"sample_{idx:02d}_{condition}.jpg"
        cv2.imwrite(str(dataset_dir / fname), img)
        rows.append(
            {
                "filename": fname,
                "expected_qr": "",
                "expected_keyword": code,
                "condition": condition,
            }
        )

    csv_path = dataset_dir / "ground_truth.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["filename", "expected_qr", "expected_keyword", "condition"])
        writer.writeheader()
        writer.writerows(rows)

    print(f"Generated {len(rows)} synthetic samples at {dataset_dir}")


def evaluate(dataset_dir: Path, output_dir: Path) -> None:
    csv_path = dataset_dir / "ground_truth.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"Missing {csv_path}. Run with --generate-synthetic or create ground_truth.csv.")

    success_dir = output_dir / "success"
    failure_dir = output_dir / "failure"
    success_dir.mkdir(parents=True, exist_ok=True)
    failure_dir.mkdir(parents=True, exist_ok=True)

    # Initialize vision pipeline without opening a live camera
    pipeline = LockerVisionPipeline.__new__(LockerVisionPipeline)
    pipeline.picam2 = None
    pipeline.cap = None
    pipeline.qr_detector = cv2.QRCodeDetector()
    pipeline.ocr = None
    pipeline._init_ocr()

    records = []
    with csv_path.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    total = len(rows)
    qr_total = 0
    qr_correct = 0
    kw_total = 0
    kw_correct = 0
    overall_correct = 0
    latencies = []

    for row in rows:
        img_path = dataset_dir / row["filename"]
        frame = cv2.imread(str(img_path))
        if frame is None:
            print(f"[SKIP] Could not read {img_path}")
            continue

        t0 = time.perf_counter()
        res = pipeline.analyze_frame(frame, run_ocr=True)
        ms = (time.perf_counter() - t0) * 1000.0
        latencies.append(ms)

        exp_qr = (row.get("expected_qr") or "").strip().upper()
        exp_kw = (row.get("expected_keyword") or "").strip().upper()
        got_qr = (res["qr_data"] or "").strip().upper()
        got_ocr = (res["ocr_text"] or "").strip().upper()

        qr_ok = True
        if exp_qr:
            qr_total += 1
            qr_ok = exp_qr == got_qr
            if qr_ok:
                qr_correct += 1

        kw_ok = True
        if exp_kw:
            kw_total += 1
            kw_ok = (exp_kw in got_ocr) or (exp_kw == got_qr)
            if kw_ok:
                kw_correct += 1

        is_success = qr_ok and kw_ok
        if is_success:
            overall_correct += 1

        # Save qualitative annotated output image
        out_img = res["annotated_frame"]
        status_txt = "SUCCESS" if is_success else "FAIL"
        color = (0, 200, 0) if is_success else (0, 0, 230)
        cv2.putText(out_img, f"{status_txt} | {ms:.1f}ms", (15, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
        target_dir = success_dir if is_success else failure_dir
        cv2.imwrite(str(target_dir / row["filename"]), out_img)

        records.append(
            {
                "filename": row["filename"],
                "condition": row.get("condition", ""),
                "expected_qr": exp_qr,
                "predicted_qr": got_qr,
                "expected_keyword": exp_kw,
                "predicted_ocr": got_ocr,
                "inference_ms": round(ms, 2),
                "fps": round(1000.0 / ms, 2) if ms > 0 else 0.0,
                "success": is_success,
            }
        )

    avg_ms = sum(latencies) / len(latencies) if latencies else 0.0
    avg_fps = 1000.0 / avg_ms if avg_ms > 0 else 0.0
    summary = {
        "total_samples": total,
        "overall_accuracy_pct": round((overall_correct / total) * 100, 2) if total else 0.0,
        "qr_accuracy_pct": round((qr_correct / qr_total) * 100, 2) if qr_total else None,
        "ocr_keyword_accuracy_pct": round((kw_correct / kw_total) * 100, 2) if kw_total else None,
        "avg_inference_ms": round(avg_ms, 2),
        "avg_fps": round(avg_fps, 2),
        "success_count": overall_correct,
        "failure_count": total - overall_correct,
        "details": records,
    }

    report_path = output_dir / "evaluation_report.json"
    report_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("\n================ VISION EVALUATION REPORT (9.1 & 9.2) ================")
    print(f"Total Test Samples      : {summary['total_samples']}")
    print(f"Overall Accuracy        : {summary['overall_accuracy_pct']}% ({summary['success_count']}/{summary['total_samples']})")
    if summary["qr_accuracy_pct"] is not None:
        print(f"QR Detection Accuracy   : {summary['qr_accuracy_pct']}%")
    if summary["ocr_keyword_accuracy_pct"] is not None:
        print(f"OCR Keyword Accuracy    : {summary['ocr_keyword_accuracy_pct']}%")
    print(f"Average Inference Time  : {summary['avg_inference_ms']} ms")
    print(f"Average Throughput      : {summary['avg_fps']} FPS")
    print(f"Qualitative Outputs     : {success_dir} & {failure_dir}")
    print(f"Full JSON Report        : {report_path}")
    print("======================================================================\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Smart Locker Vision Evaluation Toolkit")
    parser.add_argument("--dataset", type=Path, default=Path(__file__).parent / "dataset")
    parser.add_argument("--output", type=Path, default=Path(__file__).parent / "output")
    parser.add_argument("--generate-synthetic", action="store_true")
    args = parser.parse_args()

    if args.generate_synthetic:
        generate_synthetic_dataset(args.dataset)
    evaluate(args.dataset, args.output)
