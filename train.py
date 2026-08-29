import os
import json
import shutil
import argparse
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import pandas as pd
from pathlib import Path
from ultralytics import YOLO

# ── Args ──────────────────────────────────────────────────────────────────────
parser = argparse.ArgumentParser()
parser.add_argument("--resume", action="store_true", help="Resume from last checkpoint")
args = parser.parse_args()

# ── Config ────────────────────────────────────────────────────────────────────
DATA_YAML   = "/home/eizen-ait/prasad/Vehicle-Accident-2/data.yaml"
RESULTS_DIR = Path("/home/eizen-ait/prasad/training_results")
MODEL       = "yolov8n.pt"
EPOCHS      = 80
IMGSZ       = 640
BATCH       = 32
DEVICE      = 0

RESULTS_DIR.mkdir(exist_ok=True)

# ── Checkpoint logic ──────────────────────────────────────────────────────────
last_ckpt  = RESULTS_DIR / "run" / "weights" / "last.pt"
resume_run = args.resume and last_ckpt.exists()

if resume_run:
    print(f"Resuming from checkpoint: {last_ckpt}")
    model = YOLO(str(last_ckpt))
else:
    print(f"Starting fresh training with {MODEL}")
    model = YOLO(MODEL)

# ── Train ─────────────────────────────────────────────────────────────────────
# Hyperparameter rationale:
#
# Optimizer / LR
#   optimizer=AdamW   → better generalization than SGD for detection on smaller runs
#   lr0=0.001         → safe starting LR for AdamW; SGD typically uses 0.01
#   lrf=0.01          → final LR = lr0 * lrf → cosine decay from 1e-3 → 1e-5
#   warmup_epochs=3   → avoids instability in early epochs with large batches
#   warmup_bias_lr=0.1→ bias layers warm up faster (standard YOLO practice)
#   momentum=0.937    → used only if SGD; ignored for AdamW but kept for compat
#
# Regularization
#   weight_decay=0.0005 → L2 reg; prevents overfitting on imbalanced classes
#   dropout=0.0         → YOLOv8 backbone doesn't benefit much; keep 0 for detection
#   label_smoothing=0.1 → softens hard labels; critical here because accident classes
#                          have visual ambiguity (e.g. car_crash vs car overlap)
#   box=7.5             → box loss gain; higher = tighter bbox regression
#   cls=0.5             → class loss gain; lowered since we only have 2 classes now
#   dfl=1.5             → distribution focal loss; helps with scale variance in traffic
#
# Augmentation — aggressive because accident scenes are rare / imbalanced
#   hsv_h=0.015       → hue shift (handles different lighting/time-of-day)
#   hsv_s=0.7         → saturation shift (overcast vs sunny scenes)
#   hsv_v=0.4         → brightness shift (night/day variation)
#   degrees=5.0       → small rotation (cameras aren't always perfectly level)
#   translate=0.1     → random crop offset
#   scale=0.5         → random scale ±50% (handles near/far vehicles)
#   shear=2.0         → mild shear for perspective variation
#   perspective=0.0   → keep 0; perspective warp distorts bbox aspect ratios badly
#   flipud=0.0        → no vertical flip (upside-down cars don't exist)
#   fliplr=0.5        → horizontal flip (safe for traffic scenes)
#   mosaic=1.0        → mosaic augmentation ON; very effective for small objects
#   mixup=0.1         → mild mixup; helps accident class generalization
#   copy_paste=0.1    → copy-paste augmentation; synthesizes more accident instances
#
# Scheduler / Early stopping
#   cos_lr=True       → cosine LR schedule (smoother than step decay)
#   patience=20       → stop if no mAP improvement for 20 epochs (saves time)
#
# Misc
#   val=True          → validate every epoch to track mAP
#   save=True         → save checkpoints
#   save_period=10    → save checkpoint every 10 epochs (for resume safety)
#   cache=True        → cache images in RAM; RTX 5090 system likely has enough RAM
#   workers=8         → dataloader workers
#   seed=42           → reproducibility

results = model.train(
    data=DATA_YAML,
    epochs=EPOCHS,
    imgsz=IMGSZ,
    batch=BATCH,
    device=DEVICE,
    project=str(RESULTS_DIR),
    name="run",
    exist_ok=True,
    resume=resume_run,

    # Optimizer
    optimizer="AdamW",
    lr0=0.001,
    lrf=0.01,
    momentum=0.937,
    weight_decay=0.0005,
    warmup_epochs=3,
    warmup_momentum=0.8,
    warmup_bias_lr=0.1,

    # Loss gains
    box=7.5,
    cls=0.5,
    dfl=1.5,

    # Regularization
    label_smoothing=0.1,
    dropout=0.0,

    # Augmentation
    hsv_h=0.015,
    hsv_s=0.7,
    hsv_v=0.4,
    degrees=5.0,
    translate=0.1,
    scale=0.5,
    shear=2.0,
    perspective=0.0,
    flipud=0.0,
    fliplr=0.5,
    mosaic=1.0,
    mixup=0.1,
    copy_paste=0.1,

    # LR schedule
    cos_lr=True,

    # Early stopping
    patience=20,

    # Checkpointing
    save=True,
    save_period=10,

    # Performance
    cache=True,
    workers=8,
    seed=42,

    plots=True,
    val=True,
)

