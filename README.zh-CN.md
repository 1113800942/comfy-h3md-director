# H3MD Director · H3MD 导演台

[English](README.md) | **中文**

在 ComfyUI 里用 MiniMax H3 做长视频、多镜头视频——**一次生成 2 分钟以上的 1080p**。在可视化导演台里排镜头；续接的镜头
在同一条时间线上一起生成，没有接缝（**0.4.0：CCW，Chained Context Windows，接续窗口**）；做完的部分存进硬盘，哪里坏了只修哪里，
小到几秒。

> H3MD **不包含**任何 MiniMax H3 权重；模型有它自己的许可证（见 [NOTICE.md](NOTICE.md)）。

## 样片

| 2K 单段直出（2560×1408，15 秒） | 1080p 长视频（1920×1088，2 分 29 秒，节选） |
|:---:|:---:|
| <img src="docs/media/coast_2k_one_segment.gif" width="420"> | <img src="docs/media/coast_1080p_long.gif" width="420"> |
| **多镜头叙事**（1080p，2 分 19 秒，节选） | **动作复刻**：深度图 → 成片（1088×1920，2 分 13 秒，节选） |
| <img src="docs/media/palace_1080p_story.gif" width="420"> | <img src="docs/media/motion_copy_depth_vs_result.gif" width="420"> |
| **MV**：跟锁定的歌曲对口型（1920×1088，2 分 40 秒，节选） | **MV**：空镜，歌声继续（节选） |
| <img src="docs/media/mv_1080p_singing.gif" width="420"> | <img src="docs/media/mv_1080p_everest.gif" width="420"> |
| **多人换人（0.6.0）**：原片，三人跳舞（28.5 秒，节选） | **多人换人**：同一段换成三个新角色，动作、口型、熄灯和换位都保留（1664×960） |
| <img src="docs/media/multiswap_3dancers_source.gif" width="420"> | <img src="docs/media/multiswap_3dancers_swap.gif" width="420"> |

## 亮点
- **带参考视频时高清更快（0.7.0）**：高清分条时每一条只带参考视频里对应的那一截，动作复制、直接换人的高清
  那一步最多快 4.4 倍（整段快 2.7 倍，同一段、同一种子实测）；1088x1920 的 30 秒在 RTX 5090 上约 43-48 分钟。
