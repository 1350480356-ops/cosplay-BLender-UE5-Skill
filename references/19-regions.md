# 分区实渲与逐件验收

> 先确认[本项目的审片方式](review-modes.md)。下文展示严格版逐件流程。[中档均衡](balanced-review.md)使用同一套独立判读、复核和验签规则，按中档手册限定送审范围与总时长，通过 review_flow.py 操作。[原版快速](quick-review.md)无需独立送审。

先按[自动审片](auto-review.md)自检并核对用户所选模型。制作方只负责实渲、举证和返修，审片 Agent 负责定位偏差和实拍对比。

## 选择分格

新项目默认 **4 格（2×2）**，上排 A1、A2，下排 B1、B2。要改密度，直接说「这次按 9 格审片」「用 3 列 2 行」或「沿用 16 格」。前后两轮用同一布局。减少分格只改变区域数量，逐件与合并部件仍须独立覆盖，位置、几何、表面和使用痕迹的门槛不变。画面总像素和 300 PPI 要求也不变。

| 需要的布局 | 采集参数 | 范围 |
|---|---|---|
| 默认四格 | 省略或 `--grid 4` | A1 到 B2 |
| 宽幅六格 | `--grid 3x2` | A1 到 B3 |
| 竖幅六格 | `--grid 2×3` | A1 到 C2 |
| 九格 | `--grid 9` | A1 到 C3 |
| 传统十六格 | `--grid 16` 或 `--grid 4x4` | A1 到 D4 |

单个数字表示总格数，自动选最接近正方形的因数组合，列数在前。非方形布局可以明确写成「列×行」。总格数为 2 到 256，行数为 1 到 21。字母 A 至 U 表示行，V 和 W 留作版本及旁证编号。每格至少包含一个原生像素。取样边距只扩展独立曝光，成片切片不含重叠。

### 为一个项目设置

从技能根目录运行。下面的两条命令用于同一版工程。先新建清单，再按清单采集。实际运行时将路径换成自己的。

~~~sh
python -B -X utf8 scripts/review_page.py init ../job --name Demo --grid 3x2
python -B -X utf8 scripts/gpu_render.py render ../job/regions --scene ../job/set.blend --task tiles --grid-from ../job/审片清单.json
~~~

已建清单可在首次采集前把顶层 `review_grid` 写为 `6` 或 `"3x2"`。`null` 表示跟随本轮实渲。也能只在 `gpu_render.py` 采集时加 `--grid 9`，清单保持 `null`。`--grid` 与 `--grid-from` 二选一。若要改变后续新项目的偏好，在启动制作进程前设置环境变量 `COS_REVIEW_GRID`，如 PowerShell 的 `$env:COS_REVIEW_GRID='3x3'`。移除该变量后恢复内置四格。命令行或清单的明确选择优先。

### 放大复查与旧版工程

`tiles.json`、`subjects.json`、匿名图包和本版复核表保留布局。`--detail` 正式渲染沿用已核验的曝光，不再传布局参数。`review_page.py zoom` 读取同版实渲，按最终图逐像素分区。输出目录随总格数变化，实际以 `ZOOM_READY` 后的路径为准。即使总数相同，3×2 和 2×3 的裁片及回执也不能互换。

已签版固定原布局。需要改格数时开新版本，重新采集、送审和复核。缺图、错序、重复、位置错误和未声明的布局都会阻止放行。旧版 `tile-run-1 / grid4` 始终按原 4×4 核验，原有回执和图证不改。升级独立服务请看[自动审片指南](auto-review.md)。

## 1. 从主相机按选定布局实渲

从 Skill 根目录运行。工程使用真实比例、有效的透视或正交相机、最终画幅 100%、单视图，保存时关闭渲染边界。处理好缺贴图、动态模拟和外部依赖。建议打包稳定的工作副本。自定义缓存通过 `--cache` 指定。拍摄走[自动光追](17-gpu.md)，不改变全局设置。

~~~sh
python -B -X utf8 scripts/gpu_render.py render ../job/regions --scene ../job/set.blend --task tiles --frame 1
~~~

不提供 `--detail` 的普通静帧命令也会先采集分区。`--task tiles` 可加 `--samples` 指定局部采样上限，默认取 160 与工程上限中较小者。低采样不足以判断细节时重拍。`--padding` 可改相邻区域的检查余边，默认随画幅变化，至多每侧 64 像素。不要在局部步骤修改输出比例和格式。渲染器按本版布局逐次设置相机边界，按整数边界分配余下的像素，保存 16 位 PNG。保留原相机、景深、快门、照明和显影。光晕、镜头滤镜和非局部合成器可能依赖画外信息，正式全图仍需复查。

`TILES_OK` 仅代表实渲采集成功。看到 `DETAIL_PENDING` 时停在审片阶段，打开输出路径中的 `detail.html`。从 `gpu.json` 的 `selected.output` 找到本次 `tiles.json`。下文的“检查目录”指这个文件所在的目录，可能是 `tiles-02` 等后续尝试。不能拿上次失败的残片补齐本次输出。

## 2. 检查每个格子和物件

先看 `subjects.json`。清单包括渲染物件、可识别的实例、材质、几何规模及包围盒候选区域。包围盒只能帮助定位。透明玻璃、遮挡、反射、焦外和运动模糊会让可见结果与包围盒不同。对照工程的集合、实际网格与实渲逐件复核。核对脚底、承托、定位、厚度、孔洞、交界、变形、重复性及材质。检查[使用痕迹](18-wear.md)是否有原因、符合年代并保留合理干净区域。

