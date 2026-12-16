# AI 短视频全自动多窗口工厂技能套件 · `ai-video-factory-skills`

> **Autonomous Multi-Window AI Short-Video Production Suite for Antigravity**  
> 一条指令同步拉起 `3–6` 个独立 AI 对话窗口，全程免人工盯盘完成：**PPT/卖点自动拆解 → 防撞车爆款口播文案 → 高燃电影运镜分镜 → 即梦云端并发生片 → 本机 0 积分修音与联审 → `16:9` / `9:16` 双规格成品 + Codex 双封面 + 零违禁词视频号发布包 → 统一交付看板**。

---

## 一、核心痛点与全链路工作流

做带货/知识科普 AI 短视频团队最头疼 4 件事：**写稿撞车、违禁词被限流、生成人物/瓶身乱飘、单条手点太慢无法量产**。本套件把整条商业生产流水线封装为 `4` 个可插拔 Antigravity 技能与 `16` 个工程脚本：

```mermaid
flowchart LR
    A["批量产品 PPT / 简报清单"] --> B["总控大师 video-factory-master"]
    B -->|"自动解析+分配唯一钩子与隐喻"| C["ConversationService 多窗口并发 (3-6条)"]
    C --> D["爆款文案轨 viral-copywriting"]
    D -->|"Slide-9 自愈 + 近10项4-gram查重"| E["高燃分镜轨 alien-video-director"]
    E -->|"20镜交替防空墙 + EDL校验"| F["即梦云端限流并发 + GPU互斥修音"]
    F --> G["16:9 + 9:16 成片 / 3:4 + 4:3 封面 / 视频号发布包"]
    G --> H["BATCH 总交付看板"]
```

---

## 二、套件包含的 `4` 大核心技能

| 技能目录 | 核心职责 | 内置工程脚本数 |
|---|---|---:|
| [`skills/video-factory-master`](./skills/video-factory-master) | **工厂总控大脑**：PPT/DOCX 自动拆解、12 套钩子+8 套隐喻轮换池、Slide-9/广告法违禁词自动替换、近 10 项跨作品查重、本机 GPU 锁、即梦并发槽位+OAuth 寿命守卫、多窗口调度与汇总看板 | 5 |
| [`skills/viral-video-pipeline`](./skills/viral-video-pipeline) | **端到端主产线引擎**：词级 Whisper 字幕校验对齐、即梦画布并线提交与断点续接、自动 QA 联系表（含 `X=60%` 留白辅助线）、`IndexTTS-2.5` 零积分局部修音、FFmpeg 混音导双规格、视频号发布包生成 | 11 |
| [`skills/alien-video-director`](./skills/alien-video-director) | **外星人高燃分镜导演规范**：8 大视文算子、每 3 秒切换景别/奇观防连续空墙、6 项导演硬检打勾表与 HappyWan 提示词工程规范 | — |
| [`skills/viral-copywriting`](./skills/viral-copywriting) | **爆款口播文案引擎**：`6.0–6.8 字/秒` 纯汉字体量对齐、情绪节拍骨架、同义防洗稿查重与配套视频号标题标签起稿 | — |

---

## 三、已落地验证的 `9` 项工业级升级

### （一）全自动写文案 `5` 项防同质/防违规引擎
1. **标准库直读 `.pptx`/`.docx`**：免额外安装 `python-pptx`，自动提取规格、价格梯队、内嵌高清产品图，并预先标出原稿中含有的医疗/功效高危禁用词；
2. **12 套钩子 + 8 套隐喻强制轮换池**：单批 `3–6` 条自动错开开场套路与核心比喻，杜绝同品牌连续投流撞梗；
3. **跨作品历史 4-gram 查重**：自动扫描历史工程最近 `10` 条定稿，超过 `12%` 重合立即预警；
4. **39 项 Slide-9 功效红线 + 广告法极限词自动自愈**：机检命中敏感词后自动安全替换至 `0` 命中，无须停机等人工修改；
5. **真实投放指标回流进化**：支持用完播率/点击率/转化率动态调整钩子权重。

### （二）多窗口并发 `4` 项工程防撞车引擎
6. **本机 GPU 互斥文件锁（`gpu_local.lock`）**：自动串行化跨窗口 `IndexTTS-2.5` 与 `faster-whisper` 推理，防止并发显存溢出（OOM）并支持死进程自动回收；
7. **即梦云端信号量限流（默认 2 并发槽，可调 1–3）**：避免多窗口瞬间塞爆队列触发限流；
8. **即梦 OAuth Token 有效期守卫**：派发批量任务及视频提交前自动探测登录剩余分钟数；
9. **全局预算池 + 单线熔断 + 5 件套自动汇总**：单条两次不过审仅隔离为 `NEEDS_REVIEW`，其余产线照常全速交付，最终一键输出 `BATCH_<batch_id>_总交付看板.md`。

---

## 四、一键安装与快速上手

详细环境配置请见 [INSTALL.md](./INSTALL.md)。

### 1. 一键安装到本机 Antigravity 全局技能目录

**Windows (PowerShell):**
```powershell
.\install.ps1
```

**macOS / Linux:**
```bash
bash ./install.sh
```

### 2. 配置环境变量（参考 [config.example.json](./config.example.json)）

```powershell
$env:AI_VIDEO_STUDIO_ROOT = "E:\My_Video_Studio\Hub"
$env:AI_VIDEO_FINAL_DIR   = "E:\My_Video_Studio\Final_Outputs"
```

### 3. 常用核心命令

```powershell
# 全栈健康检查（零积分）
python ~/.agents/skills/viral-video-pipeline/scripts/run_antigravity_loop.py --check-stack

# 查看 GPU 锁 / 即梦并发槽位 / OAuth 剩余寿命
python ~/.agents/skills/video-factory-master/scripts/factory_guards.py --status

# 多窗口工厂零积分预演（参考 templates/batch_plan.example.json）
python ~/.agents/skills/video-factory-master/scripts/factory_dispatch.py --batch-plan ./templates/batch_plan.example.json --dry-run
```

---

## 五、商业授权与合作定制（Commercial Licensing & Support）

- 本仓库公开展示整体架构、脱敏示例模板与核心自动化工程脚本，代码著作权归仓库作者所有（详见 [LICENSE](./LICENSE)）。
- 如需 **企业级批量部署指导、整套实拍/角色 IP 资产库建设、定制行业词库、或商业授权**：
  - 联系渠道：`[此处填写您的微信 / 知识星球 / 商业授权商店链接]`

---

> 若这套多窗口视频工厂工具对您有帮助，欢迎点击右上角 **Star ⭐** 支持持续迭代！
