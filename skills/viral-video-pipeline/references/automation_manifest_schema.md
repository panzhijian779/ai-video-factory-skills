# 自动化执行清单规范（`automation_manifest.json`）

> 对应总控技能 **方案 A（1 个创意闸口 + 后端全自动无人值守）**。`run_dreamina_batch.py` 读取该清单文件，直接在本机完成认证/余额门控、可选建画布与传参考素材、`validate_prompts.py` 程序校验、顺序建节点与报价拦截、即梦云端并线提交、`operation wait` 断点续接、C→E 防 `40019` 下载归档及后置脚本钩子。

---

## 一、Manifest 字段结构

```json
{
  "project_name": "20261214_轻奢亮采复合营养片示例",
  "project_dir": "${AI_VIDEO_STUDIO_ROOT}/03_项目工程_Projects\\20261214_轻奢亮采复合营养片示例",
  "canvas_id": "<YOUR_CANVAS_ID>",
  "canvas_name": "可留空；仅 canvas_id 为空时用于新建画布",
  "job_state_file": "${AI_VIDEO_STUDIO_ROOT}/03_项目工程_Projects\\20261214_轻奢亮采复合营养片示例\\03_即梦原始素材\\job_state.json",
  "credit_policy": {
    "single_ceiling": 120,
    "batch_ceiling": 230,
    "min_remaining_balance": 2000
  },
  "node_aliases": {
    "IP_01": "<NODE_ID_SAMPLE>"
  },
  "upload_assets": [
    {
      "key": "Product_01_瓶身正面",
      "bucket": "product_canvas_nodes",
      "type": "image",
      "title": "Product_01_瓶身正面",
      "file": "E:\\...\\01_瓶身正面.png"
    }
  ],
  "validation": {
    "script": "E:\\...\\00_原脚本核对稿.md",
    "prompts_dir": "E:\\...\\prompts",
    "require_nodes": ["<NODE_ID_SAMPLE>", "<NODE_ID_SAMPLE>"],
    "require_words": ["无地球人类头发", "柔和冷白正面轮廓光"],
    "ban_words": ["男女主", "高马尾", "38岁"]
  },
  "jobs": [
    {
      "id": "S03_v4",
      "kind": "video",
      "title": "S03_v4_m2v_16s",
      "mode": "m2v",
      "model": "dreamina_happywan",
      "ratio": "16:9",
      "resolution": "480P",
      "duration": 16,
      "credit_ceiling": 110,
      "refs": [
        "node:<NODE_ID_SAMPLE>",
        "ref:IP_02"
      ],
      "prompt_file": "E:\\...\\S03_v4_prompt.txt",
      "c_temp_path": "<TEMP_DIR>\\s03_v4.mp4",
      "output_path": "E:\\...\\S03_v4_m2v_16s_raw.mp4"
    },
    {
      "id": "cover_01",
      "kind": "image",
      "title": "cover_01_base_3x4",
      "mode": "i2i",
      "model": "seedream_5.0_lite",
      "ratio": "3:4",
      "resolution": "2K",
      "count": 1,
      "credit_ceiling": 15,
      "refs": ["node:<NODE_ID_SAMPLE>", "node:<NODE_ID_SAMPLE>"],
      "prompt_file": "E:\\...\\cover_01_base_3x4_prompt.txt",
      "c_temp_path": "<TEMP_DIR>\\cover_01.png",
      "output_path": "E:\\...\\cover_01_base_3x4_raw.png"
    }
  ],
  "post_hooks": [
    {
      "python": true,
      "script": "E:\\...\\render_cover.py",
      "args": []
    }
  ]
}
```

---

## 二、标准调用模式

```powershell
# 1. 本地零积分预检（Auth + 余额 + validate_prompts + CLI --dry-run）
python "C:\Users\<USER>\.agents\skills\viral-video-pipeline\scripts\run_dreamina_batch.py" --manifest "<manifest.json>" --dry-run

# 2. 零积分建节点并向即梦询价核预算（不运行不扣分）
python "C:\Users\<USER>\.agents\skills\viral-video-pipeline\scripts\run_dreamina_batch.py" --manifest "<manifest.json>" --quote-only

# 3. 方案 A 一键全自动执行（建节点 -> 限额验价 -> 确认并线提交 -> 等待 -> C->E 下载 -> post_hooks）
python "C:\Users\<USER>\.agents\skills\viral-video-pipeline\scripts\run_dreamina_batch.py" --manifest "<manifest.json>" --execute

# 4. 断线/超时安全恢复（直接复用已冻结的 submitId 续等与下载，绝不重复扣费提交）
python "C:\Users\<USER>\.agents\skills\viral-video-pipeline\scripts\run_dreamina_batch.py" --manifest "<manifest.json>" --resume
```

---

## 三、安全与防错铁律

1. **`creditConfirmationToken` 永不落盘**：脚本仅在内存向 `node run` 传递 token 并立即销毁变量引用，严禁打印或写入 `job_state.json`。
2. **先冻 `submitId` 再调用 `node run`**：即使中途断网或 `40011` 超时，一律通过 `--resume` 继续等待原 `submitId`，严禁二次提交造成双倍扣费。
3. **服务端报错零自动重提**：若 `operation wait` 返回 `failed`（如 `serviceCode: 1`），脚本把完整响应记入 `job_state.json` 并停机告警，等待人工/导演修正后新建节点再跑。
