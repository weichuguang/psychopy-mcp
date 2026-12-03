# PsychoPy-MCP：面向 AI 智能体的心理学实验设计、生成、运行与质量控制自动化系统

**魏楚光**

（中国科学院心理研究所，北京 100101）

**摘要：** 心理学实验的可复现性不仅取决于统计方法，也取决于实验程序、条件顺序、事件标记、运行环境与数据留痕是否被完整记录。PsychoPy 是最广泛使用的开源心理学实验平台之一，但从自然语言实验意图到可运行、可审计的 PsychoPy 程序之间仍存在明显的工程门槛：条件与随机化容易出错，事件码缺少统一管理，程序检查依赖人工反复运行，运行日志、版本与数据文件之间缺少关联，与 EEG/MEG/fNIRS 等外部设备的同步配置也缺少验证机制。本文提出 PsychoPy-MCP，一个基于模型上下文协议（Model Context Protocol, MCP）的本地优先服务器，将 PsychoPy 实验的设计、条件生成、固定模板程序生成、静态与逻辑检查、事件管理、子进程运行、行为数据检查和质量控制封装为 31 个带明确参数模式与返回结构的工具，并内置 26 条版本化协议声明与 12 个方法配置。与让大语言模型直接编写并执行 Python 代码的做法不同，本系统把可执行能力固定为五类实验范式（听觉 oddball、视觉 oddball、Stroop、Go/No-Go、N-back）和一套经过审查的 Jinja2 模板：模型只能生成和修改结构化配置，程序由模板渲染；生成的程序不接收任意模型代码。系统在 Python 侧执行路径白名单、参数范围、概率、事件码与试次数校验，并对生成脚本做 AST、pyflakes、危险调用、关键 API、嵌入配置一致性与逻辑检查；正式实验必须由用户显式授权，并在独立子进程中运行。事件层以统一的 `event_mapping.yaml` 管理事件码，支持文件、LSL、串口与并口适配器，但明确区分“接口可导入”“已发送”与“外部设备已验证接收”。质量控制把执行成功与科学有效性分开：当没有光电二极管、麦克风回环、外部触发监测或放大器时钟对齐证据时，硬件时序固定标记为 `not_verified`，不会自动变为 PASS。系统在 Windows 11、Python 3.10.11、PsychoPy 2025.1.1 上完成验证：32 项 pytest 测试全部通过，Ruff 检查无告警；五个范式示例均通过静态检查与虚拟被试 smoke test；听觉 oddball 端到端运行得到 20 个试次（16 标准/4 偏差）、28 个事件与 4 次反应，事件核验与设计-输出对照均为 PASS，QC 因硬件时序未验证而为 WARNING；软件时钟下计划与实际 onset 的平均绝对误差为 1.6 ms、最大 2.7 ms（该数值不代表物理刺激精度）。本文介绍系统的架构、设计取舍、验证结果与局限，旨在为心理学实验提供一条受控、可追溯、可复现的智能化路径。

**关键词：** 模型上下文协议；PsychoPy；心理学实验；实验自动化；事件标记；可复现性

## PsychoPy-MCP: An Automated System for Psychological Experiment Design, Generation, Execution and Quality Control for MCP-Compatible AI Agents

**Chuguang Wei**

(Institute of Psychology, Chinese Academy of Sciences, Beijing 100101, China)

**Abstract:** Reproducibility in psychological experiments depends not only on statistical analysis but also on the experimental program, condition order, event markers, runtime environment and data provenance. PsychoPy is one of the most widely used open-source platforms for behavioural experiments, yet a substantial engineering gap remains between a natural-language experimental idea and a runnable, auditable PsychoPy program: condition and randomisation logic is error-prone, event codes are rarely managed centrally, program checks rely on repeated manual runs, logs, versions and data files are poorly linked, and synchronisation with EEG/MEG/fNIRS devices is difficult to verify. I present PsychoPy-MCP, a local-first Model Context Protocol (MCP) server that exposes experiment design, condition generation, fixed-template program generation, static and logic validation, event management, subprocess execution, behavioural data inspection and quality control as 31 schema-validated tools, together with 26 versioned protocol claims and 12 method profiles. Unlike approaches in which a large language model writes and executes arbitrary Python, the executable surface is fixed to five paradigms (auditory oddball, visual oddball, Stroop, Go/No-Go and N-back) and an audited Jinja2 template: the model edits structured configuration, the template renders the program, and the generated program accepts no model-written code. Python-side checks cover path allow-listing, parameter ranges, probabilities, event codes and trial counts; generated scripts are checked with AST parsing, pyflakes, dangerous-call detection, required-API checks, embedded-config consistency and logic inspection. A real experiment requires explicit user authorisation and runs in a separate process. A unified `event_mapping.yaml` defines event codes and supports file, LSL, serial and parallel adapters, while explicitly distinguishing “importable”, “sent” and “verified at the external device”. Quality control separates execution from scientific validity: without photodiode, microphone-loopback, external trigger-monitor or amplifier-clock evidence, hardware timing is reported as `not_verified`, never as PASS. On Windows 11, Python 3.10.11 and PsychoPy 2025.1.1, all 32 pytest tests passed and Ruff reported no issues; all five paradigm examples passed static checks and a virtual-participant smoke test. The auditory oddball end-to-end run produced 20 trials (16 standard / 4 deviant), 28 events and 4 responses; event validation and design-vs-output comparison passed, while QC was WARNING because hardware timing was unverified; the mean absolute difference between planned and software-recorded onset was 1.6 ms (maximum 2.7 ms), a software-clock value that does not establish physical stimulus precision. Architecture, design trade-offs, validation results and limitations are discussed.

