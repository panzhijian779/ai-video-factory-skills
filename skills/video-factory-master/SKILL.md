---
name: video-factory-master
description: >-
  总控工厂级多窗口全自动批量生产技能（3–6 条无人值守并线生产）。当用户下发批量产品清单、多个 PPT/简报文件夹、或要求「一个总控自动开多个独立对话窗口写文案+做视频+出封面+出视频号发布包+全过程免人值守」时，自动优先读取并使用本技能。集成 PPT/文案自动拆解、12 套钩子+8 套隐喻防撞车轮换库、Slide-9/广告法违禁词自动自愈、近 10 项跨作品查重、本机 GPU 互斥锁、即梦云端 2–3 并发槽位与 OAuth 有效期守卫、Antigravity ConversationService 多窗口调度及统一交付看板。
---

# `video-factory-master` · 多窗口全自动视频工厂总控技能

> **触发定位**：用户一次下发 `2–6` 个产品的 PPT/参考素材/产品图，要求 **总控自动拉起多个独立对话窗口、免人工盯盘完成全链路（自动写不撞车文案 → 分镜 → 即梦生片 → 0 积分修音与联审 → 后期双规格视频 → Codex 双封面 → 视频号发布包 → 统一看板交付）** 时，由主窗口担任 **总控大师（Master Orchestrator）**，读取并执行本技能。

---

## 一、工厂架构与 9 大核心升级组件

本技能目录下 [`scripts/`](./scripts) 与知识库协同解决「单条跑通 → 多窗口批量无人值守」的两类核心卡点：

### （一）全自动写文案 5 项防同质/防违规引擎
1. **PPT/简报自动解析（[`parse_product_brief.py`](./scripts/parse_product_brief.py)）**：纯标准库免安装直读 `.pptx`/`.docx`/`.md`/`.txt`/`.json`，提取规格数字、价格梯度、内嵌实拍产品图、原稿自带的 Slide-9/广告法高危词提醒，并按受众画像自动路由 IP 组合（`Role_Alien_Observer_A_with_Office_Partner` / `Role_Alien_Observer_B_with_Mature_Partner` / `Role_Alien_Observer_A_with_Youth_Partner`）。
2. **钩子 & 隐喻防撞车轮换池（[`copy_rotation_pool.py`](./scripts/copy_rotation_pool.py) `--allocate`）**：基于持久化账本 `L3_拆片观察池_Staging\copy_rotation_registry.json`（12 种高爆开场钩子 + 8 种痛点/壁垒隐喻），单批次强制为 `N` 个窗口分配互不重复的开场与比喻骨架。
3. **跨项目历史查重（`copy_rotation_pool.py --cross-dedup`）**：把新稿与 `03_项目工程_Projects` 最近 `10` 个项目成稿比对 4-gram 重合率（阈值 `< 12%`），严防连续 3–6 条撞梗。
4. **违禁词自动自愈（`copy_rotation_pool.py --sanitize`）**：内置 39 项 Slide-9 医疗功效红线 + 广告法极限词安全替换词典，自动将风险词改写为合规表达直至机检 `0` 命中，无需报错停机。
5. **投放反馈权重进化（`copy_rotation_pool.py --record-metrics`）**：支持回填真实完播率、点击率与转化率，动态加权高表现钩子权重回流 `L3` 池。

