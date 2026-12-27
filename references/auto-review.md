# 自动 Codex 盲审与签发

从当前解压目录的 `SKILL.md` 开始。打包、自动送审、验签、返修记录和服务端源码均在本包。装过同名技能也不引用它。下文命令都在本包根目录运行，工程放在包外。

## 使用前先看这三点

- 采用支持图片的 OpenAI Codex 模型、官方 Windows x64 Codex 桌面程序及本人已登录的 ChatGPT 账户。调用模型将消耗该账户的 Codex 额度。检查授权范围，禁止联网、仅限本地处理或未获准送出的材料留在本机。单纯解压、检查或打开审片页不触发视觉判读。
- 已安装兼容服务时直接执行 `doctor`。新电脑的独立签发服务由监督管理员一次性部署，之后项目逐次自动运行。签发密钥留在该电脑的受限服务账户。公开包不含账号、信任表或密钥。不复制其他电脑的凭据。制作 Agent 不负责登记、授权自己或配置信任表。
- Windows 服务通过独立身份隔离普通制作进程。能控制系统、服务或运行环境的管理员仍有最终控制权。外部认证请采用独立受控主机。其他系统可走[离线交接](blind-review.md)，缺签维持待核验。

## 已配置的用户

先用当前会话执行一次自检。自检核对受保护的服务、登录、公开登记、规则、相片库和当前模型设置。它不发起模型推理。

~~~powershell
python -B -X utf8 scripts/auto_blind.py doctor
~~~

返回 `ISSUER_READY`、`selected_by=thread` 和用户选定的模型后即可按原流程建模。制作会话只交实际图证和台账，所有评分留给独立审片端。用户已允许本轮匿名图证进入 Codex 且服务就绪时，不要求另开审片窗口、逐件确认或手签。没有项目送审请求时只自检。

### 1. 十六区实渲完成、正式全图之前

先按[局部手册](19-regions.md)核对本次真实局部曝光、物件范围、工艺与使用痕迹。合并网格拆条说明，遮挡区域提供附检。传入实际区表与本轮工程。

~~~powershell
python -B -X utf8 scripts/auto_blind.py run detail ../shot/tiles-01/review.json --scene ../shot/scene.blend
~~~

只有进程返回 0、`DETAIL_OK` 并对同一工程复核成功，才可以原有的 `--detail` 参数启动正式全图。换工程、相机、灯光、材质或几何后重新采集相应证据。

### 2. 各交付画面

先完成[整幅检查](06-review.md)所需的整幅、主物、落点和远景图证、工程核对及八项硬检查。每张实际交付画面各运行一次。只交 Blender 时跳过 UE 项。示例路径按项目真实目录替换。

~~~powershell
python -B -X utf8 scripts/auto_blind.py run frame ../shot/check/final/review.json --root ../shot --role final
python -B -X utf8 scripts/auto_blind.py run frame ../shot/check/clean/review.json --root ../shot --role clean
python -B -X utf8 scripts/auto_blind.py run frame ../shot/check/ue/review.json --root ../shot --role ue
~~~

### 3. 交付前原寸复核

按[全图放大复核](20-final-zoom.md)完成 300 PPI 核验、16 处原寸裁片和修改记录，再提交实际复核表。

~~~powershell
python -B -X utf8 scripts/auto_blind.py run zoom ../shot/04_审片/全图16区/本次指纹/精修复核.json
~~~

整幅和原寸均要求 `BLIND_RECORDED`、`passed=true` 和成功退出。继续核验工程、分层、审片页、图证与资产授权。任一低项、缺签或未解决问题都不会被平均分抵消。

## 用户选定的模型如何核对

