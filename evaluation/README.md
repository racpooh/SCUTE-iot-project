# Vision Evaluation Toolkit (Criteria 9.1 & 9.2)

This script evaluates the exact OpenCV + QR + RapidOCR pipeline used on the Raspberry Pi 5.

## How to Run Quantitative & Qualitative Evaluation for Your Slides
1. Capture **20–30 real test photos** using your Pi Camera 3 under varied conditions:
   - Normal lighting (LED ON)
   - Dim lighting (LED OFF vs LED ON — great before/after comparison!)
   - Tilted angle (15°–30°)
   - Motion blur / partial occlusion
2. Place them in `evaluation/dataset/` and list them in `evaluation/dataset/ground_truth.csv`:
   ```csv
   filename,expected_qr,expected_keyword,condition
   img01.jpg,SLK-2026-0001,KERRY,normal_led_on
   img02.jpg,SLK-2026-0002,FRAGILE,dim_led_off
   ```
3. Run:
   ```bash
   python evaluation/evaluate_vision.py --dataset evaluation/dataset
   ```
4. Check `evaluation/output/evaluation_report.json` (FPS + Accuracy for Slide 9.1) and `evaluation/output/success/` + `evaluation/output/failure/` (annotated examples for Slide 9.2).
