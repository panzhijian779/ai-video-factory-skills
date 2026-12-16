# 后期贴片、词级字幕、音频混音与双规格成片配方

> 对应总控技能 Stage 5。沉淀实战零报错的 FFmpeg + PIL + `faster-whisper` 合片工艺参数，可直接作为单项目 `build_overlays.py` 与 `build_final_edit.py` 的编写标准。

---

## 一、词级时间轴提取与逐字 `ASS` 字幕铁律

1. **离线 Whisper 对齐**：调用 `../scripts/extract_whisper_words.py` 产出 `_whisper_timestamps.json`（脚本已内置 `ffmpeg` 管道解码 16kHz mono float32，永久规避 Windows `pyav` `metadata_errors` 崩溃）。
2. **ASS 画布与样式**：
   - `PlayResX: 1920`, `PlayResY: 1080`
   - 默认样式：`Style: Default,Microsoft YaHei,62,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,2,0,1,4,2,2,60,60,64,1`
   - 重点词双色高亮：暖金 `{\c&H78D8FF&}` / 柔粉（或主题accent色）`{\c&H98B4FF&}`，恢复白色 `{\c&HFFFFFF&}`。
3. **零篡改与 `(不出字幕)` 强断言**：
   - 必须从 `00_原脚本核对稿.md` 生成期望纯字符串 `expected_chars`（按法规剔除标注 `(不出字幕)` 的敏感词后仅保留中文/字母/数字）；
   - 生成 `ASS` 后在代码内强制运行 `assert stripped == expected_chars`，**逐字一致才允许进入渲染**。

---

## 二、片段标准化与 0 积分「后期救片」两大绝招

1. **统一输入规格（关键防错 `setsar=1`）**：
   - 每段视频标准化滤镜必带 `setsar=1`（防止后续 `concat` 报 SAR 不匹配错误）：
     ```text
     scale=1920:1080:flags=lanczos,fps=60,format=yuv420p,setsar=1
     ```
   - 每段人声标准化与切口防爆音：
     ```text
     aresample=44100,aformat=channel_layouts=stereo,loudnorm=I=-14:TP=-1.5:LRA=11,afade=t=in:st=0:d=0.04,afade=t=out:st=<dur-0.04>:d=0.04
     ```

2. **救片绝招 A：跨版本局部裁切拼接（消除静态空墙 / 换掉错道具）**
   - 当某版本尾段出现空墙停顿，而旧版本同期正好有极佳的人物反应镜头（且旧版本某侧含有旧包装），保留新版纯净音频 `[0:a]`，从旧版 `[1:v]` 精准 `crop=w:h:x:y` 只切出人物与纯净手里道具区域，然后 `scale=1920:1080:flags=lanczos,fps=60,format=yuv420p,setsar=1` 无缝接在尾段，**0 积分补齐情绪收尾**。

3. **救片绝招 B：主体左移 + 虚化背景延展（拯救右 card 轻微侵入中线）**
   - 当优质画面中人物或手托瓶身略微靠中、可能被右侧卡片遮挡时，对该秒段切分 `[p1][p2][p3]`：
     - 取右侧边缘纯墙面 `crop=280:1080:1640:0,scale=1920:1080:flags=bicubic,setsar=1,gblur=sigma=18` 铺作底层延展墙 `[wall]`；
     - `[wall][fg]overlay=x=-225:y=0,setsar=1[p2]` 将主体平移至安全左区，再 `[p1][p2][p3]concat=n=3:v=1:a=0,setsar=1`（确保全程同声轨不停顿）。

---

## 三、PIL 透明底卖点卡与 FFmpeg 动效叠卡

1. **透明卡绘制规范（`1920×1080 RGBA`）**：
   - 严格对齐 `L2_风格包与视文算子\带货后半段贴图与卖点卡片规范.md` 六大版式（A 实拍背标红框、B 推荐 vs 杂牌、C 左右分屏、D 极简黑金/主题色角标、E 工艺/专利/SC证、F 销量榜单/保障承诺）；
   - 右侧卡片首选 `X: 1110–1865`，**底部边界 `Y ≤ 885`（`82%`）**，留足底部 `Y: 85%–93%` 字幕安全区；单卡正文 `≤ 28` 字；产品实拍图用 `img.getbbox()` 紧密裁边后再 `LANCZOS` 等比缩放贴入。
2. **0.18s 丝滑侧滑弹出 + 淡入淡出表达式**：
   ```python
   slide_expr = f"{x_off}+max(0\\,48*(1-(t-{st:.2f})/0.18))"
   # fade alpha in 0.18s, out 0.16s, overlay enable='between(t,st,et)'
   ```

---

## 四、可选 0 积分局部修音 + 氛围垫底混音

1. **氛围与音效合成（纯离线 Python/NumPy 生成，零版权风险）**：
   - 柔和弦乐/和声垫底（`Am7 → Fmaj7 → Cmaj7 → G6` 低通 `<520Hz`，低振幅 `0.032`）统一跨段底噪与衔接空间感；
   - 在每段切口 `T2/T3/T4` 叠加 `0.32s` 柔和低通滤波白噪扫风转场音（`Whoosh`）；
   - 在每张卖点卡入场时刻 `st` 叠加 `0.065s` 清脆变频提示音（`Pop`，`580→1000Hz` 指数衰减）；
   - 使用 `[0:a][1:a]amix=inputs=2:duration=first:dropout_transition=2:weights=1 0.85,loudnorm=I=-14:TP=-1.5:LRA=11[aout]` 输出恒定响度混音。
2. **按需调用本机 `IndexTTS-2.5` 局部修音（0 积分）**：
   - 若二审发现非近景口型区（或无遮挡画外音）存在单字错读且用户希望修复：从同段截取 `4–6s` 同人同情绪参考 `.wav`，调用 `${INDEXTTS_ROOT}`（`C:\AI_Runtime\IndexTTS-2.5\venv`）使用 `<文字|pinyin>` 锁死发音生成补丁句，对齐气口微淡入替换后重新渲染混音；如用户要求先出预览版，则先跳过修音直接合片。

---

## 五、双规格导出与强制交付前验收

1. **`16:9` 横屏主版**：`libx264 -preset medium -crf 18 -pix_fmt yuv420p`、`aac -b:a 192k`，保存至 `05_剪辑输出\<产品名>_16x9_成片初版.mp4`。
2. **`9:16` 竖屏抖音电影框版**：
   - 底片缩放置中：`[0:v]scale=1080:608:flags=lanczos,pad=1080:1920:0:656:black[vbg];[vbg][1:v]overlay=0:0[vout]`；
   - 透明叠加层 `chrome_9x16.png`：上方黑边（`Y: 365–585`）压主题胶囊标签 + 双行爆款钩子大标题；下方黑边（`Y: 1320`）压灰色合规小字 `内容由AI辅助生成 · 创意科普演绎仅供参考 · 非医疗建议`，完全避开抖音底部文案栏与右侧交互按钮区。
   - 保存至 `05_剪辑输出\<产品名>_9x16_竖屏抖音版.mp4`。
3. **交付前必跑验收三步**：
   - 调用 `../scripts/make_qa_contact_sheet.py` 同时生成 `16:9` 8 宫格抽帧图、`9:16` 3 联抽帧图与 2 段接缝/出卡音频切片；
   - 调用 `read_file` **实际查图听音**，核查卡片不压脸不压瓶、字幕无错字截断、切镜音画干净无爆音；
   - 运行 `Start-Process "<16:9成片路径>"` 为用户弹出桌面预览，再附上 clickable `file:///` 链接交付总结。
