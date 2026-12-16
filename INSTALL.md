# 安装与环境配置指南（INSTALL）

## 一、运行依赖要求

| 组件 | 必需/可选 | 说明 |
|---|---|---|
| **Antigravity IDE / CLI** | 必需 | 原生读取 `~/.agents/skills/` 四大技能包与 `ConversationService` 多窗口接口 |
| **Python 3.10+** | 必需 | 运行全部 `16` 个工程脚本 |
| **`dreamina-canvas` CLI (`v1.5+`)** | 必需 | 即梦国区画布资源上传、模型询价、并发执行与下载 |
| **FFmpeg & FFprobe** | 必需 | 音画剪辑、混音响度标准化（`-14 LUFS`）、接触表生成（确保已在系统 `PATH` 中） |
| **Python 第三方库** | 必需 | `pip install faster-whisper pillow numpy` |
| **Codex CLI (`codex.exe`)** | 可选 | 用于调用即梦生成定妆图与 `3:4`/`4:3` 封面底图 |
| **IndexTTS-2.5（本机 CUDA）** | 可选 | 启用 0 积分局部单字/单句声线克隆精准修音 |

---

## 二、目录结构与环境变量

本商业通用版已将所有路径解耦为可配置的环境变量（未配置时默认落在用户主目录下的 `~/AI_Video_Factory`）：

- `AI_VIDEO_STUDIO_ROOT`：工作台根目录（存放项目工程、`01_IP角色库`、`.locks`、长期知识库 `L3` 轮换池等）
- `AI_VIDEO_FINAL_DIR`：成品归档目录（存放每条视频 5 件套与总交付看板）
- `INDEXTTS_ROOT`（可选）：本机 IndexTTS-2.5 根目录
- `INDEXTTS_PYTHON`（可选）：IndexTTS-2.5 虚拟环境 `python.exe` 路径
- `FACTORY_MAX_JIMENG_SLOTS`（可选，默认 `2`，范围 `1–3`）：跨窗口并发提交即梦的最大槽位数

配置模板见仓库根目录 [`config.example.json`](./config.example.json)。

---

## 三、安装步骤

1. 下载或克隆本仓库到本地后，在仓库根目录运行安装脚本：
   - Windows：`.\install.ps1`
   - macOS / Linux：`bash ./install.sh`
2. 复制 [`templates/character_anchor_card.example.md`](./templates/character_anchor_card.example.md) 在 `${AI_VIDEO_STUDIO_ROOT}/01_IP角色库/<你的IP组合>/` 下建立你自己的角色定妆图、参考干声 WAV（2.5–6.5s）与锚点卡。
3. 运行全栈零积分自检，全部返回 `"ok": true` 即刻投入生产：
   ```powershell
   python ~/.agents/skills/viral-video-pipeline/scripts/run_antigravity_loop.py --check-stack
   python ~/.agents/skills/video-factory-master/scripts/factory_guards.py --self-test
   ```
