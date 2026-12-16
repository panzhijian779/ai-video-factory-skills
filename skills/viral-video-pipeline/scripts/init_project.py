"""Initialize a standardized viral video project workspace under the Hub."""

import os
import argparse
import datetime
import json
import re
import shutil
import sys
from pathlib import Path

DEFAULT_HUB_PROJECTS = Path(os.environ.get("AI_VIDEO_STUDIO_ROOT", str(Path.home() / "AI_Video_Factory"))) / "03_项目工程_Projects"


def sanitize_name(name: str) -> str:
    """Strip filesystem-unsafe characters from project or product names."""
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", name.strip())
    return cleaned.strip("_") or "untitled_project"


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a standard 5-folder viral video project and job_state.json.")
    parser.add_argument("--name", required=True, help="Product or project name (e.g., 轻奢亮采复合营养片示例)")
    parser.add_argument("--date", default=datetime.date.today().strftime("%Y%m%d"), help="Date prefix YYYYMMDD")
    parser.add_argument("--ip", default="待定", help="IP profile name (e.g., Role_Alien_Observer_B_with_Mature_Partner)")
    parser.add_argument("--root", default=str(DEFAULT_HUB_PROJECTS), help="Parent projects directory")
    parser.add_argument("--product-images", nargs="*", default=[], help="Optional product reference image paths")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    safe_name = sanitize_name(args.name)
    proj_dir = Path(args.root) / f"{args.date}_{safe_name}"

    subdirs = [
        proj_dir / "01_剧本与分镜" / "prompts",
        proj_dir / "02_IP形象设定",
        proj_dir / "03_即梦原始素材" / "qa_reports",
        proj_dir / "04_后期贴片与音频" / "product_assets",
        proj_dir / "04_后期贴片与音频" / "overlays",
        proj_dir / "05_剪辑输出",
    ]
    for d in subdirs:
        d.mkdir(parents=True, exist_ok=True)

    copied_images = []
    assets_dir = proj_dir / "04_后期贴片与音频" / "product_assets"
    for idx, img_arg in enumerate(args.product_images, start=1):
        src = Path(img_arg)
        if not src.is_file():
            print(f"[WARN] Product image not found, skipped: {src}", file=sys.stderr)
            continue
        dst = assets_dir / f"{idx:02d}_{src.name}"
        shutil.copy2(src, dst)
        copied_images.append(str(dst))

    job_state_path = proj_dir / "03_即梦原始素材" / "job_state.json"
    if not job_state_path.exists():
        job_state = {
            "project_name": f"{args.date}_{safe_name}",
            "created_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
            "ip_profile": args.ip,
            "canvas_id": "",
            "reference_nodes": {},
            "segments": {},
            "credit_policy": {
                "single_ceiling": 120,
                "batch_ceiling": 360,
                "min_remaining_balance": 2000,
            },
        }
        job_state_path.write_text(json.dumps(job_state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    summary = {
        "ok": True,
        "project_dir": str(proj_dir),
        "job_state_file": str(job_state_path),
        "prompts_dir": str(proj_dir / "01_剧本与分镜" / "prompts"),
        "product_assets_dir": str(assets_dir),
        "copied_product_images": copied_images,
        "output_dir": str(proj_dir / "05_剪辑输出"),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
