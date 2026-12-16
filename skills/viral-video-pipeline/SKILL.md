---
name: viral-video-pipeline
description: 零口令自动触发（端到端全流程总控，优先级高于 hyperframes）：当用户发来爆款参考视频（.mp4）、脚本文档（.doc/截图/文本）或产品实拍图，要求从爆款文案拆解改写一路做到外星人高燃剧情分镜、IP形象与双声线锁定、即梦HappyWan与Codex并线生片、两级联审、后期贴片字幕剪辑与16:9/9:16双规格成片交付，或直接点名调用全流程视频技能时，自动优先读取并执行本技能。
---

# 爆款口播改写到高燃科普成片 · 端到端全流程技能（`viral-video-pipeline`）

> **双轨绝对解耦铁律**：本技能串起「文案 → 视觉 → 生片 → 后期」全链路，但**第 1 阶段（纯文案）必须 100% 屏蔽视频生成模型限制**（忘掉 15–22 秒分镜、运镜与贴片留白）；口播原稿经用户确认锁定后进入第 3–5 阶段**一字不改**。  
> **100% 反重力单端闭环（方案 A：1 个创意闸口 + 后端全自动无人值守）**：全流程（建项 → 拆稿去重 → 高燃分镜 → 提示词校验 → 即梦并线出片、下载与自动一审 → 亲审与 0 积分修音 → 贴片/词级字幕/`16:9`+`9:16` 双规格成片交付）**全部在 Antigravity 内一体完成**，默认不再切去 Codex 窗口。用户只需过一眼「口播文案 + 高燃分镜」后回一句 **「开跑」**，后面直达可播成片。

---

## Stage 0 · 自动建项与多窗口防撞隔离

1. 调用 [`init_project.py`](./scripts/init_project.py) 在总控工位建项并自动归集产品实拍图：
   ```powershell
   python "C:\Users\<USER>\.agents\skills\viral-video-pipeline\scripts\init_project.py" --name "<产品名>" --ip "<IP名或待定>" --product-images "<图1>" "<图2>"
   ```
2. 确认生成标准 5 目录（`01_剧本与分镜/prompts`、`02_IP形象设定`、`03_即梦原始素材/qa_reports`、`04_后期贴片与音频/product_assets` & `overlays`、`05_剪辑输出`）与 `job_state.json`。
3. 多窗口并行起草不同产品时，各自使用独立项目目录、独立即梦画布 `projectId`、独立 `TASK_XXX_<项目简称>.md`，并在 `active_tasks.json` 登记，禁止覆写单个 `current_task.json`。

---

## Stage 1 · 纯文案拆解改写（委托 `viral-copywriting`）

1. **必须先读取** `C:\Users\<USER>\.agents\skills\viral-copywriting\SKILL.md` 及共享进化库 `L2`（`爆款文案骨架与情绪模型.md`）与 `L3`（`00_爆款去红利归因与原子零件库.md`）。
2. 若用户发来的是爆款参考 `.mp4` 原片，先运行 [`extract_whisper_words.py`](./scripts/extract_whisper_words.py) 提取原始口播文本：
   ```powershell
   python "C:\Users\<USER>\.agents\skills\viral-video-pipeline\scripts\extract_whisper_words.py" --inputs "<参考.mp4>" --output "<临时或项目json>"
   ```
3. 严格执行 `viral-copywriting` 的四步出稿与 4 层预检漏斗：剥离非文案红利 → 重新立切口（不逐句顺改偷懒、不造生僻词也不设死禁词）→ 套用 M1/M2/M3 骨架与 7–8 拍公式 → 体量对齐原爆款 `±5%`、核心大比喻 `≤ 2` 个、人群语境分流、左右逐拍对照；若由参考视频/参考稿改写，自动运行本地 **0 积分文本去重雷达** [`check_copy_dedup.py`](./scripts/check_copy_dedup.py)（排除品牌/成分名后输出 n-gram 重合率与 `≥6` 字连续雷同片段预警）：
   ```powershell
   python "C:\Users\<USER>\.agents\skills\viral-video-pipeline\scripts\check_copy_dedup.py" --source "<参考原稿>" --draft "<新稿>" --ignore-terms "<品牌,成分词>"
   ```