- 制作方保持 placement、geometry、surface、wear 为空，分别由签发的盲审判读计算。每项至少 9.0，用户要求更高时先提高 minimum。数字不能进位过线。
- 分区行在 `zones`，物件行在 `items`。制作方填写 `wear_detail` 和实际问题列表 `issues`。`note` 留给回件。未解决问题保持在列表里。不得把所有条目批量填成某个合格分数。相同原型可以共享造型判断，逐个核对位置、姿态与接触。不同物件的评分要反映实际质量。
- 每个物件的 `zones` 至少保留所有候选格子。根据真实阴影、镜面和跨格关系补充编号。`inspection` 选 `camera`、`supplement` 或 `both`，分别表示主相机、附检或两者兼有。没有直接命中、尺寸过小、重要遮挡、景深掩盖、透明材质背后或 `extra_required` 为真时要提供附检。可用局部变焦、临时清晰拍摄、去遮挡复核、侧视图、单件测量或承托记录，说明临时改变了什么。不要把附检照片当作正式机位。
- 检查合并网格和实例。若同一网格含多个独立物件，在 `parts` 中逐件增补。每项使用独立 `id` 和原物件 `parent`，其余字段与 `items` 相同，提供附检。填写 `inventory_note` 说明范围与遗漏检查，确认后设 `parts_reviewed=true`。没有合并物件也要写明检查依据。填 limits，reviewer 留空。需要附检时补一张独立 PNG。完成后执行 `auto_blind.py run detail`，核对签发与 `DETAIL_OK`。离线交接按[盲审手续](blind-review.md)导入有效回件再 check。
- `proof` 是附检索引。将本次图片、测量 JSON 或 CSV 放到检查目录的子目录，使用目录内相对路径和真实 SHA-256。行内的 `proof` 数组填索引键。使用单独的证据，不能用空文件或同一张局部图冒充多种检查。可用 `python -c "import hashlib,sys;print(hashlib.file_digest(open(sys.argv[1],'rb'),'sha256').hexdigest())" ./proof/seat.png` 计算。下例只示意字段，不提供默认分数。

~~~json
{
  "proof": {
    "seat": {"title":"椅脚实测","file":"proof/seat.png","sha256":"替换为实际文件的 64 位十六进制校验值"}
  }
}
~~~

## 3. 检查和返修

~~~sh
python -B -X utf8 scripts/detail_gate.py check ../job/regions --scene ../job/set.blend --frame 1
~~~

命令会更新离线 `detail.html` 和 `check.json`。通常直接使用采集输出根目录，也可传入检查目录。对比旧版时可附加 `--before ../job/earlier-regions`，两次须同机位、同画幅、同余边，保留两个目录。若清单误删且原始采集完好，可用 `init` 创建空白表，已有评分表不会被覆盖。

| 返回结果 | 下一步 |
|---|---|
| `DETAIL_PENDING`，核验时返回 2 | 按页面和 `errors` 修复低分、遗漏和未解决问题。保留问题证据。 |
| `DETAIL_ERROR`，返回 1 | 检查版本、文件内容、画幅、区域、重复行与依赖。不得手改校验值强行过关。 |
| `DETAIL_OK`，返回 0 | 打开审片页逐项复查。确认成片和净底所用的工程、帧号、素材和批准记录相同。 |

几何、物件位置、相机、材质、灯光、外部资产、效果或构图一旦改变，先定点复拍返修部位，再从新保存版本新建目录，完成全部分区复核。若只有文字纠错且画面没变，可更新评分表后再次 `check`。工具复核当前工程指纹、实际文件记录、镜头、物件和可读外部依赖。模拟、驱动、自定义节点和外部缓存仍须额外确认可重复性。

## 4. 正式渲染与审片

~~~sh
python -B -X utf8 scripts/gpu_render.py render ../job/beauty --scene ../job/set.blend --detail ../job/regions --frame 1 --format png
python -B -X utf8 scripts/gpu_render.py render ../job/master --scene ../job/set.blend --detail ../job/regions --frame 1 --format multilayer
~~~

正式命令使用全新目录。默认保留原采样与 100% 画幅。经过检查后才能使用 `--percent` 单独制作降采样预览，不得将它作为正式全图。若原图、审片页、评分、相机、帧、工程内容或依赖变化，查明原因后重新验收。试渲、测光球、单灯实验、灰模、遮罩与侧向检查不能替代正式拍摄。

用户选择 UE5 时，[任务模板](../templates/paired-job.json)的 `blender_scene`、`detail` 从任务配置目录解析，`blender_frame` 填审核帧。先通过建模验收，再核对 UE5 的关卡、实际机位、可见物件、材质和通道。UE 中重新建模或改变陈设时先回到建模阶段重新核查。

在项目[审片清单](16-delivery.md)的 `files.detail` 填相对于交付根目录的实际 `check.json` 路径，`files.gpu` 对应正式图或 EXR，`files.clean_gpu` 对应净底。离线总页应能打开逐区页与原始证据。报告分区与物件的最低分、未直接可见项的检查方式和限制。正式全图需要独立审片，各项至少 9 分。不要以局部过关代替全幅验收。

## 成片也须按原分区复核

出片前的各区独立曝光与出片后的各区原寸裁片都要留在项目中。完成正式曝光后，执行[全图分区放大精修](20-final-zoom.md)。检查边缘、噪点、景深、光照和使用痕迹的最终效果。两轮各自记录。审片首页能按分区编号查看对应实渲、精修结果和分数。