- **多人换人（0.7.1）**：几个人一次换完，不用关键帧。你的 AI 按 [`skills/h3md-multiswap-ref2va`](skills/h3md-multiswap-ref2va/SKILL.zh-CN.md)，
  用原片和每人一张图写好计划包（[用法](#多人换人)）。
<!-- 0.7.1: keyframe route kept for reference, not used
- **多人换人（0.6.0）**：把真人视频里 1–5 个人换成你的角色，动作、镜头、口型和声音都保留。一个关键帧工作流全用按钮：
  演员表上把图连到人，AI 写关键帧提示词，H3 Image 重画关键帧，导演台跑 Viggle Remake。
-->
- **每段独立 LoRA（0.6.7）**：新的 `H3MD Director Advance` 工作流里每个镜头有自己的 LoRA 表（在全片表上勾选 + 调强度）；
  `H3MD Initial Plan` 节点把镜头、素材和 LoRA 打成初始包交给 AI，AI 写好提示词交回计划包，导入就能跑。
- **试镜只跑低清（0.6.7）**：总控台试镜一行上面勾 **只跑低清**，几分钟看一段；结果进缓存，正式跑直接复用。
- **H3MD 分辨率节点（0.6.7）**：选比例 / 大小（对齐倍数 关 / 8 / 16 / 32 / 64），接在总控台上；导入计划包时自动改成计划的尺寸。
  导入计划包时还会按 H3 官方格式和 H3MD 规则检查提示词，不合格就给一段可以复制给 AI 的话。
- **无接缝长视频（0.4.0，CCW）**：导演台上勾一个开关，续接的镜头用接续窗口（Chained Context Windows）在同一条时间线上
  一起生成——没有续接接缝、不漂移、不重影；硬切照常是干净的硬切。
- **一次生成长视频**：1080p 2–3 分钟（实测：2 分 20 秒 MV，1920×1088，RTX 5090 用时 2 小时 18 分）。
- **边跑边看（0.6.5）**：**H3MD Live Preview 实时预览**窗口从低清第 3 步开始播放模型当前预测的这一段，放在画布任何地方，不用连线；看到不对就点取消。
- **坏了只修那几秒**：总控台的**重画**框（或 **H3MD Redraw 局部重绘**节点）只重画成片里的几秒（可以先改这个镜头的提示词、参考图）；`rerun_segments`
  重跑整段，两头锁住前后段。
- **动作复刻**：参考视频只提供动作（深度图 + SAM3 + Fun ControlNet），长相来自你的照片。
- **长视频不漂色**：`lowres_anchor` 让单场景长镜头从头到尾颜色和人脸都稳定。
- **按你的显卡来**：按显存自动拆段、高清条带分块、硬盘缓存和断点续跑；可选的 4B + ClipProj 编码器能省十几 GB。

## 安装

> [!IMPORTANT]
> **安装：在终端里运行下面两行命令，然后重启 ComfyUI：**
>
> ```bash
> cd ComfyUI/custom_nodes
> git clone https://github.com/1113800942/comfy-h3md-director ComfyUI-H3MD-Director
> ```
>
> 也可以用 [comfy-cli](https://github.com/Comfy-Org/comfy-cli)：`comfy node install comfyui-h3md-director`，
> 或者 ComfyUI-Manager → **Custom Nodes Manager** → 搜 **H3MD Director**。

1. 不需要 `pip install`。
2. ComfyUI 需要支持 MiniMax H3 的版本（0.43 或更新；**无接缝长视频需要 0.44 或更新**）。
3. 打开示例工作流：ComfyUI **模板 / Templates** → `ComfyUI-H3MD-Director`，或者把
   [`example_workflows/`](example_workflows) 里的文件拖进 ComfyUI。**第一次用请先开 `H3MD Director simple`（v0.3 清爽版）**：
   画布上只有三样——**总控台**（尺寸、帧数 / 插帧、修脸、种子、试镜（只跑哪几段）、风格按钮 均衡 / 高动态 / 动作复刻、低清和高清两张
   LoRA 表）、**导演台**（素材、分镜、提示词）和成片预览。模型、采样、保存的设置都收在子图里（点开就能改）。
   `H3MD Director Advance` 是同样的布局，每个镜头多一张 LoRA 表（0.6.7）。
   `H3MD Director` 是以前的完整平铺版。
   硬件：40 / 50 系显卡，**显存最低 16 GB，推荐 24 GB 以上**（在 RTX 5090 上实测；16 / 24 GB 的实测反馈欢迎告诉我们）。
   在 RunningHub 等进出子图不方便的平台上，先把子图释放（右键子图节点 → 解包 / Unpack）再改。0.6.8 起 **Import plan**
   在 RunningHub 上也能用：计划包里的图片和歌走 ComfyUI 自带的上传口，保存节点也会把成片报给 RH，结果列表里能看到视频。用时和依赖表见下面 **更多内容**。
4. 缺节点包：ComfyUI-Manager → **Install Missing Custom Nodes**。缺模型：看工作流里的 **模型下载** note，每个文件都有下载链接和存放文件夹。
5. **提示词：请用 [H3MD 提示词 skill](skills/h3md-prompt/SKILL.zh-CN.md) 来写。** 每个镜头都是一份完整的官方 H3 提示词，
   再加上 H3MD 的规则（5+17n 长度、重叠、自动拆段、标签编号、动作复刻）。在 Claude Code、Codex、Cursor 等能读
   `SKILL.md` 的工具里安装，和 MiniMax 官方的 `h3-prompt-writing` 一起用：
   ```bash
   npx skills add https://github.com/1113800942/comfy-h3md-director --skill h3md-prompt
   npx skills add https://github.com/MiniMax-AI/MiniMax-H3 --skill h3-prompt-writing
   ```
   没有这类工具：把 SKILL 文件内容贴给任意聊天 AI，让它照着写分镜。
6. **最快跑通：示例包。** 下载
   [`H3MD_demo_bluedress_seg1_v0.6.7_20261130_001.zip`](https://github.com/1113800942/comfy-h3md-director/releases/download/0.6.7/H3MD_demo_bluedress_seg1_v0.6.7_20261130_001.zip)
   （1 个 12 秒镜头，图、音乐、全部设置都在里面）。在 H3MD 导演台点 **Import plan…** → 选这个 zip →
   **Plan + all settings** → 运行。两段式采样（低清 + latent 放大）在 Loop 节点内部自动完成，其他都不用调。
7. **H3MD 在哪里读写文件**（v0.3.7 起，本机和服务器一样）：素材只从 ComfyUI 的 input / output / temp 文件夹读（计划里的路径
   相对 input 文件夹），视频只存进 output 文件夹（`output_folder` 填的是它的子文件夹），缓存放在各盘根目录的
   `H3MD_cache`（自动选）或 ComfyUI 的 temp 文件夹。要用别的文件夹，写进 `<ComfyUI 用户文件夹>/h3md/config.json`，例如
   `{"folders": ["D:/media", "E:/songs"]}`。**共享 / 服务器上的 ComfyUI**（用 `--listen`、局域网地址或云平台启动）：缓存
   一律放在 ComfyUI 的 temp 文件夹（每次运行单独一份，计划导入上限 1 GB）；同一个文件里可以用 `"mode": "local"` /
   `"shared"` 强制指定模式，`"shared_resume": true` 允许复用缓存。

## 快速开始
1. 在导演台里放好照片、参考视频和音乐，每个镜头写好提示词（用 [H3MD 提示词 skill](skills/h3md-prompt/SKILL.zh-CN.md)）。
2. Loop 节点上 `stop_after = 1`，先只跑第 1 段，看画面和速度。
3. 改回 `0`，`resume_from_cache` 打开：第 1 段从缓存取，其余段接着生成。
4. 某段坏了？在 `rerun_segments` 填段号（如 `8-10`）再跑一次，只重跑这几段。

```
H3MD Director --plan--> H3MD Loop Sampler（+ H3MD Loop Options）--long video--> H3MD Save Video Interp
```

## 无接缝长视频 — CCW：Chained Context Windows（接续窗口；窗口模式）
0.4.0 的主要功能。ComfyUI 核心的 Context Windows 把长视频分成互相重叠的窗口，重叠部分两边平均；CCW 按时间顺序跑窗口，重叠部分接手前一个窗口的结果，不平均，所以不会出现重影。

在导演台顶部勾选 **无接缝长视频**。计划完全不用改，变的只是生成方式：
* 互相续接的镜头放在**同一条时间线上一起生成**（相互重叠的上下文窗口），**没有续接接缝**，也不会一段段漂移。
* 硬切照常是硬切（窗口在切点断开，不会把前后画面混在一起）。
* 低清窗口是**接续窗口**：按时间顺序跑，后一个窗口的重叠部分直接用前一个窗口的结果，不再把两份画面平均，重叠处不会出现重影（`"chain": false` 回到原来的平均方式，重叠 56）。
* 很长的计划会分成几组（每组约 60 秒），**只在硬切处分组**——硬切本来就换画面，看不出接缝。一个连续镜头比一组还长时，导演台会提示在哪里加一个硬切。
* 每个镜头的提示词、参考图、参考视频、音乐只管自己的时间段；参考视频超过 H3 约 15 秒的上限也能用（每个窗口拿自己那一段）。
* 长镜头里的台词、歌词和动作：写上从镜头开头算起的时间，用平常的写法（`At 00:07.9 she sings: <d>[English] ...</d>.`）或 `[8s] ...`；每一条只交给含那一秒的那个窗口，不会唱两遍、演两遍（见提示词 skill）。
* 同一条连续镜头里，每个镜头只靠自己的文字：场景、光线、服装在每个镜头（包括续接镜头）里都写全，大的变化写上时间。有了接续窗口，连续镜头里的大变化（转圈、背影转正面、跑步时背景一直在换）在窗口重叠处不会再叠化（11-08 实测：转圈、背影转正面、22 秒接手两次的长镜头、12 秒海边跑步）；`"chain": false` 时仍可能叠化。
* 自动关闭：深度图 / 骨骼图控制（视频改作普通参考视频；选动作复刻时也关闭）、RefMod（人物一致性靠参考照片）。
* 局部重绘：见下面的操作步骤（0.6.6 起用总控台的**重画**框，或节点 **H3MD Redraw 局部重绘**；手写计划时 `"redraw"` 键效果一样）。跑的时候看画面用 **H3MD Live Preview 实时预览**窗口（0.6.5，取代原来只跑低清的 `preview`）。
* 插帧（48 / 60 fps）在硬切处不再把两个镜头混在一起：两个镜头之间的那一帧直接用离它最近的原帧（0.4.0；以前每个硬切都有一帧前后镜头糊在一起）。
* 内存：结果按约 10 秒一块解码并直接写进缓存，高清条带按窗口估算，2K 在 64 GB 内存上能跑（RTX 5090 实测 2560×1408、21 秒用 41 分钟）。
* 锁定的歌如果同时是 `<Audio N>`，每个窗口只带自己那一段（不再整首都带）；只改高清设置（高清 LoRA、高清窗口）时，直接用已经跑完的低清结果。
* 窗口模式下，段号（`segments_to_run`、`rerun_segments`、`stop_after`）指的是**组**，以导演台说明里列出的为准（一组 = 一起生成的几个镜头）。
* 比原来的链路慢约 25%（11-08 实测 1920×1088：低清每帧约慢 11%，高清约慢 34%）。取消勾选就完全回到原来的方式。RTX 5090 实测：2 分 20 秒、1920×1088 的 MV（3 组，48 fps）用了 2 小时 18 分，计算显存峰值 11.1 GB。

### 操作步骤
1. 在导演台勾上 **无接缝长视频**。Loop 节点上的 `resume_from_cache` 保持**打开**（示例工作流里是开的；局部重绘、续跑都靠缓存）。
2. *边跑边看（0.6.5）：* **H3MD Live Preview 实时预览**窗口节点（示例工作流里放在其他节点右边；放哪里都行，不用连线）从低清第 3 步开始，每一步循环播放模型当前预测的这一段，Loop 节点上也显示其中 8 张。不会停下来等：动作、构图不对就点取消，跑完的步数留在缓存里。设置在 H3MD Loop Options 最后两项 `live_preview`（low-res / low-res + high-res / off）和 `live_preview_from_step`。每次预览约 2 秒；用的是内置的小解码器 taeh3（MIT），比成片糊一些。
3. *只改几秒：* 在总控台的**重画**框里（0.6.6，在“试镜”上面）写要重画的时间（完整版没有总控台：用导演台和 Loop 之间那个默认旁路的 **H3MD Redraw 局部重绘**节点，选中按 Ctrl+B 打开），按整条视频的时间算：`20-24`、`1:12-1:15`，几段用逗号隔开。运行：只重算碰到这几秒的窗口，换一个新种子；其他每一帧都不变，没碰到的组直接从缓存取。不满意就再跑一次（每次换种子）；满意了把框清空（或把节点旁路），重画的这一版就保留下来。
   重画前还可以先改这个镜头：改提示词、加一张或换一张参考图（比如从衣服画对了的镜头里截一张）、换参考视频或参考音频。只有重画的那几秒用改过的内容，其余保持原样。重画做不到的：换分辨率或长度、移动硬切位置、换锁定的歌。改动大的时候，从硬切开始重画最稳（左边不用和前面的画面接）。
   重画的那几秒仍然会读提示词。超过约 10 秒的镜头，每个动作前面都要写时间（`At 00:08.000 she sits down.` 或 `[8s] she sits down.`，两种都行）；不写时间，每个窗口拿到的都是整篇，可能又从第一个动作演起。
4. *整组都不行：* 在 `rerun_segments` 填组号（组号以导演台说明里列出的为准）。
5. *中途停了、报错了、电脑重启了：* 再跑一次。跑完的组从缓存取，没跑完的那组从停下时的那一步接着跑（实测：和一口气跑完的结果逐帧相同）。

### 缓存：存了什么、占多大
* 位置：`<盘符>/H3MD_cache/resume_<编号>/`（自动选剩余空间最大的盘，或者你填的 `cache_dir`）。
* 每组：解码后的帧（`seg_XXX_frames.npy`）、最终 latent（每分钟约 0.2 GB）、`seg_XXX_progress/` 里的低清结果 `pass1.pt`（50 秒一组约 130 MB；留着，预览转完整版、局部重绘、只改高清设置时都跳过低清）。续跑用的每步存档只在这组运行时存在。
* 帧的大小：示例工作流存成 8 位（Loop Options 的 `cache_dtype = uint8`），1920×1088 每帧 6.3 MB，约**每分钟视频 9 GB**（上面那条 2 分 20 秒约 21 GB）。在这条片子上对比过：存出来的视频像素值最多差 1/255，两种缓存编码成 H.264 后和原画面一样接近（40.7 dB），看不出区别。两种情况用 `fp16`（每帧 12.5 MB，约每分钟 18 GB；节点自己的默认值）：存 10 位视频（`yuv420p10le`）时；接着做一条用 `fp16` 开始的视频时（缓存格式算在续跑设置里，中途改会整片重跑）。
* 例：上面那条 2 分 20 秒的片子，缓存文件夹 41 GB（fp16）。
* 每次局部重绘，这一组的旧版本会挪到同一个文件夹里的 `_replaced_<时间>/`（整组一份：1920×1088、53 秒一组约 15 GB）。选定之后把这些文件夹删掉。
* H3MD 自己从不删缓存：在 H3MD Save Video Interp 上打开 `delete_cache_after_save`，或者成片定稿后手动删掉 `resume_...` 文件夹。

## 多人换人

**0.7.1：几个人一次换完，不用关键帧。** 这个做法取代了原来的关键帧做法：我们自己用下来效果更好，也省事得多。把原片和每个人一张图交给你的 AI，它按 skill 写好计划包，你导入就能跑。

1. 把安装目录里的两个 skill 文件夹交给你的 AI（Claude、ChatGPT 等）：`custom_nodes/ComfyUI-H3MD-Director/skills/h3md-prompt` 和 [`skills/h3md-multiswap-ref2va`](skills/h3md-multiswap-ref2va/SKILL.zh-CN.md)。
2. 给它原片和每个新人物一张图（最好从头到鞋都看得见），说清楚谁换成谁，例如「图 1 换穿白大衣的男人」。请用你有权使用的视频和图片。
3. AI 看原片，记下几秒起谁在画面里，写提示词，跑 skill 里 `tools` 文件夹的两个检查，再交回一个 `PLAN_...zip`。
4. 在 H3MD Director 点 **Import plan…**，选这个 zip。无接缝长视频会自动打开，图片、视频、声音都在包里。
5. 总控台点 **均衡** 或 **高动态**（不要点动作复刻），再把 LoRA 全部关掉，或者只留 Motion Repair 0.5。模型子图里高清那一遍的加速 LoRA 要是 1.0：点高动态就是 1.0，点均衡会变成 0.5。
6. 先勾「只跑低清」看一遍，没问题再跑全片。

实测一段 15.8 秒、五个人来回走位的连续镜头（768x1344，一个种子，RTX 5090 上 23 分钟）：抽查 24 个时刻，在画面里的人全都换对，接缝不跳。换别的素材仍可能要换种子。

**建议开两个 AI，一个写，一个审。** 这样效果最好：出片之前，先由另一个 AI 对着 skill 把提示词查一遍。我们的免费桌宠 [Cuddlepuff](https://github.com/1113800942/Cuddlepuff) 可以把几个 AI（Claude、Codex、Gemini、Grok、DeepSeek、本地模型等）放进同一个群聊里互相交接。视频：[3 分钟介绍](https://youtu.be/QZZB22Rpuew) | [完整教程](https://youtu.be/USpK0HEr964)

下面的关键帧工作流（Viggle Remake）已注释保留，节点和示例工作流仍在包里。

<!-- 0.7.1: keyframe route kept for reference, not used
## 多人换人(0.5.0,Viggle Remake)

把真人视频里的几个人换成你自己的角色(图1 换第一个出场的人,图2 换第二个……),动作、镜头、口型和原声都保留。导演台低清这一遍用 Viggle Remake
的换人模型,高清这一遍照常用 H3MD 自己的。

1. **关键帧 + 计划包**(0.6.0):打开 `example_workflows/H3MD_Keyframe_MultiSwap_0.6.0.json`,一个工作流分两组,
   操作都是点按钮。
   - **第 1 组 Keyframe Export(导出)**:原片拖进 *Source video*(只换其中一段就在 Prepare 填 `start_s` / `end_s`,连同
     原声一起截出来),角色图放 *Picture 1/2/3*,*mapping* 留空:图1 给片子里第一个出场的人,图2 给第二个……
     (同时出场的从左往右),给了谁就一直是谁,图用完以后出场的人保持原样。跑完后 Prepare 下面出现**演员表连线面板**:
     一边是图,一边是编号的人,中间的线是机器猜的。从图拖线到人就改,点线就删。**一张图可以连多个号**:追踪把同一个人
     切成两个号(剪辑点后、转身、交错)时,从同一张图再拖一根线,两个号合成一个人;没连线的号保持原样。再跑一次,跟踪
     结果直接复用,几秒钟。描述可以不填:AI 会照着图描述每个角色,图上看不到的(半身图的裤子和鞋)会先问你。
     **H3MD Keyframe Prepare** 用 SAM3.1 跟踪每个人、找剪辑点、挑关键帧时刻(只在画面需要时放:开头、剪辑点后(同时就是大而清楚的那张)、有人出场或走开又回来、换位置、每人一张大而清楚的;不挑修图画不对的特写,也不挑人太暗看不清的帧;黑场、切镜头、转圈后跟丢的人会认回来)。画面没新变化的一段只用一张关键帧,导演台接缝带过去的帧会把换好的人带到下一段。**H3MD Keyframe Export** 写出
     `output/H3MD_keyframes/KF_<名字>_<日期>_<序号>.zip`(不会覆盖旧包),并预览这次是哪几张关键帧。
   - **把 zip 交给 AI**(Claude、ChatGPT、Gemini 等看图能力强的),配上 skill `skills/h3md-keyframe`(包里也带了一份
     简版说明)。它逐张读关键帧:谁去哪、两只手、腿、头、前后遮挡、画面裁切,回一个
     `KF_<名字>_<日期>_<序号>_answer.h3kf`(不能生成文件的 AI 就回 `.json`)。成片好坏就看这一步读得准不准:
     MiniMax H3 Image 是照着文字画的。
   - **第 2 组 Keyframe Import(导入出图)**(旁路第 1 组):在 H3MD Keyframe Import 上点 **Import package** 选 AI 回的
     文件。**H3MD Keyframe Recast** 用 MiniMax H3 Image(int8、4 MP、调过的 6 步 sigmas;5090 上每张约 25 秒)重画每张
     关键帧,**Compare** 里原图 | 新图并排、带编号。哪张明显不对:把编号和哪里不对告诉 AI,导入它的新回包,在
     **H3MD Keyframe Redo** 上点那张再运行,只重做那一张。**H3MD Keyframe Assemble** 写出
     `output/H3MD_plans/PLAN_<名字>_<日期>_<序号>.zip`,全局提示词是 LMS 的触发词。
   Remake 很听关键帧的话:关键帧和原片不能有明显偏差(人、位置、衣服、身体朝向、两只手、前后遮挡);小差别 Remake 会
   按原片拉回来。
2. **计划**:在导演台(本地或 RunningHub)导入这个 zip。
3. **运行**:打开 `example_workflows/H3MD Director Remake.json`(总控台风格 **多人换人**,Loop 的 `remake_model`
   已接好 Remake 模型;这个风格只开 LMS 一个 LoRA)。先用试镜 1 跑第一段,满意了再跑全片。
   **Remake 模型和原来的主模型都要开着,不冲突**:低清这一遍用 Remake 模型(人在这一遍换掉),高清这一遍用原来的
   H3 主模型(只补细节)。两个轮流用显卡,关掉任何一个都会出错。清爽版和完整版里也有同一个「Remake model 换人模型」节点,
   已接到 Loop:总控台选 **多人互换** 风格会自动打开它,选其他风格自动关闭(平时不会加载这个模型)。

需要自己安装:节点包 **ComfyUI-Viggle-Remake** 和模型 `viggle_remake_swap_pruned_int8_convrot.safetensors`(放
`models/diffusion_models`),都在 Hugging Face [Viggle/Viggle-Remake](https://huggingface.co/Viggle/Viggle-Remake)(许可见
其模型卡)。限制:成片 1664x960 或 960x1664(或 2560x1472),总控台填了别的尺寸导演台会自动改过来;每段 90-345 帧(自动分段会处理);每段最多 4 张关键帧;
这类计划不能开无接缝长视频。被换的人和角色的发型长短、体型、性别接近时效果最好;差很多时(如男换女、长短发差很多)
不完美,但能用。感谢 Viggle 开源 Remake。

**能做到什么、做不到什么。** 关键帧工作流要在每一刻分清谁是谁(追踪人 + 认脸),所以原片决定了效果的上限:
- **效果好:** 固定机位或镜头比较稳的视频(舞台、舞蹈或乐队表演、合唱),人可以走位、短暂被挡住,但很快会再露出脸。
  这类镜头之间有剪辑切换也没问题。
- **不完美,要看一眼演员表和关键帧,有时会换错人:** 人很多、贴着镜头交叉换位、贴脸大特写、不停有人走进走出。追踪可能把
  一个人拆成两个号,或者一时跟丢;Prepare 不会拿这些帧当关键帧,但仍可能留下配错的人。
- **不支持:** 后期剪辑加了特效的 MV,例如上一帧到下一帧人突然换了衣服、一张脸渐变成另一个人的脸、把两个人叠在一起的
  转场。这种原片的那一帧本身就同时是两个人,关键帧没法定义"这是谁"。
- **显卡:至少 16G 显存。** 导演台按你的显卡把视频切成几段,每段开头都对准关键帧;能对准关键帧的就对准,
  对不上的那一段接着上一段带过来的 39 帧继续,所以计划和显卡无关。16G 以下不支持。全是特写的一段里本来就做不了
  关键帧,如果某一段必须从那里开始,导演台会在运行说明里写出是第几秒。
-->

## 参考视频剪辑（Ref Splice，0.6.2）：从一条参考视频里取几段动作，换成自己的角色

一条参考视频里常常有好几个动作，你想换个顺序、用自己的角色来演。**H3MD Ref Splice** 节点就是为这个做的小剪辑器（示例工作流 `H3MD_Ref_Splice_0.6.2.json`）：

1. 把参考视频拖进 **Load Video**；可选：把角色图接到 `picture_1..5`。
2. **先运行一次**：自动出一份草稿（按画面动作的停顿切开）；接了角色图会出现人物面板（视频里的人；从图拖线到要替换的人，默认图 1 = 第一个出场的人）。
3. **在节点上剪**：上轨（原片位置）只能拖色块两头的白色条纹，定一个动作的起止；黄线是播放头（拖它看任意画面，切开就在这里）；下轨（播放顺序）管顺序：拖动排序、复制动作、加过渡；两段相接处拖动分界线，切点就在两段之间移动；还可以在播放头处切开、和后一段合并；顶上有撤销 / 重置。点过渡块，在橙色框里写这段过渡发生什么。节点上的播放器只播剪辑后的效果：**▶ Play the edit** 不用运行就按剪辑顺序播放（看原片用 Load Video 节点）。
4. **运行**：节点上播放拼好的预览，同时写出计划包 `output/H3MD_plans/ref_splice_<日期>_<序号>.zip`（完整路径显示在节点旁的 **Plan package / 计划包** 框里，可以直接复制）（不会覆盖旧的）；节点的 `video` 输出就是拼好的视频，接 **Save Video** 可以不经过 H3 直接存成成品。不对就改了再跑。
5. **让提示词更好（推荐）**：节点看不到画面，写的提示词比较粗。把包交给装了 H3MD skill 的 AI（第 14b 部分）：它读包里的 `ai/edit.json` 和截图，图上看不到的（裤子、鞋）先问你，重写全部提示词，交回 `<名字>_ai_<日期>_<序号>.zip`。
6. 把计划包拖进 **H3MD 导演台**（或 Import plan），先跑低清预览。不接角色图时，计划保留视频里原来的人；过渡里做什么由你决定。

过渡（实测）：不写字 = 模型自己把两个姿势连起来（约 1 秒）。**写了字**的过渡会单独生成一个不带参考视频的小镜头，前后各用 39 帧续接——放在参考视频里时，模型会照抄占位画面（重影、定格）而不理文字；单独生成后鼓掌、蹲下、大喊都做出来了（2026-11-23 实测）。一个简单动作（跪下、蹲下、鼓掌、大喊）约 1.5 秒。文字用英文写成带主语的完整句子（或交给 AI 按包写）。动作可能早 0.3–0.5 秒，这是衔接，不是逐帧精确的编排。

这里的换人是普通的参考换人（角色图 + 参考视频），大多数时候很稳；但在被换的人贴地、脸朝下这类大幅度动作里，原人可能回来约 1 秒（2026-11-23 实测，换种子同一位置复现）。可以把这个动作剪掉或缩短<!-- ；要求每一秒都换对时，请用多人换人（Remake）流程 -->。半身照看不到裤子和鞋：要写明是什么，否则会沿用原人的。

动作块没有文字框：动作完全照原片。只有过渡可以写字（空着 = 自然衔接；填了 = 写进提示词），新动作就写在过渡里。

## 每段独立 LoRA：H3MD Director Advance（0.6.7）

打开 `H3MD Director Advance`。它就是清爽版加上每个镜头下面一张 LoRA 表；原来的工作流不变。

1. **全片表**：总控台的低清 / 高清两张 LoRA 表放全片要用的所有 LoRA（风格按钮可以先填一套做起点；之后一直用你自己的表，
   再按风格按钮才会重填）。
2. **每个镜头**：在镜头下面勾这一段要用的 LoRA、调强度。和全片表不一样的地方会高亮；新加的镜头默认沿用上一个镜头的勾选。
   LoRA 组合变了，无接缝长视频会在这里断开一组（硬切照样干净，续接的镜头用 39 帧续接）。
3. **给 AI 的初始包**：先粗排镜头（不用写时间和提示词），挂上各自的图片 / 视频 / 歌，然后点 **H3MD Initial Plan** 节点上的按钮。
   它保存 `INIT_<名字>_<日期>_<序号>.zip`（素材、勾上的 LoRA、强度、本机能找到的触发词）并自动复制路径。把它连同
   [提示词 skill](skills/h3md-prompt/SKILL.zh-CN.md)（第 15 节）交给 AI，说清你想要什么。
4. AI 交回 `PLAN_<名字>_<日期>_<序号>.zip`：**Import plan…** → 运行。要改已有的计划，用 **Export plan** 导出，让 AI
   只改你点名的镜头，交回一个新编号的 `PLAN_` 包。

包名以类型开头，同一个文件夹里会按类型排在一起：`INIT_`（给 AI 的初始包）、`KF_`（关键帧导出）、`PLAN_`（要导入的计划包）。编号不会重复使用。

**导入计划包时检查提示词**：按 H3 官方格式和 H3MD 规则查（段落、标签、镜头时间在本段之内）。查到的问题用黄字列出，不拦导入；
点 **复制给 AI** 会复制一段话，让 AI 把这几段重写成一个新编号的 `PLAN_` 包。专项 skill（跳舞、打斗……）导入时不查，
由写计划包的人自己查（`skills/h3md-prompt/check_prompts.py --task dance` 做能自动查的部分）。

**试镜只跑低清**：勾上试镜一行上面的 **只跑低清**，试镜框里填段号，运行：只跑这一段的低清，存成 `H3MD_lowres_00001_.mp4`。
不勾就是低清 + 高清都跑。两种都会进缓存，正式跑直接复用。

**H3MD 分辨率节点**：选比例和大小（短边、长边或百万像素），或直接填宽高；对齐倍数按钮取 8 / 16 / 32 / 64 的倍数。
每个示例工作流里它都接在总控台上；别的要宽高的节点也能用。H3MD 自己按 32 的倍数跑，选别的倍数尺寸会变时节点上会提示。

## 反馈问题

在导演台点 **Report 诊断报告**（在 Export plan 旁边），把 `output/H3MD_reports/` 里的 zip 附到 [GitHub issue](../../issues)。
里面是我们查问题要用的：显卡、显存（和上次运行的峰值）、ComfyUI / torch / H3MD 和相关节点包的版本、模型找没找到、
全部节点参数（带名字，每个节点开着、旁路还是静音，见 `settings.md`）、关键开关（分块、缓存、LoRA……）、和随包示例工作流不同的地方、按提示词 skill 规则对计划的检查（长度、窗口交接、Remake 关键帧……），以及最近几次运行的 H3MD 日志和报错。
不含用户名、电脑名、文件夹（路径只留文件名），也不含任何图片、视频、音频；不想带提示词就取消勾选 **prompts**。
报告只存在你自己的电脑上。

## 更多内容（点开查看）

<details>
<summary><b>这个节点包做什么</b></summary>

* **多段续接**：`H3MD Loop Sampler` 按导演台的计划把所有镜头/分段跑完。续接的镜头用上一段最终 latent 的尾巴做重叠
  前缀（`overlapIn` 22 或 39 帧，drift 方式：采样中轻微重噪、最后精确还原），硬切（`overlapIn` 0）则独立生成。超过
  token 预算的镜头会自动拆成子段。
* **两段式采样（自带，不用另装）**：每段都走 `H3MD Sampler`，用 H3MD 自己的两段式引擎：先低清跑前几步，
  用学习型 H3 潜空间放大器放大，再高清跑完。音频在两遍里是同一条轨迹。
* **高清自动分块**：`highres_tiling`（默认开）每段先测空闲显存，放得下就整帧跑，放不下就切成最少的条带；万一爆显存，
  会自动多切几条重跑高清阶段（低清结果保留），并记住这台机器的情况。
* **硬盘缓存 + 断点续跑**：`cache_mode = disk`（默认）时每段采样完立刻解码写进硬盘，内存里一次只有一段；打开
  `resume_from_cache` 后重新排队会跳过已完成的段，seed 自动沿用上次那次运行的。
* **流式出片**：`long video` 输出 → `H3MD Save Video Interp`，从缓存一段一段读帧、（可选）RIFE 插帧、编码写文件。
* **导演台**：`H3MD Director` 自带可视化编辑器（素材库、时间线、镜头标签页、@ 引用素材，图片标签带缩略图）。
* **动作复刻**：`H3MD Depth Control` 把参考视频转成深度图 / SAM3 人物剪影，走 Fun ControlNet + `<Video N>`。

</details>

<details>
<summary><b>安装细节和依赖</b></summary>

1. 把整个文件夹放到 `custom_nodes/ComfyUI-H3MD-Director`
   （`git clone https://github.com/1113800942/comfy-h3md-director custom_nodes/ComfyUI-H3MD-Director`，或直接复制）。
2. 按下表安装需要的节点包，然后重启 ComfyUI。
3. 不需要额外 `pip install`：H3MD 只用到 ComfyUI 自带的 torch、numpy、PyAV、Pillow、einops。
4. 下载学习型潜空间放大器（推荐）放到 `models/latent_upscale_models/`：`minimax_h3_latent_upscaler_3d_fp16.safetensors`
   或它的微调版（如 `h3_upscaler_lms_v0.1_fp32.safetensors`（即旧名字 `h3_upscaler_sharpness_2000steps_v0.1_fp32.safetensors`））。0.6.94 起必须放一个：`upscaler_model = none` 时会停下并提示去哪里下载。

**示例工作流**
* `H3MD Director simple.json`（清爽版，**推荐从这里开始**）：总控台 + 导演台 + 预览，模型 / 采样 / 保存收在子图里；不用
  Crystools、easy-use、LayerStyle、TE-Speed 这些节点；0.6.6 起里面的节点全部是 H3MD 自己的或 ComfyUI 自带的（只有动作复刻用的 TARA 节点是第三方的，默认旁路）。小显存：把 32B 编码器换成 4B + ClipProj（完整版里 ClipProj 节点默认旁路，见下面“文本编码器怎么选”）。
* `H3MD Director Advance.json`（0.6.7）——清爽版加每个镜头一张 LoRA 表和 **H3MD Initial Plan** 节点（见「每段独立 LoRA」）。
* `example_plans/h3md_silver_warrior_1min_v3.zip`——可直接导入的 **1 分钟打斗**示范计划（9 个镜头，1280×704，不带素材）：
  导演台点 **Import plan…**，选这个 zip，选"只导入计划"。配合总控台"高动态"风格（每条线只开一个 weapon LoRA）。
* `example_plans/H3MD_dance_3girls_kpop_0.6.6_plan.zip`：可直接导入的**三人 K-pop 跳舞**计划包（2 个分镜，28.5 秒，1664×960，含三张参考图），
  用 four bunny 的跳舞 LoRA 做：打开 `H3MD Director simple.json`，在导演台点 **Import plan…** 选这个 zip，打开无接缝长视频后运行。
  均衡模式的 LoRA：低清 `H3 DANCE-four bunny` 0.9 + `Dance Beat-Sync Slider` 1.5，高清只要 `H3 DANCE-four bunny` 0.45。
  教程见 EP12。换别的人：换掉参考图，并把三个人物描述改成符合新图里的人。
* `H3MD Director.json`（完整版）——样片用的完整设置，画布上有修脸和补帧开关（发布时都是关的）、多 1 步精修和几个方便的小工具。
* `H3MD Director Remake.json` + `H3MD_Keyframe_MultiSwap_0.6.0.json`:多人换人。后一个做关键帧(配 AI,见「多人换人」)和计划包,前一个跑视频。
* `example_plans/H3MD_multiswap_3dancers_0.6.0_plan.zip`（只在 GitHub 上，ComfyUI Manager 装的包里没有）:做好的**多人换人**计划包(三人舞蹈,28.5 秒,两次换位、一次熄灯,
  原片和 14 张换好的关键帧都在里面):打开 `H3MD Director Remake.json`,导演台点 **Import plan…** 选这个 zip,直接跑。

| 节点包 | 在工作流里做什么 | 要不要装 | 不装会怎样 |
|---|---|---|---|
| ComfyUI 0.43+（自带 MiniMax H3 节点；无接缝长视频需要 0.44+） | 模型、采样器、VAE | **必需** | — |
| H3MD Director（本包） | 导演台、循环采样、保存、深度 / SAM3 动作复刻 | **必需** | — |
| [ComfyUI-KJNodes](https://github.com/kijai/ComfyUI-KJNodes) + SageAttention 包（2.x） | SageAttention：注意力更快、更省显存。`H3MD Sage Attention` 节点调用 KJNodes 的补丁，并在节点上显示是否生效；没生效时点“怎么装”按钮看安装步骤。FeedForward 分块补丁 0.6.6 起内置在 H3MD 里 | 推荐 | 不报错：节点原样放行，只是更慢、显存占用更高 |
| [ComfyUI-ClipProj](https://github.com/nicolab28/ComfyUI-ClipProj) | 4B 文本编码器投影，省 10 GB 以上显存 | 只有用 4B 编码器时需要 | 改用 32B 编码器 |
| RIFE 补帧 | 总控台 / `H3MD Save Video Interp` 的 `interpolate`（24 → 30 / 48 / 60 fps） | **0.6.3 起内置**（网络和权重随 H3MD 一起，MIT） | 不用另装；发布时默认关 |
| VOSR 2.0（人脸修复） | `H3MD Save Video Interp` 里的修脸 | **0.6.6 起内置**（代码来自 ComfyUI-VOSR2，Apache-2.0）。模型文件（约 7 GB）第一次用时自动下载到 `models/vosr2/VOSR2`；外接的 VOSR 2.0 加载器仍然可以接 `vosr2_model`（完整版就是这样接的） | 不用另装；修脸发布时默认关。模型下载不了时不做修复照常保存，报告里写明原因 |
| SAM3.1（`sam3.1_multiplex_fp16.safetensors`，放 `checkpoints/`，ComfyUI 核心自带节点） | 修脸（0.5.3）：在脸部裁图上找出头部，H3 只在里面重画。保存节点的 `redraw_model` / `redraw_clip` / `redraw_vae` / `redraw_audio_vae` 接采样用的 H3 模型（带 768 加速 LoRA）、文字编码器和两个 VAE（示例工作流已接好） | 修脸必需 | `face_refine` 保持关 |
| 跟脸和贴回（ComfyUI-H3-FaceRefine 1.1.2，Carasibana，MIT）+ 人脸检测 | 修脸：找到并跟住主角的脸（`detector`），把修好的脸贴回去 | **0.6.6 起内置**，自带人脸检测模型（`face_yolov8n_v2`，随 H3MD 一起）：不用装 ultralytics / insightface，也不用下检测模型。只有额外功能才按需加载：用 `models/ultralytics/bbox/` 里别的检测模型要装 `ultralytics`，`cut_detection = auto` 要装 `scenedetect` | 不用另装 |
| [ComfyUI-H3-FaceRefine-Plus](https://github.com/AnniCodex/ComfyUI-H3-FaceRefine-Plus)（AnniCodex，MIT） | 修脸保存节点的可选输入 `stitch_mode = plus`（去锯齿贴回，光影取原图、细节取修复图）和 `flow_lock`（把修复后的五官用光流钉回原位，减少脸抖动），需要 opencv-python | 可选 | 两项保持默认（`standard` / 关）；没装 Plus 包时节点自动退回并在报告里说明 |
| [ComfyUI-SeedVR2_VideoUpscaler](https://github.com/numz/ComfyUI-SeedVR2_VideoUpscaler) | 修脸选 `refine_model = SeedVR2` 时用：它的 DiT / VAE 加载节点接保存节点的 `seedvr2_model` / `seedvr2_vae`（TE-Speed 加速版也能接） | 可选 | 用 VOSR2，或 `face_refine` 保持关 |
| T8 语义桥（MiniMax H3 prompt enhancer T8） | 它的"语义桥 / 模型与设置"或多桥组合可以直接接 Loop 的 `semantic_bridge`（计算和我们自己的语义桥节点一样） | 可选 | 用我们的 H3MD 语义桥节点（示例工作流里已经接好、默认旁路：选中按 Ctrl+B 打开；风格按钮不再自动开桥）。语义桥原作者不建议和参考图、参考音频对口型一起用 |
| Sigma Refiner（多 1 步精修） | `H3MD Sigma Refiner` | **0.6.6 起内置**（数值和 YCNodes 的 `H3SigmaRefiner` 一致） | 不用另装 |
| [rgthree-comfy](https://github.com/rgthree/rgthree-comfy) | Power Lora Loader（一个节点挂多个 LoRA）和标题标签 | 仅完整版，可选 | 清爽版和多人换人版只用 H3MD 和 ComfyUI 自带节点 |
| Crystools、Easy-Use、LayerStyle、CRT-Nodes | 开关、数值、清显存、计时（尺寸选择 0.6.7 起用 H3MD 分辨率节点） | 仅完整版，可选 | 出片用不到 |

所有示例工作流里**补帧和修脸默认都是关的**，需要时自己打开。补帧不用另装任何东西（0.6.3 起内置）。0.6.6 起修脸不用再装别的节点包（只需要 SAM3.1，第一次用时自动下载 VOSR 2.0）；缺东西时不修脸照常保存，报告里写明原因。
缺哪个节点包，ComfyUI 打开工作流时会列出来（ComfyUI-Manager → **Install Missing Custom Nodes**）。

**推荐 LoRA（全部可选）。** 总控台的风格按钮用的是这几个。它们是推荐，不是必装：没有的那一行显示“未下载”并自动跳过（不报错），
每一行都可以关掉或换成你自己的。文件名用作者的原名或者自己改名都行：0.6.6 起总控台按文件大小和 SHA256 认文件，不看名字。
都放 `models/loras/`。

| 文件（官方名） | 用途 | 来源 |
|---|---|---|
| `H3_Combat_V2.safetensors` | 打斗 | huggingface.co/JOKER141/MiniMax-H3-Combat-Base-V2 |
| `Bunny_weapon_combatV1.safetensors` | 兵器打斗 | huggingface.co/JOKER141/MiniMax-H3-Weapon-Combat-LoRA |
| `H3_Fight_Flow_V1.safetensors` | 打斗互动 | huggingface.co/JOKER141/H3-Fight-Flow-Fight-Interaction-LoRA |
| `Motion_Repair_V2.safetensors` | 动作连贯 | civitai.com/models/2890788（V2；Hugging Face 上 JOKER141/MiniMax-H3-General-Motion-Continuity-Repair 放的是 V1，不是同一个文件） |
| `H3-Licon-VBVR-I2V.safetensors` | 动态 / 物理 | huggingface.co/LiconStudio/Minimax-H3-VBVR |
| `MiniMaxH3_Enhancer_minimaxh3_3432130_epoch_10.safetensors` | 细节 | civitai.com/models/3025511 |
| `h3-realism-people-t2v-i2v-r2v.safetensors` | 真人质感 | huggingface.co/fal/MiniMax-H3-Realism-People-LoRA |
| `minimax_h3_lms_v1.0_r64.safetensors` | 清晰度（lms） | huggingface.co/Alissonerdx/Minimax-H3-ComfyUI 的 `loras/` 文件夹 |

</details>

<details>
<summary><b>硬件要求和用时（实测）</b></summary>

测试机只有一台：**RTX 5090 32 GB**、Ryzen 9 9950X3D、**64 GB 内存**、ComfyUI 0.43、PyTorch 2.13 + CUDA 13.0；
hybrid b25-49 int8 底模、32B int8 文本编码器、4 步加速 LoRA、两段式采样（低清 6 步 + 高清 3 步）。

| 分辨率 | 每段约 15 秒 | 2 分 40 秒整片 | 高清分块 | 内存峰值 | 硬盘缓存（整片） |
|---|---|---|---|---|---|
| 704×1280 | 约 4 分钟 | 47 分钟（12 段） | 1–2 条 | 约 54 GB | 约 22 GB |
| 1088×1920 / 1920×1088 | 约 8–12 分钟 | 约 1.5–2 小时（11 段） | 2–3 条 | 约 35 GB | 约 70 GB |

* 每次开跑的第 1 段会多 1 分钟左右（加载模型）。
* 模型文件：底模 19.5 GB；32B 编码器 25.3 GB（或 4B 编码器 5.3 GB + ClipProj 0.5 GB）；视频 VAE 4.9 GB；
  音频 VAE 0.6 GB；加速 LoRA 每个 0.3–1.8 GB。模型大约 55 GB，另外留出缓存空间。
* **4B 编码器 + ClipProj 对比 32B**（704×1280，同一个种子）：画质一样，速度也一样（每段 203 秒对 199 秒）；
  只是省显存（10 GB 以上），对很细的提示词稍微没那么听话。
* 1088×1920 下每 243 帧缓存约 3 GB（fp16）；出片后可以用 `delete_cache_after_save` 删掉。
* **只在 RTX 5090 上测过。** 显卡小的话，先用 4B 编码器 + ClipProj、704×1280、每段 10 秒左右、参考图少而小
  （见 **小显存**）。分块估算在第一次爆显存重试后会记住你的显卡。
* 欢迎在 [Discussions](https://github.com/1113800942/comfy-h3md-director/discussions) 里报你的显卡、分辨率和每段用时，
  我们会补进这张表。

</details>

<details>
<summary><b>保存和分享计划（Export plan / Import plan…）</b></summary>

导演台计划栏上方单独一行（空白导演台也显示）：
* **Export plan + media**：一个普通 `.zip`，里面有计划、整张工作流（所有节点设置：LoRA 和权重、种子、Loop Options、
  保存设置）、一份可读的参数清单、最新成片的第 1 帧缩略图，以及照片和歌。自己用：跑出满意效果后存下来，下次打开换张照片、
  改改时长再跑。超过 200 MB 的参考视频要勾选 "incl. big ref video" 才放进去。
* **Export plan (no media)**：同样的内容，不带照片和歌，用来分享配方，不外传别人的照片和音乐。
* **Import plan…**：打开上面导出的 `.zip`，或者智能体按 [H3MD 提示词 skill](skills/h3md-prompt/SKILL.zh-CN.md)
  （12b 节）写出来的计划 `.json`。素材放进 `input/H3MD_plans/<名字>/`（不会覆盖已有文件）。**Plan only** 只替换当前
  导演台的计划；**Plan + all settings** 用 ComfyUI 正常的加载流程在新标签页打开保存的工作流，缺的节点照常显示红色，
  缺的模型照常弹下载窗口。发现的问题（长度不是 5 + 17n、重叠不对、`<Picture N>` 没有对应图片、缺文件）逐条列出，
  不会悄悄替你改。

包里不放：成片视频、缓存、模型、RefMod 文件（在 `manifest.json` 里列出）。格式说明：
[docs/plan_format.md](docs/plan_format.md)。

</details>

<details>
<summary><b>只重跑有问题的段（rerun_segments）</b></summary>

片子跑完后如果某几段有问题（跳变、穿帮），不用整片重做：
1. 保持 `resume_from_cache` 打开，其他设置不变；可以改参考图、提示词（**总长和参考图像素尺寸保持不变**，否则自动拆段会变）。
2. 在 Loop 节点最上面的 `rerun_segments` 填要重跑的段，从 1 数，和日志里的“segment 8/16”一致：如 `3`、`4-6`、`8-10, 13-14`。
3. 每一块的开头接上一段的结尾；结尾的 39 帧锁成下一段的旧开头（高清、低清、音频都锁），所以下一段及以后一帧不动。
   选了最后一段，或下一段是硬切时，不锁结尾。连续的几段请一起选（如 8-10），被锁的那一头必须是好的。
4. 其余段直接从缓存取，输出仍是完整视频。被重跑段的旧文件挪到缓存文件夹里的 `_replaced_<时间>` 留底。
5. `rerun_new_seed`（默认开）：重跑的段用新的随机种子，提示词和参考图没改也能抽到不同结果。
开跑前日志会列出每段是“cache”还是“RERUN（head/tail）”；缺缓存时直接报错并列出缺哪几段。

</details>

<details>
<summary><b>长视频漂移和 lowres_anchor</b></summary>

这是 H3 一段接一段续写的共性问题（各家续写节点都有），只能压住、不能根除。实测 16 段：饱和度 0.32→0.46，锐度明显上升。
颜色漂移在**低清阶段**就产生了（模型续写自己的结果），表现为 24 个 latent 通道的均值和幅度慢慢偏移。
* 单一场景的长视频（动作复刻、长镜头）：`H3MD Loop Options` 末尾的 `lowres_anchor` 设 1。每个续接段低清跑完、放大前，
  新画面的通道统计拉回本镜头第一段，低清接续数据也一起校正，偏差不会传到下一段。需要 `continue_lowres_prefix = native_lowres_carry`。
  场景本该变色的叙事视频不要开（硬切后会以新镜头的第一段为准）。
* v0.2.0：`hires_anchor`（现在是 `H3MD Loop Options` 最后一项）对高清结果做同样的校正（下一段也从高清结果接续）。单独效果小
  （同一种子前 5 段：色差 0.29 → 0.13，锐度 −10.6% → −7.6%，饱和度不变），所以默认关。
* v0.2.0：保存节点（H3MD Save Video Interp / Face Refine）上的 **`drift_correct = auto`** 在写成片时、在像素层面把剩下的
  漂移拉回来。缓存不变，关掉再存一次就能对比。
  * **怎么判断。** 硬切一定换新参照。同一个镜头里，亮度、对比度或色调明显变了（天黑、室内到室外）也换新参照：漂移不会
    这样变（3 分钟长镜头 14 段里亮度变化不到 0.7%、对比度 1%、色差小于 1）。然后在同一个参照下，只有饱和度、锐度呈现
    清楚、稳定的趋势（每段都多一点）时才校正；随画面内容忽高忽低的（跳舞、有人进出）不动。只去掉漂移本身，并按相邻段
    平滑；锐度只往回补，从不弄糊。1–2 段的不动。每段的判断和理由写在 `<视频>_drift.json`。
  * **实测。** 3 分钟一镜到底（经保存节点从缓存重存）：饱和度 +8.4% → 最多 +1.5%，锐度 −18% → 最多 +3.1%，亮度、
    对比度不变。11 个镜头全是硬切的 MV：一帧没动。16 段跳舞（动作复刻）：只轻微收色 2–6%，锐度不动。合成的白天变黑夜：
    夜景被认成新场景，保持是黑的。这是根据测量做的判断，不保证都对：看报告，判断错了就关掉。
  * 已经做好的成片（或不是 H3MD 做的视频）：[`tools/drift_correct.py`](tools/drift_correct.py)
    `video.mp4 --segments 294,362,362,362:0,362`（`:0` = 硬切）或 `--plan 工作流.json`（没有自动拆段的计划）。
  * 同类做法：matlowai 的 ComfyUI-MAINodes（H3 Delta Color Carry）和它的上游 NikoDemon80 / ethanfel 的
    ComfyUI-MiniMaxH3-Contex-Loop（latent_color_carry）也是"在画面上拉回第一个场景"，它们是在下一段生成*之前*校正接续部分。
    这里没有用它们的代码。
* 其他建议：每段都放参考照片锚定身份和颜色；参考照片不要太浓太锐；提示词少写打光形容词（glowing、radiant 等）；
  特别长的片子在自然切点用参考照片重新起。


**实测：3 分钟一镜到底**（[视频](https://youtu.be/ewb1Ui5OIfs)）。3 分 07 秒，机位固定，不剪辑：14 段通过 39 帧
latent 重叠接续，704×1280，`lowres_anchor = 1`。每段都和第 1 段比，用的是 [`tools/drift_report.py`](tools/drift_report.py)
（你也可以拿它测自己的视频）：

| Segment | Time | Brightness % | Contrast % | Saturation % | Sharpness % | Colour shift |
|---:|---|---:|---:|---:|---:|---:|
| 1 | 0.0–12.2 s | +0.0 | +0.0 | +0.0 | +0.0 | 0.00 |
| 2 | 12.2–25.7 s | -0.1 | +0.6 | -1.2 | -1.9 | 0.24 |
| 3 | 25.7–39.2 s | +0.3 | +0.5 | +0.1 | -5.3 | 0.31 |
| 4 | 39.2–52.6 s | +0.5 | +1.0 | +0.7 | -7.8 | 0.29 |
| 5 | 52.6–66.1 s | +0.2 | +0.5 | +3.7 | -9.6 | 0.31 |
| 6 | 66.1–79.5 s | +0.3 | +0.9 | +3.7 | -9.3 | 0.35 |
| 7 | 79.5–93.0 s | +0.4 | +0.5 | +4.6 | -12.9 | 0.45 |
| 8 | 93.0–106.5 s | +0.0 | -0.0 | +5.6 | -12.5 | 0.49 |
| 9 | 106.5–119.9 s | +0.2 | -0.2 | +6.4 | -13.3 | 0.58 |
| 10 | 119.9–133.4 s | +0.0 | -0.6 | +7.4 | -13.5 | 0.72 |
| 11 | 133.4–146.8 s | -0.0 | -0.3 | +7.4 | -12.9 | 0.69 |
| 12 | 146.8–160.3 s | +0.7 | -0.4 | +6.4 | -14.9 | 0.63 |
| 13 | 160.3–173.8 s | +0.1 | -0.5 | +7.7 | -14.9 | 0.74 |
| 14 | 173.8–187.2 s | +0.4 | -0.6 | +8.5 | -12.3 | 0.69 |

<img src="docs/media/drift_3min_single_take.png" width="640">

* 亮度、对比度的变化都在 1% 以内；颜色偏移小于 1（肉眼看不出）。
* 饱和度慢慢上升约 8.5%，大约 2 分钟后基本不再涨。作为对照，同样的链式接续**不开** `lowres_anchor` 时，饱和度从
  0.34 涨到 0.48（约 +40%）。
* 锐度下降 10–15%：画面略微**变柔**，不是变锐、变老。第 1 段是纯音乐前奏、动作少，所以它本来就最锐。
* **不可能做到完全不劣化**，但 3 分钟里人脸、场景、光线都保持一致。想确认的话，用这个脚本测你自己的设置。

</details>

<details>
<summary><b>动作复刻（depth）的规则</b></summary>

* 视频勾了 depth，就**只驱动深度 ControlNet，不当 `<Video N>` 参考**（自动，没有开关）。导演台里它也不占 `<Video N>` 编号。
  原因：黑底剪影当参考时，模型会把黑底或灰色影棚照搬进画面。勾了原声的深度视频例外，仍是 `<Video N>`（日志警告）。
* 勾了 depth 却没接 `H3MD Depth Control`，开跑前直接报错。
* **参考照片不要用纯色/灰色影棚背景**（实测：关掉 `<Video>` 参考后，灰底照片仍会把画面拉灰）。用真实场景照片，或把人物抠出来放在模糊的目标场景上；
  全身照最好不露地板，地板在提示词里只写一种（纯色无纹理最稳）。

</details>

<details>
<summary><b>主要功能怎么用</b></summary>

**导演台 `H3MD Director`**
* `plan_json` 是唯一的数据源，编辑器读它、改完写回它；右上角可在 Editor / JSON 之间切换。
* 素材库（图片 / 视频 / 音频）：上传、或从 `input/` 文件夹选文件，拖到镜头上即可分配。
* 镜头长度是 5+17n 帧（24 fps）。有参考视频的镜头，长度跟着视频走。宽高会对齐到 64 的倍数（低清阶段正好是一半）。
* 提示词里输入 `@` 或点标签按钮插入素材标签（`<Picture N>` / `<Video N>` / `<Audio N>`），编号顺序就是后端实际用的顺序。
* **写提示词前先看清每张 `<Picture N>` 是什么**（标签按钮上有缩略图）：人物、服装、场景要分别对应到真正包含它的那张图。
  把空场景图写成“人物”会让画面中途跳到别的背景或服装。`skills/` 里有中英文写法说明。

**`H3MD Loop Sampler` + `H3MD Loop Options`**
* 主节点：模型、采样器、sigmas、seed、cfg、`transition_step`（低清跑几步）、`lowres_scale`、
  `upscaler_model`（必选）、`seed_mode`（默认 increment：第 k 段用 seed + k）、`highres_tiling`、最上面的 `rerun_segments` / `stop_after` / `rerun_new_seed`、
  `cache_mode`、`resume_from_cache`。
* 高级开关在 `H3MD Loop Options` 里，接到 `options`；不接 = 全部默认值。节点默认只显示常用项，勾“高级选项”显示全部。
* 输出：`latent`、`images`（只是 64x64 占位图）、`audio`、`frame_count`、`summary`（每段的 seed、分块、每步耗时）、`long video`。
* **`long video` 要接 `H3MD Save Video Interp`**——这是唯一按有限显存/内存设计的出片路径。

**硬盘缓存**
* 缓存文件夹：`resume_<hash>`（打开 `resume_from_cache` 时固定，能断点续跑）或 `run_<时间>_<pid>`。
* 位置：`cache_dir` 为空时自动选（已有的 `H3MD_cache` → 剩余空间最大的本地盘）。自己填的 `cache_dir` 必须在
  `<盘>/H3MD_cache` 里、ComfyUI 的 output / temp 文件夹里，或 `h3md/config.json` 列出的文件夹里（v0.3.7）。
* Loop 自己不会在出片前删缓存。要删就在 `H3MD Save Video Interp` 打开 `delete_cache_after_save`（视频完整写好后才删）。
  1088x1920、243 帧一段大约 3 GB（fp16）。

**`H3MD Save Video Interp`**
* H3 固定 24 fps。开插帧时从 24 插到 `target_fps`；不插帧又把 `target_fps` 设成非 24，声音会对不上（日志会警告）。
* `format`：`video/h264-mp4`（默认）、`video/h265-mp4`、`image/gif`、`image/webp`、`image/png-sequence`（后三种没有声音）。
* chunk 大小按空闲显存/内存自动决定；显存不够会自动减半重试，最后退到 CPU。

</details>

<details>
<summary><b>小显存</b></summary>

* **高清阶段**：`highres_tiling` 保持打开。它按空闲显存自动决定切几条（最多 12 条），放得下就整帧，不会白白变慢。
  爆显存时会自动多切几条重跑；切到最多还不行，就再打开前馈分块重跑一次；仍然不行才报错，并提示怎么调。
* **低清阶段**：没有分块。爆显存时会提示在 H3MD Loop Options 里把 `ff_chunk_rows` 设成 8192（前馈按行分块，结果不变，稍慢）。
* **参考素材占的显存不会随切条变小**：参考图、参考视频、音频和文字在每一条里都是整份的。实测 1088x1920、带 2 张图 +
  1 段参考视频，每条里约 3.7 万行是这些固定内容。所以 **16 GB 以下的卡请用较低分辨率**（如 768x1344 或更小）、
  较短的段（`length` 小一些）、更少/更小的参考素材。
* **模型权重**：交给 ComfyUI 自己的显存管理（DynamicVRAM、`--lowvram`、`--reserve-vram N`）。H3MD 的 LowVRAM LoRA Loader
  可以按 token 分块加载 LoRA。
* `unload_idle_models`（默认开）在两遍之间、每段之间卸载文本编码器 / VAE 等闲置模型；`vram_release = deep` 段间还会清理缓存。
* 显存估算按 RTX 5090 32 GB 实测校准；你的机器第一次爆显存后会被记进 `user/h3md/tiling_calibration.json`，之后自动多切几条。

</details>

<details>
<summary><b>模型清单</b></summary>

示例工作流顶层有一个 `models` 数组（ComfyUI 工作流规范，<https://docs.comfy.org/specs/workflow_json>），每条有
`name`、`url`、`directory`（必填）和 `hash` / `hash_type`（可选）。ComfyUI 前端打开工作流时，如果 `models/<directory>/`
里没有这个文件，就在“缺少模型”弹窗里显示下载按钮。限制：只接受 Hugging Face / Civitai 地址；扩展名只能是
`.safetensors` / `.sft` / `.ckpt` / `.pth` / `.pt`；`directory` 必须是已注册的模型文件夹；**`name` 必须和节点里选的文件名
完全一致**，否则那一条不会显示。

| name | directory | source |
|---|---|---|
| `minimax_h3_hybrid_fl2va_ref2va_b25-49-int8.safetensors` | `diffusion_models` | huggingface.co/smhfacct/Minimax-H3-fl2va-ref2va-hybrid-models |
| `Huihui-Qwen3-VL-4B-Instruct-abliterated-int8_convrot.safetensors` | `text_encoders` | huggingface.co/ahmed22xa/Huihui-Qwen3-VL-4B-Instruct-abliterated-comfy |
| `minimax_h3_video_vae_fp16.safetensors` | `vae` | huggingface.co/Comfy-Org/MiniMax-H3 |
| `minimax_h3_audio_vae_fp32.safetensors` | `vae` | huggingface.co/Comfy-Org/MiniMax-H3 |
| `mmh3-4b-ClipProj-v3.1-mlp.safetensors` | `clip_projections` | huggingface.co/NicoLab28/ClipProj-MiniMax-H3 |
| `h3_upscaler_lms_v0.1_fp32.safetensors` | `latent_upscale_models` | huggingface.co/Alissonerdx/Minimax-H3-ComfyUI 的 `latent_upscaler/` 文件夹（和旧名字 `h3_upscaler_sharpness_2000steps_v0.1_fp32.safetensors` 是同一个文件，旧名字那份现在在 `experiments/`，sha256 相同；已经下载了哪个就用哪个） |
| `Motion_Repair_V2.safetensors` | `loras` | FourBunny 的「BUNNY General Motion Continuity Repair」V2：civitai.com/models/2890788（Hugging Face 上 JOKER141/MiniMax-H3-General-Motion-Continuity-Repair 放的是 V1，不是同一个文件） |
| `H3_Combat_V2.safetensors` | `loras` | huggingface.co/JOKER141/MiniMax-H3-Combat-Base-V2 |
| `minimax_h3_fl2v_turbo_4step_v1.2_768p_comfyui_bf16.safetensors` | `loras` | huggingface.co/lightx2v/Minimax-h3-Turbo |
| `sam3.1_multiplex_fp16.safetensors` | `checkpoints` | huggingface.co/Comfy-Org/sam3.1 |
| `minimax_h3_lms_v1.0_r64.safetensors` | `loras` | huggingface.co/Alissonerdx/Minimax-H3-ComfyUI 的 `loras/` 文件夹（不是 RunningHubAI 的 `..._r64_r`，那是另一个文件） |

每个模型有自己的许可证，使用前请看它的模型页。`ClipProjApply` 那条只有装了 ComfyUI-ClipProj 才显示。

</details>

<details>
<summary><b>注意事项和已知问题</b></summary>

* 走 `latent` / 外部解码出来的图片 / `audio` 这些路径处理大/长视频，**不保证**显存/内存不爆；外部一次解码整段 latent，
  接缝处也可能和 `long video` 出的片子略有不同。只有 `long video` → `H3MD Save Video Interp` 是按有限显存/内存设计的。
* `images` 输出只是 64x64 占位图（`cache_mode = ram` 例外）。
* 旧工作流：已删除的选项（`merge_images`、Save Video Interp 的 `preset` / `cache_folder` / `pingpong` / `fps` 输出等）
  加载时按名字对齐并丢弃，其他参数不错位；旧的 `H3MD Loop Sampler (legacy)` 节点保留，旧存档照常打开。
* `video/h265-mp4` 和 10-bit（`yuv420p10le`）**还没测过**。
* `resume_from_cache` 的缓存键不包括模型、LoRA 和放大器；换了这些请关掉 resume 或清掉缓存文件夹。
* 这一版换了采样引擎，旧版留下的缓存不会被续跑使用；旧工作流里的 `H3MD Loop Options` 节点请删掉重新放一个（选项变了）。
* **文本编码器怎么选**：32B（`qwen3vl_32b_minimax_h3_int8_convrot`）对提示词理解最准；显存不够就用 4B
  （`qwen3vl_4b_fp8_scaled`，Load CLIP 的 type 选 `krea2`）+ ClipProj，能省十几 GB，画质不受影响，只是理解稍弱、画面细节和
  32B 略有不同。ComfyUI 0.44 上实测（RTX 5090、64 GB）：
  它编码慢很多（每次 29 秒，32B 5 秒；窗口模式每个窗口都要编码），内存 / 显存峰值几乎一样（51 / 29.7 GB 对 50 / 30.9 GB），
  因为 ComfyUI 会从硬盘流式加载 32B。32B 根本加载不了时再用它。**同一部片子从头到尾用同一个编码器**，不要在
  `rerun_segments` 重跑时中途换。
* **快动作残影**：快速甩手、挥手时偶尔有一瞬间的残影（多只手）。原因是时间上 4 帧压成 1 帧，再加上少步数；可以用
  `rerun_segments` 换种子重跑那一段。
* 动作复刻的分镜总长会自动对齐到参考视频（5+17n 向上取整），导出后把超出参考视频的最后几帧剪掉。

</details>

<details>
<summary><b>H3MD 用到的技术和思路，以及致谢</b></summary>

MiniMax H3 单次最多十几秒。要做两三分钟的长视频，难点不在“能不能接上”，而在接了十几段之后还**不跳、不漂、不爆显存、坏了能修**。下面是我们踩过的坑和解法，欢迎拿去改进。

### 1. 用 latent 接续，不走像素
- **问题**：常见做法是把上一段解码成视频再编码回去当参考，每接一次就糊一点、偏色一点。
- **做法**：直接拿上一段**最终 latent 的最后 39 帧**当下一段的开头（noise mask = 0 锁住），采样时只给开头几帧轻微重加噪，最后再精确还原。合并时重叠部分取后一段的。

### 2. 两段式采样 + 低清原生接续
- **做法**：先在一半分辨率跑 6 步，用学习型潜空间放大器放大，再在全分辨率跑 3 步（0.6.94 起是 H3MD 自己的引擎；0.6.93 及之前内置 Luna-H3-Sampler）。
- **低清原生接续**：下一段的低清开头直接用上一段**自己的低清结果**，不从高清缩回去，两条链各自连贯。

### 3. 按显存自动拆段、自动分块
- 每个镜头先按 token 预算估算（画面 + 参考视频 + 图片），超了就自动拆成等长的续接段，拆点尽量放在参考视频动作安静的地方。
- 高清阶段先测空闲显存，放得下就整帧跑，放不下就切成最少的条带；万一爆显存就多切几条重跑，并记住这台机器的情况。
- 慢步保护：一步突然慢 4 倍以上，说明显存耗尽、权重在来回搬，自动停下，缓存保留。
- 0.7.0：参考视频和镜头时间对齐时，按条切开：每一条只拿跟自己对应的那几行参考（外加一点边距），位置按整段参考的网格取，不再每一条都把整段参考重算一遍。

### 4. 硬盘缓存、断点续跑、只重跑坏的段
- 每段采样完立刻解码写硬盘，内存里一次只有一段；重开时跳过已完成的段。
- **重跑选定段**：选中的段开头接上一段，**结尾也锁成下一段的旧开头**（高清 latent、低清结果、音频三样都锁），所以换进去的新段两头都无缝，其他段一帧不动。不用为一处跳变重跑 5 小时。

### 5. 动作复刻：深度只驱动 ControlNet
- 激烈动作可以另外用第三方的 **TARA** 动作迁移 LoRA（Alissonerdx，配 ComfyUI-BFSNodes），当作普通节点接进 H3MD 工作流：
  原片当普通 `<Video 1>`（不勾 depth）、加 TARA LoRA、BFS 的 TARA 节点只接低清模型、提示词加 `motion_transfer:`，
  把清爽版里的「Sage 低清」节点旁路掉（Sage 会让 TARA 失效）。清爽版的模型区已经放好两个 TARA 节点（平常旁路，旁边有说明）：在总控台点「动作复刻」会自动打开它们并旁路「Sage 低清」，点「均衡」「高动态」自动恢复。TARA 不属于本节点包：请自己安装 ComfyUI-BFSNodes（Manager → 安装缺失节点）和 LoRA（缺少模型窗口里下载）。
  动作复刻的镜头长度：跟随原片的镜头，长度取原片长度，再对齐到 H3 的 5+17n 帧。提示词里有 `motion_transfer:`
  （用 TARA）时，在原片结尾处**向下取整**（TARA 要求每一帧都有原片对应，所以最多少原片结尾 0.7 秒）；**其他功能**
  照旧**向上取整**。这个长度不用自己设，提示词第一行的 `Duration:` 也会自动改成实际长度。
  0.4.6 起：原片比镜头短不超过 16 帧（镜头向上取整多出来的那一档）时，用原片最后一帧补到镜头长度（分段和窗口模式都一样），
  没写 `motion_transfer:` 也不会再报 TARA 的"identical temporal grids"；总控台风格选「动作复刻」时，计划里没有触发词的话，
  排队时会自动把 `motion_transfer:` 加到全局提示词最前面（工作流里你写的文字不会被改）。

- 参考视频 → Depth Anything V2 深度图 → SAM3 只保留人物 → Fun ControlNet，**只作用在低清阶段**。
- **实测教训**：把黑底白人形的剪影同时当 `<Video N>` 参考喂进去，模型会把黑底、灰色影棚照搬进画面。现在深度视频只驱动 ControlNet，不当参考。

### 6. 参考照片会被“照搬”的东西（实测）
- 灰色 / 纯色影棚背景 → 视频跑进灰色影棚。解法：把人物抠出来，放到目标场景的模糊背景上。
- 照片里露齿大笑 → 视频里一直笑到僵。解法：提示词写明“身份照照片，表情不照照片”。
- 木地板、地砖、镜子这类纹理 → 每段长得不一样。解法：只写一种纯色地面。

### 7. 长视频漂移：在低清阶段按通道拉回（lowres_anchor）
- **问题**：一段接一段续写，颜色越来越深、越来越锐、人越来越显老。这是各家 H3 续写方案都有的共性问题。
- **定位**：我们把 16 段缓存里的低清结果和最终结果分开测，发现颜色漂移**在低清阶段就产生了**（饱和度 0.39 → 0.58），高清阶段只加一个固定偏移，不累积。漂移的形状很简单：24 个 latent 通道的均值和幅度慢慢偏移。
- **做法**：每段低清跑完、放大前，把新画面的通道均值和幅度拉回**本镜头第一段**的统计，低清接续数据也一起校正，误差就传不到下一段。
- **结果**：133 秒整片饱和度一直在 0.33–0.36，不开时是 0.34 → 0.48；锐度不再上涨，人不再变老。
- **走过的弯路**：一开始拿“上一段的保留帧”当标准去校正，没效果，因为那几帧本身已经漂了，等于拿漂过的对齐漂过的。**锚点必须选一个没漂的源头。**

### 8. 编码器：32B 和 4B + ClipProj
- 4B + ClipProj 能省十几 GB 显存，画质不受影响，只是对提示词的理解稍弱。从零生成完全可用；同一部片子不要中途换编码器。

### 9. CCW：接续窗口（Chained Context Windows，0.4.0）
- **问题**：一段段接（第 1 条）每个接口都有一点接缝，漂移也会越积越多。ComfyUI 核心的 Context Windows 把整条镜头分成
  互相重叠的窗口一次采样，但**重叠部分两边平均**：画面变化大的地方（转圈、背影转正面），两份不同的画面一平均就是重影——
  我们 2 分 20 秒的测试片里有 5 处。
- **做法**：低清阶段按时间顺序跑窗口，后一个窗口和前面窗口的重叠部分，直接用前面窗口这一步的结果（输入和输出），不再
  平均。计算量不变。高清阶段仍用平均窗口（画面在那时已经定了）。
- 硬切是窗口的边界（不会跨切点混画面），长计划只在硬切处分组（约 60 秒一组）。每个窗口拿到自己那部分提示词：带时间的
  句子（`At 00:07.9 ...`、`[8s] ...`）只交给画那一秒的窗口；参考照片跟着提到它的窗口走。
- **结果**：2 分 20 秒测试片里的 5 处重影全部消失；比一段段接慢约 25%。

### 10. 局部重绘：在成片上加一层噪声遮罩
- 只采样碰到所选秒数的那几个窗口，其余部分用噪声遮罩锁住；低清阶段被锁住的部分用这条成片**自己的**低清结果；只解码
  改过的那几块。旧版本挪到 `_replaced_<时间>/`，不会丢。
- **测试里学到的**：软过渡的边会出双重曝光 → 改成硬边；拿缩小的最终 latent 当低清底子会发白 → 改用成片自己的低清结果。

### 11. 方法上的经验
- **先查社区，再做测试**：一天只能跑几次测试，别人踩过的坑先看。
- **用数字说话**：每段测饱和度、拉普拉斯锐度，再截脸对比，不靠“感觉好像”。
- **离线分析缓存**：缓存里存着每段的低清和最终 latent，不占显卡就能定位问题出在哪一步。

### 致谢 👍
H3MD 站在很多人的肩膀上。下面这些作者的代码、模型或公开分享的经验给了我们直接的思路，在这里给他们点个赞：

**引擎、模型与节点**
- 👍 [MiniMax](https://huggingface.co/MiniMaxAI) 开源 H3，[Comfy-Org](https://huggingface.co/Comfy-Org/MiniMax-H3) 做了 ComfyUI 原生支持
- 👍 [Comfy-Org](https://github.com/comfyanonymous/ComfyUI)：ComfyUI 核心里给 MiniMax H3 用的 Context Windows，CCW 就是在它上面改的（上下文窗口的思路最早来自 Kosinkadink 的 [AnimateDiff-Evolved](https://github.com/Kosinkadink/ComfyUI-AnimateDiff-Evolved) context options）
- 👍 [Luna-H3-Sampler](https://github.com/lunaaispace-eng/Luna-MinimaxH3)，作者 lunaaispace-eng（现位于 Luna-MinimaxH3）：H3MD 在 0.6.93 及之前内置的两段式采样引擎（0.6.94 起 H3MD 用自己的引擎）
- 👍 [LBH-123-AI](https://huggingface.co/LBH-123-AI/Minimax_h3_latent_Upscaler)：学习型潜空间放大器（MIT）
- 👍 [Alissonerdx](https://huggingface.co/Alissonerdx/Minimax-H3-ComfyUI)：lms（旧名 sharpness）放大器和 lms LoRA
- 👍 [nkxx188/ComfyUI-MiniMaxH3-Easy](https://github.com/nkxx188/ComfyUI-MiniMaxH3-Easy)：高清条带分块的思路（MIT）
- 👍 [Kijai](https://github.com/kijai/ComfyUI-KJNodes)：SageAttention / FeedForward 省显存补丁，DMAD 转换
- 👍 [NicoLab28/ClipProj](https://github.com/nicolab28/ComfyUI-ClipProj)：4B 编码器投影，让小显存也能跑
- 👍 [alibaba-pai Fun ControlNet](https://huggingface.co/alibaba-pai/MiniMax-H3-Fun-Controlnet-Union)、[Depth Anything V2](https://github.com/DepthAnything/Depth-Anything-V2)、[SAM3](https://huggingface.co/Comfy-Org/sam3.1)：动作复刻的三块基石
- 👍 [smhfacct](https://huggingface.co/smhfacct/Minimax-H3-fl2va-ref2va-hybrid-models)（fl2va × ref2va 混合模型）、[t8star](https://huggingface.co/t8star)（curveproj 兼容 LoRA）、[lightx2v](https://huggingface.co/lightx2v/Minimax-h3-Turbo)（Turbo LoRA）、[DMAD](https://huggingface.co/ZhengmingYu/DMAD)、[fal](https://huggingface.co/fal/MiniMax-H3-Realism-People-LoRA)（realism people）、[JOKER141](https://huggingface.co/JOKER141/MiniMax-H3-Combat-Base-V2)（Combat LoRA）

**长视频漂移：公开分享经验的作者**
- 👍 [tritant/ComfyUI_MiniMax_H3_Extender](https://github.com/tritant/ComfyUI_MiniMax_H3_Extender)：公开记录“每接一段对比度就上升”，并指出参考图会把颜色带进来
- 👍 [NikoDemon80/ComfyUI-H3-Motion-Context](https://github.com/NikoDemon80/ComfyUI-H3-Motion-Context)：latent 接续代替像素往返，以及“最后一步少加锐度”的思路
- 👍 [mark9009/ComfyUI-H3-LongTake](https://github.com/mark9009/ComfyUI-H3-LongTake)：关键帧锚定和接缝颜色匹配的实测数据
- 👍 [EchoHeadache/comfyui-aex-drift](https://github.com/EchoHeadache/comfyui-aex-drift)：交接匹配、接缝锚定的思路。我们试过之后改成了锚定第一段，但正是它让我们想清楚“锚点要选没漂的源头”
- 👍 [roycho87/clown_context_suite](https://github.com/roycho87/clown_context_suite)：周期性干净锚点的想法
- 👍 dev.to 上 [10 段链式实测](https://dev.to/nefayran/chaining-image-to-video-clips-from-the-last-frame-what-10-links-did-to-a-face-minimax-h3-46e0) 的作者：把“脸会变老、锐度过冲”量化出来

### 特别鸣谢 👍
[t8star] [JOKER141]-Bunny [TE MAN] 等多位大佬长期为社区提供的公益教学, 他们制作了很多杰出的作品和分享了很多思路和经验, 给他们点赞!

谢谢大家把踩过的坑公开出来，H3MD 也会继续把我们的发现分享回社区。

</details>

每个节点和选项的完整说明（英文）：[docs/technical-reference.md](docs/technical-reference.md)。

## 许可证
ComfyUI-H3MD 版权所有 (C) 2026 YJ，按 GNU Affero 通用公共许可证第 3 版或更新版本（SPDX `AGPL-3.0-or-later`）发布，
附加一条：分发或作为在线服务提供时，必须保留明显的署名“基于 H3MD 导演台 / H3MD Director（ComfyUI-H3MD-Director），作者 YJ”。允许商用；修改后通过网络
提供给别人用，必须公开修改版源码。全文见 [LICENSE](LICENSE)，说明见 [NOTICE.md](NOTICE.md)。包里自带的
第三方代码各自保留原许可证（见 NOTICE.md）。