**Keywords:** Model Context Protocol; PsychoPy; psychological experiments; experiment automation; event markers; reproducibility

## 1 引言

心理学实验的可复现性危机已被广泛讨论，但讨论往往集中在统计报告与数据共享，较少触及实验程序本身。一个看似简单的反应时实验，至少包含条件定义、随机化、刺激呈现、反应采集、事件标记、数据写入和环境记录等环节；其中任一环节的隐性选择，都可能让同一份“方法”在不同实验室产生不同的数据。PsychoPy 以 Python 为基础，同时提供 Builder 图形界面与 Coder 编程接口，已成为行为实验、认知任务与神经科学实验的主要平台之一（Peirce, 2007; Peirce et al., 2019）。然而，从实验设想到可运行程序之间仍有明显的工程门槛。

第一是程序编写门槛。Coder 模式要求研究者理解窗口、时钟、刺激、键盘、事件与数据写入的协作关系；Builder 模式降低了门槛，但复杂条件、自适应流程和外部设备控制仍需要写代码。第二是条件与随机化门槛。条件比例、block 内平衡、连续条件限制、N-back 序列约束等细节容易在循环与随机化逻辑中出错，且错误往往不会在“程序能跑”时暴露。第三是事件标记门槛。视觉刺激的事件标记应与窗口刷新同步，听觉刺激的起始时间不能用播放函数返回时间代替；事件码还需要与放大器、LSL 接收端或并口设备匹配。第四是运行与留痕门槛。实验程序版本、配置、条件文件、刺激清单、随机种子、运行日志与数据校验值之间缺少系统关联，事后很难复原“当时究竟运行了什么”。第五是设备同步门槛。PsychoPy 可以输出 LSL、串口或并口事件，但“接口存在”不等于“外部设备收到”，更不等于“毫秒级同步”。

大语言模型（large language models, LLMs）与模型上下文协议（Model Context Protocol, MCP）为降低这一门槛提供了新路径。MCP 由 Anthropic 于 2024 年提出，以客户端—服务器架构把外部工具与数据源接入 LLM 应用（Anthropic, 2024）。在神经生理数据分析中，MNE-MCP 与 EEGLAB-MCP 已展示了“自然语言意图—结构化工具—结果核验”的可行性：前者把 MNE-Python 封装为结构化工具与技能（Xue et al., 2026），后者把 MATLAB/EEGLAB 的真实计算限定在固定工具与前置门控之内（Wei, 2026）。但这些系统处理的是**已经采集完成的数据**；它们不面对真实被试、实时刺激呈现、运行中断和实验设备控制。把同样的“让模型写代码并执行”范式直接搬到实验运行环节，风险更高：模型生成的代码可能改变刺激时序、覆盖数据、误触硬件，或在被试在场时产生不可逆的行为。

因此，本文选择“受控执行 + 固定模板 + 结构化配置”的路线。PsychoPy-MCP 不向模型暴露任意 Python 或 shell 执行接口；模型负责把实验需求转成配置，服务器负责校验配置、生成条件文件、从固定模板渲染一个独立、可审计的 PsychoPy Coder 程序，并在用户授权后以子进程运行。系统把“执行成功”与“科学有效”分开，把“接口可用”与“硬件已验证”分开，把“计划时间”“软件时间”“外部设备时间”分开。本文的贡献包括五个方面。其一，架构层面：给出 MCP 服务层、实验管理层、固定模板生成层、子进程运行层与数据/QC 层的分层设计。其二，接口层面：实现 31 个结构化工具，覆盖五类实验范式、条件生成、静态与逻辑检查、事件管理、运行控制与 QC。其三，可信机制层面：以统一返回信封、运行目录、参数/版本/哈希记录和协议门控支撑可追溯性；正式运行必须显式授权，事件硬件未验证时固定标记为 `not_verified`。其四，方法学层面：把 26 条协议声明与 12 个方法配置组织为版本化数据，并由 8 类 preflight 动作执行可判定的门控。其五，验证层面：报告 32 项 Python 测试、五个范式的 smoke test、协议级 MCP 客户端检查与一个听觉 oddball 端到端案例，并明确哪些结论尚未建立。

## 2 系统设计

### 2.1 总体架构

PsychoPy-MCP 采用五层结构（图 1、表 1）。最上层是任意支持 MCP 的客户端（如 Codex、VS Code 等）；客户端以自然语言接收任务，通过标准输入/输出上的 JSON-RPC 与服务通信。第二层是 MCP 服务层（`server.py`），注册 31 个工具、写入服务器级调用规则并统一返回信封。第三层是实验管理层，负责项目、配置、条件文件、刺激清单、固定模板脚本生成、静态/逻辑检查与文档。第四层是运行与事件层：由 `RuntimeManager` 以独立子进程启动生成的 PsychoPy 程序，事件适配器在实验内发送标记，状态文件把进度回传给 MCP。第五层是数据与留痕层：配置、条件、脚本、事件映射、刺激清单、运行元数据、日志与数据文件均写入项目目录，关键产物附带 SHA-256。

![图 1 PsychoPy-MCP 的系统架构与数据流](docs/figures/architecture.png)

**表 1 PsychoPy-MCP 的分层架构**

