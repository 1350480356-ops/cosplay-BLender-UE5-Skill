# COS Backplate Lab

**[下载 v1.2.5 安装包](https://github.com/1350480356-ops/cosplay-BLender-UE5-Skill/releases/download/v1.2.5/cos-backplate-lab-v1.2.5.zip)**　·　[发行说明](https://github.com/1350480356-ops/cosplay-BLender-UE5-Skill/releases/tag/v1.2.5)　·　[上一个版本](https://github.com/1350480356-ops/cosplay-BLender-UE5-Skill/releases/tag/v1.2.4)

[English](README.en.md) · [安装](#安装) · [提示词](#三种用法) · [交付](#交付清单) · [手册](references/08-tools.md) · [更新](CHANGELOG.md)

**一图造境** 是为真人 COS 摄影制作三维空景的 Codex Skill。用参考图、文字描述或已有的 `.blend` 开始，交付能继续编辑的场景和合成素材。

<a href="docs/capabilities-zh.png"><img src="docs/capabilities-zh.png" align="right" width="158" alt="一图造境 · 26 项技能宣传插画，点击查看大图"></a>

要把一位提灯的 COSER 放进雨后的站台，鞋跟该踩在哪块石板上？雨棚会遮住脸侧的暖光吗？哪些雨丝应该挡在裙摆前面？

- **拍摄前**，匹配镜头和站位，推算棚灯位置。
- **出片前**，默认实渲四个分区，逐件检查道具、材质与使用痕迹。
- **交付时**，提供 300 PPI 成片、可编辑工程、约定的分层文件和离线审片页。

## v1.2.5　同一个镜头，换引擎前先比一张

只想用 Blender 时，可以跳过 UE。需要复拍时，新工程优先 **UE 5.9**。旧工程保留原件，在副本中核对 5.8 与 5.9 的摄影机、曝光和渲染通道。两版画面相当时采用 5.9。

- **同机位对照**　先读回实际队列和相机，再按整幅与分区计算差异。最后由选定的审片流程看图判断。
- **原生分层 PSD**　在 Windows 版 UE 5.9 中可分别渲染全景、净底与透明前景。用 Photoshop 合成人像时，关闭全景，把人像放在净底和前景之间。分层文件核验后另存为 16 位、300 PPI。
- **本机 Unreal MCP**　可选的只读核对会先确认编辑器进程与工程，再检查关卡和摄影机。无需在全局配置里注册服务。

[实操手册](references/ue59.md) · [静帧任务](templates/ue-still.json) · [分层任务](templates/ue-layers.json)

## 选一种审片方式

一个安装包里有两种方式。新项目第一次启动时，Agent 会先让你选。说「用原版」或「用新版」也可以直接开始。选择只保存在当前版本的审片清单里，续作无需重复确认。

| 选择 | 适合什么项目 | 如何审片 |
|---|---|---|
| **原版快速** | 试稿、改构图和快速迭代，流程较快 | 由当前会话看图自评。固定四格，逐件检查，再核对整图和原尺寸细节。无需独立签发服务。 |
| **新版严格** | 重视成片精细度、材质真实性和复杂装配的项目 | 用当前 Codex 模型独立判读和复核签发。要求更细，低分要返修、复拍，**复杂场景可能跑十几个小时**，并使用登录账号的 Codex 额度。 |

两种都保留**布料模拟、装配检测、结构零件精雕、使用痕迹、硬件光追检测、300 PPI 输出和离线审片页**。出片前先独立实渲四格，出片后按实际像素再逐格放大。新版可按项目调整分格。审片时间取决于场景和返修次数，结果以实际画面和检查记录为准。

~~~text
$cos-backplate-lab 按这张图做一个雪夜庭院，只用 Blender。
~~~

不写方式就会看到选择。已有偏好时直接说「这次用原版快速审片」或「这次用新版严格审片，目标 9.5 分」。手动启动桌面选择窗口可在解压目录运行以下命令。

~~~sh
python -B -X utf8 scripts/review_flow.py init ../courtyard-v01 --dialog
~~~

关闭窗口不会建档。没有桌面窗口时，可用 `--review-mode quick` 或 `--review-mode strict` 代替 `--dialog`。聊天客户端可使用内置选择卡或文字提问。未选择时不启动渲染或送审。旧版 v1.2.3 的独立签发项目沿用原方式。切换方式时新建版本，保留旧记录。

[双模式操作指南](references/review-modes.md) · [原版评分表与规则](references/quick-review.md) · [新版签发配置](references/auto-review.md) · [更新记录](CHANGELOG.md)

**v1.2.1 · 挂布实测**　窗帘后面的一根细杆，可能穿过布面却碰不到任何顶点。新版在布面与道具相交处增加测点，复核各片挂布的固定点、垂落和压入深度。保留原有调用方式和检查表。见[装配指南](references/22-assembly.md)与[署名和许可](NOTICE.md)。

**v1.2 · 装配复核**　道具安装、机械连接、硬表面、重复构件和帘布多了可量的检查。它们细化现有的几何精雕与逐件验收，不改变 26 项能力分组。按[装配指南](references/22-assembly.md)和[示例清单](templates/assembly.json)设置需要检验的关系。无需另装建模技能包。

**[v1.1 独立盲审](references/blind-review.md)**　[28 张实拍基准](assets/photo-bench/index.json)

默认留出人物位置，方便后期合成。可全程使用 Blender，也可选用 UE5 同机位复拍。

[放大查看能力海报](docs/capabilities-zh.png)（早期示例中的 16 格可在新版严格模式按需选择。）

<br clear="right">

<details>
<summary>展开查看 26 项能力和对应指南</summary>

| 环节 | 能力 | 从这里开始 |
|---|---|---|
| 01–07 场景搭建 | 图文建模、旧工程精修、摄影机匹配、本地资产检索、PBRMAX 素材选用、Tripo 或混元 3D 辅助建模、几何精雕 | [相机](references/01-camera.md) · [资产](references/02-assets.md) · [形体](references/03-shape.md) |
| 08–14 写实渲染 | PBR 材质、自然做旧、物理接触、摄影布光与体积雾、镜头与景深、显卡识别、硬件光追与回退 | [材质](references/04-surfaces.md) · [摄影](references/10-photography.md) · [显卡](references/17-gpu.md) |
| 15–20 渲染与精修 | Cycles 渲染、可选 UE5 同机位复拍、独立分区实渲、逐件检查、四项局部验收、成片放大复查 | [复拍](references/11-field-validation.md) · [两种审片方式](references/review-modes.md) |
| 21–26 合成与交付 | 站位与遮挡、棚灯换算、PSD 与 EXR 分层、离线交互审片、版本对比、完整性检查 | [站位](references/12-ground-check.md) · [分层](references/05-render.md) · [交付](references/16-delivery.md) |

</details>

## 安装

两种方式共用同一个技能目录。原版快速可以直接开始，新版严格需另按下方说明配置签发端。

1. 下载并解压 `cos-backplate-lab-v1.2.5.zip`，也可使用仓库的 **Code → Download ZIP**。
2. 选择同时包含 [SKILL.md](SKILL.md)、`quick`、`scripts`、`assets` 和 `references` 的这一层。目录名应为 `cos-backplate-lab`，保留内部目录结构。
3. 将整个目录放在以下一个位置。更新时先备份旧目录，避免把两个版本相互覆盖。

| 使用范围 | 安装后的入口文件 |
|---|---|
| 仅当前项目 | `<项目根目录>/.agents/skills/cos-backplate-lab/SKILL.md` |
| 当前用户 | `$CODEX_HOME/skills/cos-backplate-lab/SKILL.md` |

未设置 `CODEX_HOME` 时，Windows 用户可使用 `%USERPROFILE%\.codex\skills\cos-backplate-lab`，macOS 和 Linux 用户可使用 `~/.codex/skills/cos-backplate-lab`。

回到项目，在 Codex 中输入 `$` 并选择 `cos-backplate-lab`。如果没有显示，先检查 `SKILL.md` 外面是否多套了一层同名文件夹，再重新打开 Codex。

### 配置独立签发（仅新版严格）

自动审片使用 **Windows x64、官方 Codex 桌面程序、已登录的 ChatGPT 和独立签发服务**。包内提供客户端、监督端源码和一次性配置工具。新电脑由监督管理员按[安装指南](references/auto-review.md)部署，已有兼容服务的电脑直接自检。安装 Skill 本身不会修改系统服务或触发模型请求。

在 Codex 中打开解压后的技能目录，让它运行以下自检。返回 `ISSUER_READY` 和 `selected_by=thread` 后即可按正常方式发起场景制作。

~~~powershell
python -B -X utf8 scripts/auto_blind.py doctor
~~~

> 请使用 $cos-backplate-lab 按参考图搭建无人布景。只用这个包里的脚本。允许用当前 Codex 模型审查本次匿名渲染图证。每轮退回先修复再送审，保留审片页和回执。

自动送审会使用该账户的 Codex 额度。会话没有可核实的模型、服务未就绪或用户禁止外发时保持待核验。跨平台或纯离线制作可以沿用[匿名包交接与签发](references/blind-review.md)。

## 先试一下

在包含 `SKILL.md` 的目录打开终端。下面两条命令只需 Python 3.11 或更高版本，无需启动 Blender、登录云端或提供照片。

~~~sh
python -B -X utf8 scripts/shot_plan.py templates/one-photo.json
python -B -X utf8 scripts/review_flow.py init ../station-v01 --review-mode quick --name "雨夜站台" --edition V01 --shot "主机位"
~~~

第一条命令用[示例标注](templates/one-photo.json)计算机位。预期焦距为 **35 mm**，水平视角为 **54.432°**，机距约 **4.86 m**。它读取 JSON 中的消失线和尺度信息，不能直接把照片路径当作标注文件。

第二条命令明确选用原版快速，在技能目录旁新建 `station-v01`，打开 `雨夜站台_审片.html` 查看待补清单。想测试选择窗口时，另用新目录并把 `--review-mode quick` 换成 `--dialog`。

### 制作环境

| 需要做什么 | 准备什么 |
|---|---|
| 建模、布光和 Cycles 渲染 | 推荐 Blender 5.3。将 `blender` 加入 PATH，或在命令中用 `--blender` 指定可执行文件。 |
| 原寸裁片、选区、EXR 检查和 PSD 组装 | 推荐独立的 64 位 Python 3.12 环境，安装 [requirements.txt](requirements.txt)。 |
| UE5 同机位复拍 | 可选，优先 UE 5.9，兼容已有的 5.8 工程。需准备实际关卡、摄影机、Level Sequence 和保存好的 Movie Render Queue 任务。 |
| 精雕与材质 | 先查当前工程和本地资产库。可用的优质资产越丰富越好，建议按建筑、道具、植被、材质和环境光分类。缺件时可检索 [PBRMAX](https://www.pbrmax.cn/discover?lan=zh-CN)。 |

使用 Tripo 或混元 3D 制作复杂初形时，需要自己的服务或本地环境以及相应授权。技能包不附带建模软件、模型权重、商业贴图或云端额度。使用个人照片和付费服务前，请先确认授权范围和费用。

<details>
<summary><strong>安装图像依赖并运行全部自检</strong></summary>

在技能根目录运行，建议将虚拟环境放到技能目录之外。不要把这些依赖装入 Blender 或 UE 编辑器自带的 Python。

**Windows PowerShell**

~~~powershell
python -m venv ../cos-image-env
$img = "../cos-image-env/Scripts/python.exe"
& $img -m pip install -r requirements.txt
& $img -m pip check
& $img -B -X utf8 tools/check.py --full
~~~

**macOS / Linux**

~~~sh
python3 -m venv ../cos-image-env
../cos-image-env/bin/python -m pip install -r requirements.txt
../cos-image-env/bin/python -m pip check
../cos-image-env/bin/python -B -X utf8 tools/check.py --full
~~~

可用 `python -B -X utf8 tools/check.py` 运行 16 组基础检查。完整自检覆盖 20 组测试。独立签名用例需要系统 OpenSSH，使用临时测试密钥，不读取个人密钥，不会登记正式审片人。显卡回退测试使用模拟记录，本机能否开启硬件光追须用真实试渲确认。

</details>

### 单独验证布料功能

在技能根目录运行下方命令。若 Blender 不在系统路径中，请换成程序的完整路径。使用空白后台进程，测试不会读取或保存你的工程。

~~~sh
blender -b --factory-startup --disable-autoexec --python-exit-code 7 --python tests/cloth_blender.py
~~~

看到 `CLOTH_FIT_OK` 表示测试挂布完成。检查实际镜头时须按[装配指南](references/22-assembly.md)填写该工程的测点和容差。历史记录可以继续查看，新测量值需重跑检查才能生成。

## 三种用法

### 1. 按参考图搭景

在 Codex 里附上图片，再粘贴以下内容。

~~~text
$cos-backplate-lab 按附图制作雨夜车站，横构图 7680 × 4320。
保留站台边线、雨棚和立柱的透视。只做无人空景。
人物将站在画面右侧三分之一处，穿鞋身高 172 cm，发饰再高 12 cm。
左边给裙摆留空间。把镜前雨丝和栏杆分别出透明层。
我只用 Blender。先给审片页，再给工程、300 PPI 成片、净底和接景 PSD。
~~~

### 2. 只有文字描述

~~~text
$cos-backplate-lab 做一座雪后山间驿站，清晨逆光，远山有薄雾。
用宽 1.8 米的门洞作比例参照，比较 25、35、50 mm 的取景。
保留全身和长道具的空间。门槛有脚步磨损，屋檐下的积雪薄一些。
先查本地资产库，交付时附站位和棚拍光位建议。
~~~

### 3. 接手旧工程并用 UE5 复拍

~~~text
$cos-backplate-lab 保留原工程，在新版本中锁定当前机位和画幅。
检查石阶承托、潮湿木材和重复纹理，保留修前同机位底片。
先完成 Blender 精修，再用我提供的 UE5 工程复拍。
审片页里列出两端的相机误差、灯光差异和实际渲染文件。
~~~

## 质量怎么检查

**先实渲，再出全图，最后复查真正交付的文件。** 两轮共用同一布局与编号，默认 A1、A2、B1、B2，检查的问题不同。

| 环节 | 实际检查 |
|---|---|
| 构图与布景 | 锁定相机和真实尺度，检查脚底、头饰、动作空间及前后遮挡。 |
| 材质与做旧 | 按年代、天气和接触频率，分别处理把手、门槛、积尘、雨痕和受保护表面。 |
| 出片前分区 | 用同一机位分别拍摄每个带邻区余量的局部。逐区、逐件评价摆放、几何、表面和做旧。任一项不足 9.0/10 先返修。 |
| 正式出片 | 核对工程、帧号、图证和评分。得到 `DETAIL_OK` 后才启动正式全幅渲染。 |
| 出片后分区 | 从交付原图无损分区，检查焦外、降噪、光晕、遮挡和接缝。支持原寸、2 倍、4 倍、拖动与同位对照。 |
| 整体验收 | 两种方式都检查镜头、构图、结构、材质、接触、灯光、空气感、交付。原版整图单项至少 8.5 分、加权至少 9 分，局部每项至少 9 分。新版每项和加权总分均至少 9 分。用户要求更高时提高门槛。全部硬检查都需通过。 |

### v1.2　相邻零件怎样一起检查

例如把车厢壁灯固定到木板上。先标出灯座背面与木板安装点，记录接触方向、允许的空隙和横向偏移。把数值保存到与工程相邻的 `room.blend.fit.json`。出图时会先查结构，分格审片页可展开实测结果。正式渲染前会重新核对清单和测量，改过结构需重新取证。旧工程没有清单时仍走原流程。

可选建造工具支持生成避开门洞的整排构件、按实际尺寸加倒角、设置软装悬挂与碰撞。检查模式不修改原工程。静态测点、布料采样和拓扑统计只能说明测量范围内的状态，还需要在同机位实渲核对。

### 新版严格如何判读与签发

制作 Agent 负责建模、实渲和返修。独立视觉 Agent 只看匿名图证，给出观察和缺陷等级。**制作方手填 10 分、修改审片人名称或重用另一张图的回件，均不能放行。** 程序验签后计算得分，旧项目保留历史，续作时重新盲审。

- **分三次验收。** 出片前逐区、逐物件、逐部件审查。每张成片、净底和所选 UE5 镜头各做八项审查。出片后再按原像素复查全部分区。大量物件可以分批审查，合并时核对完整性。
- **对照真实摄影。** 安装包的 [观景册](assets/photo-bench/gallery.html) 内有 12 张单幅照片和 16 张实拍全景取景。下载后离线打开。按光照、材质和空间各选一张不同的适用样张，指出画面位置、可比条件和差异。[摄影样张索引](assets/photo-bench/index.json)含来源、用途、拍摄者与校验值。
- **每一笔扣分都可追溯。** 微小偏差扣 0.2，局部偏差扣 0.6，明显破绽扣 1.2，关键错误扣 3 分。单一图证上限 9.5，有独立旁证和复核理由才可能达到 10。单项不得低于 9.0 或用户更高要求，未解决问题必须退回。例，材质项 8.9，其余七项均为 9.5，加权 9.38 仍需返修。

**每批各有独立的判读与复核。** 授权后，`run detail` 检查分区和物件，`run frame` 逐张检查整幅，`run zoom` 复核原寸裁片。任一环节发生模型改派、证据缺失或验签失败，都暂停放行。已签回执可本地复用，修改场景才按新图证重审。签发密钥由隔离的签发方保管。不能让制作方自评或代签。

[自动审片与签发](references/auto-review.md) · [离线交接及扣分](references/blind-review.md) · [独立审片任务说明](references/reviewer-brief.md) · [规则实现](scripts/blind_rules.py)

~~~sh
python -B -X utf8 scripts/blind.py bank 雨夜
python -B -X utf8 scripts/auto_blind.py doctor
~~~

摄影样张取自 [Poly Haven 摄影资产](https://polyhaven.com/hdris)，遵循其 [CC0 素材许可](https://polyhaven.com/license)。该素材许可仅说明摄影样张的来源和使用条件。

[使用痕迹](references/18-wear.md) · [独立实渲](references/19-regions.md) · [全图放大复核](references/20-final-zoom.md) · [评分细则](references/06-review.md)

### 显卡与光追

默认 `auto` 模式会查询本机 Cycles 设备并试渲。优先使用确认可用的硬件光追，其次为普通 GPU，最后使用 CPU。设备回退时保留原画幅和采样设置。

~~~sh
python -B -X utf8 scripts/gpu_render.py probe ../device-test
~~~

请使用尚未存在的输出目录。查看 `gpu.json` 的 `selected.name`、`selected.backend` 和 `selected.hardware_rt`。`true` 表示确认启用，`false` 表示关闭，`null` 表示无法确认。正式渲染使用的设备应以该帧自己的报告为准。

UE5 根据自身工程和图形环境独立判断 Path Tracer 或 Deferred。双引擎交付需要两次真实渲染。[显卡选择与回退](references/17-gpu.md) · [双引擎复拍](references/11-field-validation.md)

### 原生 300 PPI

Blender 在 PNG 编码前设置可写图像缓冲的密度。PSD 直接写入横纵分辨率资源，正式文件在交付前回读。UE5 保留原始 EXR，显影后的交付 PNG 也需要达到 300 PPI。

**像素决定细节，PPI 决定打印尺寸。** 7680 × 4320 像素按 300 PPI 打印约为 65.02 × 36.58 厘米。PNG 每米记录整数像素，有些读图工具会显示 299.9994 PPI。

已有旧图时，可另存一份印刷文件再检查。下面的操作保留原文件、像素、颜色和分层，目标文件必须使用新名字。

~~~sh
python -B -X utf8 scripts/print_density.py export ../shot/display.png ../shot/final_300ppi.png
python -B -X utf8 scripts/print_density.py export ../shot/composite.psd ../shot/composite_300ppi.psd
python -B -X utf8 scripts/print_density.py check ../shot/final_300ppi.png ../shot/composite_300ppi.psd
~~~

[300 PPI 出图与核验](references/21-print.md)

## 交付清单

每个新建、续作或复拍项目都要附带可离线打开的 **`项目名_审片.html`**。不同版本分别保存。网页引用同目录中的图像和记录，交接时请保留完整目录。

| 文件或视图 | 用途 |
|---|---|
| 成片和净底 | 查看最终光影，以及移除近景后的人像接景空间。 |
| 前后对照、灰模和视差 | 检查结构、透视和修改效果，识别遮挡关系。 |
| 站位和选区 | 按身高查看可站范围，检查前景压住人物的边缘。 |
| 可编辑 `.blend` 工程 | 调整相机、几何、灯光与材质。 |
| 多层 EXR、透明 PNG、灰度选区、分层 PSD | 按交付约定保留线性母版与可继续合成的图层。 |
| 审片清单、分区记录与设备报告 | 回查版本、设备、分数依据、返修记录和待处理项。 |

[完整交付流程](references/16-delivery.md) · [选区与分层](references/05-render.md) · [显色核验](references/13-linear.md)

## 常见问题

**原版快速也需要配置签发服务吗？**

不需要。原版在当前会话看图评分。新版使用包内的 `scripts/auto_blind.py` 和独立服务，需要完成自检。新版缺签时继续保留待审记录，不自动切换。

**为什么这次没有弹窗？**

检查当前版本是否已有清单，或指令中是否已经指定了原版或新版。已选方式不会重复询问。聊天里可以直接选择，Windows 交互终端可显示 Tk 选择窗。无图形界面且未选方式时返回 `REVIEW_MODE_REQUIRED`，等用户给出选择后再建档。

**缺件时是否自动调用 Tripo？**

先查本地资产和可用线上来源。仍缺可用模型就直接在 Blender 补建。Tripo 按用户选择使用。

**为什么刚生成的审片页提示缺图？**

`init` 只建立项目清单和阶段页。填写实际文件后依次执行 `zoom`、`build`、`check`。未完成的阶段可以查看进度，不能算通过验收。

**为什么没有直接开始整图渲染？**

两种方式都需核对同机位四格和逐件记录。新版严格还要核验签发端与回执。若改变工程或原图，请按提示重新检查受影响的证据。

**可以只出 Blender 背景吗？**

可以。提示词中写明只用 Blender 即可。公开包可生成接景 PSD，未附带独立的真人修图工具。

**哪些文件可以放进仓库？**

建议将工程、人物照片、资产索引、浏览器凭据、日志与测试输出放在仓库之外。发布自己的素材前，请核对来源和授权。报告问题时尽量使用可公开的最小示例。

## 署名和许可

通用代码和文档默认采用 [MIT](LICENSE)。标注为 GPL 的 Blender 脚本及示例采用 [GPL-3.0-or-later](LICENSES/GPL-3.0-or-later.txt)。摄影样张保留 CC0 和原作者信息。方法参考、授权范围和随包声明见[署名与许可说明](NOTICE.md)。

## 目录导航

[技能入口](SKILL.md) · [制作脚本](scripts/) · [操作指南](references/) · [工程模板](templates/) · [离线网页模板](assets/) · [测试](tests/)