1. [选择模块](../scripts/codex_selection.py)通过官方桌面程序读取当前会话的模型设置，明确排除历史轮次。只将模型标识写入服务请求，不发送原会话编号、预览、工程路径或对话。独立终端没有当前会话时，仅接受用户显式指定的 `--model`。在会话内不能用此参数改换用户选择。
2. 服务确认账户有该图像模型，按同一模型分别启动空白、只读、工具隔离的判读和复核会话。每批均有[视觉要求](visual-mandate.md)、[判读表规则](reviewer-brief.md)和实拍对照。按原有短任务配置使用模型支持的 medium 推理档或其默认推理档。不会复制主会话的执行时长、历史、项目权限或联网工具。
3. 视觉会话先独立观察。复核会话核对图证、判读与证据覆盖。管理员维护的服务只接收白名单图证和规则，拒绝制作方提交的分数、签名或答案。服务端与包内客户端分别核实模型、独立会话标识和条目总数，审计摘要绑定在已签判读的 `run` 中。若 Codex 报告改派、模型不匹配、工具调用或隔离不足，停止签发。核验依据为 Codex 报告的模型标识和事件。
4. 临时图证包限固定名 PNG、清单、规则和模型标识。判读消息仅包含允许的图像、匿名关系、实拍基准及判读要求，复核另看候选意见。图片自身仍可能含人物、水印、二维码和可识别内容。送出前检查画面和权利。服务及项目仅按审查需要记录状态、回件和摘要。工程目录内的 `盲审回执` 包含本地匿名证据副本，按项目隐私管理，禁止把它提交到公开仓库。

## 如何读状态与继续返修

| 状态 | 下一步 |
|---|---|
| `ISSUER_READY` | 服务和模型选择自检完成。实际模型可用性与图像能力在请求开始时检查。 |
| `DETAIL_OK` | 本轮局部与技术检查已通过，核对工程一致性。 |
| `REWORK` | 阅读低项、原因和未解问题，保留原回执，按实际情况精修后另存新版本、实渲和复验。签收低分不能放行。 |
| `REVIEW_HOLD` | 复核不同意签发，查回执目录中的 `复核退回.json`，按意见处理。 |
| `BLIND_PENDING` 或非零退出 | 未通过。核对登录、模型权限、依赖和服务版本，恢复后用原表原票据重试。没有自动改走 API 或降级放行。 |

同一票据重复运行会优先验签复用，保留 `盲审回执` 和原表。中断保留原票据与模型，禁止改名、删除回执或靠切换模型重复抽分。旧版签名仅按原有规则验签，`pairing_verified=false` 表示旧回执没有新版同模型凭证。不得倒推为已完成新版同模型审核。

## 监督管理员首次部署

仅在新电脑部署一次。需要 Windows x64、PowerShell 7.2+、系统 OpenSSH 客户端、.NET Framework 的 x64 C# 编译器、官方 Codex 桌面程序和已登录的 ChatGPT。解压到本机普通目录。使用准备运行 Codex 的同一 Windows 用户，先核对发布包的摘要与源码。不要将密钥或账户拷入解压目录。

### 可选预检

~~~powershell
pwsh -NoProfile -File ./supervisor/Setup.ps1 -Prepare
~~~

该步骤只在新建的临时目录内构建并验证运行环境，不登记服务或生成密钥。`-Output` 可指定尚不存在的目录。预检和首次安装使用 Python 官方 3.12.10 嵌入包与 PyPI Pillow 13.0.0 的 Windows x64 文件，下载后核对固定 SHA-256。若本机不能下载，以 `-Dependencies` 指向已准备好 `python-3.12.10-embed-amd64.zip` 和 `pillow-13.0.0-cp312-cp312-win_amd64.whl` 的目录。校验失败时停止。

### 仅首次安装

在同一账号的管理员 PowerShell 窗口内审阅[安装程序](../supervisor/Setup.ps1)，确认允许安装本机服务并启用独立签发后执行。

~~~powershell
pwsh -NoProfile -File ./supervisor/Setup.ps1 -Install
~~~

服务名 `CosBlindIssuer`，虚拟服务账户按需启动，空闲退出。程序和公钥表位于系统 Program Files 下的 `COSBackplateLab`，工作状态由系统 ProgramData 下的同名目录管理。安装过程使用该服务建立独立签名身份，仅公布核验材料，管理员保管首次登记指纹。安装后回到普通 Codex 会话执行自检。不要在已有信任表的主机覆盖安装。

### 已有兼容独立服务

仅适用于已部署相同签发协议、实拍库和判读规则的兼容 Windows 服务。确认没有审片任务，待服务空闲退出后由监督管理员运行。

~~~powershell
pwsh -NoProfile -File ./supervisor/Setup.ps1 -Upgrade
~~~

升级检查现有身份和协议，只更新匹配的审片模块，保留签发身份、原有回执和信任表。已是当前版本会直接返回。环境不兼容或首次安装中断时保留所有已有登记和文件，由监督管理员排查。不要让制作 Agent 删除旧密钥、替换信任表或代签。