| 层级 | 主要组成 | 职责 |
|---|---|---|
| 客户端层 | Codex、VS Code 等 MCP 客户端 | 自然语言输入、参数确认、结果解释 |
| MCP 服务层 | `server.py`（31 个工具 + 服务器规则） | 工具注册、统一信封、调用顺序约束 |
| 实验管理层 | 项目/配置/条件/模板/验证/文档服务 | 配置校验、条件生成、固定模板渲染、静态与逻辑检查 |
| 运行与事件层 | `runtime_service.py`、模板运行时、适配器 | 子进程、状态文件、事件发送、协作停止 |
| 数据与留痕层 | `runs/<id>/`、`docs/` | 数据、日志、元数据、哈希、QC 报告 |

一次实验的生命周期如图 2 所示：创建项目 → 建立并验证配置 → 生成条件文件 → 生成脚本 → 静态与逻辑检查 → 运行前准备 → smoke test → 用户授权后正式运行 → 数据/事件检查 → QC 与 BIDS 风格导出。前六步是纯静态或文件操作；只有 smoke test 与正式运行会打开窗口并写行为数据。正式运行必须有 `authorized=true`，这不是一个可以默认打开的技术参数，而是把“研究者确认”编码进接口的边界。

![图 2 推荐的实验生命周期](docs/figures/workflow.png)

### 2.2 核心设计原则

**第一，受控执行而非代码生成。** 生成的程序来自固定 Jinja2 模板，模板包含窗口、时钟、刺激、事件、响应、数据写入、异常清理和停止检查等经过审查的片段；配置只提供参数，不提供代码。系统不暴露 `exec`、`eval`、shell 或任意文件写入接口。这样做的代价是范式覆盖面有限：新范式需要在模板中增加分支并经过测试，而不能由模型在运行时临时创造。收益是能力边界可审计，且模型无法通过“写一段代码”绕过安全校验。

**第二，Local-first 与子进程隔离。** 实验刺激呈现与反应采集在本地 PsychoPy 中完成，不依赖云端模型；MCP 服务器也不执行实验主循环。`psychopy_start_experiment` 使用 `subprocess.Popen` 启动子进程，记录 PID、启动时间、命令、日志路径与运行目录；子进程崩溃不会拖垮 MCP 服务。停止时先写 `stop.request`，等待子进程协作退出；只有 `force=true` 才终止或 kill，且终止前会核对 PID 的命令行是否确实指向本项目的脚本。

**第三，可复现优先。** 每次运行保存配置、条件文件、脚本、事件映射的 SHA-256，记录 Python/PsychoPy/平台版本、随机种子、运行参数与日志。条件文件是试次顺序的唯一来源，运行时不重新随机化；随机化在生成条件文件时一次性完成并记录 seed。这一选择牺牲了“运行时再随机”的灵活性，换取了“设计文件与实际执行一致”的可审计性。

**第四，软件时间与物理时间分离。** 视觉事件通过 `win.callOnFlip` 写入，标记与同一次屏幕刷新关联；听觉事件在 `sound.play()` 后写入，并记录软件时间。但 PsychoPy 的 flip 时间与播放调用时间都不是物理刺激起始时间（Peirce et al., 2019; Bridges et al., 2020）。系统在 `interpretation_limits`、事件日志字段、QC 报告与 BIDS sidecar 中反复标注这一点：`onset_source` 为 `psychopy_software_clock`，`hardware_verified` 为 `false`，硬件时序检查为 `not_verified`。缺少独立验证时，QC 总体状态至少为 WARNING。

**第五，事件语义由研究者确认。** 事件码是物流信息，不是条件定义。系统可以检查事件码唯一、范围合法、与配置一致、日志中无缺失/重复/乱序，但不能替研究者确认“代码 1 代表标准刺激”。因此事件映射与 BIDS 导出都保留语义确认与来源标注，避免把“程序跑通”误读为“事件语义正确”。

### 2.3 工具与五类实验范式

31 个工具按阶段分为八组（表 2）。工具数量不是目标；每个工具都有明确的参数模式、返回结构、错误码与解释边界。所有工具返回统一信封：`success` 只表示操作完成，`warnings` 记录需要研究者注意但不阻断的情况，`errors` 以 `code`/`message`/`hint` 给出可操作诊断，`artifacts` 列出路径、类型、字节数与 SHA-256，`provenance` 记录版本与平台，`runtime` 记录耗时与运行目录，`interpretation_limits` 固定提示解释边界。

**表 2 工具分组**

| 组 | 工具数 | 代表工具 | 作用 |
|---|---:|---|---|
| 项目管理 | 3 | `create_experiment_project`、`get_experiment_project`、`list_experiment_projects` | 创建、读取、发现项目 |
| 环境与配置 | 5 | `get_psychopy_environment`、`create_experiment_config`、`validate_experiment_config`、`generate_condition_file`、`generate_stimulus_manifest` | 环境报告、配置、条件、刺激清单 |
| 生成与检查 | 4 | `generate_psychopy_script`、`validate_psychopy_script`、`inspect_experiment_logic`、`generate_experiment_documentation` | 模板生成、静态/逻辑检查、文档 |
| 事件管理 | 6 | `create_event_mapping`、`validate_event_mapping`、`configure_event_output`、`send_event`、`validate_event_log`、`export_bids_events` | 事件映射、输出配置、日志核验、BIDS 风格导出 |
| 运行管理 | 5 | `prepare_experiment_run`、`start_experiment`、`get_experiment_status`、`stop_experiment`、`get_experiment_log` | 运行前准备、子进程、状态、停止、日志 |
| 数据与 QC | 5 | `inspect_experiment_data`、`generate_experiment_qc_report`、`run_experiment_preflight_test`、`run_experiment_smoke_test`、`compare_experiment_spec_and_output` | 数据检查、QC、preflight、smoke、对照 |
| 协议知识层 | 3 | `method_catalog`、`protocol_claims`、`method_preflight` | 方法配置、声明、门控 |
| 合计 | 31 | | |