### （二）多窗口并发 4 项工程防撞车引擎
6. **本机 GPU 互斥锁（[`factory_guards.py`](./scripts/factory_guards.py) `acquire_gpu_lock`）**：自动串行化全机跨窗口的 `IndexTTS-2.5` 声线克隆（~4.4 GB 显存）与 `faster-whisper` 抽词，支持死进程/超时自动回收，彻底杜绝多窗口同时推理显存 OOM。
7. **即梦云端有限并发信号量（`acquire_jimeng_slot`，默认 2 槽，可调 1–3）**：已注入 [`run_dreamina_batch.py`](../viral-video-pipeline/scripts/run_dreamina_batch.py)，保证全机最多仅 `2` 个窗口同时在即梦云端并线提交与轮询，避免瞬间并发过载排队或限流。
8. **OAuth 登录态有效期守卫（`check_oauth_ttl`）**：总控开窗前与子窗口每次执行 `run_dreamina_batch.py --execute` 前自动检查即梦 OAuth 剩余有效期，不足安全时长立即预警停机防半路掉线。
9. **全局预算分配与单条异常隔离 + 交付总看板（[`factory_dispatch.py`](./scripts/factory_dispatch.py) / [`factory_dashboard.py`](./scripts/factory_dashboard.py)）**：每个子窗口独立拥有自己的项目目录、画布/任务账本与积分天花板；任意单条两次质检不过仅将自身标为 `NEEDS_REVIEW` 止损，绝不连累其余产线；最终一键汇总 `${AI_VIDEO_FINAL_DIR}\BATCH_<batch_id>_总交付看板.md`。

---

## 二、标准总控调度四步走

1. **整理批量计划清单（`batch_plan.json`）**：
   ```json
   {
     "batch_id": "20261217_batch_01",
     "total_credit_budget": 1400,
     "min_remaining_balance": 2000,
     "max_jimeng_slots": 2,
     "model": "pro",
     "tasks": [
       {
         "product_name": "产品A名称",
         "brief_file": "E:\\...\\产品A.pptx",
         "product_image": "可选：不填则自动用PPT提取的最大实拍图",
         "notes": "可选附加卖点"
       }
     ]
   }
   ```
   *(安全红线：单批次建议 `2–6` 个、硬上限 `8` 个并发窗口；默认 `min_remaining_balance = 2000` 不可突破。)*

2. **零积分预检（必跑 `--dry-run`）**：
   ```powershell
   python "C:\Users\<USER>\.agents\skills\video-factory-master\scripts\factory_dispatch.py" --batch-plan "<batch_plan.json>" --dry-run
   ```
   - 核验可用积分、OAuth 剩余分钟数、`ConversationService` 环境变量、PPT 解析、钩子防撞车分配及子窗口指令长度（0 开窗、0 积分消耗）。

3. **一键拉起多窗口全自动生产（`--spawn`）**：
   ```powershell
   python "C:\Users\<USER>\.agents\skills\video-factory-master\scripts\factory_dispatch.py" --batch-plan "<batch_plan.json>" --spawn
   ```
   - 自动创建独立项目目录 → 写入 `product_facts.json` 与 `job_state.json` → 通过 Antigravity 本机 `ConversationService/CreateConversation` 拉起 `N` 个独立可见窗口，各窗口以 **`--autonomous` 免人工闸口模式** 全速自动交付。

4. **巡检状态与生成总交付看板**：
   ```powershell
   python "C:\Users\<USER>\.agents\skills\video-factory-master\scripts\factory_dashboard.py" --batch-id "<batch_id>"
   ```
   - 实时查看各窗口 `runState`、各条估算耗分与 `16:9 / 9:16 / 3:4 / 4:3 / 视频号发布包` 5 件套齐套情况，输出总表至 `${AI_VIDEO_FINAL_DIR}\BATCH_<batch_id>_总交付看板.md`。

---

## 三、维护与排障工具命令

- **查看当前 GPU 锁、即梦并发槽位与 OAuth 剩余寿命**：
  ```powershell
  python "C:\Users\<USER>\.agents\skills\video-factory-master\scripts\factory_guards.py" --status
  ```
- **回收投放数据（喂回 `L3` 轮换权重）**：
  ```powershell
  python "C:\Users\<USER>\.agents\skills\video-factory-master\scripts\copy_rotation_pool.py" --record-metrics --hook-id H01 --completion 0.42 --ctr 0.08 --conversion 0.03
  ```
