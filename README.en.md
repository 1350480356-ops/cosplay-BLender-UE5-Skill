# COS Backplate Lab

**[Download v1.2.5](https://github.com/1350480356-ops/cosplay-BLender-UE5-Skill/releases/download/v1.2.5/cos-backplate-lab-v1.2.5.zip)** · [Release notes](https://github.com/1350480356-ops/cosplay-BLender-UE5-Skill/releases/tag/v1.2.5) · [Previous version](https://github.com/1350480356-ops/cosplay-BLender-UE5-Skill/releases/tag/v1.2.4)

[简体中文](README.md) · [Setup](#setup) · [Example](#example) · [Print output](#print-output) · [Changes](CHANGELOG.md)

**Build an editable 3D environment for a real cosplay photograph.** Give Codex a reference image, a written brief, or an existing Blender project. Leave the model out of the render, reserve space for the pose, and separate the foreground elements that should overlap the costume.

The workflow covers camera matching, scene assembly, material wear, Cycles lighting, optional UE5 retakes, and an offline review page. Most of the field guides and the review interface are in Simplified Chinese.

## UE 5.9 stills

Blender-only projects can skip Unreal. For a UE reshoot, prefer 5.9 for new work. Keep existing 5.8 projects intact and test upgrades on separate copies. Match the shot, pass and exposure before comparing the full frame and each region. Use 5.9 when the results are comparable.

On Windows, the optional [UE workflow](references/ue59.md) includes [editor discovery](scripts/ue_engine.py), [matched stills](templates/ue-still.json), a local read-only [Unreal MCP check](scripts/ue_mcp_check.py), and a [Movie Render Graph preset builder](templates/ue-layers.json). Check the native 16-bit PSD layers and alpha, then save a separate 300 PPI copy. For a portrait, hide Beauty and place the subject above Clean and below Foreground. Keep the EXR masters and check the look separately.

## Choose how to review a project

Version 1.2.5 ships both options in **one ZIP**. The agent asks once when starting a new project edition. You can also specify the mode in your request.

| Mode | When to use it | Review process |
|---|---|---|
| **Original · Quick** | Drafts and fast iterations | The current session visually reviews four rendered regions, each item, each frame and native crops. No separate signing service is needed. |
| **New · Strict** | Scenes that need a closer inspection of materials, connections and fine detail | Independent Codex review and countersigning, followed by repairs and new exposures. Complex projects may take **well over ten hours** and use the signed-in account's Codex quota. |

Both keep cloth simulation, mechanical assembly checks, fine part modeling, physical wear, GPU checks, 300 PPI export and an offline review page. Both start at 2×2. Quick uses a fixed four-cell layout. Strict also supports custom layouts. Time and results vary by project.

~~~sh
python -B -X utf8 scripts/review_flow.py init ../scene-v01 --dialog
~~~

For a terminal or a headless workflow, replace `--dialog` with `--review-mode quick` or `--review-mode strict`. Closing the picker cancels setup. The selection is stored in the project manifest and reused on resume. Existing v1.2.3 signed projects stay in Strict. To change modes, start another edition and collect fresh evidence.

[Workflow](references/review-modes.md) · [Quick scoring](references/quick-review.md) · [Strict service](references/auto-review.md)

## Set up automatic review for Strict only

The ZIP includes the Codex client, Windows supervisor source, and [setup guide](references/auto-review.md). No other installation of this skill is needed. On x64 Windows, use the official Codex desktop app, a signed-in ChatGPT account, the system OpenSSH client, PowerShell 7.2+ and the .NET Framework x64 compiler. From the extracted skill directory a supervisor can run `pwsh -NoProfile -File ./supervisor/Setup.ps1 -Prepare` to build and check the isolated runtime. It downloads two pinned Python dependencies unless provided locally. After reviewing the source, a supervising administrator uses `-Install` once to create a restricted, on-demand signing service. Use `-Upgrade` only for a compatible existing installation. The ZIP contains no accounts, private keys or trust store.

Inside the intended Codex conversation, run `python -B -X utf8 scripts/auto_blind.py doctor`. Look for `ISSUER_READY`, `selected_by=thread` and the current model. The client requests model metadata without loading prior turns. A standalone terminal needs an explicit `--model`. For each authorized batch two isolated Codex sessions use the selected model to review and verify anonymous images. The service checks their distinct identities and model reports. A reroute, missing signature or unsupported model blocks approval.

Only authorized evidence may be sent. Running a review uses Codex quota. Inspect visible content for identifying details. The process covers `run detail`, `run frame` for each requested output and `run zoom`. Retain the original sheet and receipts on retries. A signed rejection remains a rejection. Use the [offline handoff](references/blind-review.md) on other systems or when network use is prohibited. Reuse available assets first, then build missing pieces in Blender. Tripo is optional.

## Curtain and tablecloth checks in v1.2.1

The new cloth module measures individual support groups, vertical drop and sampled penetration. It probes separate cuts where a thin or forked fitting crosses a face. Blender still runs the physics simulation. Existing `build.hang(...)` calls and `.blend.fit.json` plans remain valid. Run the measured check again for new depth readings. One frame cannot certify an entire simulation.

From the skill folder, run the following test in a fresh Blender process. It creates a small test panel, advances through frame 12 and prints `CLOTH_FIT_OK` on success.

~~~sh
blender -b --factory-startup --disable-autoexec --python-exit-code 7 --python tests/cloth_blender.py
~~~

## Assembly checks in v1.2

For a saved copy such as `room.blend`, place a project-specific `room.blend.fit.json` beside it. Adapt the [example](templates/assembly.json) to the shot. The [assembly guide](references/22-assembly.md) covers mating surfaces, shaft alignment, hard-surface topology, repeated modules and curtain samples. The optional builder can create a row with reserved openings, add a measured bevel, or set up a pinned cloth test on a copy. None of the builders runs during inspection.

Declared checks run before region capture and are verified again before a final render. Previous projects without a plan keep their original workflow. Results describe measured geometry in one frame. The separate photographic review still determines release.

## Independent assessment in Strict mode

Use a fresh, isolated visual agent who did not build the scene. Give that agent only the anonymous packet. It records observations and defect levels against three separate photographic references for light, material response and depth. The builder cannot approve a shot by filling in numbers. The 28 offline [photo references](assets/photo-bench/gallery.html) comprise 12 flat camera photographs and 16 perspective views from photographed panoramas. The [catalog](assets/photo-bench/index.json) lists provenance and hashes. [Poly Haven CC0 asset terms](https://polyhaven.com/license) cover those photographs.

Before formal rendering, every region, item and part needs a valid signed review. Each output needs a separate full-frame review, followed by review of native crops from the same grid. Penalties are 0.2, 0.6, 1.2 and 3.0 points by severity. A single view caps a criterion at 9.5. A genuinely separate corroborating view and a reason can raise the ceiling to 10. Every required criterion and weighted total must meet 9.0 or the higher agreed threshold.

**Prerequisite for approval** — System OpenSSH with SSHSIG support and a trusted review supervisor on a separate account or device. The supervisor registers a dedicated public verification key on the checking host. Never share the private key with either agent. Without an authorized signer, evidence capture and review remain available while formal production and final approval stay pending. Run `python -B scripts/blind.py doctor` to check readiness. Read the [setup and handoff guide](references/blind-review.md) before starting. The manual route stays offline. The optional automatic route sends approved evidence through Codex.

## Setup

1. Unzip the release. If you downloaded the repository, rename the extracted directory to `cos-backplate-lab`.
2. Put the complete folder under `.agents/skills/` in one project, or under `$CODEX_HOME/skills/` for your user. The final path should end in `cos-backplate-lab/SKILL.md`. Keep the two HTML templates in `assets/`.
3. Open the project in Codex and select `$cos-backplate-lab`. If needed, reopen Codex after checking the directory structure.

Use Blender 5.3 for the primary workflow. Optional UE work prefers 5.9, supports existing 5.8 projects and requires a real level, a camera, a Level Sequence and a saved Movie Render Queue job. The package contains no proprietary assets, cloud credits, 3D generators or modeling applications. Start with local assets. If needed, find licensed material through [PBRMAX](https://www.pbrmax.cn/discover?lan=zh-CN) or another provider. Tripo and Hunyuan 3D are optional external services.

### Try the tools offline

From the folder containing `SKILL.md`, run these commands with Python 3.11 or newer. They work without a GPU or a 3D editor. Signature tests require system OpenSSH and use disposable test credentials.

~~~sh
python -B -X utf8 tools/check.py
python -B -X utf8 scripts/shot_plan.py templates/one-photo.json
python -B -X utf8 scripts/review_flow.py init ../station-v01 --review-mode quick --name Station --edition V01 --shot Main
~~~

The calibration example uses annotated lines and returns a 35 mm lens estimate. Open `../station-v01/Station_审片.html`. This first page lists outstanding evidence. Use a new output folder for a second run.

For the image tools, create a separate 64-bit Python 3.12 environment. On Windows PowerShell use the following commands.

~~~powershell
python -m venv ../cos-image-env
$img = "../cos-image-env/Scripts/python.exe"
& $img -m pip install -r requirements.txt
& $img -m pip check
& $img -B -X utf8 tools/check.py --full
~~~

On macOS or Linux, use `python3 -m venv ../cos-image-env` and call `../cos-image-env/bin/python` for the three commands that follow. The full suite runs fourteen groups of tests. The image stack has been checked on Windows.

## Example

Attach your reference and send this to Codex.

~~~text
$cos-backplate-lab Build a rainy train platform from the attached reference.
Deliver an empty 7680 × 4320 background. Keep the camera low.
Reserve the right third for a model measuring 172 cm in shoes, plus 12 cm of headwear.
Keep loose rain and the railing on separate foreground layers.
Use Blender only. Deliver the review page, editable scene, 300 PPI final image,
clean plate and layered PSD.
~~~

For an existing scene, request a new version with a locked camera and supply the earlier frame for comparison. If you want a UE5 retake, supply the actual UE project and request a second render at the same camera position.

## What gets checked

- **Before the full frame**, both modes inspect independent camera regions and the geometry, support, materials and wear of individual items. Every local component must reach at least 9.0.
- **At handoff** the workflow checks the actual full-size files again using the same grid. Open the local review page to inspect details at 1×, 2× or 4×, compare revisions, check proposed foot and head positions, and inspect masks.
- **Scoring** in Quick uses eight weighted whole-frame categories with a minimum of 8.5 per category and 9.0 overall. Strict requires an independent review, at least 9.0 in each category and 9.0 overall. Both apply higher requested targets and enforce all technical checks.

Use `python -B -X utf8 scripts/gpu_render.py probe ../device-test` to test Cycles on a new device. Set `--blender` if Blender is outside PATH. Auto mode prefers confirmed hardware ray tracing, then a standard GPU and finally CPU rendering. Check the actual frame's `gpu.json`. UE5 checks its own rendering path.

## Print output

The Blender writer sets the image buffer density before PNG encoding. The PSD writer includes horizontal and vertical resolution records. Use the following commands to make a new print copy of an existing image and inspect it. Keep both filenames in the same format. The exporter accepts PNG and PSD and refuses to overwrite an existing destination.

~~~sh
python -B -X utf8 scripts/print_density.py export ../shot/display.png ../shot/final_300ppi.png
python -B -X utf8 scripts/print_density.py check ../shot/final_300ppi.png
~~~

A 7680 × 4320 image at 300 PPI prints at about 65.02 × 36.58 cm. The pixel dimensions stay unchanged. A PNG may report 299.9994 PPI because its density is stored in integer pixels per metre. Keep the original linear EXR when preparing a display PNG.

## Sharing a project

The review HTML references its surrounding files. Keep the entire delivery directory together and outside the public repository. Before sharing a bug report, remove client photographs, licensed assets, absolute paths, device identifiers and credentials.

## License and credits

The default is [MIT](LICENSE). Blender API files and examples tagged GPL use [GPL-3.0-or-later](LICENSES/GPL-3.0-or-later.txt). Photo samples retain CC0 terms and artist credits. See [notices and attributions](NOTICE.md) for the scope and acknowledgements.

[Skill instructions](SKILL.md) · [Tool reference](references/08-tools.md) · [Delivery checks](references/16-delivery.md) · [Print workflow](references/21-print.md)