五类范式共享同一运行时骨架，差异由配置驱动（表 3）。听觉 oddball 自动生成带 5 ms 斜坡的 16-bit WAV 标准/偏差音；视觉 oddball 支持圆、方、三角、十字、菱形与矩形；Stroop 在条件文件中记录文字、墨水颜色、RGB 与正确键；Go/No-Go 记录 Go/No-Go 条件与抑制要求；N-back 生成固定序列并标记 target/nontarget。每个范式都有独立示例项目，包含配置、条件、事件映射、刺激清单、生成脚本与说明文档。

**表 3 五类实验范式**

| 范式 | 关键参数 | 默认事件 | 默认反应规则 |
|---|---|---|---|
| Auditory Oddball | 标准/偏差频率、概率、时长、ISI | STD_ONSET, DEV_ONSET, RESPONSE, BLOCK_START/END | 偏差音按空格 |
| Visual Oddball | 形状、颜色、大小、概率 | 同上 | 偏差刺激按空格 |
| Stroop | 颜色、文字、RGB、一致概率 | CONGRUENT_ONSET, INCONGRUENT_ONSET, RESPONSE, BLOCK_START/END | 按墨水颜色 r/g/b/y |
| Go/No-Go | Go/No-Go 概率、形状、反应窗 | GO_ONSET, NOGO_ONSET, RESPONSE, BLOCK_START/END | Go 按空格，No-Go 抑制 |
| N-back | n 层级、字母池、匹配概率 | TARGET_ONSET, NONTARGET_ONSET, RESPONSE, BLOCK_START/END | target 按空格 |

### 2.4 固定模板生成与静态验证

程序生成是本系统最重要的工程环节。系统采用“结构化配置 + 固定模板 + 受约束参数填充”：`generation_service.py` 读取已通过校验的 `experiment.yaml`、`conditions.csv` 与 `event_output.yaml`，把配置以 Python 字面量形式嵌入模板，渲染出独立的 `scripts/experiment.py`。模板包含以下固定结构：导入与命令行参数、读取条件文件、初始化日志与状态文件、创建窗口、初始化刺激/音频、逐试次呈现、flip 回调事件、响应采集、增量写入 `trials.csv`/`events.tsv`/`responses.tsv`、block 起止事件、停止请求检查、异常处理、`finally` 清理与 `win.close()`。

生成后的脚本再由 `validate_psychopy_script` 做静态检查（表 4）。AST 检查语法；pyflakes 检查未定义名（并单独列出非致命警告）；危险调用检查拒绝 `exec`、`eval`、`os.system`、`subprocess.*`、`pickle.loads` 等；关键 API 检查要求窗口、时钟、`waitKeys`、事件/试次/反应文件、窗口关闭与 `finally` 存在；嵌入配置检查用 `ast.literal_eval` 解析脚本中的 `CONFIG`，并与 `experiment.yaml` 的范式、block 数、试次数和事件映射逐项比对；听觉范式还检查 tone 文件是否存在。`inspect_experiment_logic` 进一步检查条件覆盖、事件名映射、响应试次的正确键、无限循环、异常清理、响应日志与数据覆盖保护。

**表 4 生成脚本的静态与逻辑检查**

| 检查 | 方法 | 失败后果 |
|---|---|---|
| 语法 | `ast.parse` | 拒绝运行 |
| 未定义名 | pyflakes | 拒绝运行 |
| 危险调用 | AST 调用名 | 拒绝运行 |
| 关键 API | 源码标记 | 拒绝运行 |
| 嵌入配置一致 | `ast.literal_eval` + 配置比对 | 拒绝运行 |
| 事件码唯一 | 配置与脚本 | 拒绝运行 |
| 刺激文件存在 | 文件系统 + SHA-256 | 拒绝运行 |
| 逻辑覆盖 | 条件/事件/响应/循环/清理 | FAIL 或 WARNING |

静态检查通过不等于实验设计正确。它不能判断条件是否回答了研究问题，不能发现“所有试次都用了同一刺激”这类语义错误，也不能证明时序。因此系统把静态检查、smoke test 与真实运行分开，并在返回体中保留 `interpretation_limits`。

### 2.5 事件协议与运行安全

事件层以一份 `event_mapping.yaml` 为唯一来源。事件名与事件码必须唯一，码值限制在 0–255；映射必须与 `experiment.yaml` 的 `events` 一致；每个范式有必需事件。生成脚本只引用嵌入的 `EVENT_OUTPUT` 与 `CONFIG["events"]`，不在不同模块中硬编码。视觉事件在 `win.callOnFlip` 回调中写入；听觉事件在播放调用后写入；block 起止与 RESPONSE 事件分别记录。`events.tsv` 的字段包括事件名、码、试次、block、条件、计划时间、软件时间戳、onset 时间、帧、输出方法与输出状态；RESPONSE 的 `extra` 保存 key、RT 与正确性。

