# Codex 任务书模板、多窗口隔离与云端并线协议

> 对应总控技能 Stage 4。用于生成 `${AI_VIDEO_STUDIO_ROOT}\02_发给Codex任务箱_Inbox\TASK_XXX_<项目简称>_...md`，并登记至 `active_tasks.json`。

---

## 一、`active_tasks.json` 登记片段（多窗口防撞）

多个窗口并行生产时，向 `${AI_VIDEO_STUDIO_ROOT}\02_发给Codex任务箱_Inbox\active_tasks.json` 的 `projects` 对象下写入本项目独立键，**绝不相互覆盖单个 `current_task.json`**：

```json
"<YYYYMMDD_项目名>": {
  "task_id": "TASK_XXX_<PROJECT_KEY>",
  "task_file": "${AI_VIDEO_STUDIO_ROOT}/02_发给Codex任务箱_Inbox\\TASK_XXX_<项目简称>.md",
  "canvas_id": "<projectId_或_NEW>",
  "project_dir": "${AI_VIDEO_STUDIO_ROOT}/03_项目工程_Projects\\<YYYYMMDD_项目名>",
  "job_state_file": "${AI_VIDEO_STUDIO_ROOT}/03_项目工程_Projects\\<YYYYMMDD_项目名>\\03_即梦原始素材\\job_state.json",
  "status": "ready_for_codex",
  "credit_policy": {
    "single_ceiling": 120,
    "batch_ceiling": 360,
    "min_remaining_balance": 2000
  },
  "pending_segments": ["S01", "S02"]
}
```

### 给用户的单句标准 Codex 派单口令（每次直接复制给用户转贴 Codex）

```text
读取 ${AI_VIDEO_STUDIO_ROOT}\02_发给Codex任务箱_Inbox\TASK_XXX_<项目简称>.md 并严格按其中指令执行（同步更新 active_tasks.json 与项目 job_state.json）。
```

---

## 二、`TASK_XXX_<项目简称>.md` 标准模板

```markdown
# TASK_XXX：<项目名> — <目标幕数与模式，例：5 节点并线生成 S02–S04（--mode m2v）>

## 1. 画布与固定参考节点（严禁漏传或复用历史失败节点）

- **项目目录**：`${AI_VIDEO_STUDIO_ROOT}\03_项目工程_Projects\<YYYYMMDD_项目名>`
- **即梦画布 ID**：`<canvas_id>`（新项目填「新建画布并写回 job_state.json」；续跑项目必须唯一复用已有画布）
- **必挂参考节点（4–5 节点：`2 人图 + 2 声线 [+ 1 产品正面实拍图]`）**：
  1. 主角1（外星人）定妆图（`image`）：`node_xxx`（或首次上传 `<IP_01 绝对路径>`）
  2. 主角2（地球人）定妆图（`image`）：`node_xxx`（或首次上传 `<IP_02 绝对路径>`）
  3. [可选强烈推荐] 官方产品正面实拍图（`image`）：`node_xxx`（或上传 `04_后期贴片与音频/product_assets/<产品图>`）
  4. 主角1 纯净参考声线（`audio`）：`node_xxx`（首跑仅 2 人图跑 S01 验真后截取 `2.5–6.5s` 干声 WAV 上传）
  5. 主角2 纯净参考声线（`audio`）：`node_xxx`
- **防错硬规定**：每次重跑必须为目标幕创建**全新视频节点**，严禁复用此前报 `serviceCode: 1` 失败或已判退修的旧节点或历史 `submitId`。
- **状态文件**：`...\03_即梦原始素材\job_state.json`
- **一审规范**：`${AI_VIDEO_STUDIO_ROOT}\02_发给Codex任务箱_Inbox\CODEX_QA_SCHEMA.md`

---

## 2. 积分门控与云端并线执行协议

- **执行前查余额**：先运行 `dreamina-canvas credit`，若扣后余额将低于 `2,000` 积分立即停机。
- **预算上限**：单段报价上限 `<110–150>` 积分；本批总报价上限 `<230–450>` 积分。超限立即停机汇报。
- **云端并线四步曲**：
  1. **顺序创建与报价**：先在同一画布依次执行各段 `node create`（不带 `--run`）与 `node quote`（防并发写草稿触发 `draftVersion` 冲突），确认全部节点接受引用且总报价在预算内；
  2. **快速确认并线提交**：依次执行 `node confirm --credit-ceiling <上限>` 与 `node run --credit-token <token>`，在调用等待前**立刻将全部 `nodeId` 与 `submitId` 持久化写入 `job_state.json`**，让多段在即梦云端同时渲染；
  3. **超时与报错铁律**：遇 `40011` 等待超时**只准用 `operation wait "<submitId>"` 续接，严禁重新提交扣二次积分**；遇 `serviceCode: 1` (`resubmittable: false`) 严禁自动重提或复用该节点，保留完整错误 JSON 并回报 Antigravity；
  4. **防 `40019` C 盘纯英文中转下载**：`dreamina-canvas resource download --output` 一律写入 `<TEMP_DIR>\<ascii_name>.mp4`，下载成功后用 Python `shutil.copy2` 归档至项目 `03_即梦原始素材\` 并校验 C/E 双端 `SHA-256` 一致。

---

## 3. 执行明细（逐幕列出）

- **`Sxx`**：
  - 提示词文件：`...\01_剧本与分镜\prompts\Sxx_prompt.txt`
  - CLI 参数：`--mode m2v --model dreamina_happywan --ratio 16:9 --resolution 480P --duration <秒> --ref "node:..." ...`
  - C 盘中转：`<TEMP_DIR>\<proj>_sxx.mp4`
  - E 盘归档：`...\03_即梦原始素材\Sxx_m2v_<秒>s_raw.mp4`
  - 一审报告：`...\03_即梦原始素材\qa_reports\Sxx_m2v_codex_qa.json`

---

## 4. 务实一审判标（防止误杀可 0 积分后期修复的优质画面）

1. **右侧 60% 留白可贴片性**：核查后半段带货镜头主角手臂、躯干与瓶体是否收在画左 `38%–45%` 以内，右侧 `X: 60%–97%` 是否干净可贴卖点卡。
2. **口型同步与防挡嘴**：核查单人短问句是否有人抢口型、结尾句是否闭嘴配画外音或被瓶身遮挡。
3. **声场纯净**：重点复听是否出现钢琴/弦乐/合成器自动铺底音乐。
4. **480P 瓶标微字豁免**：只要实拍瓶大轮廓与撞色标签正确（无透明白瓶/错色盖/屏幕假字幕），480P 分辨率导致瓶身极小印刷字模糊**只标 `UNCERTAIN`** 供 Antigravity 核定（后期有高清实拍卡兜底），严禁判硬 `FAIL`。
5. **个别单字偏音豁免**：若画面、留白、口型与声场均佳，仅画外音个别字咬字偏差（如「胺」读偏「埃」），精确记录起止秒数并标 **`UNCERTAIN`**（勿整段判 `FAIL`），交给 Antigravity 用本机 `IndexTTS-2.5`（0 积分）局部补音。
6. **回写收尾**：完成后更新 `job_state.json`，并将 `active_tasks.json` 中本项目 `status` 设为 `"awaiting_antigravity_review"`。
```