4. **【人工卡点 1】**：发出「原稿 vs 新稿左右对照 + 纯口播稿」，用户确认后按纯汉字实算切分入 `01_剧本与分镜/00_原脚本核对稿.md`（标清 `(不出字幕)` 敏感词），**此后一字不改**。

---

## Stage 2 · IP 形象 + 双声线 + 产品实拍第 5 节点锁定

1. 优先复用 `${AI_VIDEO_STUDIO_ROOT}\01_IP角色库\` 既有成熟 IP（如 `Role_Alien_Observer_B_with_Mature_Partner`、`Role_Alien_Observer_A_with_Youth_Partner`），读取其 `角色锚点卡.md`、单人定妆图与参考声线 WAV。
2. 需建新 IP 时，由 Antigravity 自动调用 [`dispatch_codex.py`](./scripts/dispatch_codex.py)（非交互拉起本机 `codex.exe exec`）生成单人纯底定妆图（外星人需具鲜明非人科幻特征，地球人高度贴合目标受众；仅在 Codex 不可用时改用 `image-generator` 或 `run_dreamina_batch.py` 兜底），审核定妆后落盘 `角色锚点卡.md`（写清外貌、服饰、护脸打光与禁用漂移词）。
3. 只要项目有官方实拍产品正面图，即指定为**第 5 参考节点**（构成 `2 人图 + 1 产品图 + 2 声线 = 5 节点`），彻底消灭透明瓶/错色瓶漂移。
4. **【人工卡点 2】**：复用既有 IP 直接跳过本卡点；新建 IP 须由用户确认定妆图后推进。

---

## Stage 3 · 外星人高燃分镜 + HappyWan 提示词 + 程序双验（委托 `alien-video-director`）

1. **动笔前强制 `read_file` 重读原文**（禁止凭记忆或上下文摘要写）：
   - `C:\Users\<USER>\.agents\skills\alien-video-director\SKILL.md`
   - `${AI_VIDEO_STUDIO_ROOT}\00_知识库_长期进化\L1_底层宪章与品控红线.md`
   - `L2_风格包与视文算子\` 下三份规范（高燃剧情框架与运镜、HappyWan 即梦书写规范、后半段贴图与卖点卡规范）
   - 对应 IP 的 `角色锚点卡.md` 原文
2. 先编写分镜设计稿（严守 8 大视文算子、每幕纯汉字实算 `6.0–6.8 字/秒` 对应 14–22s、前 3 秒生理级爆发+外星物理突袭、每 6–8 秒 1 次脑洞奇观、每幕 `≥ 3` 种动态运镜、单镜 `≤ 3.5–4.0s`、冷瓷角色护脸冷白正面轮廓光、桌面纯色磨砂无标瓶、后半段「左人右卡」主体/瓶身锁死画左 `38%–45%` 不越中线）。
   - **高剧情丰富度 · 防空墙站桩铁律**：卖点段严禁连续两镜（超过 `3.5–4.0s`）安排单人对着空墙站桩托瓶念卖点！必须采用 **「2.5–3s 干净左人右卡贴大实证卡 ↔ 2.5–3s 脑洞奇观/双人荒诞反差交互（卡片缩为右上角轻量角标）」** 交替推进，确保每 3 秒都有新事件、新景别与情绪反差。
   - 文末强制附上 **《6 项导演硬检打勾表》**。
3. **【唯一创意闸口（方案 A）】**：将「锁定口播稿 + 高燃分镜设计稿（含新 IP 定妆图若新建）」一并交用户审阅；用户回复 **「开跑」** 后，自动生成 `01_剧本与分镜/prompts/Sxx_prompt.txt`（EDL 四段式、连续无空隙时间戳、起幅留白 0.2–0.4s、显式 `无背景音乐` 与双声线/产品 `{{node:...}}` 绑定），不再反复打断用户。
4. **交稿前程序双检**（零报错才准并线执行）：
   ```powershell
   python "C:\Users\<USER>\.agents\skills\viral-video-pipeline\scripts\validate_prompts.py" --script "<00_原脚本核对稿.md>" --prompts-dir "<prompts目录>" --require-nodes "<逗号分隔nodeId>" --require-words "<必现锚点词>" --ban-words "<禁用漂移词>"
   python "C:\Users\<USER>\.agents\skills\viral-video-pipeline\scripts\run_dreamina_batch.py" --manifest "<batch_manifest.json>" --dry-run
   ```

---

## Stage 4 · 反重力单端直连出片与自动初筛（`run_antigravity_loop.py` 主通道）

1. **唯一默认主通道（100% Antigravity 内闭环，无需切去 Codex）**：参照 [automation_manifest_schema.md](./references/automation_manifest_schema.md) 写好项目 `batch_manifest.json`，先 `--dry-run` 本地预检，再直接运行统一循环器 [`run_antigravity_loop.py`](./scripts/run_antigravity_loop.py)：
   ```powershell
   python "C:\Users\<USER>\.agents\skills\viral-video-pipeline\scripts\run_antigravity_loop.py" --manifest "<batch_manifest.json>" --execute
   ```
   - 该命令自动串联执行：**[`run_dreamina_batch.py`](./scripts/run_dreamina_batch.py)**（余额与单条/批次积分上限熔断、先冻 `submitId` 防双扣、遇 `40011` 自动 `--resume` 续接、遇 `serviceCode: 1` 停机绝不重提、C 盘中转下载并 SHA-256 校验归档 E 盘）→ 遇成片视频自动触发 **[`auto_qa_clips.py`](./scripts/auto_qa_clips.py)**（Whisper 逐字比对、静音间隙 BGM 能量扫描、生成带 `X=60%` 红色竖向留白参考线的抽帧联系表）。
   - **可选外派通道**：仅当用户明确点名交由 Codex 执行时，才退回 `TASK_XXX_<项目简称>.md` + [`dispatch_codex.py`](./scripts/dispatch_codex.py)。
2. **首跑 vs 批量分流**：
   - **新 IP 首跑**：先仅挂 `2 人图` 跑 `S01` 验真，过审无 BGM 后立即用 `ffmpeg` 裁取各主角 `2.5–6.5s` 纯单人干声 WAV，实听确认无串音/电音后由 `run_dreamina_batch.py` 自动上传画布音频节点，再跑 `S02–S0N` 全部 `图 + 音（+ 产品图）` 并线生成。
   - **成熟 IP / 节点已锁**：直接由 `run_antigravity_loop.py --execute` 顺序创建+询价→并线提交云端渲染→自动下载归档并产出首轮质检。
3. **两级务实联审（自动初筛 + Antigravity 亲审，0 积分能救不重抽）**：
   - 自动一审（`qa_reports/*_auto_qa.json` & `*_qa_sheet.jpg`）明确规定：480P 瓶标微字糊化或个别单字偏音仅标 `UNCERTAIN` 不判硬 `FAIL`。
   - Antigravity 随后用 `read_file` 亲查抽帧表与可疑视频/音频片段，优先采用 **0 积分挽救**：结尾空墙跨版本拼接、微越中线左移+虚化延展、画外音错字直接调用 [`patch_audio_indextts.py`](./scripts/patch_audio_indextts.py)（本机 `${INDEXTTS_ROOT}`，0 积分）自动克隆匹配响度拼接替换。仅前段核心画面崩坏或严重自带伴奏打架时才局部重跑（最多自动返工 1 次后防呆停机）。

---

## Stage 5 · 后期贴片、词级字幕、可选 0 积分修音与双规格成片

按 [post_production_guide.md](./references/post_production_guide.md) 执行全自动后期工程（建立并运行项目下的 `build_overlays.py` 与 `build_final_edit.py`）：

1. 运行 [`extract_whisper_words.py`](./scripts/extract_whisper_words.py) 提取各原始片段词级时间戳，精确切分 100% 逐字匹配的 `ASS` 字幕短句（隐藏 `(不出字幕)` 敏感词），脚本内强断言 `assert stripped == expected`。
2. PIL 生成透明底 RGBA 卖点实证卡片（版式 A–F，单卡 `≤ 28` 字，底部边界 `Y ≤ 82%` 避开字幕），用 FFmpeg `0.18s` 侧滑淡入叠至右侧留白区。
3. FFmpeg 标准化各幕为 `1920×1080` / `60fps` / `yuv420p` / `setsar=1` / `-14 LUFS`（按需融入跨版本裁切拼接或左移避让滤镜），叠入 `<520Hz` 温和弦乐和声氛围底垫与转场 `Whoosh`/出卡 `Pop` 音效。若检测到画外音个别错读字，直接自动调用 [`patch_audio_indextts.py`](./scripts/patch_audio_indextts.py)（0 积分，不额外停机打断）完成局部气口替换后合片。
4. 同步交付双规格成片与封面至 `05_剪辑输出\`：`16:9` 横屏主版 + `9:16` 竖屏抖音电影框版（上黑边爆款钩子标题 + 下黑边 AI 合规提示）；如有待生成封面，由 Antigravity 通过 [`dispatch_codex.py`](./scripts/dispatch_codex.py)（或备用 [`run_dreamina_batch.py`](./scripts/run_dreamina_batch.py)）生图并串联 `render_cover.py` 一并跑完。
5. 自动生成并合规校验视频号发布包：调用 [`build_publish_pack.py`](./scripts/build_publish_pack.py) 自动生成 `05_剪辑输出\发布包_视频号标题简介标签.md` 与 `publish_metadata.json`（强制校验主标题 `≤16` 有效字、`5–8` 个 `#标签`、简介及置顶首评零 Slide-9 功效违禁词与广告法极限词），并随同双规格成片与封面同步归档至 `${AI_VIDEO_FINAL_DIR}\<项目名>\`。
6. 运行 [`make_qa_contact_sheet.py`](./scripts/make_qa_contact_sheet.py) 导出 `16:9`/`9:16` 抽帧联系表及接缝音频切片，调用 `read_file` **亲眼看图 + 亲耳听音**验收全部通过后，用 `Start-Process` 弹出桌面播放器预览横屏成片。
7. **【收口交付】**：交付双规格成片、双规格封面与视频号发布包链接及摘要，由用户确认定稿归档或微调。

---

## 工厂免人工闸口模式（`--autonomous`，由 `video-factory-master` 多窗口派发时激活）

当本对话窗口是由 `video-factory-master` 通过 `ConversationService` 自动拉起执行批量产线时，按以下无人值守闭环规则执行：
1. **全程免人工卡点确认**：跳过 Stage 1 人工确认、Stage 2 新建定妆停顿、Stage 3「开跑」等待与终审前 `Start-Process` 阻塞等待；仅在单幕返工 2 次仍失败或积分上限拦截时写 `job_state.json["factory_status"] = "NEEDS_REVIEW"` 并停机，绝不影响兄弟窗口。
2. **强制文案防撞车与自动自愈**：写稿必须严格采用 `assigned_angle` 分配的钩子与比喻骨架，写后运行 `copy_rotation_pool.py --sanitize` 消除全部违禁词，并运行 `copy_rotation_pool.py --cross-dedup` 确保近 10 项 4-gram 重合率 `< 12%`。
3. **自动走满后期 5 件套并回写完成态**：完成 `16:9` / `9:16` 视频、`3:4` / `4:3` Codex 封面与 `build_publish_pack.py` 视频号发布包并经 `read_file` 亲查接触表后，全部归档至 `${AI_VIDEO_FINAL_DIR}\<项目名>\` 并将 `job_state.json["factory_status"]` 设为 `"COMPLETED"`。

---

## Stage 6 · 定稿归档与知识进化

用户回复 **「归档 / 定稿 / 收工」** 时：
1. 读取并执行 `studio-manager` 技能，将最终双规格成片及核心物料归位至 `${AI_VIDEO_FINAL_DIR}\`。
2. 将本次验证有效的镜头技巧、剪辑避坑或提示词规则写入 `L3` 观察池；满足 **「跨视频复现 ≥3 条 + 因果清晰 + 无红线冲突 + 实测过关」** 四道门控后才晋升写入 `L2`/`L1`。