事件输出支持四种适配器：文件（始终可用）、LSL（需 `pylsl`）、串口（需 `pyserial`）、并口（需 `psychopy.parallel`）。`configure_event_output` 只写配置并返回 `capability_available` 与 `hardware_verified=false`；`send_event` 默认 dry-run，非 dry-run 硬件发送还要求 `confirm_hardware=true`。这是刻意的：MCP 可以配置和测试接口，但实时事件发送必须发生在本地实验程序的执行路径中，不能由远程模型在实验进行时临时调用。LSL push 时间、串口写入时间与并口脉宽都不是放大器时钟；没有外部验证时，系统只声称“已发送”，不声称“已接收”或“已同步”。

运行安全由子进程与状态机保证。`prepare_experiment_run` 做静态检查并写 `run_spec.json`，不执行任何试次；`start_experiment` 要求 `authorized=true`，拒绝覆盖已有 `trials.csv`，记录 PID/命令/启动时间/日志路径；子进程在每个试次开始检查 `stop.request`，实现协作停止；`stop_experiment` 在进程未退出时先 terminate，只有 `force=true` 才 kill，并在终止前核对 PID 的命令行是否包含本项目脚本，避免误杀系统进程。`get_experiment_status` 用 `psutil` 检查 PID 是否存活；若控制器认为在运行但进程已消失，返回 `exited_without_final_state` 并提示查看日志。

### 2.6 协议知识层与门控

自然语言驱动实验的核心风险不是“生成不出来”，而是“生成得看起来对”。模型倾向于顺着用户的描述快速给出参数，跳过必要的前提核查：在没有确认事件语义时配置 trigger，在没有验证音频设备时启动听觉实验，在已有数据上覆盖运行，或把“软件时间”说成“硬件时间”。PsychoPy-MCP 因此引入一个轻量但可执行的知识层：26 条版本化协议声明（`claims.json`）与 12 个方法配置（`methods.json`），覆盖时序、随机化、事件、数据、QC、运行、BIDS 与生成八类主题。每条声明包含编号、正文、风险和来源定位；每个方法配置声明参数、检查项、引用声明与是否可执行。

`psychopy_method_preflight` 对 8 类动作做 dry-run：`create_config`、`generate_conditions`、`generate_script`、`validate_script`、`start_run`、`event_output`、`qc`、`export_bids`。门控项状态为 `pass`、`advisory` 或 `blocked`；阻断时不执行任何动作，返回 `GATE_BLOCKED`。如果研究者明确要求继续，必须提供不少于 20 个字符的理由；理由、阻断项与时间写入 `docs/method_preflight_<action>.json`。覆盖不是跳过检查：它把“我知道有风险但仍决定继续”变成一条有理由、可核查的记录。若本来没有阻断项，覆盖不生效，避免把“本来没问题”记录成“人工放行”。

### 2.7 数据与质量控制

每次运行形成独立目录，包含 `run_spec.json`、`controller.json`、`run_state.json`、`events.tsv`、`responses.tsv`、`trials.csv`、`experiment.log`、`run_metadata.json` 以及检查/QC 产物。`inspect_experiment_data` 检查文件存在与可读、必填列、重复试次、条件分布、响应完整性、正确率、RT 分布与异常值、事件输出错误、软件 onset 偏差。`validate_event_log` 比较预期确定性事件与实际事件，检查未知事件、错误代码、重复、顺序与时间戳单调性；响应遗漏被标记为行为遗漏，不当作 trigger 缺失。`compare_experiment_spec_and_output` 比较设计试次数、条件计数、事件计数、事件顺序、刺激时长与 ISI 范围。

`generate_experiment_qc_report` 生成 Markdown 与 JSON。总体状态规则为：存在 FAIL 则为 FAIL；否则只要存在 WARNING 或 `not_verified` 则为 WARNING；只有全部通过才为 PASS。由于系统不进行独立硬件时序测量，QC 报告中的 `timing.hardware` 与 `frames.drop` 固定为 `not_verified`，因此当前版本的 QC 总体通常为 WARNING。这不是缺陷，而是设计选择：把“缺少硬件验证”标为通过，才是对读者的误导。报告同时列出 `checks_not_performed`（光电二极管/麦克风测量、外部触发延迟、放大器时钟对齐、神经数据质量、被试依从性），并写入文件 SHA-256。

`export_bids_events` 生成 BIDS 风格的 `sub-<id>_task-<task>_events.tsv/.json`。`onset` 以实验开始为原点、单位秒；sidecar 明确写入 `TimeSource: "PsychoPy software clock (not hardware verified)"`、`hardware_verified: false` 与 `BIDSCompliance: "Partial"`。这不是完整 BIDS 数据集，也不把软件 onset 当作采集端事件时间。只有在完成时钟对齐与逐事件对应验证后，才能把该值用于 EEG/MEG/fNIRS 的 event-locked 分析。

### 2.8 测试与验证

验证分五个层次（表 5）。第一，单元/集成测试：32 项 pytest 覆盖项目创建与路径拒绝、五范式配置与验证、条件平衡与可复现性、脚本生成与静态/逻辑检查、危险调用与未定义名拒绝、事件映射、运行准备与授权门控、合成数据的 QC 与 BIDS 导出，以及一个真实子进程 smoke test。第二，静态质量：`ruff check src tests` 无告警。第三，五范式 smoke test：每个范式都在虚拟被试、缩短时序、无音频的条件下完成完整软件流程；事件核验与设计-输出对照均为 PASS。第四，协议级验证：用官方 MCP Python 客户端经 stdio 连接服务器，完成 `initialize`、`tools/list`（31 个工具）与 `tools/call`。第五，端到端案例：听觉 oddball 的实际运行指标（见 3.4 节）。

**表 5 测试与验证结果**