# ── Copy best weights ─────────────────────────────────────────────────────────
weights_src = RESULTS_DIR / "run" / "weights" / "best.pt"
weights_dst = RESULTS_DIR / "best.pt"
if weights_src.exists():
    shutil.copy(weights_src, weights_dst)
    print(f"\nBest weights saved → {weights_dst}")

# ── Load CSV & save stats ─────────────────────────────────────────────────────
csv_path = RESULTS_DIR / "run" / "results.csv"
df = pd.read_csv(csv_path)
df.columns = df.columns.str.strip()

best_idx = int(df["metrics/mAP50(B)"].idxmax())
stats = {
    "best_epoch":      best_idx + 1,
    "best_mAP50":      round(float(df["metrics/mAP50(B)"].max()), 4),
    "best_mAP50_95":   round(float(df["metrics/mAP50-95(B)"].max()), 4),
    "final_precision": round(float(df["metrics/precision(B)"].iloc[-1]), 4),
    "final_recall":    round(float(df["metrics/recall(B)"].iloc[-1]), 4),
    "total_epochs":    len(df),
}
with open(RESULTS_DIR / "stats.json", "w") as f:
    json.dump(stats, f, indent=2)
print(f"\nStats: {json.dumps(stats, indent=2)}")

# ── Plot ──────────────────────────────────────────────────────────────────────
epochs = df["epoch"] + 1

fig = plt.figure(figsize=(20, 14))
fig.suptitle(
    "YOLOv8n Training — Vehicle vs Accident (2 Classes)\n"
    f"Best mAP@50: {stats['best_mAP50']} at epoch {stats['best_epoch']}",
    fontsize=15, fontweight="bold", y=0.98
)
gs = gridspec.GridSpec(3, 3, figure=fig, hspace=0.45, wspace=0.35)

def plot_metric(ax, col, title, color, ylabel=""):
    ax.plot(epochs, df[col], color=color, linewidth=2)
    ax.set_title(title, fontsize=11, fontweight="bold")
    ax.set_xlabel("Epoch", fontsize=9)
    ax.set_ylabel(ylabel, fontsize=9)
    ax.grid(True, alpha=0.3)
    ax.set_xlim(1, len(epochs))

# Row 1 — Losses
ax = fig.add_subplot(gs[0, 0])
plot_metric(ax, "train/box_loss", "Train Box Loss", "#e74c3c", "Loss")

ax = fig.add_subplot(gs[0, 1])
plot_metric(ax, "train/cls_loss", "Train Class Loss", "#e67e22", "Loss")

ax = fig.add_subplot(gs[0, 2])
plot_metric(ax, "train/dfl_loss", "Train DFL Loss", "#c0392b", "Loss")

# Row 2 — Val losses
ax = fig.add_subplot(gs[1, 0])
plot_metric(ax, "val/box_loss", "Val Box Loss", "#8e44ad", "Loss")

ax = fig.add_subplot(gs[1, 1])
plot_metric(ax, "val/cls_loss", "Val Class Loss", "#9b59b6", "Loss")

ax = fig.add_subplot(gs[1, 2])
plot_metric(ax, "val/dfl_loss", "Val DFL Loss", "#6c3483", "Loss")

# Row 3 — Metrics
ax = fig.add_subplot(gs[2, 0])
plot_metric(ax, "metrics/mAP50(B)", "mAP@50", "#27ae60", "mAP")
ax.axhline(stats["best_mAP50"], color="gray", linestyle="--", alpha=0.5, linewidth=1)
ax.annotate(f'Best: {stats["best_mAP50"]}',
            xy=(stats["best_epoch"], stats["best_mAP50"]),
            xytext=(8, -18), textcoords="offset points", fontsize=8, color="gray")

ax = fig.add_subplot(gs[2, 1])
plot_metric(ax, "metrics/mAP50-95(B)", "mAP@50-95", "#2980b9", "mAP")

ax = fig.add_subplot(gs[2, 2])
ax.plot(epochs, df["metrics/precision(B)"], color="#1abc9c", linewidth=2, label="Precision")
ax.plot(epochs, df["metrics/recall(B)"],    color="#e74c3c", linewidth=2, label="Recall")
ax.set_title("Precision & Recall", fontsize=11, fontweight="bold")
ax.set_xlabel("Epoch", fontsize=9)
ax.legend(fontsize=9)
ax.grid(True, alpha=0.3)
ax.set_xlim(1, len(epochs))

plot_path = RESULTS_DIR / "training_plot.png"
plt.savefig(plot_path, dpi=150, bbox_inches="tight")
plt.close()
print(f"Plot saved → {plot_path}")
print("\nAll done!")
print(f"  Weights : {weights_dst}")
print(f"  Stats   : {RESULTS_DIR / 'stats.json'}")
print(f"  Plot    : {plot_path}")