| 层次 | 覆盖内容 | 结果 |
|---|---|---|
| pytest | 项目/配置/条件/生成/验证/事件/运行/QC/协议/五范式 | 32/32 通过 |
| Ruff | `src` 与 `tests` | 无告警 |
| 五范式 smoke | 虚拟被试、缩短时序、无音频 | 5/5 完成；事件 PASS、对照 PASS、QC WARNING |
| 协议级 | 官方 MCP 客户端：initialize、tools/list、tools/call | 通过；31 个工具可见 |
| 听觉 oddball 端到端 | 20 试次、28 事件、4 反应 | 事件 PASS、对照 PASS、QC WARNING |

需要明确测试的边界。32 项测试不意味着 31 个工具各自都有独立测试，也不意味着所有错误分支都被覆盖；它证明的是核心流程、关键安全边界与五个范式能够协同工作。五范式 smoke test 使用虚拟被试与缩短时序，不是真实实验；它证明软件流程可运行，不证明物理时序、音频起始或外部设备接收。协议级验证证明客户端能看到并调用工具，不证明每个工具的输出在科学上正确。

### 2.9 与 EEGLAB-MCP、MNE-MCP 的协同

PsychoPy-MCP 不应成为孤立工具，而应作为“实验—采集—分析”链条的起点。与 EEGLAB-MCP（Wei, 2026）和 MNE-MCP（Xue et al., 2026）的分工可以概括为：PsychoPy-MCP 负责实验设计、刺激呈现、反应记录与事件管理；MNE-MCP 负责 EEG/MEG 数据读取、预处理与 ERF/ERP 分析；EEGLAB-MCP 负责 MATLAB/EEGLAB 侧的脑电分析。三者通过统一的事件映射、运行目录与元数据衔接：PsychoPy-MCP 导出的 `events.tsv`/BIDS 风格文件提供事件码与软件 onset；采集系统提供放大器时间；分析侧在确认时钟关系后进行 epoching。需要强调的是，PsychoPy 的软件 onset 不能直接作为采集端事件时间；跨系统衔接的前提是事件对应与时钟对齐验证，而不是文件格式兼容。

## 3 使用建议

### 3.1 系统要求与安装

本系统在 Windows 11 专业版（10.0.22621）、Python 3.10.11、PsychoPy 2025.1.1、MCP Python SDK 1.30.0 上完成实测。PsychoPy 对 Python、图形后端和依赖版本有约束，因此安装应使用 PsychoPy 自带 Python 创建的独立虚拟环境，或直接使用已验证的 PsychoPy 环境；不要为了安装 MCP 而升级或替换现有 PsychoPy 环境。推荐：

```bash
D:\PsychoPy2025\python.exe -m venv --system-site-packages .venv
.venv\Scripts\python.exe -m pip install -e .
```

配置集中在 `config/default.yaml`，至少确认三项：允许读取/创建项目的根目录、输出根目录，以及 `runtime.psychopy_python`。若服务器与 PsychoPy 不在同一解释器，必须把后者指向 PsychoPy 的 Python。MCP 客户端只需登记一条服务器条目，指定解释器、模块入口（`-m psychopy_mcp.server`）与配置文件路径。启动后先调用 `psychopy_get_psychopy_environment`，确认 Python/PsychoPy 版本与核心模块可导入；环境问题越早暴露，后续运行的可信度越高。

### 3.2 典型工作流

推荐按图 2 的顺序使用工具。设计阶段先创建项目与配置，再生成条件文件与刺激清单；生成阶段渲染固定模板并做静态/逻辑检查；运行前先 `prepare_experiment_run`、`run_experiment_preflight_test` 与 `run_experiment_smoke_test`；确认参数、被试信息、刺激、事件映射与物理环境后，由用户明确授权，再调用 `start_experiment(authorized=true)`；运行中通过状态与日志监控；结束后检查数据、事件、设计与输出的一致性，生成 QC 报告，必要时导出 BIDS 风格事件。多步操作优先使用服务器提供的固定工具与 preflight，而不是让模型临时拼接代码。

### 3.3 自然语言交互示例

表 6 展示一段典型对话（为聚焦交互逻辑，返回内容经过精简；数值为示例性说明）。需要强调：事件语义与正式运行授权必须由研究者确认；smoke test 不是真实实验。

**表 6 自然语言交互示例：听觉 oddball**

| 角色 | 内容 |
|---|---|
| 用户 | 我要做一个听觉 oddball：500 Hz 标准音 80%，1500 Hz 偏差音 20%，100 ms，ISI 800–1000 ms，偏差音按空格。两个 block，每个 10 试次。 |
| 智能体 | 先检查环境，再创建项目与配置。 |
| 智能体 | [调用] `psychopy_get_psychopy_environment` → Python 3.10.11、PsychoPy 2025.1.1，核心模块可导入 |
| 智能体 | [调用] `psychopy_create_experiment_project` → 项目结构创建 |
| 智能体 | [调用] `psychopy_create_experiment_config` → 配置与事件映射写入；验证 PASS |
| 智能体 | [调用] `psychopy_generate_condition_file` → 20 试次，16 标准/4 偏差 |
| 智能体 | [调用] `psychopy_generate_stimulus_manifest` → 两个 tone WAV，含 SHA-256 |
| 智能体 | [调用] `psychopy_generate_psychopy_script` + `validate_psychopy_script` + `inspect_experiment_logic` → 静态检查 PASS |
| 用户 | 先跑一个自动测试。 |
| 智能体 | [调用] `psychopy_prepare_experiment_run` + `psychopy_run_experiment_smoke_test` → 虚拟被试完成 20 试次；事件 PASS、对照 PASS、QC WARNING（硬件时序未验证） |
| 用户 | 参数确认，被试已就位，可以正式运行。 |
| 智能体 | [调用] `psychopy_start_experiment(authorized=true)` → 子进程 PID 与运行目录；随后轮询状态 |
| 智能体 | 运行结束后检查数据与事件，生成 QC；明确软件时间与硬件时间边界。 |

### 3.4 听觉 oddball 端到端案例

为在真实软件流程上展示能力，本节报告一次由 smoke test 驱动、在虚拟被试与缩短时序下完成的听觉 oddball 运行。配置为 500 Hz 标准音、1500 Hz 偏差音、80%/20%、2 个 block × 10 试次，标准/偏差事件独立编码。运行结果：20 个试次（16 标准、4 偏差），28 个事件（16 STD_ONSET、4 DEV_ONSET、2 BLOCK_START、2 BLOCK_END、4 RESPONSE），4 次反应；事件核验 PASS，设计-输出对照 PASS；数据检查 WARNING、QC WARNING，原因是 `timing.hardware` 与 `frames.drop` 为 `not_verified`。软件时钟下计划 onset 与实际 onset 的平均绝对误差为 1.6 ms、最大 2.7 ms；该数值只说明软件调度在本次 smoke 运行中的一致性，**不是**物理刺激呈现精度，也不能外推到真实实验或硬件设备。

这一案例的边界必须说清楚。第一，虚拟被试的 4 次反应是程序模拟的，不是人类行为；准确率 1.0 没有科学意义。第二，缩短时序（刺激 30 ms、ISI 30 ms、反应窗 100 ms）只用于快速验证，真实实验应使用配置中的 100 ms/800–1000 ms/1200 ms。第三，软件 onset 误差不包含显示器刷新、音频起始、操作系统调度或外部设备延迟；真实 EEG/MEG/fNIRS 实验必须用光电二极管、麦克风回环、硬件 trigger 监测或放大器事件日志独立验证。第四，该案例只验证了一个范式在一台 Windows 机器上的软件链路，不代表所有范式、所有平台或所有设备。

## 4 结论与局限

本文介绍了 PsychoPy-MCP：一个把 PsychoPy 实验设计、条件生成、固定模板程序生成、静态/逻辑检查、事件管理、子进程运行、行为数据检查与 QC 封装为 31 个结构化工具的本地优先 MCP 服务器。它面向的是心理学实验中一个具体而普遍的困境：图形界面易用但难以留痕，手写脚本可留痕但门槛较高，而让模型直接写并执行实验代码又不可接受。系统的回答是把能力边界固定下来：五类范式、固定模板、结构化配置、路径白名单、无任意代码执行；把过程记录下来：配置、条件、脚本、事件映射、刺激清单、运行元数据、日志与哈希；把结果与结论分开：`success` 只说明操作完成，`interpretation_limits`、QC 的 `not_verified` 与未检查项清单提醒使用者不要越界解读。

本研究的局限同样需要明确。第一，验证集中在一台 Windows 机器、Python 3.10.11 与 PsychoPy 2025.1.1；其他平台、PsychoPy 版本或图形后端可能表现不同。第二，没有完成真实被试实验，也没有完成光电二极管、麦克风、LSL 接收端、串口/并口设备或放大器时钟的端到端验证；因此本文不主张任何毫秒级同步结论。第三，事件适配器的“可导入”不等于“可用”，硬件发送与接收均未在本机验证。第四，固定模板提高了可审计性，但限制了范式覆盖面；复杂自适应实验、在线实验、Builder 工程文件与完整 BIDS 数据集尚未支持。第五，32 项测试覆盖核心流程与关键边界，但不是每个工具、每个错误分支都有独立测试；测试通过不等于科学设计正确。第六，QC 是行为日志层面的检查，不检查 EEG/MEG/fNIRS 信号质量、被试依从性或实验设计效度；当硬件时序未验证时，总体状态至少为 WARNING。第七，条件文件固定顺序带来可复现性，但也意味着运行前若要改变随机顺序，必须重新生成条件文件并重新检查。

未来工作有四个方向。其一是设备验证：把光电二极管/麦克风回环、LSL 接收端、串口/并口回环与放大器时钟对齐纳入可重复的验证脚本，并把验证结果写入运行元数据。其二是范式与生成能力：在保持固定模板的前提下增加更多范式、自适应流程、反馈与多阶段设计，并为每个新增分支配套正常、边界与异常测试。其三是标准与互操作：完善 BIDS/EEG-BIDS 导出、与 MNE-MCP/EEGLAB-MCP 的事件交接口径，以及在报告中统一记录时间来源与验证状态。其四是部署与审阅：在 local-first 前提下提供容器化/团队审阅选项，并把协议知识层以 MCP Resources 形式发布，使同一份声明既能被工具读取，也能被人审阅。回到最初的问题：智能体应当以何种方式介入心理学实验？本文的立场是，它应当介入“编排、生成与记录”，而不应代替研究者做“被试安全、事件语义与科学判断”。把可执行能力限定在经审查的模板内，把每一步参数与产物固定下来，把硬件与时序的验证责任明确交还给研究者——这三件事做到了，自然语言才真正降低了门槛，而不是把门槛挪到了看不见的地方。

## 数据与代码可用性

本文描述的 PsychoPy-MCP 当前版本为 0.1.0。代码与示例存放于作者的 GitHub 仓库 `weichuguang/psychopy-mcp`，当前为公开仓库（https://github.com/weichuguang/psychopy-mcp），采用 MIT 许可。仓库包含：Python 服务端源码（31 个工具、配置/条件/生成/验证/事件/运行/QC 服务、协议知识 JSON）；五个示例项目；32 项 pytest 测试；协议级验证脚本说明；以及本预印本 Markdown 版本。本文报告的全部数值来自工具的真实返回值与测试输出；smoke test 使用虚拟被试与缩短时序，不包含任何可识别的个人数据。真实被试实验与外部硬件时序验证尚未完成，相关结论不在本文范围内。

## 利益冲突声明

作者声明不存在利益冲突。

## 参考文献

Anthropic. (2024). *Model Context Protocol: An open standard for connecting AI assistants to data systems.* https://modelcontextprotocol.io

Bridges, D., Pitiot, A., MacAskill, M. R., & Peirce, J. W. (2020). The timing mega-study: Comparing a range of experiment generators, both lab-based and online. *PeerJ, 8*, e9414. https://doi.org/10.7717/peerj.9414

Delorme, A., & Makeig, S. (2004). EEGLAB: An open source toolbox for analysis of single-trial EEG dynamics including independent component analysis. *Journal of Neuroscience Methods, 134*(1), 9–21. https://doi.org/10.1016/j.jneumeth.2003.10.009

Gorgolewski, K. J., Auer, T., Calhoun, V. D., Craddock, R. C., Das, S., Duff, E. P., Flandin, G., Ghosh, S. S., Glatard, T., Halchenko, Y. O., Handwerker, D. A., Hanke, M., Keator, D., Li, X., Michael, Z., Maumet, C., Nichols, B. N., Nichols, T. E., Pellman, J., … Poldrack, R. A. (2016). The brain imaging data structure, a format for organizing and describing outputs of neuroimaging experiments. *Scientific Data, 3*, 160044. https://doi.org/10.1038/sdata.2016.44

Gramfort, A., Luessi, M., Larson, E., Engemann, D. A., Strohmeier, D., Brodbeck, C., Goj, R., Jas, M., Brooks, T., Parkkonen, L., & Hämäläinen, M. (2013). MEG and EEG data analysis with MNE-Python. *Frontiers in Neuroscience, 7*, 267. https://doi.org/10.3389/fnins.2013.00267

Hong, S., Lin, Y., Liu, B., Liu, B., Wu, B., Zhang, C., Wei, C., Li, D., Chen, J., Zhang, J., Wang, J., Zhang, L., Zhang, L., Yang, M., Zhuge, M., Guo, T., Zhou, T., Tao, W., Tang, X., … Wu, C. (2024). *Data Interpreter: An LLM agent for data science* (arXiv:2402.18679). arXiv. https://doi.org/10.48550/arXiv.2402.18679

Kirchner, W. K. (1958). Age differences in short-term retention of rapidly changing information. *Journal of Experimental Psychology, 55*(4), 352–358. https://doi.org/10.1037/h0043688

Kriegeskorte, N., Simmons, W. K., Bellgowan, P. S. F., & Baker, C. I. (2009). Circular analysis in systems neuroscience: The dangers of double dipping. *Nature Neuroscience, 12*(5), 535–540. https://doi.org/10.1038/nn.2303

Lazic, S. E. (2010). The problem of pseudoreplication in neuroscientific studies: Is it affecting your analysis? *BMC Neuroscience, 11*, 5. https://doi.org/10.1186/1471-2202-11-5

Lowin, J. (2024). *FastMCP: A fast, Pythonic way to build MCP servers and clients.* GitHub. https://github.com/jlowin/fastmcp

MacLeod, C. M. (1991). Half a century of research on the Stroop effect: An integrative review. *Psychological Bulletin, 109*(2), 163–203. https://doi.org/10.1037/0033-2909.109.2.163

Peirce, J. W. (2007). PsychoPy—Psychophysics software in Python. *Journal of Neuroscience Methods, 162*(1–2), 8–13. https://doi.org/10.1016/j.jneumeth.2006.11.017

Peirce, J., Gray, J. R., Simpson, S., MacAskill, M., Höchenberger, R., Sogo, H., Kastman, E., & Lindeløv, J. K. (2019). PsychoPy2: Experiments in behavior made easy. *Behavior Research Methods, 51*(1), 195–203. https://doi.org/10.3758/s13428-018-01193-y

Pernet, C. R., Appelhoff, S., Gorgolewski, K. J., Flandin, G., Phillips, C., Delorme, A., & Oostenveld, R. (2019). EEG-BIDS, an extension to the brain imaging data structure for electroencephalography. *Scientific Data, 6*, 103. https://doi.org/10.1038/s41597-019-0104-8

Polich, J. (2007). Updating P300: An integrative theory of P3a and P3b. *Clinical Neurophysiology, 118*(10), 2128–2148. https://doi.org/10.1016/j.clinph.2007.04.019

Stroop, J. R. (1935). Studies of interference in serial verbal reactions. *Journal of Experimental Psychology, 18*(6), 643–662. https://doi.org/10.1037/h0054651

Wei, C. (2026). *EEGLAB-MCP: An automated MATLAB/EEGLAB EEG analysis system for MCP-compatible AI agents* [Preprint]. ChinaXiv.

Xue, J., Wei, C., & Zhu, T. (2026). *MNE-MCP: An automated neurophysiological analysis system for MCP-compatible AI coding assistants* [Preprint]. ChinaXiv. https://chinaxiv.org/abs/202606.00065
