# Task Log

## TASK-0454 / 原物化发布前身份锚点与显式只读对账 / 2026-10-30

- 解除原link成功但回复丢失后的身份恢复缺口：共享固定目录发布新增可选同步on_staged，刷盘后/独占link前观察准确暂存名和不可变身份，回调后复核；ops on_prepared保存原完整request/归档/collection/artifact/目录/暂存身份及实际admission，完成后重验当前ticket、应用guard和目录再发布。无参数原v1行为保持。
- 新显式reconcile仅读原历史/归档/文件，要求原prepared与同一目录/dev/inode/mode/size/mtime/hash、单链接普通文件，形成完整prepared+v1 receipt对账记录；reader绑定完整首次观察，后续变化拒绝。无新ticket、写、清理或自动采用同字节新inode；残留暂存硬链接拒绝，保留准确名供未来独立写权限清理。调用者保管可信prepared/composite；不是issuer认证、恶意owner隔离或跨源/断电事务。
- TEST-1056：稳定源码1089通过、48新增；四文件Ruff/格式/内存编译及仓库契约通过。原RED缺入口1、initial107/expanded153通过保留；两处测试import排序提示已修，未放松产品检查。OSS-0454复用原publisher/归档/授权/v1 reader与PSF/MIT组件，无新依赖/vendor/legacy。14文件精确提交清洁收据外置TASK-0454/receipt.json，不推送。
- candidate/engineering_validation_only不晋升；当前core/ops API已闭合明确准备的回复丢失恢复，MCP锚点持久/权限发行及标签组合、残留暂存的独立权限清理、真实后端/共享运营/科学生产与原全面审查继续。无真实计算训练/runner/服务/SSH/SLURM/远端/安装/MCP同步/全局/hooks/子agent/用户数据/根.chem-compute；缓存/临时/证据外置，整体goal active。

## TASK-0453 / 外部收集文件显式读取范围贯通能量与标签接续 / 2026-10-30

- 实际断点为原归档/物化允许项目外evidence，后续收集文件路径仍限project。十个现日常工具增加可选当前顶层collected_read_root，复用core证据目录准入和路径检查，仅允许收集output_directory与四/七文件；全部收集路径先核再恢复payload，不扩大CSV/pool/queue/publication/model/prediction或写权限。省略时保持原project-local和无环境根行为。
- 当前范围必须在每次prepare/materialize/replay显式声明，receipt/manifest/历史preparation与nested feedback不能授权；原物化恢复、标签和下一轮preparation identity绑定规范scope，科学source摘要不混读取权限，原v1持久schema不改。两日常模式从最初外部原证据的同一候选两状态，走原归档/物化/能量绑定、独立合成review、五行标签冻结/双组列到下一轮准备，新源码进程有当前scope完整重放、缺省拒绝；只明确新labels目录变化，evidence与执行器计数保持。
- TEST-1055：稳定源码直接相关312 passed、31新增；九文件Ruff/格式/内存编译及仓库契约通过。非法当前范围、链接/越界/来源漂移、CSV/queue/destination逃逸、历史scope篡改及嵌套scope拒绝；最近0450-0452精确源码/提交摘要与专项XML复核。RED预期缺schema失败1，energy-initial通过2、external-initial通过2、scope-green通过101；后补新进程/范围和INCAR漂移断言由最终完整运行覆盖，没有把中间初验当最终证据。
- OSS-0453复用现core guard、原领域/来源/队列/标签链和已装PSF/MIT组件，无新依赖/vendor/legacy/科学默认；08/接口/能力边界同步。18文件精确本地提交及清洁收据外置TASK-0453/receipt.json，不推送。仅candidate/engineering_validation_only，不晋升、不宣称全core/真实后端/科学或生产可用；未知写显式对账、共享运营、真实后端与原全面审查继续，整体goal active。缓存/临时/记录全外置，复用现runner/static/task-closeout，不新建流程框架，无真实计算训练/runner/SSH/SLURM/服务/远端/安装/MCP同步/全局/hooks/子agent/用户数据/根.chem-compute。

## TASK-0452 / 原物化回执接入已发布状态能量准备 / 2026-10-30

- 新日常仅读入口从原completed/inspection/runtime/首次collection和七份明确archive/materialization pins恢复原能量来源，推导原完整bundle、run/state/structure/method/atom及文件映射，复用原published输入绑定，返回前重验原来源和同目录本地身份；调用者只明确能量种类、参考态和修正，不自动review或另填运行/产物身份。
- 两状态均走原持久候选队列、合成执行器、原清单/字节归档/物化；最初即冻结电化学base并保留预测/评估来源，经显式独立合成review接已有标签准备/物化、五行冻结及下一轮训练准备，双组列保留。只允许预定新labels目录变化，无额外执行器/queue变更。新进程无当前权限或环境写根仅读恢复，篡改、混回执、不同目录、预算、来源与文件身份漂移拒绝。
- TEST-1054：稳定源码直接相关150 passed、14新增；五文件Ruff/格式/内存编译及仓库契约通过；最近0449-0451按已提交六Python摘要和193专项已通过XML复核，原七文件两模式本轮重验。不重跑全core/相邻引擎/真实服务。原RED及测试断言/电化学fixture特征、目标、服务路由和方法参考政策失败保留；均修正测试设置，未放松产品门。
- OSS-0452复用原组件与已装PSF/MIT依赖，无新依赖/vendor/legacy/科学默认；08/接口/能力边界同步，精确14文件本地提交及清洁收据外置TASK-0452/receipt.json，不推送。candidate/engineering_validation_only不晋升；结果文件维持project-local且原external evidence范围，非跨源事务/issuer认证/整库回滚保护。未知写显式对账、真实后端/共享运营与科学生产及原全面审查仍开放，整体goal active。无真实计算/训练/runner/SSH/SLURM/服务/远端/安装/MCP同步/全局/hooks/子agent/用户数据/根.chem-compute。临时和验证外置；误写的四个自有Ruff缓存已保留迁出，原缓存不动，见hygiene.json；复用现task-closeout脚本。

## TASK-0451 / 原归档本地物化接入日常项目工具 / 2026-10-30

- 把原完整归档接日常单文件无覆盖落盘和仅读恢复；复用原completed/输入发布/首次collection恢复、project issuer、ops物化/历史reader、固定目录发布器及记录，独立当前local/materialize/vasp/原filename与固定profile权限，不借collect/archive权限。原本地权限投影提取共用helper，归档行为保持；原物化增加必要同步guard，在固定目录句柄内发布前后核原来源/归档pin/当前parent和票据，默认调用与v1持久schema不变。
- 明示既有外部输出/新attempt/store分离，严格整数单文件预算0..128MiB与当前storage双限制；禁止链接/已有目标/覆盖。意图、观察和最终回执无覆盖保存，失败保留实际可得准入/观察回执及可能发布状态；未知文件不采用或重发。历史过期后完整replay/inspector及新源码进程仅读，不续权/写文件/变更队列。七份原文件经源码归档/物化工具接原准备输入/能量绑定，完整原bundle保留，INCAR漂移拒绝。
- TEST-1053：稳定源码直接工具/原读取归档/固定目录及路由回归234 passed；ops非真实服务包970 passed、3集成项排除、两真实服务模块忽略；共1204 passed、79新增。六文件静态/格式/内存编译和仓库契约通过，精确16文件提交清洁收据外置TASK-0451/receipt.json。188通过/21导入错误的初始运行由边测边改导致，不能作干净基线；原RED、七文件fixture顺序和来源intent断言修正证据保留，不补造未产生的准入或观察回执。
- OSS-0451复用现组件及PSF/MIT已装依赖，无新依赖/vendor/legacy/科学默认；08/14/接口与能力工程边界同步。本项独立公共本地写边界不混真实执行；仅candidate/engineering_validation_only，不晋升。完整标签更新/冻结/下一轮组合、未知写显式对账、真实后端/共享运营/科学生产和原全面审查仍开放，整体goal active。无真实运行/训练/runner/SSH/SLURM/服务/远端/安装/MCP注册同步/全局/hooks/子agent/用户数据/根.chem-compute/推送。

## TASK-0450 / 原产物归档与恢复接入日常项目工具 / 2026-10-30

- 闭合ops已有归档而Codex日常工具无入口的断点：新增归档/仅读两工具，复用原完整completed来源、runner/归档/ArtifactStore及现记录范围组合；原issuer按独立当前local/archive/vasp/profile/原filename和descriptor派生精确票据，默认collect权限不扩大。原角色/ID/实际读取和逐写准入保留；原字节工具仅提取自动票据helper供复用，原59项回归保持。
- 外部独立新attempt持久保存pending/意图/回复/检查点；确认raw后当前权限续描述不重读远端，未知写不自动重发/采用。当前权限/来源前后重验，失败保存可得实际回执并屏蔽未校验异常内容；新检查点前失败保留原resume指针。完整恢复/重放与新源码进程仅读原库/对象/记录不变；原始payload单文件128MiB及累计raw+descriptor显式预算，记录/manifest开销除外，非硬资源隔离。
- TEST-1052：主回归529 passed，最后严格预算类型修正补充10 passed，共61新增独立用例；209基线、缺工具/预算类型RED、4修正初验及扩展/修正中间失败保留。浮点整值预算在发票前明确拒绝。四文件静态/编译与仓库契约通过；OSS-0450选择现发行器/存储/归档和已装stdlib/Pydantic/jsonschema，无新依赖/vendor/legacy或科学默认。14/接口/能力工程可用边界同步；精确提交清洁收据外置TASK-0450/receipt.json。本项公共归档权限边界独立，不混物化工具或真实执行；无真实运行/服务/远端/安装/同步/全局/hooks/子agent/用户数据/根.chem-compute/推送，仅candidate/engineering_validation_only。
- 下一项是将原安全本地物化接日常工具和独立当前项目写权限，再验队列完成→标签更新/下一轮组合。未知接受/写入显式对账、整库回滚/发行者/跨系统事务、共享运营、真实后端和科学生产及原全面审查继续；既有缺历史失败不补造，整体goal active。


## TASK-0449 / 原清单单产物字节接入日常项目工具 / 2026-10-30

- 闭合原ops有读取/归档/物化但Codex无原字节工具的缺口：新日常源码工具限原completed任务、首次完整collection及明示当前project/lease/外部runtime与摘要；复用原inspection/输入发布/queue/adapter/dispatcher/bottom来源，原issuer自动精确单文件ticket，原resolver提取共享接受检查并增加显式bytes分支，默认observe/manifest权限保持。读前后重验当前授权/来源，返回原artifact/collection和实际回执，保持原角色与ID。
- 本项单独公共读取及精确授权边界，不混归档/物化写权限。仅内存base64，严格0..8MiB逻辑响应预算，合法空文件可用零payload存储；缺历史/store/错误范围不补造/重收manifest/隐式修复，当前应用profile决定程序。内部ticket可能外部本地写，准确报告尝试与未知副作用，不广告只读/幂等。额外RED确认底层异常含未验证stdout/stderr；工具边界屏蔽内容且保留实际授权，原runner合同不变。
- TEST-1051：最终403 passed（XML 389.709s），59新case；159近三项基线、缺入口RED、56初验、46修正与15追加、错误消息RED及2项GREEN均外置；六个测试夹具/断言失败不抹去。覆盖原七文件/二进制/空/两日常模式、当前权限/预算/精确ticket、来源及输出漂移、错误/新源码进程恢复；原三库字节不变，原生命周期/项目权限/对账/路由和bytes/归档/物化直接回归通过。四文件静态/编译及仓库契约通过；不宣称全core、真实服务或安装器通过。
- OSS-0449选择现ToolSpec/router、project issuer/共享来源检查/原reader与已装stdlib/Pydantic/jsonschema/MCP；比较Paramiko/SFTP、fsspec/DVC及ASE/pymatgen，无新依赖/复制legacy/科学默认。14/接口登记同步；精确提交清洁收据外置TASK-0449/receipt.json。无真实运行/服务/远端/安装/MCP同步/全局/hooks/子agent/用户项目数据/根.chem-compute/推送，保持candidate/engineering_validation_only，整体goal active。
- 下一缺口是把原归档/安全物化接入显式日常工具及独立当前项目写权限，再验证队列完成→标签更新/下一轮组合。内存读取不完成持久结果落地，不承诺跨系统事务/硬内存隔离/发行者认证；未知接受/写入对账、真实后端、共享运营、科学生产及原全面审查继续，缺失历史不补造。

## TASK-0448 / 归档产物无覆盖本地物化与能量接续 / 2026-10-30

- 闭合原归档仅有bytes而本地能量入口需七文件的缺口：复用原完整归档读取/ArtifactStore/逐操作授权，新增独立本地物化权限和版本化回执；保留原清单、原artifact和CAS副本映射。核心共享发布工具新增固定目录句柄分支，逐层nofollow/相对fd读写、完整暂存/刷盘/硬链接独占发布、写后原hash/size/目录及文件身份核验；已有名字即使相同也不采纳，不扫描未知暂存或删最终产物。
- 原回执仅读恢复重验原归档/完整collection/历史写准入及本地身份，历史ticket过期不续权/补写；异常保留当前准入及可能已发布标记。合成七文件完整走原清单→归档→物化→原准备输入/能量绑定，原bundle/输入输出角色与ID保持；改INCAR后物化恢复和原能量恢复均拒绝。新源码进程凭可信JSON回执/原外部SQLite恢复，所有外部文件字节不变，无transport/store写调用。
- TEST-1050：最终运维非真实服务包+原发布/存储/能量直接回归1079 passed（XML 26.380s）/0失败错误跳过；3集成项排除、两真实PostgreSQL/Redis模块忽略；89新增（ops52/core37），4文件Ruff/格式/内存编译与仓库契约通过。160基线/2缺入口RED/18初验/89扩展/87专项；七文件夹具目录与命名空间两次失败记录保留。完整core未复跑：前轮0446已知两缺历史失败仍开放，且存在导入期连接真实服务及安装器检查；本轮按用户边界聚焦实际触及行为，不宣称全core通过。
- OSS-0448复用原工具及本机官方标准库/Pydantic，无新依赖/vendor/legacy或科学默认。docs/08及接口登记更新；命令、源许可摘要及精确提交清洁收据见/Users/yangz/Python/validation/chem-development-20261029/TASK-0448/receipt.json。仅外部合成文件/假executor；无真实计算训练/runner/SSH/SLURM/服务/远端/安装/MCP同步/全局/hooks/子agent/用户数据/根.chem-compute/推送，工程候选不晋升。
- 后续应把原字节归档/安全物化接入显式工具与项目权限组合，再验证队列完成后的标签更新/下一轮组合；未知接受或写入显式对账、共享运营、真实后端及科学/生产与原全面审查继续。单文件可见性非多文件/断电事务或恶意目录所有者隔离，后续parser仍重读；调用者须保存可信回执，整体goal active。

## TASK-0447 / 原产物字节归档与检查点恢复 / 2026-10-30

- 将原完整终态清单/独立当前字节读取接原ArtifactStore：原始binary原样写明示key，规范来源描述写key.archive.json；原role/hash/size/run及完整请求/清单/实际读取授权、原始对象回执和本层准入记录保持，原artifact与归档CAS artifact映射明确。每次写有当前object_store.write门与原store自有门，可选原command原样传递不推断许可；不新增存储/队列/必选core端口/MCP或issuer。
- 复用现多对象发布的调用者保管检查点模式，必需同步回调在写前保存pending意图，在完整readback及原历史重验后保存确认前缀；错误保留最新checkpoint/最后回执和拒绝准入证据。完整恢复与确认原始对象前缀只读，无远端读/对象重写/历史续权；确认raw后用当前权限接描述写并另存当次destination，不改原来源。未知写和检查点确认丢失不自动重发，部分raw可读但complete=false；调用者须保存最新检查点，回滚/丢失/整库重写和跨系统原子性不由此保证。
- TEST-1049：运维非真实服务包及3份直接存储/恢复专项1031 passed、3集成项排除；最终异常准入证据补充后新归档61 passed；2文件Ruff/格式/内存编译与仓库契约通过；最近0444-0446基线124通过/1真实服务项排除，缺模块RED 2失败；首实现2个原command受限失败，随后2个描述超原4KiB夹具预算失败，改为复用可选明确command（非自动digest许可）及fixture显式64KiB预算后2通过；45扩展、153原读取/收集恢复通过。61新case覆盖空/binary、实际描述内容、权限/预算/范围/类型反例、前缀/未知写、回调隔离/失败、来源/对象漂移、完整重复/过期仅读、当前独立续写和外部SQLite第4检查点新源码进程恢复；仅读前后源库/对象字节一致。3条故意伪类型序列化警告保留。
- OSS-0447选择原runner/ArtifactStore/Pydantic/stdlib及现内部检查点模式；比较DVC/MLflow/直接对象SDK/科学包，未加依赖/复制engine或外部实现/读取legacy，元数据及源摘要外置。docs/08与接口登记明确合同；精确提交清洁收据/Users/yangz/Python/validation/chem-development-20261029/TASK-0447/receipt.json。无服务/真实SSH/SLURM/runner/计算训练/远端/安装/MCP同步/全局/hooks/子agent/用户数据/根.chem-compute或推送。工程候选不晋升；下一项安全本地物化接原能量入口，再接显式工具/授权组合。当前真实后端、未知接受/写对账、共享运营、科学生产、原全面审查及缺失历史继续，goal active。

## TASK-0446 / 合法空产物接入共享归档 / 2026-10-30

- 共享写请求移除内容至少一字节限制，content仍必填，空内容保持原SHA-256/byte_size=0/角色/producer/run和所有当前权限、namespace、预算、不可覆盖/保留门；原本地和S3适配器无需实现改动。08合同登记v1加性准入修正，不改schema/版本/科学默认。复用原ArtifactStore、Pydantic与hashlib/boto3，不加替代编码/store/依赖/legacy；OSS-0446。
- TEST-1048：199 passed，1真实服务项排除；7新增空产物检查；4文件Ruff/格式/内存编译和仓库契约通过；最近0443-0445基线122通过，原RED 6失败/1通过，修复后空专项7通过。本地重启读回、原清单hash安全重试、无权限无目录及篡改拒绝；内存S3空Body和保留版本读回。扩大核心包探针354通过/2失败后主动中止（exit2），两项为原0183/0187执行JSONL缺失；测试源码与HEAD相同、不导入生产代码，证据historical-probe.json，不算全包通过/不补造历史。
- 精确提交与清洁收据/Users/yangz/Python/validation/chem-development-20261029/TASK-0446/receipt.json。仅仓库外合成对象、内存S3与假executor，无真实服务/SSH/SLURM/runner/计算训练/远端、安装/MCP同步/全局/hooks/子agent/用户数据或根.chem-compute/推送；不晋升。下一项接原字节读取与现ArtifactStore持久归档/仅读恢复，再接无覆盖本地物化和工具标签；整体goal及原全面审查继续。

## TASK-0445 / 按原终态清单有界读取产物字节 / 2026-10-30

- 原持久runner按完整原请求/句柄/计划和首次终态manifest选择单文件，当前run.collect及独立字节命令权限/原profile/target和caller/storage预算通过后读取；权限后和读后重验原历史。固定只读程序nofollow/普通文件/前后path与descriptor身份、实际大小和原hash核对，严格有界JSON/canonical base64响应本地再验。返回内存binary、脱离原artifact、原collection结果摘要及当前授权ref，不改原角色/queue/持久历史；原manifest-only权限仍拒绝。
- TEST-1047：最终运维包非真实服务路径及2份直接恢复专项956 passed/0失败错误跳过（XML 102.717s），73新增；4文件Ruff/格式/内存编译及仓库契约通过；最近0442-0444基线77通过，缺方法RED 2失败，初24通过。扩展161项为150通过/11测试错误：2大字节参数自动ID进入PYTEST_CURRENT_TEST导致本机exec参数超限，8状态断言应为fail，1句柄字段应为external_id；显式短ID/原合同修正后169通过。首final.xml 955通过，另新增存储单位边界RED 1失败，按原ops提交/项目生命周期1024**3统一后新专项73通过，再完成最终验收。初Ruff导入/all排序及fixture默认表达式提示已修。
- OSS-0445复用原profile-bound RemoteCommandExecutor/当前授权journal/持久提交与collection和PSF标准库；比较现SCP提交上传器、ArtifactStore及SFTP/Paramiko/rsync，未新增传输框架/依赖/必选core端口。官方本机stdlib源摘要/许可及Pydantic元数据见reuse-sources.json，无新联网检索/vendor/legacy。docs/14/16及接口登记明确新命令和内存返回边界。
- 精确14文件提交/清洁收据：/Users/yangz/Python/validation/chem-development-20261029/TASK-0445/receipt.json；命令/log/XML/cache/tmp/合成文件与SQLite全部外置。仅假executor及本地固定程序读取合成字节，无真实runner/SSH/SLURM/计算/训练/服务/远端读写、安装/MCP同步/全局/hooks/子agent/用户数据/根.chem-compute或推送。仅工程候选，不认证首次未见历史/发行者，不保证跨系统原子性或恶意远端硬内存隔离。下一项须接原ArtifactStore授权归档/只读恢复和本地无覆盖物化，再接工具/标签；整体目标、真实暂存下载、未知接受/共享运营/科学生产及原全面审查继续，TASK-0373历史不补造。

## TASK-0444 / 原收集输入角色接入准备输入绑定 / 2026-10-30

- 修复0443真实复现的收集清单→能量来源断点：四个输入仅在完整有效准备输入绑定下接纳原input或rendered_input，原receipt/四ID/hash/size/run/结构/方法/原子数及实际本地字节门保持；未绑定POSCAR和所有输出仍按原角色拒绝。原接受计划/历史bundle不改写，角色仍进入review摘要。复用原published collection、bind/restore和reaction label，不增加转换器/存储或科学默认。
- TEST-1046：最终VASP包及4份直接源码工具专项789 passed/0失败错误跳过（XML 304.226s），27新增；3文件Ruff/格式/内存编译及仓库契约通过；最近0441-0443基线160通过。role-red.xml 7失败/62排除，确认四输入/两日常模式真实角色错误；初role-green.xml 97通过。最终增强两模式源码工具恢复→published collection→合成review能量绑定→原公开绑定→新源码进程restore，完整原bundle一致，终态重放零传输。原rendered_input JSON与回执保持；两测试文件格式提示已修。
- OSS-0444选择原准备输入/解析/恢复门及core ArtifactRole，外部reuse-sources.json复核本机Pydantic2.13.4/MIT、ASE3.29.0/LGPL-2.1-or-later、pymatgen2026.5.4/MIT与官方项目链接/源摘要；后两者不能定义本项目准备receipt角色语义，无新依赖/vendor/legacy/联网检索。docs/06/16及接口登记同步条件兼容；旧严格读者消费新接纳input来源前需更新，无schema字段/版本或摘要算法变化。
- 精确13文件提交/清洁收据：/Users/yangz/Python/validation/chem-development-20261029/TASK-0444/receipt.json；命令/log/XML/cache/tmp/合成文件/SQLite均外置。仅源码/合成review与权限/假executor，无真实计算/训练/runner/SSH/SLURM/服务/远端查询传输下载写、安装/MCP同步/全局/hooks/子agent/用户数据/根.chem-compute或推送。仅工程候选，不认证执行/审查发行者或科学/生产；本项闭合角色消费断点，不宣称整条计算链完成。原始字节暂存下载、未知接受/跨系统事务、共享运营与原全面审查继续，TASK-0373历史不补造。

## TASK-0443 / 完成收集回执的持久保存与恢复接线 / 2026-10-30

- 原底层成功终态收集先保存完整请求/清单/历史授权回执及原提交摘要，再返回队列完成证据；复用原DurableStateStorePort/SQLite，create-only首回执冻结、写前摘要/确认/独立读回匹配，竞争只接受同一完整产物bundle。新只读getter重验原绑定，不发传输/写或新权限；collect重用历史前仍检查当前权限。原固定状态工具首次完成与终态重放返回完整原回执及摘要，旧缺回执明确false/null，不补造/重新远端收集。
- TEST-1045：最终运维包非真实服务路径及3份直接专项934 passed/0失败错误跳过（XML 163.318s），26新增；4文件静态/格式/内存编译及仓库契约通过；最近0440-0442基线205通过，保存缺口RED 2失败、工具输出RED 2失败；底层/重启217通过。中间1项测试误用字段已改missing_file_policy。首收尾932通过/2失败因提前模型校验改变原非法请求返回，调整至原失败门内后相关99通过，再完成最终934通过。原角色桥接RED两份日志保留，真实POSCAR角色不匹配未由本项解决；验收只证明原角色/实际合成字节保持，不声称标签链闭合。
- OSS-0443复用原core JSON摘要/端口、ops SQLite、runner授权与响应验证及原工具，不新建ArtifactStore/队列/权限或依赖。外部reuse-sources.json复核官方CPython/PSF、Pydantic2.13.4/MIT及既有SQLite证据；无新联网检索/legacy/vendor。docs/16和接口登记同步私有state v1及additive响应，无core必选端口或原submit schema改动。
- 精确13文件提交/清洁收据：/Users/yangz/Python/validation/chem-development-20261029/TASK-0443/receipt.json；命令/日志/XML/cache/tmp/合成SQLite均外置。仅源码/合成权限/假执行器，无真实运行/训练/runner/SSH/SLURM/服务/远端查询传输下载写、安装/MCP同步/全局/hooks/子agent/用户数据/根.chem-compute或推送。仅工程候选，不认证未见记录/整库重写或保证跨系统事务；无原始字节下载。下一项修复已复现input与rendered_input消费断点，未知接受/真实暂存下载/共享运营/科学/生产及原全面目标继续；TASK-0373缺失历史不补造。

## TASK-0442 / 底层恢复的已观察提交与写回完整性 / 2026-10-30

- 原底层runner保留本实例已观察完整提交记录，按原core规范JSON摘要核对转换前持久来源：同handle下输入来源/本地目录/收集策略/清单类型/原请求时间及首次接受信息不能被改写；pending仅能按原意图接受，accepted不能回退，已观察记录消失不再提交。写入前固定原摘要，隔离端口输入，写确认与独立读回必须匹配原期望。拒绝不污染原观察；仍允许键序变化、调用方新requested_at重放、原当前终态缓存及逐操作当前权限。
- TEST-1044：最终运维包非真实服务路径及3份直接恢复专项939 passed/0失败错误跳过（XML 21.923s），30新增；2文件静态/格式/内存编译及仓库契约通过；最近0439-0441基线238。原28项RED为27失败/1通过；首次聚焦126通过/1失败仅为既有缺记录错误文案，保留旧accepted submission not found片段后127通过。追加2项未决意图在pending/accepted阶段被替换的检查通过。首包级937通过，最终加入两项后939通过；3集成项和两份未标记的真实PostgreSQL/Redis模块显式排除，未触服务。初Ruff正则字面量提示已改raw string。
- OSS-0442复用原core摘要/持久端口、ops SQLite、原运行器与Pydantic模型，复核本机官方CPython JSONEncoder/PSF、Pydantic2.13.4/MIT及既有SQLite证据，无新联网检索/依赖/vendor/legacy。模型转换、v1字段/摘要算法、原授权/科学默认不变；已完成写或传输不伪造回滚。docs/16同步恢复语义并指向已有上层恢复工程覆盖，避免沿用旧缺口描述。
- 精确10文件源码/暂存/提交和清洁收据见/Users/yangz/Python/validation/chem-development-20261029/TASK-0442/receipt.json；完整命令、日志/XML/cache/tmp/合成SQLite均外置，仅源码/合成权限/假传输与记录视图。无真实计算/训练/runner/SSH/SLURM/服务/远端查询传输下载写、安装/MCP同步/全局/hooks/子agent/用户数据或根.chem-compute改动，不推送。仅工程候选，不认证首次未见来源或跨进程抵抗整库重写/回滚，不解决未知远端接受或跨系统原子提交；真实暂存下载/当前取消日志组合/共享运营/backend/科学/生产及全面目标继续，TASK-0373历史不补造。

## TASK-0441 / 未决占用恢复的原快照与读回身份 / 2026-10-30

- 原内存/SQLite恢复在授权前后按既有core规范JSON摘要核对完整claim快照，campaign独立读回完整spec也按同一身份规则比较，区分自由来源中的nested布尔/整数/浮点；完整原时间无例外。每次recover/reconcile lookup独立深拷贝请求，回调不能替换原期望或改变下一次读取。不再绑定变化任务，冲突读回不poll/collect，不重提/释放未知占用；实际已写入的绑定保留，不伪称回滚。
- TEST-1043：最终编排包非真实服务测试及8份队列/恢复直接专项1661 passed/0失败错误跳过（XML 171.693s），108新增；3文件静态/格式/内存编译及仓库契约通过；最近0438-0440 baseline.xml 205 passed。新专项red.xml为104失败/4通过，无setup错误；最小修复后focused.xml为196 passed（108新增+原88）。覆盖内存/SQLite、六种类型互换、task_payload/resource_hints、授权前/后快照、成功/丢失确认的读回、lookup参数/下一次lookup隔离，键序兼容及完整入队时间，原恢复/当前权限/并发/中断/证据门和固定状态工具直接回归。
- 复用原core JSON摘要、Pydantic模型、原queue锁/SQLite事务及campaign恢复算法，OSS-0441复核本机官方CPython JSONEncoder/PSF、Pydantic2.13.4/MIT与既有官方SQLite资料，无新联网检索/依赖/锁/vendor/legacy。三生产修复点不改v1字段、模型转换、摘要算法、权限或科学默认；未补服务backend端口。
- 精确11文件源码/暂存/提交和工作区/暂存区清洁核对见/Users/yangz/Python/validation/chem-development-20261029/TASK-0441/receipt.json；完整命令/log/XML/cache/tmp/合成SQLite均外置。所有测试显式排除integration/real_compute，无真实计算/训练/runner/SSH/SLURM/服务/远端查询传输下载写，无安装/MCP同步/全局/hooks/子agent/用户数据或根.chem-compute改动，不推送。仅工程候选，不认证发行者、防整库回滚或跨源/权限/存储事务；底层runner其他来源边界、真实暂存下载/当前取消日志/共享运营/backend/科学/生产及全面目标继续，TASK-0373历史不补造。

## TASK-0440 / 候选入队确认与重复恢复的完整来源核对 / 2026-10-30

- 原ML候选绑定在已有任务读取、竞争插入恢复和首次入队返回三处统一重建原queue记录并核对完整JSON任务规格，只保留顶层enqueued_at例外。I/O前深拷贝调用方嵌套来源并固定原core摘要，返回值隔离端口对象，当前state/run/evidence保留；坏成功返回不被后续读取掩盖，不再次enqueue或派发。复用原端口、Pydantic和core摘要（OSS-0440），无字段/算法/权限/科学默认或依赖变更。
- TEST-1042：最终编排包非真实服务测试及8份直接调用专项1430 passed/0失败错误跳过（XML 204.930s），67新增；2文件静态/格式/内存编译及仓库契约通过；最近0437-0439基线181 passed。初55项RED为48失败/7通过；首聚焦59通过/6失败为SQLite键序断言错误，比较同一存储读取的原记录后76通过。补查询回调共享来源变化RED后增加输入深拷贝，最终聚焦77通过。67新增覆盖类型互换、三返回路径、完整spec错绑、无效模型/版本、返回隔离、时间/键序、当前进展、丢失写确认和SQLite恢复。
- 包级命令误选真实PostgreSQL integration用例，曾尝试连接localhost:5432并被拒绝；中断日志出现12失败、无最终XML，后续定位319通过/1连接拒绝。未建立服务连接或启动服务；保留失败，最终显式排除integration/real_compute，不能把排除项声称为通过。官方复用证据初误将类源码摘要与整个文件比较，按原inspect.getsource(JSONEncoder)口径核对成功，原证据未更改。
- 精确10文件源码/暂存/提交和清洁核对、日志/XML/cache/tmp/合成SQLite见/Users/yangz/Python/validation/chem-development-20261029/TASK-0440/receipt.json。仅工程候选，不认证queue发行者、独立证明commit、防整库回滚或跨来源/权限/存储事务；端口已执行写入不会被回滚。未真实计算/训练/runner/SSH/SLURM/传输/下载/远端写，无安装/MCP同步/全局/hooks/子agent/用户数据或根.chem-compute改动，不推送。原queue claim和底层runner其他完整性待实证、真实暂存下载/取消日志/共享运营/backend/科学/生产及全面目标继续；TASK-0373历史不补造。

## TASK-0439 / 上层运行适配器完整恢复上下文的 JSON 身份 / 2026-10-30

- 已复现独立adapter在原派发来源nested类型变化后仍返回保存的接受结果。复用core原规范JSON摘要，核对显式dispatch/submit参数、直接及物化接受读取、重放、缓存刷新、原意图完成、完整历史绑定和存储确认。journal保留已观察prefix，含pending、完整authorization_binding及已接受result；允许追加任务/pending推进accepted，禁止删除/改写已观察context；后续运行状态不改写首次接受。保留原请求时间重放例外、字段/schema/hash和既有模型校验/转换，无迁移、补历史或续权。
- 最近0436-0438 baseline.xml 155 passed；red.xml 1 failed，初50项red-complete.xml 48 failed/2 passed证实接受读取/重放/缓存/写回/未决/完整组绑定漏检。首focused.xml 115 passed/13 failed：12项错把夹具已建空库当成本次写入，改为字节不变/无记录；1项旧错误文案断言改为允许更早prefix拒绝。生产门不放宽。修正focused-corrected.xml 128 passed，补首次接受不可改写后focused-final.xml 129 passed；初Ruff导入顺序和未用变量已修正。最终12份直接专项526 passed/0失败错误跳过（XML 250.768s），63新增；4文件静态/格式/内存编译及仓库契约通过。命令/环境、日志/XML/cache/tmp/合成SQLite和精确12文件源码/暂存/提交清洁核对见/Users/yangz/Python/validation/chem-development-20261029/TASK-0439/receipt.json。
- OSS-0439选择原core摘要、原adapter/CAS/物化/当前权限路径；复用本机官方CPython json/PSF、Pydantic MIT及既有SQLite官方摘要证据，无新依赖/vendor/legacy读取。只修原campaign adapter，不扩queue/底层其他比较，不认证发行者、防整库回滚或跨源/权限/存储事务。无真实计算/训练/runner/SSH/调度/远端查询/传输/下载/写/服务、安装/MCP同步、全局/hooks、子agent或用户数据/根.chem-compute修改；仅工程候选不晋升。真实暂存/下载、当前取消日志、全局配额/共享运营、backend/科学/生产资格和原全面目标继续，TASK-0373缺失历史不补造，整体goal active，本地提交干净不推送。

## TASK-0438 / 持久派发来源与回执的精确 JSON 身份 / 2026-10-30

- 原共享dispatcher会把嵌套布尔/整数/浮点值按普通相等比较混同，已复现来源改变仍返回原接受。复用既有durable_state_payload_sha256及Pydantic JSON，在原请求重放、已观察前缀、原意图完成、已接受回执、写入确认、读回和二次接受/路由确认处区分完整持久JSON；重放只排除requested_at，完成仍需原时间，相同键序变化可复用。字段/schema/hash算法不变，无迁移、修历史或新执行权限。
- 最近0435-0437 baseline.xml 122 passed；red.xml 1 failed，完整red-complete.xml 70 failed/3 passed证实各原保护漏检；修复后focused.xml 73 passed，补充回调期间变化后focused-final.xml 75 passed。初Ruff仅3处正则需raw string，修正字面前缀后regex-corrected.xml 75 passed，生产源码不变；最终回归使用同一生产源码，测试正则含义相同，精确提交版本另经75项验证。最终11份直接专项561 passed/0失败错误跳过（XML 228.545s），75新增；3文件静态/格式/内存编译及仓库契约通过。命令/环境、日志/XML/cache/tmp/合成SQLite与精确11文件源码/暂存/提交和清洁核对见/Users/yangz/Python/validation/chem-development-20261029/TASK-0438/receipt.json。
- 只修core本地持久dispatcher；adapter、底层runner与queue其他普通比较仍待按实际来源门单独核实，不能宣称全仓解决。OSS-0438选择原规范摘要/原端口，无新依赖/vendor/legacy读取；本机官方json源码/文档与既有SQLite/PSF、Pydantic MIT证据外置。无真实计算/训练/runner/SSH/调度/传输/远端写/服务、安装/MCP同步、全局/hooks、子agent或用户数据/根.chem-compute修改；仅工程候选不晋升，不认证发行者、防整库回滚或跨来源/权限/存储事务，真实暂存/下载/当前取消日志/backend/科学/生产资格和原全面审查继续，TASK-0373缺失历史不补造，整体goal active。本地提交干净不推送。

## TASK-0437 / 已接受固定状态的未决占用恢复入口 / 2026-10-30

- 新增源码工具ml_train_recover_vasp_state：只选原claim，重验完整组/发布字节、既有外部三库/命名空间/容量、lower和adapter完整请求/接受结果、原dispatcher意图与队列来源。独立当前observe权限经原生命周期解析器验证后，仅投影本地queue.dispatch/runner.dispatch；空命令，无run.submit，原预算只匹配历史任务不重新分配。原campaign单占用恢复算法修复已有路由并绑定queue；重复只验证，未知/缺接受保持占用，无远端查询或重提。
- 检查中发现应用原profile不含python3，0436首次冻结原profile而0434对账派生manifest profile，底层严格身份会拒绝接续。red-profile-confirmed.xml 1 failed复现后，统一首次/恢复/对账派生profile，保留原严格身份和独立命令门，不隐式修改旧库。该修复是本项接受状态接续的上游前置。
- 最近0434-0436 baseline.xml 117 passed；缺工具red.xml 1 failed。首profile反例因fixture漏source_profile_ref失败，补齐后真实不一致RED保留。first.xml 27 passed/1 failed为controlled被路由器提前拒绝、无handler结果的断言错误；仅修fixture断言后expanded.xml 40 passed，allocation.xml 1 passed。另补red-intent-type.xml 1 failed复现dispatcher数字/布尔类型混同，新增入口以规范JSON逐次核对原意图；intent-type-corrected.xml与intent-drift.xml各1 passed，旧版acceptance-final.xml保留，最终以加固版为准。最终8份直接专项378 passed/0失败错误跳过（XML 353.333s），43新增；4文件静态/格式/内存编译与仓库契约通过。两日常模式/两中断点、旧submit撤销或过期、当次权限不续算力、新进程/重复、原七文件结果接续、完整接受/来源/权限/路径反例与部分失败均为合成验收；全部命令/日志/XML/cache/tmp/SQLite及精确12文件源码/暂存/提交与清洁核对见/Users/yangz/Python/validation/chem-development-20261029/TASK-0437/receipt.json。
- OSS-0437复用原接受/claim/CAS/当前权限和既有官方证据，无新依赖/vendor/legacy读取。本项规范JSON检查只加固新恢复入口，共享dispatcher普通相等比较的其他调用路径仍待单独核实。路由与队列之间非跨存储事务；撤权可留下已修路由和未决queue，来源后漂移可留下已绑定run，响应如实报告。无真实计算/训练/runner/SSH/调度/传输/远端写/服务、安装/MCP同步、全局/hooks、子agent或用户数据/根.chem-compute改动；候选工程验收不晋升，真实暂存/下载、取消/日志、backend/科学/生产资格和全面目标继续，TASK-0373缺失历史不补造，整体goal active，本地提交干净不推送。

## TASK-0436 / 固定状态首次提交的显式工具入口 / 2026-10-30

- 新增源码工具ml_train_submit_vasp_state，将原来源检查/当前项目submit解析/具体物化/三层持久运行记录与原精确队列派发组合。只选择原READY、无run/claim且零重试的状态；已接受返回原reconcile工具提示，已有占用或结果未知均不自动重提。原spec不变，无平行队列/runner/授权发行器。
- 原入队与runtime双摘要、完整组/数据/候选/发布文件及脚本、应用当前profile、当前项目权限先验；外部SQLite及sidecar路径拒绝reparse，新库需已有父目录，既有库先只读核对完整当前列与当前revision历史，不修补。逐操作重验来源/权限与首次资格，原物化核对完整暂存声明和预算后才提交；失败报告尝试和当前队列，操作后漂移不隐藏已接受运行。
- 最近0433-0435 baseline.xml 133 passed；缺工具red.xml 1 failed。首轮green.xml 27 passed/1 failed为测试记录漏填recorded_at；expanded.xml 35 passed/2 failed包含已启动旧fixture和裁掉必需查询命令的profile fixture，修正后corrected.xml 37 passed，未放宽生产门。最终11份直接专项392 passed/0失败错误跳过（XML 359.588s），37新增；4文件静态/格式/内存编译与仓库契约通过。两日常模式、单次接受/重复、未知保留claim、来源/权限/profile/路径/预算/既有库拒绝、新进程重复和原七文件结果对账均为合成验收；完整命令/日志/XML/cache/tmp/SQLite及精确12文件源码/暂存/提交/清洁核对见/Users/yangz/Python/validation/chem-development-20261029/TASK-0436/receipt.json。
- OSS-0436复用原端口与既有官方证据，无新依赖/vendor/legacy读取。运行配置及暂存声明来自受信任应用，不证明真实远端暂存；无跨来源/权限/存储/远端原子事务。真实暂存/下载、未知claim显式恢复入口、取消/日志、真实backend/科学/生产资格及全面目标继续，TASK-0373缺失历史不补造。无真实计算/训练/runner/SSH/SLURM/传输/远端写/服务、安装/MCP同步、全局/hooks、子agent或用户数据/根.chem-compute改动；候选工程验收不晋升，整体goal active，本地提交干净不推送。

## TASK-0435 / 原队列精确选择单任务派发 / 2026-10-30

- 在核实首次派发工具断点时发现原dispatch_ready_tasks仅campaign/engine过滤，无法明确指定非队首状态。为原方法增加可选精确task_id：原就绪集先取出后与范围求交，再应用limit；不匹配不回退到其他任务。选中占用直接按ID只读查找，不受其他占用截断，不释放或自动恢复。保留原claim/当前权限/完整来源/接受结果与未知提交保护，无平行队列或执行器。
- 最近0432-0434 baseline.xml 148 passed；red-selector.xml 1 failed复现不支持task_id。初期fixture误用MockEngineRunner不存在的属性，随后focused.xml 30 passed/12 failed因合成预算缺walltime被原runner.dispatch门正确拒绝；仅修fixture并保留日志，生产门不变。focused-corrected.xml 42 passed。最终10份直接专项478 passed/0失败错误跳过（XML 26.555s），42新增；2文件静态/格式/内存编译与仓库契约通过，完整命令/日志/XML/cache/tmp/合成SQLite及精确10文件源码/暂存/提交与清洁核对见/Users/yangz/Python/validation/chem-development-20261029/TASK-0435/receipt.json。
- 内存/SQLite两实现覆盖低优先级非队首精确派发、campaign/engine范围和limit、其他任务完整记录不变；缺失/依赖未完成/不同范围/字面空格不回退，非法selector先于queue发现拒绝；多占用后仍只报告选中冲突，撤权前后不提交；双控制器只提交一次、已派发重建无重提、响应丢失保留原claim。OSS-0435复用原端口和既有官方证据，无新依赖/vendor/legacy。
- 本项为首次提交入口的真实上游前置，公共API边界独立提交，不将其称为已暴露首次执行工具或完成整体闭环。仅合成权限与假runner、外部临时SQLite；无真实计算/训练/runner/SSH/SLURM/传输/远端写/服务、安装/MCP同步、全局/hooks、子agent或用户数据/根.chem-compute改动。本地提交干净不推送，候选工程验收不晋升，整体goal active，TASK-0373缺失历史不补造。

## TASK-0434 / 已接受固定状态的显式结果对账入口 / 2026-10-30

- 原检查工具只读取队列声明，当前内部恢复/权限链未接可调用入口。新增源码工具ml_train_reconcile_vasp_state：钉住原入队请求及runtime摘要，重验整组/候选/数据/发布输入，显式选择原已接受任务和原持久三层命名空间，使用应用当前profile和独立当前observe/collect权限，接原campaign对账及七文件证据门；完成与重复不改spec、不重提。新进程恢复与两日常模式均为合成工程验收。
- 发布绑定篡改用例曾失败（expanded.xml 30 passed/1 failed）；抽取原物化器发布来源校验供两入口共用，首次、每次授权前及成功返回前重验发布绑定、固定输入和有界脚本。查询后来源漂移拒绝收集；数据库及sidecar路径拒绝reparse，原store构造前只读拒绝无关schema、缺历史表或缺当前revision，不隐式初始化/修补。请求不能指定SSH程序，当前应用profile匹配原目标/远端根；固定manifest程序仍受原精确当前授权约束。
- 最近0431-0433专项baseline.xml 163 passed；缺工具red.xml 1 failed，first.xml 3 passed；发布校验修复后hardened.xml 99 passed；最新新增模块latest.xml 38 passed。最终11份直接专项415 passed/0失败错误跳过（XML 394.063s），38新增；4文件静态/格式/内存编译与仓库契约通过。完整命令和外部日志/XML/缓存/tmp/合成SQLite及精确12文件源码/暂存/提交、清洁核对见/Users/yangz/Python/validation/chem-development-20261029/TASK-0434/receipt.json。
- 复用选择见OSS-0434，无新依赖/vendor/legacy或联网检索。该工具非跨文件/存储/远端事务，失败可能已观察或更新队列，返回操作尝试与进展，不虚称无副作用。它只收hash/byte清单，无下载/解析批准/标签更新/下一轮入队，不授首次提交、未知claim恢复、取消或日志。真实暂存/下载、后端、科学/生产资格与全面审查继续；TASK-0373缺失历史不补造，整体goal active。无真实计算/训练/runner/SSH/SLURM/远端写/服务、安装/MCP同步、全局/hooks、子agent或用户数据/根.chem-compute改动，本地提交干净不推送。

## TASK-0433 / 当前项目授权接固定状态查询与收集 / 2026-10-30

- 已接受固定状态可通过受信任应用的原持久上下文reader，将现有项目lease派生的独立当前observe/collect票据接原适配器callback与持久底层运行器。重验完整原spec/dispatch/接受handle/远端绑定及收集计划，精确查询命令、七文件与字节预算、当前父授权/项目/路径/profile/产物范围；保留历史submit授权引用，不借旧授权续权，只投影当次单操作。
- 原票据读取/父授权校验抽为共用路径，原submit解析器复用；原查询命令和完整收集计划共用纯构造器，无新发行器/队列/存储。标准库glob.escape将原manifest程序作为字面命令授予原fnmatch门，避免程序中的[]/*意外扩权。复用依据见OSS-0433，无新依赖/vendor/legacy或新联网检索。
- 最近0430-0432六模块204 passed；缺少解析器RED与末次来源回调撤销却放行RED均已保留。修复顺序为所有来源回调后再最终重验当前票据/父授权，专项1 passed；首版36 passed、扩展与原0432共107 passed。最终13模块547 passed/0失败错误跳过（XML 222.619s），53新增；6文件静态/格式/内存编译与仓库契约通过。两日常模式×旧submit撤销/过期四组合在双层重启后用当前独立权限完成原queue及七文件合成证据，不重提、不改spec。重新派生有效票据后直接验证storage/profile/产物界限，来源/完整计划/权限/读取漂移和字面命令扩大拒绝均覆盖。
- 外部TASK-0433/receipt.json核对精确14文件源码/暂存/提交及清洁状态；日志/XML/缓存/tmp/SQLite仅/Users/yangz/Python。仅工程候选不晋升，无真实计算/训练/runner/SSH/SLURM/传输/远端写/服务、安装/MCP同步、全局/hooks、子agent或用户数据/根.chem-compute改动，本地提交干净不推送。MCP执行入口、独立真实暂存/下载、取消/日志、全局配额与跨存储原子授权、科学/生产资格仍独立；原TASK-0373缺失历史不补造，整体goal active。

## TASK-0432 / 当前项目授权接固定状态派发 / 2026-10-30

- 最终TEST-1034：11模块489 passed/0失败错误跳过、57新增；5文件静态/格式/内存编译与契约通过，外部13文件精确源码/暂存/提交及清洁收据。

- 现有项目lease增加可选明确五类资源和runner配置界限；新只读应用解析器复用原内部submit票据发行ID/命令集、票据根与当前父lease检查，核对完整原任务、项目/目标/路径、精确命令/七产物、有效期/撤销、资源组总额及原文字预算，接0431来源绑定与原物化/adapter。原队列spec不变，不从历史续权，不推定生命周期或暂存许可。OSS-0432复用原抽象及已有官方Python/Pydantic证据，无新依赖/vendor/legacy。
- 最近0429-0431专项147 passed；明确预算未保存的RED已复现，新增57专项通过，两日常模式走原工具固定状态→当前项目lease/内部票据→queue/具体物化/adapter假派发→接受恢复，不重复提交。五类资源逐项超限、整组预算、文字预算、来源/路径/命令/产物/权限拒绝、读取漂移及返回隔离/无写均覆盖。
- 扩展回归初次488 passed/1 failed：历史测试漏列原默认cancel操作；仓库外运行任务起点5da9d20e的原授权函数复现默认含cancel（original-default.xml 1 passed），仅修正旧断言，生产默认不变，单项复验通过。初期fixture误传binding合同字段及字典ref导致的setup错误已修正，未放松生产门；日志全部外置。最终验收见TEST-1034与外部TASK-0432/receipt.json。
- 本项为独立授权公共合同边界，未混入MCP执行入口、远端暂存或生命周期授权发行。仅当前源码/合成授权/输入、假runner、仓库外SQLite；候选工程验收不晋升，不认证发行者、真实远端/科学/生产资格，不核算其他项目作业或提供跨文件原子授权事务。TASK-0373缺两份历史JSONL仍不补造；整体goal active，无真实计算/训练/SSH/调度/传输/远端写/服务、安装/MCP同步、全局/hooks、子agent或用户数据/根.chem-compute改动；本地提交后干净，不推送。

## TASK-0431 / 原队列来源绑定独立当前派发权限 / 2026-10-30

- 最终TEST-1033：11模块571 passed/0失败错误跳过（XML 99.417s），53新增，8文件静态/格式/内存编译与契约通过；外部19文件源码/暂存/提交及清洁收据。
- 确认原工具入队只授予queue.enqueue，原固定ref不能代表当前执行权限；选择core显式完整原任务/当前票据绑定，原队列/dispatcher继续独立逐操作评估，具体物化经原票据投影及原提交配置门，完整绑定在原adapter意图和接受上下文保存/恢复。直接票据同ID规则保留，原spec和来源ref不变，历史记录不续权。
- 最近0428-0430专项155 passed；缺模型RED及布尔/整数类型变化两项RED均已复现，规范JSON摘要修正后直接授权35 passed。原固定状态两日常模式派发/重启/七文件收集、权限反例、接受与未知中断及当前权限恢复见TEST-1033和外部TASK-0431收据；仅当前源码/合成权限/假runner/外置SQLite。初始联调选到父任务、误判占用冲突返回、文件导入/格式问题已修正；发现类型身份问题后中断旧验收保留日志，在修正源码重新收尾。
- 复用原权限评估/票据投影/claim/CAS/收集及既有Python/Pydantic官方证据，无新依赖/vendor/legacy。无真实运行/远端/安装/子agent或用户数据变更；不签发真实项目权限，不增加MCP执行入口/远端暂存事实或科学/生产资格。下一独立缺口为当前项目scope与原执行入口的实际组合；TASK-0373缺失历史不补造，整体goal active，本地提交干净不推送。

## TASK-0430 / 已发布固定VASP状态的具体物化 / 2026-10-30

- 最终9份直接专项444 passed/0失败错误跳过（XML 346.617s），65新增及2个强化原链联调用例；4文件Ruff/格式/内存编译和仓库契约通过。

- 将上一项测试内示例替换为实际应用物化实现；重验完整原claim/状态组/候选与数据模型来源、全部发布文件和固定脚本、显式暂存清单/远端绑定及当前权限/预算；按原资源生成运行请求和完整七文件收集计划，接原adapter持久化/重启，原spec不变。抽取原收集恢复检查共享，完成状态与后续评审规则保持。OSS-0430复用原renderer/合同/CAS/授权/收集，无新依赖/锁/vendor/legacy或科学默认。
- TEST-1032及外部TASK-0430/receipt.json记录实际结果。联调修正未导出类的导入、合成job-start verifier类型/重建model参数和清单fixture；发现直接应用调用未传当前日常模式、以及parsable输出不兼容原runner接受解析，分别在调用范围传模式和使用原sbatch输出形式。底层原权限门拒绝缺停止条件的fixture后，补齐当前目标/停止条件并纳入物化预检，未放宽原门。
- 仍工程候选不晋升；MCP执行入口、实际远端暂存/核实、软件/环境/科学资格与运营和原全面目标继续。无真实执行/训练/SSH/调度/传输/服务、安装/MCP同步、全局/hooks或用户数据/根.chem-compute改动；TASK-0373缺两份历史JSONL不补造。整体goal active，本地提交后干净，不推送。

## TASK-0429 / 固定队列来源接可恢复物化派发 / 2026-10-30

- 应用可显式配置受信任物化器，将完整原claim/队列规格和固定来源转成原运行器提交请求及收集计划；输出重构校验后，在底层submit前沿既有CAS保存原请求、完整物化上下文和来源摘要，队列spec不变。原嵌入payload路径仍重建和核对，不能切换旧尝试；accepted/pending/只读恢复和生命周期不再次物化，恢复无须当前物化器。原dispatcher当前授权、queue权限、响应/接受结果/收集和依赖门保持。 复用原core合同/CAS、adapter完整journal及原队列/权限/收集门（OSS-0429），无新依赖/锁/vendor/legacy或科学默认。
- TEST-1031：生产修改前最近0426/0427/0428专项208 passed；缺物化合同1项预期RED。最终31份直接专项1233 passed/0失败错误跳过（XML 10.548s），包含29新增。工具入口生成固定状态队列在assist/reproducible经合成物化接原提交/重建/收集，原spec不变；新源码进程不调物化/提交/授权/真实subprocess。6文件Ruff/格式/内存编译、仓库契约及精确16文件源码/暂存/提交blob与干净核对见外部TASK-0429/receipt.json。 联调fixture初始缺精确当前票据身份和完整逐状态资源预算，被现有授权门拒绝；补fixture后原收集会把attempt绑定到run，修正测试预期。新进程曾依赖不可导入的测试packages命名空间，改为生产factory和本地假对象；变更文件未用变量/导入排序由Ruff修正，未放宽生产门。启动上下文只读识别旧Windows设计根/过期代码图，无安装或刷新。
- 物化器为应用受信任端口，负责原来源/发布输入/资源/路径/方法检查及适当授权解析，不从任务载入代码，不提交/远端或队列写入、不发行权限。本项只有合成物化器和假runner；实际生产物化实现、MCP执行入口、远端输入核实、真实计算/训练/共享运营/科学资格和生产晋升仍开放。缺接受事实的pending不重发，hash不认证发行者或防整库回滚。无依赖安装/MCP同步、全局/hooks、真实SSH/调度/传输/服务或用户数据/根.chem-compute改动；TASK-0373两份历史执行JSONL仍缺失不补造。候选工程验收（candidate / engineering_validation_only）不晋升，整体goal active；本地提交不推送。
- Process delta：重复点为多层fixture与提交一致性核对；本次复用原工具入队/发布fixture、参数化聚焦runner及既有外部task-closeout.py完成精确暂存/提交读回，不加框架。临时脚本/日志/XML/cache/tmp均外置，无仓库输出；最终工作区/暂存区清洁见收据。


## TASK-0428 / 从已保存接受结果修复未决派发路由 / 2026-10-30

- 适配器在底层提交前保存完整原派发/claim/队列规格上下文，以独立只读能力核对已保存接受结果、原物化请求和完整收集计划。调度器仅在完整原意图和当前runner.dispatch权限下重验来源/注册并用原CAS修复回执、独立读回，再接原队列当前queue.dispatch权限、原占用快照绑定、新鲜查询/完整收集/依赖释放。普通必选端口和原只读recover_dispatch不变；不新建意图、不重提、不借历史票据续权。 复用原适配器物化预检/journal、core CAS及队列/授权/收集门（OSS-0428），无新依赖/锁/vendor/legacy或科学默认。
- TEST-1030：生产修改前最近0425/0426/0427专项213 passed；适配器接受而dispatcher最终写前中断1项预期RED。最终29份直接专项1204 passed/0失败错误跳过（XML 7.100s），其中61新增；四层独立新源码进程、两队列/并发和中断均覆盖。8文件Ruff/格式/内存编译、仓库契约及精确18文件源码/暂存/提交blob与干净核对见外部TASK-0428/receipt.json。 中间GREEN因合成RecordingRunner缺收集前额外fresh COMPLETED而停下，仅补fixture；额外参数绑定测试首次导入未从所属模块导出，修正测试导入；导入及__all__排序由变更文件Ruff修正，未放宽生产门。启动上下文只读识别旧Windows设计根缺失/代码图过期，无安装或刷新。
- 仅当前源码、合成fixture、假executor和仓库外临时SQLite工程验收，候选能力（candidate / engineering_validation_only）不晋升。旧记录缺完整原派发上下文、适配器也pending/缺结果或未知远端事实保持未决；MCP实际执行入口接线、服务后端、共享运营耐久性、发行者认证/整库回滚、真实运行/科学资格/生产晋升及全面目标仍开放。TASK-0373两份历史执行JSONL仍缺失，不补造。无真实计算/训练/SSH/调度/传输/服务、安装/MCP同步、全局/hooks或用户数据/根.chem-compute变更；本地提交不推送，整体goal active。
- Process delta：慢点为多层恢复fixture和逐文件暂存核对；复用同一参数化新进程harness及现有外部task-closeout.py，不增加框架或仓库临时脚本。本次直接应用；临时脚本/日志/XML/cache/tmp全部外置，最终工作区/暂存区干净核对见收据。


## TASK-0427 / 已接受派发结果接回未决队列占用 / 2026-10-30

- 已保存的接受结果可由原占用身份和完整队列规格摘要只读找回；内存/SQLite队列在原锁/事务内核对完整READY记录、当前queue.dispatch权限并在回调后重验，再绑定原运行。恢复不调用派发/提交，不写派发存储或借历史票据续权；普通派发保存原claim及整份规格摘要。精确读回处理竞争和丢失写确认，接原新鲜查询/响应/完整证据收集与依赖释放门；查询失败如实报告已绑定状态，竞争终态也重验已收证据。 复用core持久CAS与原本地队列/权限/收集门（OSS-0427），无新依赖/锁/vendor/legacy或科学默认。
- TEST-1029：最近0424/0425/0426专项202 passed（生产修改前）；原claim恢复缺口和竞争终态空证据各1项预期RED。新增88 passed；最终28份直接专项1143 passed/0失败错误跳过（XML 6.750s）。9文件Ruff/格式/内存编译、仓库契约及精确19文件/源码/暂存/提交blob与干净核对见外部TASK-0427/receipt.json。 独立新源码进程同时重建队列、调度器、上层适配器及底层运行器，禁dispatch/submit/真实subprocess，用假executor完成新鲜状态查询/完整收集/后继释放，再恢复为空。联调初次因合成输入缺资源预算被现有授权门拒绝，诊断后补齐fixture预算；未放宽生产门。Ruff修正lambda定义、导入及导出排序；旧Windows设计根和代码图仅只读识别，无安装/刷新。
- 仅当前源码、合成fixture、假传输与仓库外临时SQLite工程验收，候选能力（candidate / engineering_validation_only）不晋升。必须显式配置持久派发和上下两层恢复，并由应用重注册可信运行器。无原尝试身份的历史记录、pending intent、明确拒绝或未知远端结果不自动接管/释放/重发；数据库服务后端未加新可选端口，共享运营/发行者认证/整库回滚/真实运行、科学资格、生产晋升和原全面目标继续开放。TASK-0373两份历史执行JSONL仍缺失，不补造。无真实计算/训练/传输/SSH/调度/服务、安装/MCP同步、全局/hooks或用户数据/根.chem-compute变更；本地提交不推送，整体goal active。


## TASK-0426 / 本地调度器持久路由恢复 / 2026-10-30

- 现有本地调度器增加显式持久状态端口与命名空间，要求严格当前派发授权；提交前CAS独占完整请求意图，接受后校验运行标识并保存/读回原回执及路由。新实例由应用重新注册可信runner，恢复查询、取消和收集，原上下层分别重验当前权限与执行/收集上下文。精确已接受请求排除requested_at后可在容量检查前重读，回调后重验保存记录；未知/中断/冲突不自动重发，明确提交前拒绝保留。并发保留既有前缀，跨任务同run_id拒绝，缓存不能绕过持久记录，缺省进程内行为保持。 复用core CAS、ops SQLite及原授权/响应门（OSS-0426），无新依赖/锁/vendor/legacy或科学默认。
- TEST-1028：最近0423/0424/0425专项198 passed（61.75s，生产修改前）；原构造器缺持久参数的RED为1预期失败；最终735 passed/0失败错误跳过（XML 4.940s），59新增。3文件Ruff/格式/内存编译及仓库契约通过，精确13文件/源码/暂存/提交blob与干净核对见外部TASK-0426/receipt.json。 新专项59 passed；独立新源码进程禁submit/真实subprocess，同时重建调度器/adapter/底层并恢复状态、日志、收集和取消。三层联调曾因fixture票据身份/引用类型被原门拒绝，修正测试输入；一次断言误把假executor的tuple当dict，读回类型后修正；子进程测试模块导入路径不适用，改为仅生产源码和显式假executor，失败断言仅报告stderr，环境repr在外部旧失败日志/XML去敏。生产门未放宽。旧Windows设计根/旧图只读识别，无刷新/安装。
- 仅当前源码/合成fixture/假传输/仓库外临时SQLite工程验证，候选能力（candidate / engineering_validation_only）不晋升。未决queue claim核对/接管、远端接受但本地结果丢失、历史逐操作回执、共享运营/身份认证/数据库完整回滚与真实运行/科学资格/生产晋升及原全面目标继续开放；应用须显式配置三层恢复，不自动注册可执行对象。TASK-0373两份历史执行JSONL仍缺失，不补造。无真实SSH/传输/调度/计算/模型/训练/服务、安装/MCP同步、全局/hooks、用户数据或根.chem-compute改动；整体goal active，本地提交不推送。


## TASK-0425 / 上层运行适配器持久恢复 / 2026-10-30

- 上层运行适配器可显式选择共享持久端口、稳定命名空间及当前逐操作授权回调，提交前CAS独占完整意图和容量，保存/读回完整接受结果与原收集计划；新实例接持久底层运行器恢复状态、日志、取消和收集。精确已接受请求排除requested_at后回放原run_id，不重发或回退观察；未决意图和不确定写保持占位，不自动重发。每次回调重新解析当前权限，原底层门保持；缓存不能绕过存储，重启后须新鲜无错误终态观察才释放容量，带错误终态阻止完成收集，隔离回调/runner输入与返回观察的可变对象。 复用既有core CAS/ops SQLite、原响应绑定与应用授权回调（OSS-0425），无新依赖/锁/vendor/legacy或科学默认。
- TEST-1027：最近0422/0423/0424专项178 passed（140.11s，生产修改前）；原新adapter缺旧run的RED为1预期失败；最终451 passed/0失败错误跳过（XML 3.466s），66新增。3文件Ruff/格式/内存编译及仓库契约通过；精确13文件、暂存/提交blob和干净核对见外部TASK-0425/receipt.json。 独立新源码子进程同时恢复上下层四操作，禁真实进程和重复submit；同任务竞争仅一次submit，两个不同任务在容量1/2下保持前缀/上限。四种写前后中断、八种异常存储回执/读回及十种上下文损坏均保留实际状态并拒绝误报成功，24种当前权限拒绝不达runner。一次补测试的patch上下文不匹配，读回后精确应用；测试行内多语句经Ruff格式修复；旧Windows设计根/旧图只读识别，未刷新或安装。
- 仅当前源码/合成fixture/假传输/仓库外临时SQLite工程验证，候选能力（candidate / engineering_validation_only）不晋升。未修复内存dispatcher跨进程路由和未决queue claim接管；远端接受与最终本地写非事务，丢失接受结果须独立核实。hash不认证发行者或抵抗完整数据库改写/回滚；历史逐操作回执、共享运营/独立身份/硬隔离、真实计算/训练/科学资格/生产晋升及原全面目标继续开放。TASK-0373两份历史执行JSONL仍缺失，不补造。无真实传输/SSH/调度/计算/模型/训练/服务、安装/MCP同步、全局/hooks、用户数据或根.chem-compute改动；整体goal active，本地提交不推送。


## TASK-0424 / 底层运行器持久运行恢复 / 2026-10-30

- 底层运行器可选择core持久状态端口与显式命名空间，先CAS独占原提交意图，保存原完整请求/精确transport/提交回执/接受结果并读回后返回；完整原handle可在新实例恢复状态、日志、取消和产物清单收集。当前操作授权逐次复用原门，采用当前主机时间；历史提交回执仅按原时刻重建，不授予新权限。已接受的精确请求排除requested_at后可回放原结果，不重新提交也不回退已有观察；未决意图、超时、异常或写冲突保持未决。缓存不能绕过持久记录重验，原无存储模式保持。 复用既有core CAS/hash、ops SQLite、原授权与响应绑定（OSS-0424）；无新存储/队列/授权系统、依赖/锁/vendor/legacy或科学默认。
- TEST-1026：最近0421/0422/0423专项141 passed（160.09s，生产修改前）；原新实例缺handle的RED为1预期失败；首绿23、扩展64/73/77 passed；最终385 passed/0失败错误跳过（XML 3.034s），77新增。2文件Ruff/格式/内存编译及仓库契约通过，源码/文本/diff/精确12文件/暂存/提交blob与干净核对见外部TASK-0424/receipt.json。 扩展过程中修正三处测试契约误用：日志stream必填、日志拒绝抛ValueError、无效remote binding在更早验证拒绝；未放宽生产门。一次apply_patch上下文因Ruff已移除未用import而不匹配，整块未应用，读回后精确重施。官方Python3.12 sqlite3资料下载保存；一次只读start context复核旧Windows设计根/旧图，无刷新/安装。
- 仅当前源码/合成fixture/假RemoteCommandExecutor和仓库外临时SQLite工程验证，候选能力（candidate / engineering_validation_only）不晋升。记录hash/交叉绑定不证明发行者或抵抗完整数据库重写/回滚，远端接受与最终本地写非跨系统事务；丢失接受结果仍须人工核实，不自动重发。上层adapter内存上下文、队列未决claim接管、历史逐操作回执归档、共享运营/独立身份/硬隔离、真实模型/计算/科学与生产资格及原全面审查继续开放。TASK-0373两份历史执行JSONL仍缺失，不补造。无真实SSH/调度/计算/模型/训练/远端/服务、安装或MCP同步、全局/hooks、用户数据/根.chem-compute改动；整体goal active，本地提交不推送。


## TASK-0423 / 父任务进展后的状态组入队恢复 / 2026-10-30

- 状态组入队先只读定位原项目证据根的规范意图；精确核对完整请求/计划摘要/原操作/全部任务规格后，复用原来源和结构输入重建，父任务及已有状态进展后可恢复零任务、部分或完整组。无原意图仍通过首次规划，改变请求或意图不能收养旧组；当次仅允许enqueue的授权、整组及逐项预算与core严格队列保持。 授权后、补缺项前、读回前及结果记录后重验当前证据根/完整意图/原来源/整组规格，漂移保留实际任务和证据前缀，修复后恢复；不重置已有状态，不覆盖冲突。内部授权上下文只读选项不建目录、不进入JSON schema或授予许可，缺省创建行为及原操作/意图/授权/结果格式与null规范化保持。 复用现有授权上下文、持久意图、ML完整输入恢复及core严格队列（OSS-0423），无新队列/授权系统/状态机/依赖/锁/vendor/legacy或科学默认变化；意图读取按预期长度限制，既验长度也验完整字节。
- TEST-1025：最近0420/0421/0422专项134 passed（178.05s，生产修改前完成），两次RED各1预期失败（重规划探针和原handler父running直接拒绝），首绿50 passed、扩展127 passed；最终360 passed/0失败错误跳过（XML 204.111s），55新增与普通/电化学×两日常模式四组合通过。3文件Ruff/格式/内存编译及契约通过，最终源码摘要/文本/diff/精确14文件/暂存/提交blob与干净核对见外部TASK-0423/receipt.json。 一处新测试import排序在RED前局部修正；两次RED均为原代码预期失败，首绿与扩展无实现失败。最终前增加等长度意图字节变更和定长读取、澄清共享默认描述，最终源码摘要保持；只读启动检查旧Windows索引/旧图，不刷新安装。
- 仅假模型、合成输入与仓库外临时SQLite/证据工程验收，候选能力（candidate / engineering_validation_only）不晋升。意图/队列内容不是发行者或实际执行认证；来源/证据/队列观察非原子，逐任务事务非组事务，路径检查非OS沙箱。独立持久生命周期/派发/RunnerPort/硬隔离、真实模型/科学/生产资格和原全面审查继续开放；TASK-0373两份历史执行JSONL仍缺失，不补造。无真实模型加载/训练/推理、计算/runner/SSH/调度/远端/服务、安装同步/全局/hooks、用户数据或根.chem-compute改动；整体goal active，本地提交不推送。

## TASK-0422 / 已入队状态在父任务进展后发布与恢复 / 2026-10-30

- 已入队的固定状态组可在父任务运行/完成或兄弟进展后首次发布输入、恢复部分文件；复用原历史输入重建和只读队列，核对计划内容承诺、原排名/全部来源/结构输入/准备摘要与原操作下整组精确规格，不重跑首次规划或入队。选中状态仍须未派发，项目内及显式外部来源/路径和组规格在输入前、绑定前、成功前三个操作边界重验。 复用原core范围/只读SQLite/独占发布与ML完整输入恢复（OSS-0422），无新状态机/队列/存储/依赖/锁/vendor/legacy读取或科学默认。原首次规划/准入和发布绑定/恢复合同保持。
- TEST-1024：最近0419/0420/0421专项135 passed（184.39s，生产修改前完成），两次RED各1预期失败，修正局部导入循环及新增测试的部分失败结果断言后短验2 passed；最终391 passed/0失败错误跳过（XML 402.468s），46新增及普通/电化学×两日常模式四组合全绿。3文件Ruff/格式/内存编译与仓库契约通过，最终源码摘要/文本/diff/精确14文件/暂存/提交blob及干净核对见外部TASK-0422/receipt.json。 过程日志保留初次顶层import导致的循环依赖（改为调用时导入），以及44 passed/1 failed的测试误取部分失败结果binding（生产恢复已成功；只修断言，不扩返回合同）。原外部路径先验探针对应改为拦截已有输入恢复入口，拒绝门未放宽。
- 仅假模型、合成POTCAR/收集输出与审查、仓库外临时SQLite/本地文件工程证据，仍为候选能力（candidate / engineering_validation_only），不晋升。历史内容承诺不认证发行者或真实父运行，来源/队列/文件观察非原子，路径门非OS沙箱，选中状态检查与写入非跨系统事务。状态组入队恢复仍重跑首次规划，父进展后的完整/部分入队恢复需另项验收；独立持久生命周期、调度/RunnerPort/硬隔离、真实模型和科学/生产资格及原全面审查继续开放；TASK-0373两份历史执行JSONL仍缺失，不补造。无真实模型加载/训练/推理、计算/runner/SSH/调度/远端/服务、安装同步/全局/hooks或用户数据/根.chem-compute改动；整体goal active，本地提交不推送。

## TASK-0421 / 外部模型与预测接原下一轮评估 / 2026-10-30

- 下一轮评估显式读取当前证据根内模型/预测，规范目录绑定原评估身份及恢复；原反馈CSV/收集状态/队列/旁文件仍项目内，全部路径先验后重验原固定准备、冻结分组/配方、预算和模型约定，复用原完整holdout与区间评估及候选导入/排名/恢复。 复用core范围门及原ML评估/反馈/导入排名（OSS-0421），无新依赖/锁/vendor/legacy读取或科学默认变化；公共入口单独选择接纳，共享准备/schema默认保持。
- TEST-1023：最近三项126 passed（生产修改前完成），入口RED1预期失败，green95 passed；最终444 passed/0失败错误跳过（XML 124.820s），40新增逐节点及两模式×路径/file URI四组合通过。2文件Ruff/格式/内存compile及契约通过，最终源码摘要/文本/diff/精确13文件/暂存/提交blob与干净核对见外部TASK-0421/receipt.json。 初次测试文件两处导入排序已在RED前局部修正；启动检查器只识别OSS表行，生产编辑前补明确TASK-0421表行且读回，原start-context不重建；过程记录保留。
- 仅不透明合成模型/转存预测、合成收集输出/审查和临时SQLite工程证据，不晋升；无真实模型加载/训练/推理、科学/runner/远端/服务、安装同步/全局/hooks或用户数据/根.chem-compute改动，完整性/误差/覆盖率不认证真实执行或科学校准，跨来源观察非原子。发布仍调用原planner而保留父任务未派发约束；生命周期/调度/硬隔离、真实模型与科学生产资格、0373两份历史JSONL及原全面目标开放，整体goal active；本地提交不推送。

## TASK-0420 / 外部已发布状态接原只读收集与标签冻结 / 2026-10-30

- 原只读收集接当前调用者显式目录，与保存准备的规范范围相等后重验完整来源/固定输入/整组完成run与七产物/发布及收集文件；范围先验、历史排名及发布路径先于领域恢复，清单不授予权限。正常父进展不重计划/入队/发布，原独立审查/状态绑定、双状态反应标签及结构反应分组冻结保留发布证据。 复用core范围门/只读SQLite、原ML完整恢复和VASP审查/标签/ML冻结（OSS-0420），无新依赖/锁/vendor/legacy读取；共享admission及共用恢复默认保持。
- 最近三项110 passed、入口RED1预期失败；首绿81 passed（21初始新增与60原收集），扩展48 passed。顶层import排序和未用_records导入已局部修正，无生产门放宽，过程说明保留。TEST-1022：最终380 passed/0失败错误跳过（XML 349.540s）；48新增逐节点，两组普通/电化学×assist/reproducible四组合均实际通过。2文件静态/格式/内存编译及契约、最终源码摘要/文本/diff/13文件/暂存/提交blob及提交后干净核对见外部TASK-0420/receipt.json。
- 仅假模型/合成POTCAR与输出/临时SQLite及合成独立审查门工程证据，不晋升；队列声明/审查引用不认证真实执行或科学资格，文件/队列非原子快照，无真实模型/计算/runner/远端/服务、安装同步/全局/hooks或用户数据/根.chem-compute改动。本地提交不推送。下一轮评估外部范围、发布父任务限制/生命周期、调度/硬隔离/真实模型与科学生产资格、0373两份历史JSONL及原全面目标仍开放，整体goal active。 复用外部参数化收尾助手，未新增产品流程。

## TASK-0419 / 外部状态任务接原可恢复输入发布 / 2026-10-30

- 原发布schema拒绝外部目录。本项选择接纳并规范范围，全部路径在领域/计划读取前先验，复用完整原计划/排名恢复与原操作/整组规格绑定；外部来源在输入发布前、任务绑定前、最终成功前重验，漂移停止并保留实际文件，固定摘要显式恢复。无声明/null原身份与内容保持，共享默认和收集不扩权。
- TEST-1021：最近三项94 passed；入口RED1预期失败；首绿54 passed（初始4新节点及原发布），扩展47 passed；最终349 passed/0失败错误跳过（XML 331.348s），47项新增与四组合逐节点核对。三边界模型/环境漂移保留0/6/7文件后恢复、六种写前后中断、完整/部分新源码进程无模型/写队列/runner恢复、并发/字节mtime保持及路径/来源/结构任务拒绝通过。新测试两处import顺序已局部修正，无生产门放宽。2文件静态/格式/内存编译及契约通过，源码摘要一致，精确文件/暂存/提交blob与干净核对在外部收据。
- OSS-0419复用core范围门/独占发布/只读SQLite、原VASP发布及固定计划/完整ML恢复，沿用官方pathlib证据，无新依赖/锁/vendor/legacy读取。原发布仍要求未派发父任务计划；单文件独占非组原子，收集/下一轮及全面目标继续。本轮假模型/合成POTCAR/临时SQLite及仓库外文件工程验证，无真实模型/计算/runner/远端/服务、安装同步/全局/hooks或用户数据/根.chem-compute改动，不晋升。本地提交干净，不推送；外部收尾助手复用。

## TASK-0418 / 外部状态队列接入原只读进展检查 / 2026-10-30

- 原检查schema拒绝外部目录，共用输入恢复未向排名传范围、重建准备时也漏绑定。本项仅检查入口显式接纳并规范目录，先验提交摘要再保存原规范操作身份，复用原排名路径先验/完整来源恢复和准备重建，最后读取原精确任务/依赖快照。正常父/状态进展不重计划/入队，来源/环境/结构/任务漂移拒绝；共享恢复默认与发布/收集不扩权。
- TEST-1020：最近三项93 passed；预期RED1 failed；首绿106 passed，扩展133 passed；最终435 passed、0失败/错误/跳过（XML 421.362s），31项新增及四组合全绿。扩展测试尾段误插引起F841/F821和局部import顺序问题已修，首绿收集前仅有初始四新增节点，不冒称覆盖最终文件；无生产门放宽。3文件静态/格式/内存编译及契约通过，最终来源摘要一致，精确文件/blob/提交后干净核对在外部TASK-0418收据。
- OSS-0418选择现有core范围门/只读SQLite、原ML/VASP输入恢复及状态观察，复核前项官方pathlib证据，无新依赖/锁/vendor/legacy读取。复用外部收尾助手；本轮假模型/合成fixture/临时SQLite工程验证，不晋升，无真实模型/计算/runner/远端/服务、安装同步/全局/hooks或用户数据/根.chem-compute改动。发布/收集/下一轮范围及全面目标继续，用户授权本地提交且干净，不推送。

## TASK-0417 / 外部状态计划接入原可恢复队列 / 2026-10-30

- 原状态入队拒绝0416外部计划，且授权记录后只复查队列冲突。本项选择性接纳目录，复用原准备/完整固定计划规范化并绑定原操作/意图/入队授权及恢复请求；持久授权后写入器打开前及后续缺失状态写前重验外部来源/范围。原SQLite逐任务事务、不可覆盖证据、冲突/幂等/并发及组前缀恢复保持；缺省/null原身份保持，共享默认不扩后续写入口或只读检查。
- TEST-1019：最近三项88 passed；预期入口RED1 failed，首次连接成功但错误保护正常新增证据的测试失败1项，限定保护原产物/worker后修复；局部import的I001已修，无生产门放宽。focused99 passed；最终496 passed、0失败/错误/跳过，XML414.784s（终端414.80s），32项新增及四组合全绿；后加4项项目路径边界以最终验收为准。3文件静态/格式/内存编译、契约及源码摘要保持/文本/diff通过，原日志/命令/XML和提交干净核对在外部TASK-0417收据。
- 六类授权后漂移、两状态间漂移均停止，保留记录及精确前缀，修复后同请求补齐；提交前后四种中断、新源码进程禁模型库/产物write/runner恢复、并发与已有状态进展保持。目录规范化同操作，另一有效目录不能收养原组，票据仅允许入队不能领取。OSS-0417复用原core/ML/VASP/campaign/jsonschema/Pydantic/pathlib/SQLite及前项官方证据，无新依赖/锁/vendor/legacy读取；外部收尾助手复用，不新增产品流程。
- 发布/只读状态检查/收集仍缺范围；共用输入恢复须同时传目录并重建包含目录绑定的准备摘要，下一轮评估也待接线。调度/独立生命周期/硬隔离、真实模型/科学/生产、0373历史缺日志和全面目标开放；组非原子、不认证来源、不晋升。用户授权本地提交并确认干净、不推送；无子agent、真实执行/远端/服务、安装同步/全局/hooks或用户数据/根.chem-compute改动。

## TASK-0416 / 外部排名接入VASP内存准备和状态计划 / 2026-10-30

- 原准备入口schema及排名恢复未接0414已可入队的外部产物。本项选择性连接两个P0只读工具，复用core范围门/ML完整恢复、原VASP内存输入生成和campaign状态编译器；规范目录进入准备内容/摘要和恢复请求，原计划/任务通过准备摘要绑定范围。状态计划保存准备入口规范化后的请求，另一有效目录也不能沿用旧摘要；缺省/null保持旧内容/摘要及返回。共享schema默认及后续写入口不扩权。
- 据当前源码修正旧交接推断：准备与计划只在内存生成结果，状态入队/输入发布/派发各有独立边界。原队列路径/旁文件、全部来源/结构反应分组、任务摘要/提案重构、未派发状态、标签角色/全部结构输入及总预算门复用，无新科学默认、存储、队列或权限系统。
- TEST-1018：最近三项97 passed；预期入口RED1 failed；首绿81 passed、扩展138 passed；最终336 passed、0失败/错误/跳过，XML272.702s（终端272.71s），31项新增及四组合逐节点确认。新源码进程无模型库/存储write/可变队列恢复、字节mtime保持；范围/来源/任务/结构/预算/摘要漂移拒绝。初次测试fixture别名及局部import的lint问题已修，事实说明保留；3文件静态/格式/内存编译及契约通过，命令/原日志/XML和提交干净核对在外部TASK-0416收据。
- OSS-0416复用原core/ML/VASP/campaign及现有jsonschema/Pydantic/pathlib/SQLite和前项官方证据，无新依赖/锁/vendor/legacy读取。只证明合成工程连接，不晋升；原状态入队尚缺范围及持久授权后来源重验，需独立接线/恢复验收；输入发布、收集及下一轮范围继续。调度/独立生命周期/硬隔离、真实模型/科学/生产、0373历史缺日志和全面审查开放。复用仓库外参数化收尾助手，验收目录清单限定深度避免遍历fixture；用户授权本地提交不推送，无子agent、真实执行/远端/服务、安装同步/全局/hooks或用户数据/根.chem-compute改动。

## TASK-0415 / 外部排名进入原历史候选重叠检查 / 2026-10-30

- 原历史候选检查未传外部目录，无法消费0414已能入队的排名。本项顶层选择性接入原显式范围，当前/全部历史路径先验后恢复排名、读取原只读SQLite精确任务集合；规范目录绑定观察摘要和恢复请求，原request/snapshot/spec摘要及身份/状态策略保持。无声明/null原结果保持，快照/队列不推导许可，其他准备/反馈入口不扩权。
- 普通/电化学两日常模式原CLI假模型→外部排名→原队列→重叠检查、新源码进程禁止模型库/存储write/可变队列恢复、文件字节/mtime保持、原任务进展重放通过；坏范围、当前/历史源池越界、内容/范围漂移先于队列读取拒绝，重算历史任务摘要仍不能绕过原提案重构。混合项目内当前排名与外部历史可读，声明规范化保持观察，另一有效声明改变观察摘要。
- TEST-1017：基线首次文件名误写0测试，修正后98 passed；RED1 failed，首绿48 passed，扩展71 passed。扩展插入辅助函数时误移参数标记，扩展轮只跑默认组合；修回后四组合另4 passed（5.416s），生产代码未变。原收尾623 passed、0失败/错误/跳过，XML250.790s（终端250.80s），其中28项新增默认节点通过；四组合补验单独记录不冒称宽回归已覆盖四项。最终4文件静态/格式/内存编译及契约通过，命令/原日志/XML和收据在/Users/yangz/Python/validation/chem-development-20261029/TASK-0415。
- OSS-0415复用原core/ML/campaign/只读SQLite及JSON Schema/Pydantic/pathlib官方证据，无新依赖/锁/vendor/legacy读取；只证明合成工程连接，不晋升。VASP准备、state_collection排名恢复及round_evaluation模型/预测仍缺显式范围，后续反馈需逐项实证；调度/独立生命周期/硬隔离、真实模型/科学/生产资格、0373历史缺日志和全面审查继续开放。临时文件/日志均在仓库外；外部参数化收尾助手复用文件集合/摘要/提交后干净核对，不加入产品框架。用户授权本地提交不推送，无子agent、真实运行/远端/服务、安装同步/全局/hooks或用户数据/根.chem-compute改动。

## TASK-0414 / 外部候选排名接入原可恢复队列 / 2026-10-30

- 原队列入口拒绝0413的外部产物目录声明，现选择性扩展其嵌套排名请求，调用原排名/路径门验证来源和固定摘要。显式目录规范化后纳入原操作身份、意图与授权引用，缺省/null保留原项目内身份；持久授权记录后、队列写入前重验完整外部排名，漂移保留已有记录且不入队。原campaign绑定、SQLite幂等/恢复和queue.enqueue授权复用，无新队列/存储/权限系统。
- 普通/电化学两日常模式原CLI假模型结果→排名→原队列、新源码进程禁止模型库和产物write恢复、并发重放及写后中断均验收；源/池/队列仍项目内，坏范围/内容/排名漂移拒绝，声明变化不能收养已绑定任务，原入队票据不能领取/派发。历史检查、VASP准备和反馈未自动扩权。
- TEST-1016：最近三项140 passed，入口RED1 failed，首绿5 passed；扩展15 passed后因测试缺SqliteQueueConsumer导入失败，补回并修测试lint后78 passed。收尾416 passed，28项新增全绿，0失败/错误/跳过，XML187.445s（终端187.45s）；4文件静态/格式/内存编译及仓库契约通过，精确命令/原失败日志/XML和收据在/Users/yangz/Python/validation/chem-development-20261029/TASK-0414。
- OSS-0414复用原core/ML/campaign/SQLite与JSON Schema/Pydantic/pathlib官方证据，无新依赖/锁/vendor/legacy读取；只证明合成工程连接，不晋升。后续历史候选检查及VASP准备的外部范围、原调度/独立生命周期/硬隔离、实际模型/科学/生产资格、0373两份历史JSONL与全面审查继续开放。用户授权本地提交并确认干净，不推送；无子agent、真实模型/runner/远端/服务、安装同步/全局/hooks或用户数据/根.chem-compute修改。

## TASK-0413 / 外部工作器结果接入日常只读评估和排名 / 2026-10-30

- 0412可从外部证据存储恢复模型并输出预测，原日常工具仍仅允许项目内产物。本项在五个只读工具注册层增加显式目录声明，复用core路径门；CSV和候选池仍项目内，历史模型/预测经原URI、哈希、模型/数据/分组和训练评估来源校验。环境本身不扩权，排名恢复必须重新声明；原领域快照/摘要及缺省/null返回形状保持，原shared schema和队列/其他副作用合同不扩展。
- 普通/电化学、assist/reproducible原候选CLI假模型输出进入评估/导入/预览/排名/恢复；新源码进程禁止模型库导入与存储write仍恢复原排名，字节/mtime保持。缺声明、非法范围/URI、source/pool越界、环境和文件内容/来源绑定漂移拒绝；无新存储/权限/模型系统和科学默认。
- TEST-1015：最近三项180 passed，入口RED1 failed；最终1997 passed、0失败/错误/跳过，40项新增全部通过，终端251.12s；两文件静态/格式/内存编译和契约通过。过程中的测试辅助模块导入路径、动态路由模块拦截及空source_refs被schema先拒绝的断言错误均修正，错误选择器未运行测试，原日志保留，未修改生产门来绕过测试。命令/XML/收据在/Users/yangz/Python/validation/chem-development-20261029/TASK-0413。
- OSS-0413复用原core/Pydantic/jsonschema/pathlib官方证据，无新依赖/锁/vendor/legacy读取。只证明合成工程连接，不证明执行者认证、实际模型性能、OS沙箱/并发快照或科学/生产资格，不晋升。下一处为ml_queue_admission._schema仍拒绝外部排名声明，队列接线需独立验收；其他整体缺口与0373缺日志保持开放。用户授权验收后本地提交保持干净，不推送；无子agent、真实模型/runner/远端/服务、安装同步/全局/hooks或用户数据/根.chem-compute修改。

## TASK-0412 / 独立证据存储连接候选工作器 / 2026-10-30

- 原0411可在独立证据根发布，0409工作器却将所有来源/产物限制在项目，本项补原core请求可选显式只读目录。声明进入原完整摘要和run.execute精确命令授权，无声明/None保留原v1摘要；当前证据根本身不扩权，旧精确命令票据不能覆盖变化。core在预检前后检查，CLI只传同一声明，ML原始来源和候选池保持项目限制；ops外部profile根精确匹配声明，逐次读重验后仍委托原存储清单/哈希/namespace，write恒拒绝。
- 普通/电化学合成归档经原日常发布工具生成交接，实际候选CLI用假模型生成原预测，进入原导入/排序；保存启动请求/预测后，新源码进程禁止模型库及存储写入仍恢复相同排名，字节/mtime不变。范围漂移、源/池越界、父遍历/源码/缺失/符号链接/原精确票据拒绝；启动后漂移保留started/failed，无完成bundle、不自动重跑。
- TEST-1014：最近三项179 passed，缺入口RED1 failed，首绿2 passed、扩展95 passed、日常工具连接2 passed、恢复16 passed；最终专项49 passed，其中40项为本次新增。ML与CLI全包及直接相关core/ops收尾1994 passed、1既有研究证据前提skipped、0失败/错误，XML105.206s（终端105.23s）。8文件Ruff/格式/内存编译、仓库契约及文本/diff通过；完整命令/日志/XML/研究证据及收据在/Users/yangz/Python/validation/chem-development-20261029/TASK-0412。
- OSS-0412复用原core/ML/ops、Pydantic和pathlib（PSF）；官方3.12文档确认包含判断仅词法，因此保留原严格解析/父遍历及各级symlink检查，不新增依赖/锁/vendor/legacy读取。公开合同、组件/接口和工程可用边界更新；无新CAS/授权系统或方法默认，candidate/engineering_validation_only保持，不晋升。
- 下一处源码证据为ml_train._check_artifact_path仍把模型/预测文件限项目，工作器输出在外部证据根，后续日常排序范围接线继续开放；原queue/RunnerPort调度、独立生命周期/硬隔离、真实模型/科学/生产及全面审查也未完成，0373缺日志不补造。用户已授权每项完成后提交并保持干净，本项据此本地提交，不推送；无真实模型/runner/远端/数据库服务、安装同步、全局/hooks或用户数据/根.chem-compute修改。

## TASK-0342—TASK-0411 积累完成工作合并提交收尾 / 2026-10-30

- 用户已明确授权本地提交并要求每项任务结束工作区干净，覆盖此前本轮不提交限制；不推送。此次不新增能力任务或改变能力成熟度，合并提交268项原有改动：电化学标签及来源/分组冻结、逐行评估和候选排序、可恢复队列与收集反馈、训练归档/交接/工作器及日常发布工具，附既有文档/方法/依赖锁和仓库外环境布局说明。原TASK-0342/0343/0344复用，历史“未提交”原文保留。
- TEST-1013：现有主环境和原focused runner，显式外部pytest-target及--no-install；ML全包加本次改动的campaign/core/VASP/CLI/ops专项和直接相关旧回归共4324 passed，0失败/错误/跳过，XML耗时692.827s。166份Python文件Ruff、格式与内存编译及仓库契约/文本/diff通过。首次格式探测有一份既有修改文件未规范化，限定修正后语法树相同；不启用hooks、不做全仓自动格式化。
- 原268文件完整备份/摘要、差异、精确命令/日志/XML及提交前后核对在/Users/yangz/Python/validation/chem-development-20261029/commit-closeout-20261030。旧各任务收据及研究/复用决策沿用，无新依赖安装或legacy检查。TASK-0373缺失的两份真实execution JSONL仍开放，本轮未选历史真实日志测试，未补造证据。
- 仅当前源码、合成fixture、假模型/runner及外部临时存储的工程验证。无真实模型加载/训练/推理、计算、远端、服务数据库、安装/注册/同步MCP、全局配置或用户数据/根.chem-compute改动；无科学或生产晋升。独立证据根到候选工作器、调度/硬资源隔离与原全面目标继续开放，整体active。

## TASK-0411 / 日常工具发布归档并持久保存恢复检查点 / 2026-10-30

- 原0410领域发布已可用，本次接入两项日常MCP工具，固定归档文件/摘要补原请求正文；项目来源、显式外部证据根、存储和独占新尝试目录先验。原归档/模型/验证预测写入、原误差重算和模型交接保持，未扩大原object_store.write许可或增加研究准入；工作器只读端口不改，默认领域调用不写新记录。
- 可选确认回调在原读回后持久保存回执前缀；对象写前/回复/检查点/完整结果逐文件独占发布。显式原检查点+新尝试目录续接先逐项重读，不自动接纳未决对象；写后丢回复、读回或检查点/清理失败保留准确已确认进度、最后回复和未确认记录路径/摘要。新源码进程/stdio禁止模型库仍可恢复并只读重验，完整检查点不需当前写许可；未完成请求仍固定原票据，不自动换票。
- TEST-1012：最近三项151 passed、入口RED1 failed；本次测试先修指标识别、票据scope及路由schema预期，修复回执须按JSON模式恢复不可变字段的实际缺陷。发布/原领域110 passed后，ML全包和直接相关工具/路由/工作器/存储收尾1911 passed，XML耗时97.292s。最终复核发现宽证据根可能覆盖源码目标，抽取原项目排除规则并对每个具体目标复用；新增5项边界及相关工具89 passed，终端29.44s，原项目根等价专项3 passed，XML耗时0.841s。失败原日志、精确命令/XML/6文件静态/格式/内存编译/契约与旧dirty保护均在外部TASK-0411/receipt.json；不重复0373已缺历史日志验收。
- OSS-0411沿用原core/ML/ops、JSON Schema/Pydantic和标准库；官方Python3.12目录独占/hard-link语义作参考，无新依赖/锁/vendor/legacy读取。工具文档、06契约、组件/接口/能力边界同步，candidate/engineering_validation_only保持、不晋升。路径门非OS沙箱、来源非跨源快照、逐份发布非事务/断电保证，128MB单记录与payload预算非硬隔离。独立证据根到现有项目内候选工作器的范围衔接、队列调度/独立运行生命周期、真实模型及科学/生产资格和全面审查继续开放；整体active，无PR/提交推送。

## TASK-0410 / 训练归档发布衔接验证评估与模型交接 / 2026-10-30

- 原归档、模型提取、验证预测、评估和交接各自可用，但测试仍手工拼接多次写/读。本次ML领域组合原归档写入、原产物端口、原验证导出/评估及交接，返回三份原存储回执与完整交接；实际模型引用、冻结数据/配方/结构反应组/参考证据、训练评估/方法来源保留。普通/电化学发布结果可直接接原假模型候选推理、导入和排序。
- 派生模型/预测写请求不扩大原profile/namespace/ticket/operator/purpose/command/producer；每次真实写调用前消费原object_store.write准入，工作器存储端口仍只读。已写对象必须原hash-pinned读回核对完整内容/上下层角色/运行/授权引用；原验证读边界仅增加可选返回完整回执，既有调用行为保持。显式预算包含三份payload保守上界，非硬内存/磁盘隔离。
- 非跨对象事务；失败保留阶段、已确认原回执、最后尝试及原回复，缺回执/读回失败不标完成、不盲目重试/覆盖/删除。调用者显式带检查点恢复时逐项先重读，只继续后续写；实际预测键待模型身份确定后准入，不用虚构摘要误拒绝精确命名空间。完整回执可新源码进程禁模型库重验，无写入或授权续期；来源文件仍须保留。
- TEST-1011：0407/0408/0409基线211 passed；缺入口RED1 failed；初轮28 passed/2 failed源于本次电化学指标预期与预览字段断言错误，修正后30 passed；原候选链32 passed；扩展及原验证120 passed；收尾1643 passed、44项本次新增全绿、0失败/错误/跳过/deselected，55.73s。4文件Ruff/格式/内存编译、仓库契约、diff与261项旧dirty保护见外部收据；未重复选择0373历史真实JSONL测试，缺失继续开放。
- OSS-0410复用原core/ML/ops端口与Pydantic/标准库，官方scikit-learn 1.9.1持久化约束为行为参考，无新依赖/锁/vendor/legacy读取。06契约、组件/接口和能力边界更新，无PR或能力晋升。仅合成外部临时存储/假模型工程验证；日常发布工具入口、队列调度、独立运行生命周期/硬资源限制、真实模型与科学/生产资格及全面审查继续开放，整体active，未提交推送。

## TASK-0409 / 候选推理连接显式工作器并保存可恢复排序输入 / 2026-10-30

- 原候选推理/恢复与排序已有实现，0408统一工作器只支持训练。本次ML插件接原候选推理，core在原授权/启动占用规则下提供可选应用端口与有界多产物；CLI仅注入ops项目本地只读原存储委托，ML不构造存储或直接执行进程。预检重验原归档交接、候选池/特征/分组/预算但不加载模型，启动记录写入后才原样调用受限恢复与逐树预测。
- 输出完整推理回执与原prediction_bytes，原导入/排序直接消费；原数据/配方/实际模型/训练评估/候选行/方法及来源绑定保持。所有输出名和合计字节先验，单项ID不变，多项ID绑定文件名；第二文件发布失败保留第一文件/启动与失败记录，不生成完成bundle、不重跑。只读端口检查原始根/对象/清单/各级symlink后委托原hash/metadata，拒绝写；原profile根格式不迁移。目录检查抽取core，原训练路径复用，科学方法/默认信任不改。
- TEST-1010：最近三项207 passed；入口RED1 failed。初次接线60 passed/1 failed，外部直接预检确认把存储根当文件检查；加原目录范围门后61 passed。边界43 passed，完整新增47 passed；收尾1631 passed、1项原研究证据前提skipped、0失败/错误/deselected。新进程禁用模型库仍重放普通/电化学预测和原排名，无重读模型执行。完整命令/XML/静态/格式/内存编译/契约/文本/diff及255项旧dirty保护在外部receipt；0373历史两项真实JSONL缺失不补造，本轮未重复选其测试。
- OSS-0409复用原领域/共享执行和存储及官方scikit-learn/skops边界，无新依赖/锁/vendor/legacy读取。06契约及组件/接口/能力边界更新，保持candidate/engineering_validation_only、不晋升。仅假模型/假树/合成外部临时存储；训练输出到独立模型/评估交接的编排、原队列调度、独立进程恢复、硬资源隔离、可信执行/来源与科学/生产资格、全面审查继续开放；整体active，未提交推送。

## TASK-0408 / 显式训练工作器连接统一命令与可收集归档 / 2026-10-30

- 原fit、归档与收集解析已存在，缺少统一可显式调用的入口。本次沿原插件注册接入当前进程工作器：核心复用原操作授权与独占文件发布，ML仅连接原冻结清单/训练/规范归档；统一命令支持只读授权范围检查和显式执行。未增加通用runner或伪称调度闭环。
- 请求摘要绑定完整来源/身份/预算，领域构造前检查项目范围与符号链接；预检前后按本机当前时间复核原授权。外部尝试目录原子占用，训练前持久写启动回执，输出接原ArtifactBundle；已有目录、训练/序列化/发布失败均保留、不自动重跑或覆盖。存储预算包含4MB记录开销，启动回执明确resource_limits_enforced=false，外层仍需提供进程与硬资源限制。
- TEST-1009：最近0405/0406/0407专项187 passed；缺入口RED1 failed；初轮27 passed/1 failed发现原收集器仅支持mae/rmse，新增执行前明确合同检查并修正本次fixture。最终本次60项专项全绿；ML/CLI全包及直接相关core收尾1613 passed、2项0373已登记历史JSONL缺失failed、1项原研究证据前提skipped、0 errors/deselected，31.521s。未制造历史证据或削弱测试，完整非全绿结果保留；静态/格式/内存编译/契约/文本/diff和249项旧dirty保护见外部收据。
- OSS-0408复用既有Typer/Pydantic/标准库与原共享授权/插件/发布/领域实现，无新依赖/锁/vendor/legacy读取。06契约及组件/接口/能力边界登记，不改变candidate/engineering_validation_only、不晋升。仅假模型和合成外部临时工程验证；原队列调度接线、独立进程恢复、硬资源隔离、实际模型与科学/生产资格、0373历史证据及全面审查继续开放；整体active，未提交推送。

## TASK-0407 / 提交响应绑定原请求后才接纳运行句柄 / 2026-10-30

- 沿训练执行接线调查确认原fit/候选推理仍无生产调用，通用本地进程runner也未实现；未用组合函数冒称worker闭合。转先修复共享上游：原campaign适配器只比较响应内部run_id，错误请求/任务/profile句柄可进入后续查询、取消和收集，失败分支读取不存在的failure_message。
- core复用原响应重构门，绑定提交前独立快照的请求/任务/profile/远端namespace与显式规范上下文/链，拒绝删除/替换/注入及未来阶段声明；无研究上下文的日常路径继续支持。适配器重验并脱离原可变输入和响应，原授权与收集计划保存独立记录；重复run_id不覆盖不同句柄/请求/计划，精确幂等回复保留已有观察。底层已调用后均保持submission_uncertain，原队列占用不释放、不自动重提/取消。
- TEST-1008：最近0404/0405/0406专项158 passed；错误身份RED3 failed；首绿102 passed。扩展两轮各4 failed源于新远端夹具不满足原工作目录/不可变staging条件，随后1 failed为issue工厂误传dict引用；仅修正fixture，日志全部保留。最终1439 passed，104项本次新专项，12项外部集成deselected，0失败/错误/跳过，67.09s；原campaign全包、相关core/ops runner/授权/队列及ML入队工具，静态/格式/内存编译/契约/文本/diff和保护见外部receipt。
- OSS-0407复用Pydantic官方重构与原core/campaign队列权威，无新依赖/锁/vendor/legacy读取；07契约及接口登记更新，无PR或能力晋升。仅假运行器/内存/仓库外SQLite工程证据，不认证真实运行/返回者身份或科学/生产资格。活动表持久恢复、训练worker接线、硬资源隔离、0373历史JSONL和全面审查继续开放；整体active，未提交推送。

## TASK-0406 / 收集的随机森林归档接入原引擎分析 / 2026-10-30

- 原引擎只能解析reported数值JSON，原训练适配器的规范归档直接被拒绝。现从原collect委托返回的ArtifactBundle接入parse/analyze：绑定归档角色/媒体、bundle运行与全体生产者/运行、唯一归档和产物身份，验证字节后复用原严格解码/冻结来源/结构反应分组/固定validation矩阵；重算原单目标MAE/RMSE。原误差算法仅提取共享私有函数，AST对照证明算术与其余评估逻辑等价。
- 原reported指标路径保留，其他JSON仅留在files，不能覆盖training_archives内的重算指标。保留归档/数据集/配方/清单/分组/验证行、方法、来源、计划模型引用及内嵌模型摘要；不把计划引用替换成实际模型登记。只读解析不加载模型/不写存储，新进程禁用sklearn/skops导入仍可重读普通及电化学结果。
- TEST-1007；1523 passed，43项本次新专项，0失败/错误/跳过/deselected，50.786s。最近0403/0404/0405专项基线197 passed；原引擎拒绝RED1 failed；首次修复用错清单摘要属性导致1 failed，改为原规范清单摘要后相关168 passed，最终新专项43 passed。所有中间结果保留在外部日志，不当作最终通过证据。
- OSS-0406复用原core文件校验、域归档/训练数据读取和原误差计算，标准库JSON/Pydantic，无新依赖/锁/vendor/legacy读取。06契约登记新增解析行为；无PR或能力晋升。原worker执行接线、硬资源隔离、实际模型/运行真实性、跨源原子性、科学资格/生产可用性、0373历史JSONL和全面审查继续开放；整体active，未提交推送。

## TASK-0405 / 本地产物特殊字符路径的编码与不可变恢复 / 2026-10-29

- 原本地存储直接拼接file URI，路径中的%/#/?、空格和Unicode无法可靠交给原核心/ML解码器。新object/manifest引用复用Path.as_uri；原对象定位、内容寻址、schema和端口字段保持，08契约记录v1行为修订。无新解码器/存储/工具/执行入口，profile根的原构建约定未迁移。
- 旧持久清单只允许当前哈希绑定对象路径的精确原始拼接形式或新规范形式；原内容/清单预期哈希、全部元数据、授权和幂等门保持。读回/原授权重试不重写对象/清单，保留原object_uri、产物ID、摘要、来源/授权引用；返回manifest位置正确编码。旧歧义URI不自动修复，也不承诺可直接供通用URI消费者解引用。
- TEST-1006；580 passed，46项本次新专项，0失败/错误/跳过/deselected，34.228s。最近0402/0403/0404专项基线249 passed；初次新测试因ops测试目录不在导入路径而收集错误，改用现有runpy模式复用原fixture；原存储根#路径RED1 failed/37 deselected，修复首绿53 passed。最终覆盖新旧清单独立进程重开、特殊根/对象名、读取/幂等不写与重算摘要后的URI替换拒绝；合成普通/电化学、assist/reproducible到原工具/队列及新源码进程恢复通过。全部假模型和仓库外临时存储/SQLite，无真实训练/推理/远端。
- OSS-0405复用Python3.12官方Path.as_uri及原core/ops/ML端口，无依赖/锁/vendor/legacy代码读取；原成熟度不变、不晋升。真实模型兼容性/worker接线、硬资源隔离、旧歧义引用显式迁移、跨源原子快照/并发替换、0373历史JSONL和全面审查继续开放；整体active，未提交推送。静态/契约/文本/diff及236项旧dirty保护见外部收据。

## TASK-0404 / 原产物文件引用接入日常ML评估排序与队列 / 2026-10-29

- 原本地ArtifactStore返回file URI，但既有ML工具仅接受普通绝对路径，原存储产物进入候选排名时即拒绝。现在复用core.local_reference_path取得与域读取相同的路径，再执行原项目范围/父段/存在/各级符号链接检查；查询/片段/控制字符和非本地引用拒绝，原uri/回执/摘要不重写，CSV source_path仍只接受普通绝对项目路径。无新存储、队列、工具或执行入口。
- 原存储的合成普通/电化学模型与预测经既有评估、候选导入、排序、排名JSON恢复及原SQLite队列入队；新连接重读及幂等重放保持实际模型、冻结数据/分组、方法、候选与推理来源绑定。新源码MCP进程能只读恢复/重排，无假后端注入；工具阶段不增加假加载/预测调用。仅queue.enqueue授权，runner派发仍禁用。
- TEST-1005；463 passed，69项本次新专项，0失败/错误/跳过/deselected，188.587s。最近0401/0402/0403专项基线252 passed；原存储URI排序RED1 failed，修复GREEN1 passed；扩展178 passed、补充19 passed/50 deselected。首次两轮扩展验收各462 passed/1 failed，独立复现1 passed；隔离为本次fixture先替换准备函数、后首次加载生产工具导致按值导入的模式闭包泄漏。调整工具先初始化后再替换，隔离GREEN70 passed，产品校验不放宽。直接相关工具/存储、静态/格式/内存编译/契约/文本/diff与旧234项dirty保护记录在外部receipt。
- OSS-0404：复用原core解析器/路径门/ArtifactStore/ML工具/队列和标准库urllib.parse，已读Python3.12官方文档，无新依赖/vendor/legacy读取。仅工程candidate，不晋升；未真实加载/训练/推理/runner/远端/MCP安装同步。原存储特殊字符路径编码、并发替换/跨源原子快照、真实模型兼容性/worker接线、科学资格、0373历史JSONL缺失及全面审查仍开放，整体active；未提交推送。

## TASK-0403 / 恢复模型生成候选预测并接原排序 / 2026-10-29

- 补齐原受限恢复到候选预测的断点：原来源重放后按冻结配方投影有限候选特征，显式预算及单位一致性检查后恢复新对象，顺序逐树预测；标准库fmean/pstdev生成均值/总体标准差及显式uncertainty_sampling分数。原候选池校验/JSON上下文抽为内部复用，原恢复类型/版本/信任门保留；不重建存储或排序。
- 调用方经原已授权ArtifactStore保存JSON后，新只读交接逐字节核对并进入原候选导入与排序；已知标签精确排除和标签身份角色保持。请求/回执可JSON恢复，新源码进程禁止模型库导入仍能重读；推理/恢复回执摘要随原提案来源保留。
- TEST-1004；1419 passed，82项本次新专项，0失败/错误/跳过/deselected，41.355s；最近0400/0401/0402基线249 passed。缺入口RED、首轮2失败源于本次回执构建误把原不可变tuple当Python list，改为保留原生对象；随后首绿3 passed，扩展315 passed，补充79 passed，单树/原单位3 passed。仅合成来源/假加载器/假树/外部临时存储，未真实加载或执行模型。
- OSS-0403：官方sklearn预测/estimators_和标准库统计，原受限恢复/候选导入/排序/core产物，无新依赖/vendor/legacy读取。版本化三个显式方法配置，不静默选择科学策略。仍candidate/engineering_validation_only，不晋升；树间离散度未校准，单位仅声明与原unit字段一致性，不是执行认证或科学资格。原worker接线/真实模型兼容性、硬资源隔离、0373历史JSONL缺失及全面审查继续开放，整体active，未提交推送。

## TASK-0402 / 原归档随机森林的受限模型恢复 / 2026-10-29

- 当前归档只恢复字节，尚不能交给后续候选推理。新增显式恢复域入口，重放原交接及来源/实际产物后复用已恢复上下文；旧交接公开签名、校验和结果保持，不重复读取归档，旧只读接口不调用加载器。
- 原未压缩ZIP先检查成员/总字节/schema字节、深度和节点预算，拒绝重复/缺失schema、压缩/加密/异常名称、重复JSON键和非有限值。精确绑定原skops/sklearn版本；官方类型审计必须为空，loads仅trusted=[]，不把扫描结果作为信任列表，无pickle/joblib回退。加载后核对精确森林/树类型、全部参数、唯一树对象和拟合形状；兼容性警告中止，返回对象及绑定来源的恢复回执，不训练/推理或写入。
- 最近0399/0400/0401基线259 passed；缺入口RED1 failed；假加载路径首绿3 passed。扩展初版234 passed/1 failed为runpy后测试比较不同dataclass类实例，改为核对真实后端各接口身份后237 passed；补充预算/读取/树身份13 passed/85 deselected。静态初版导入/排序/单行测试格式已修正；最终统计见TEST-1003和外部receipt。
- 新源码进程禁止导入真实模型库，显式注入假加载器仍可重放并得到新对象；普通/电化学来源均覆盖。复用原产物/交接和官方skops/Pydantic/标准库，无新依赖/vendor/legacy；官方0.16.0资料与本机API/许可见OSS-0402及外部研究记录。
- 新入口是反序列化操作，只供另有授权的worker显式调用，未接CLI/MCP/runner，不扩展旧只读入口。不证明任意恶意模型安全、硬资源限制、真实恢复兼容性/训练推理/运行记录/科学资格；本轮全部假加载器与合成容器。受信来源、进程隔离及后续对象再验证仍必要；候选推理/评分/校准和全面审查、0373历史证据缺失继续开放，整体目标active，未提交推送。
- 收尾实测：1283 passed，98项本次新专项，0失败/错误/跳过/deselected，24.54s；直接相关静态、格式、内存编译、契约、文本和diff检查通过，旧内容保护及精确命令见外部receipt。


## TASK-0401 / 归档评估结果显式交接到模型记录与候选排序 / 2026-10-29

- 原归档计划模型引用与实际存储模型ID不同，直接送入旧preview会被拒绝。新增只读结果交接：重放0400验证，复用已恢复归档上下文，不重复读取归档；原训练准备和计划引用保持原样，单独映射到新观测结果合同与实际产物ID。
- 复用原训练preview工厂及模型记录包工厂，派生模型摘要/大小/格式/存储、特征配方、原参数/种子/资源/停止条件、冻结分区与来源哈希、重算指标/目标/方向。模型包保持工程审查、禁止外部登记或晋升。原评估公开签名和所有读取/指标门保持，私有上下文回传仅供本交接使用；AST等价证据在外部收据。
- 普通及完整电化学来源的交接结果实际进入原候选导入与排序，生成实际模型绑定的候选提案；候选分数及不确定度只来自合成文件。JSON及独立源码进程可恢复交接和排序，禁止模型库导入；改摘要不能掩盖映射、记录、指标、分组、来源漂移。读取失败直接传播，不写入/自动重试/删除，恢复原临时内容后可重新读回。
- 最近0398/0399/0400基线289 passed；缺入口RED1 failed；初次GREEN因Literal上不支持strict约束收集失败后改为显式false类型校验，路径首绿3 passed。扩展初版270 passed/1 failed为测试取错临时profile路径，改用原读回URI后271 passed；指标目标与合同补充5 passed/67 deselected。最终收尾结果见TEST-1002与外部receipt；静态导入/导出排序仅修本轮文件。
- 复用当前内部接口、Pydantic/标准库及0399留存的官方持久化原文，无新依赖、vendor或legacy读取。仅工程验证，不认证训练/推理/运行记录、外部注册/部署、科学资格或生产晋升；原本地来源和产物需保留，无跨源事务/硬内存限额。真实执行入口、受信模型恢复与候选推理/校准、全面审查及0373历史JSONL缺失继续开放；整体目标active，未提交推送。
- 收尾实测：1185 passed，72项本次新专项，0失败/错误/跳过/deselected，21.11s；直接相关静态、格式、内存编译、仓库契约、文本和diff检查通过，保护结果见外部收据。


## TASK-0400 / 归档验证预测接入原逐行误差评估 / 2026-10-29

- 新只读接口重读原归档与独立模型产物，模型字节/角色/媒体类型/producer/run和上下层回执必须与归档一致；生成原row_predictions.v1规范JSON，绑定完整冻结数据/配方/目标、实际存储模型ID和原训练/验证/评估引用。计划模型引用仍保留在原归档，不改原训练请求，也不将归档ID冒作模型ID。
- 模型和预测由调用方经原已授权ArtifactStore保存；新接口仅read。评估请求绑定三个原read请求和显式预算/指标，先重读并验证保存预测与导出字节完全一致，再调用原逐行评估器重算完整validation误差；指标序列必须与原训练准备相同，无mae_ev到mae的隐式映射、重新选指标、test评估或不确定度推导。
- 新回执包装原请求和原评估回执，以规范摘要绑定；恢复需重读来源/归档/模型/预测并重算，原始类型比较避免复制NaN/bool被归一后接受。独立源码进程禁止导入sklearn/skops仍可重放。复用原存储/归档/评估器与Pydantic/标准库，无新依赖、存储、指标算法、执行器或legacy读取；OSS-0400与方法配置记录边界。
- TEST-1001；最近0397/0398/0399基线253 passed in2.72s；缺入口RED1 failed in0.84s，首绿1 passed in0.56s；扩展261 passed in4.71s，电化学等补充5 passed/74 deselected in0.83s。最终1113 passed，79项本次新专项，0失败/错误/跳过/deselected，18.55s。初次静态导入/未用变量/单行格式已修正；未放宽生产断言。局部静态/格式/内存编译、契约/文本/diff和216项旧dirty/HEAD/index保护见外部收据。
- 只证明归档预测到原本地误差评估的工程链；模型路径仍为假估计器/假序列化器，不证明真实推理、训练/运行记录真实性或科学资格。原评估器本地文件范围不变，源CSV须保留；原归档数据限额与调用方评估读取预算分别执行，不宣称底层I/O/硬内存/跨源原子性。独立产物分别保存，无自动重试/删除/回滚；外部模型登记、候选推理/排序接线、真实执行入口、全面审查及0373历史JSONL缺失继续开放，不晋升，未提交推送。


## TASK-0399 / 训练结果通过原产物接口归档与只读恢复 / 2026-10-29

- 内存训练结果可编为单个不可变归档：显式skops输出格式/精确版本、原训练请求/清单、模型字节/摘要、声明的训练/验证/评估身份和行绑定预测联合保存。序列化前重验来源/分组/固定分区/预算、结果数据/版本、估计器全部参数/拟合形状/树数及行身份；复用0398非执行预检，原fit/predict行为保持。
- 复用core原ArtifactStore请求/授权/准入和不可覆盖协议；写入前验证canonical内容与元数据，返回后核对回执/内嵌产物身份。JSON读请求可在独立源码进程用新适配器恢复；重验内容/清单哈希、规范编码、字节预算、原CSV来源和分组。不加载模型、不调用skops.loads、不导入归档提供的信任名单、不执行推理。
- 选择官方skops.io.dumps、标准库JSON/base64及原存储；新懒加载归档可选依赖与独立方法配置，不vendor、不读取legacy。仓库外离线解析，仅合入本包及新skops0.16.0块，其他package块逐字节保留，无安装/同步。OSS-0399记录MIT许可和官方API；官方库只对合成标量字典做dumps核对，无模型执行。
- TEST-1000；最终1010 passed，108项本次新专项，0失败/错误/跳过/deselected，10.31s。基线231 passed；缺模块RED1 setup error；新增行身份必须先于序列化和整数0不得作执行标记两项反例先2 failed后修正；扩展204 passed及补充6 passed。初次收尾选择器路径错误导致0 tests/exit4，按rg返回的core路径修正；外部锁合并脚本初版按包名丢失多版本块，外部校验拒绝后修正为保留原块，入仓前/后离线检查均通过。Ruff仅修本轮导入/导出排序，静态/内存编译/契约/文本/diff及212项旧dirty保护见外部收据。
- 归档角色ml_training_archive，保留计划模型引用，不冒作已注册模型产物或执行证明。运行引用仅绑定声明；来源须保留，无跨源原子快照。调用方读取预算在port返回后/JSON前，序列化和底层I/O分配未设硬限制。失败不自动重试/删除，写入确认失败不代表未写。仍candidate / engineering_validation_only，不晋升；真实训练/加载/候选推理/原执行入口及全面审查、0373历史JSONL缺失继续开放，未提交推送。


## TASK-0398 / 冻结矩阵接入显式随机森林领域适配器 / 2026-10-29

- 新版本请求绑定原训练清单和精确scikit-learn 1.9.x版本；18项构造参数必须显式提供，核对种子/CPU预算、特征/样本数及float32溢出。复用原来源/分组/固定分区读取；只向fit传训练特征/目标及显式均匀权重，predict只接验证特征。结果为内存估计器、原完整清单/数据和行绑定的有限一维验证预测，不保存/加载模型或生成运行证明。
- 复用官方RandomForestRegressor算法，懒加载random-forest可选依赖；无新森林、拆分、指标、runner/存储/授权。仓库外先解析锁文件，只取本包及scikit-learn/threadpoolctl三个相关记录，其余原package块逐字节保留，仓库离线lock --check通过；无安装/同步。OSS-0398与版本化工程方法配置记录支持子集、float32转换/均匀权重及不确定度未推导边界。
- TEST-0999；886 passed，102项本次新专项，0项deselected、0失败/跳过，pytest耗时9.90s。最近三项及事务窄修复基线278 passed；缺入口RED1 failed，首绿1 passed；初版92 passed，补充后101 passed，最终含原评估器误差重算和JSON恢复。新增映射输出反例先1 failed后修正；首次fixture误用原生校验传JSON列表造成1 setup error，改按原JSON接口构造，未放宽生产门。静态/格式/内存编译/契约/文本/diff及保护见外部收据。
- 无真实fit/predict或科学计算；只调用记录型假估计器。未接CLI/MCP/worker执行入口、硬内存/墙钟限制、模型持久化/恢复或候选推理，不授予执行权、认证发行者或晋升科学/生产资格。整体及原全面审查继续，0373历史两项JSONL缺失不补造；未提交推送。


## TASK-0397 / 冻结训练准备接入清单与固定分区读取 / 2026-10-29

- 新版本本地清单绑定完整训练准备、显式模型参数/finite_float64编码/读取预算和派生数据摘要。读取器重验既有冻结/标签来源/逐结构成员分组/训练预算，按冻结特征与行顺序生成有限数值训练/验证矩阵，保留行哈希、原行号和分组；其余分区只返回计数，不暴露测试值，不随机重分区/缩放/填补。
- 原ML引擎输入校验消费新清单并拒绝源漂移/读取失败；原独占物化仍只复制清单。日常只读工具先检查项目来源路径，返回清单/摘要与重放请求，不写文件/执行训练。原无版本通用清单保留；显式未知版本拒绝。复用现有CSV/冻结/准备/文件入口与Pydantic，无新依赖/legacy/模型执行器。
- TEST-0998；898 passed，59项本次新专项，0项deselected，0失败/跳过，pytest耗时66.87s。最近三项基线311 passed；缺入口RED1 failed。扩展中2项为新测试导入位置错误，已修；新增复制参数NaN/Infinity反例3 failed后改为原始类型重验，领域43 passed；前轮工具/领域50 passed，包含新源码进程重放。导入/局部格式已修正。
- 仅输入工程资格，不证明训练器实际消费或履行模型参数/CPU/内存/停止条件。源文件必须保留，不打包CSV/远端训练、不认证模型/来源发行者或科学资格，不新增执行授权、存储/调度/晋升。原全面审查、真实训练接线与0373两项历史JSONL缺失仍开放；未提交推送。


## TASK-0396 / 终态容量在查询取消间只释放一次 / 2026-10-29

- 旧源码RED分别复现未终态取消误释放、重复取消未阻止、轮询终态不释放。数据库派发器查询/取消共用私有事务：按run行FOR UPDATE读取状态及既有completed_at，重验当前响应后写状态/首个完成观察时间，首次确认终态才同事务释放一次容量。重复终态取消在runner调用前拒绝；已知终态变成其他状态返回明确冲突，不覆盖原记录。
- rollback失败时关闭并丢弃连接，避免未回滚写入重新入池；不自动重试外部取消。复用原列/驱动，无schema变更/迁移、新依赖或科学默认。旧FakeConnection仅补SELECT所需state/completed_at，原身份/错误断言保留。完成时间是本机首次确认终态的观察时间，不伪作实际调度完成时间。
- TEST-0997 / INIT-0503；1156 passed，70项本次新专项，12项外部集成deselected，0失败/跳过，pytest耗时2.26s。最近0393/0394/0395基线315 passed；三个RED分别1 failed（未终态检查另7 passed）。初轮232 passed，增加下一候选入队串接后233 passed；导入/未用测试变量和局部格式已修正。
- 纯内存假事务证明非终态保留、交错/重复只计一次、独立运行/对象重建/终态冲突、写入/提交确认丢失/rollback失败边界；本地线程只模拟锁序，不证明真实PostgreSQL竞争。既有completed_at按原取消已释放解释，不自动修复历史失真/注册快照覆盖。真实DB/持久运行服务/科学生产资格、原全面审查及0373历史缺失仍开放；未提交推送。


## TASK-0395 / 运行响应先绑定再落库或完成队列 / 2026-10-29

- 旧生产源码RED分别证明错run状态未被数据库派发器拒绝、错run收集返回被适配器采信。复用0394共用状态检查，内存/数据库后续查询和取消先重验再返回/写入；数据库异常回滚本次事务，不因错运行更新状态/负载。SSH适配器在缓存前重验状态及取消请求/原handle，失败回执拒绝。
- core复用原Pydantic rich response模型统一重构；队列完成收集需精确绑定request_id、bundle/status run、每项producing_run_id，并声明COMPLETED、无failure及非空产物引用。错误返回用原响应绑定异常/恢复报告保持队列及依赖，之后正确响应可继续原产物门。底层RunnerPort失败诊断接口保留；不认证字节/来源发行者或科学收敛。
- TEST-0996 / INIT-0502；1088 passed，192项本次新专项，12项外部集成deselected，0失败/跳过，pytest耗时2.28s。最近三项基线177 passed；两项RED各1 failed。首轮243 passed/1 failed为新测试误将typed取消回执中可合法重构的嵌套字典判无效，改为无效嵌套内容，并补合法映射正常测试；随后249 passed。导入/测试lambda风格已修正。
- 无新依赖/legacy读取/runner/队列/存储或科学默认，仅合成/假连接/外部SQLite工程。有效非终态取消和重复取消的既有负载计数未在本项重设，后续需专项处理；跨源原子性/持久run映射/真实接线/原全面审查及0373历史缺失开放。数据库旧初始化第91行行尾空白保留；未提交推送。


## TASK-0394 / 提交不确定性不再释放队列占用 / 2026-10-29

- 旧生产派发器RED复现：submit返回有效编号后get_status抛ValueError被误报submission_rejected。两派发器现分离提交和首次观察；有效编号保留receipt，未知/无效/错run状态以SUBMITTED及明确未验证元数据返回。无有效编号/编号冲突/普通提交异常或提交后SQL/commit失败均submission_uncertain，不自动重试；编排保留原claim，只有明确未提交拒绝可释放。数据库rollback不冒充撤销外部运行。
- 将原campaign运行状态重验移到core共用，原轮询/超时恢复错误码与行为保持；新增ValueError兼容的显式拒绝异常，仅假运行器和SSH适配器的本地预检在提交前抛出。原正常成功回执元数据保持空。无新依赖/legacy读取、运行器/队列/存储权威/授权或科学默认；ADR-0011及接口/组件说明同步。
- TEST-0995 / INIT-0501；894 passed，66项本次新专项，12项外部集成deselected，0失败/跳过，pytest耗时2.25s。最近0391/0392/0393基线160 passed；RED1 failed证明既有缺口。首轮199 passed/1 failed为假SQL测试误把FOR UPDATE识别为UPDATE，已修正；新增测试曾因相对导入缺失收集失败，已修正。第二轮48 passed，扩展后230 passed；均不累计为最终总数。
- 不确定claim在内存和外部SQLite重启后仍阻止重提；已知run后续通过原计划预期输出门完成，空/缺预期产物失败且不释放下游。仅合成工程验证，未知run需人工或未来有证据核对，未加自动解锁/取消/重试。持久run映射、跨源原子性、实际执行接线、原全面审查及0373两项历史真实JSONL缺失仍开放；未提交推送。

- 文本检查保留一项既有基线：数据库源文件整文件仍在旧初始化方法第90行含行尾空白，原备份有三处。本次只格式化派发方法；其余文件文本和新增差异检查通过，未清理无关源码。


## TASK-0393 / 超时恢复保留运行身份和完成证据门 / 2026-10-29

- 旧源码复现：错run失败状态会失败当前任务，空产物可被超时恢复记为完成并释放依赖。复用0392状态形状/run_id检查，确认同run失败/取消才记录对应终态，不按年龄重试。完成状态交回原带计划reconcile_active_tasks检查预期输出；超时扫描不收集/完成，last_task_reconciliations复用原报告模型明确未决原因。
- TEST-0994 / INIT-0500；794 passed，57项新专项/6项旧源码匹配非完成响应及队列对照（仅排除明确时间戳），12项外部集成deselected，0失败/跳过，pytest耗时2.05s。最近0390/0391/0392基线147 passed in33.52s；首个RED为新报告缺失1 failed in0.61s；两项具体行为RED各1 failed in0.40s。初轮141 passed in0.84s；增补任务隔离/格式后63 passed in0.74s，含57新专项/6旧源码完整响应及队列对照（仅去明确时间戳）。初轮静态发现新测试导入/未用项和格式问题，均已修正。
- 原队列spec.evidence_refs为可能的输入来源，不伪作输出预期；正确完成仍能在内存和SQLite重启后通过原入口继续，空/缺预期/不可用产物受原门约束。无新依赖/legacy读取、运行器/队列或科学默认。报告仅最近调用内存观察，非持久权威；状态读写非原子、真实执行接线/持久run映射/原全面审查及0373历史缺失仍开放。无子agent/真实执行/远端/安装同步/用户数据或根.chem-compute变更/提交推送。


## TASK-0392 / 队列返回身份核对 / 2026-10-29

- 当前源码复现：错task_id成功回执会被绑定到当前任务。复用core模型重新验证并核对成功/失败回执的task_id、engine_family、runner_profile_ref和合同版本；无效/错配返回保留持久claim，返回当前任务的不可自动重试失败，不误记当前任务失败。轮询核对run_id，错配/无效状态不更新队列、不收集或释放依赖，重启恢复给出明确阻塞并允许后来重新观察有效状态。
- TEST-0993 / INIT-0499；735 passed，54项新专项/4项旧源码响应和队列对照（仅排除明确时间戳），12项外部集成deselected，0失败/跳过，pytest耗时1.90s。最近0389/0390/0391基线135 passed；RED1 failed确认真实串接风险；初轮91 passed/2 failed为新测试误解原is_retryable派生属性，改为验证回执和原策略，修正后95 passed。外部对照先后1收集错误、56 passed/2 failed，分别为importlib模式导入和遗漏started_at时间归一，均仅修正外部测试；最终58 passed含54新专项和4旧源码对照（仅排除明确时间戳）。初轮Ruff提示正则需raw string，已修正。
- 无新增依赖或legacy读取；仍只验证声明身份/形状，不认证来源、真实执行或产物；不自动解除不确定claim。真实执行连接、持久run映射、跨源原子性、科学/生产资格和原全面审查开放，0373两项历史真实JSONL缺失不补造。无子agent/真实模型训练计算runner/远端/安装同步/用户数据或根.chem-compute变更/提交推送。一次格式化命令沿用既有忽略Ruff缓存，后续检查禁用缓存；未清理旧缓存。


## TASK-0391 / 2026-10-29 / 严格本地派发可复核当前操作授权

- 原内存派发器严格模式固定ticket=None，无法消费有效应用授权。本项增加可信构造回调及目标环境，泛化已有core私有本地操作检查供队列和派发共用，按runner.dispatch独立检查当前引用/票据身份/范围/有效期/停止条件/预算；能力查询前和提交前各重验，实际交给假运行器的是经验证的请求副本。
- 严格派发必须显式给出正CPU和时长预算，原别名/冲突门复用，不补默认；入队/队列派发许可不授予runner.dispatch，日常operation_request引用不要求研究决策。兼容skip默认保持；无新存储/票据发行、真实runner或科学默认。TEST-0992；359 passed，49项新专项/8项旧源码完整对照，0失败/跳过，0项deselected，pytest耗时63.34s，静态/编译/契约/文本/diff和旧改动保护见外部TASK-0391收据。
- 仅合成票据/内存假运行器/仓库外临时SQLite，完成严格队列→编排→假派发及队列重启重新注入工程验收。两次检查非跨源原子，未认证发行者或独立引擎命令授权；内存run映射仍不持久，真实执行接线/运行身份核对及原全面审查继续开放。0373历史两项真实JSONL不补造。未安装同步/提交/推送。


## TASK-0390 / 2026-10-29 / 新一轮候选的显式历史身份重叠筛查

- 复现两轮请求可为同候选生成两个ready任务；原幂等只覆盖相同提案。本项新增只读检查入口，固定当前/历史排名和不可变任务规格，一次读取明确历史任务集，重验原来源/提案绑定，按完整声明身份列与显式状态策略返回匹配证据及原始保留提案。正常进度可重放，不把失败/完成观察当成科学结论。
- 复用原排名恢复/campaign绑定/core只读队列和标准库精确键，无新存储/依赖/执行权；TEST-0991，224 passed，44项新专项/3项旧源码完整对照，0失败/跳过，0项deselected，pytest耗时75.74s，静态/格式/内存编译/契约/文本/diff及旧改动保护见外部TASK-0390收据。
- 只覆盖指定历史集，非全队列扫描/预约或并发唯一；不更改原排名/入队政策，不自动补位或推定几何/方法/电位/pH等价。仅工程candidate，来源须保留、文件/队列非原子，WAL可协调sidecar；无真实训练计算/runner/远端、安装同步、科学晋升或提交。整体与全面审查、真实执行接线及0373历史两项JSONL缺失继续开放。


## TASK-0389 / INIT-0496 / 2026-10-29 — 已入队候选逐状态进度与恢复动作的只读检查

- 原状态任务已有固定计划、入队、输入发布和完成后收集，但缺少整组当前进度/失败接续入口。新增ml_train_inspect_vasp_states，从完整固定入队请求与摘要恢复历史承诺，复用原排名/模型/数据/输入重验、原admitted specs和core显式任务集只读快照；整组规格逐项等值后，在同一次队列读取中观察状态任务及直接依赖，返回状态计数、原run/failure/claim、原队列重试属性和下一动作提示。父/子进度正常变化不重做准入，不重置任务；缺失组/依赖或来源、规格/承诺漂移拒绝。
- 检查成功与任务成功分开：失败/取消仍可被正常检查并明确标记，完成只表示队列声明，仍须收集原输出与科学审查；retryable仅原政策属性，retry_permitted始终false。没有创建授权/队列、领取、重试、物化或执行。复用OSS-0389，无新store/queue/retry框架/依赖/科学默认/legacy。源文件和队列非跨源原子；SQLite只读连接仍可能协调WAL sidecar，不认证实时runner或发行者。
- 最近0386/0387/0388专项基线144 passed in43.05s；入口缺失RED1 failed/1 deselected in1.80s。首轮2 failed in2.73s为测试误判原入队无依赖任务应pending，实际ready；扩展21 passed/20 failed in36.73s为合成记录遗漏原核心必需的时间/claim/run字段，以及测试误用数据文件路径/SQL列/快照字段，未放宽核心；修正后41 passed in38.08s。初始lint的导入排序和单行语法已修。safety44 passed/1 failed in40.97s，因补WAL限制文字时父子进程读取不同源码导致完整结果对照差异；随后冻结源码统一最终重验。最终296 passed，42项新专项/3项旧源码完整对照，0失败/跳过，0项deselected，pytest耗时236.40s，详见TEST-0990和外部TASK-0389收据；不累计中间通过数。
- 原170 dirty全备份，范围外字节、旧台账/README正文、原ml_train除新工具接线外语法树、HEAD/暂存区保护；3个触及Python文件静态/格式/内存编译、契约/文本/diff通过。只当前源码和仓库外合成项目/SQLite/缓存/日志，无子agent/安装同步/全局/hooks/根.chem-compute或用户数据、真实模型训练计算runner/SSH/SLURM/远端、提交推送。工程candidate，整体及全面审查开放，0373两项历史真实JSONL缺失保留。


## TASK-0388 / INIT-0495 / 2026-10-29 — 候选排序显式排除冻结数据集的已知标签键

- 原候选导入验证整个预测池，但不与冻结标签比对，最高分已知样本可重复进入提案。本项增加可选且版本化的精确CSV组合键策略：调用方声明数据集列→候选列、方法/来源及匹配引用预算；整池原验证通过后，读取所有冻结分区，保留完整分数和每项排除的候选行/匹配原行摘要与键值，原benchmark/排名仅消费剩余候选。全排除沿原门阻止提案。恢复沿原回执重导入重新计算排除，原MCP路径准入/排名/队列沿用，无新工具/存储/依赖/legacy，复用OSS-0388。
- 不按反应号隐式推定条件等价。精确CSV文本不归一数值/单位/几何结构；调用方遗漏电位/pH等条件可能过度排除，方法说明已明确。新策略使用导入回执v2；预测输入仍为原v1，未选择策略的完整请求/回执/benchmark/绑定和摘要对照保持。原来源需保留，文件/队列非原子观察；不认证模型训练/推理、来源发行者、科学等价或不确定性。
- 最近0385/0386/0387专项基线155 passed in99.52s；RED1 failed in0.30s→首GREEN1 passed in0.22s；expanded39 passed in0.31s。首MCP/旧源码对照8 passed/6 failed in5.48s，为测试误用私有绑定函数名和误判原入队重放不应新增授权审计记录；仅修测试，原现场不变。修正后safety53 passed in5.39s。初始lint四项局限本项导入/导出排序、未用import与单行迭代用法，已修。最终997 passed，49项新专项/4项旧源码完整对照，0失败/跳过，0项deselected，pytest耗时92.22s，完整命令/log/XML见TEST-0989及外部TASK-0388收据，不累计中间通过数。
- 原166 dirty完整备份，范围外逐字节、旧台账/README正文、原MCP除工具说明外的语法树和ML导出原顺序/内容、HEAD/暂存区保护。5个触及Python文件静态/格式/内存编译、契约/文本/diff通过。仅当前源码和仓库外合成本地工程验证；原队列专项只入队重放，不领取/派发。无子agent、安装/同步/全局/hooks/根.chem-compute或用户数据、真实模型训练计算runner/SSH/SLURM/远端或提交推送。整体/全面审查继续开放，0373两项历史真实JSONL缺失保留。


## TASK-0387 / INIT-0494 / 2026-10-29 — 已固定下一轮准备连接转存预测评估与排序

- 原下一轮准备和通用预测评估均已有，但应用调用需重新拼装dataset/profile/metrics/model上下文。本项新只读入口消费固定准备重放请求，先准入模型/预测和全部反馈路径，复用原准备重验收集来源/队列/更新CSV/分组/预算，再派生预测评估数据/训练profile/指标并核对模型输出身份。原逐行验证/误差/区间和训练评估预览生成可直接供原排名使用的evaluation_request，沿来源保留准备身份及完整重放输入。复用OSS-0387，无新解析器/指标/存储/依赖/legacy/科学默认。
- 固定准备摘要必需，不接手工观测指标或替换dataset/profile/metrics；仅validation进入原预览，test不得改作验证。重放重验原来源与完整派生内容；转存模型只核对opaque字节和声明的身份/上下文，不证明训练/推理或发行者，非跨源原子快照，不修改队列/自动审查/执行许可。
- 最近三项baseline150 passed in108.45s；入口缺失RED1 failed/1 deselected in1.43s→首GREEN2 passed in2.23s；expanded53 passed in27.96s。整链首轮2失败为测试错误访问排名preview.dataset_snapshot，修正为原嵌入预测回执及dataset_validation_sha256/group_columns后2 passed/53 deselected in2.85s；初次lint有未用导入和排序问题已修复。safety59 passed in32.02s；最终442 passed，55项新专项/4项旧源码完整对照，0失败/跳过，0项deselected，pytest耗时78.38s，真实命令/log/XML/检查与旧源码完整对照见TEST-0988及外部TASK-0387收据，不累计中间通过数。
- 原163 dirty完整外部备份，范围外字节、原台账/README正文和ml_train未改AST、HEAD/暂存区保护。只当前源码/合成本地工程candidate，所有cache/tmp/SQLite/输入/log在外部；无子agent、安装同步/全局/hooks/根.chem-compute或用户数据、真实模型训练计算runner/SSH/SLURM/远端或提交推送。整体及全面审查开放，0373两项历史真实JSONL缺失未补造。


## TASK-0386 / INIT-0493 / 2026-10-29 — 已完成收集来源直接驱动标签更新与下一轮计划

- 原标签更新入口消费手工行，完成队列/原始能量与标签的核对在更新后的反馈阶段才执行。本项接通写前完整路径：原收集回执重解析和标签/证据投影→显式每反应分区→原ML内存CSV/分组/来源更新计划→原campaign完成任务/run/七产物/候选身份/固定输入门。可信内存验证回调只绑定原域实现实际重派生的精确prospective回执及标签投影，不接受调用者行/独立计划/跳过标志，不读取不存在的目标CSV。
- 新准备/发布工具消费原完整来源，返回固定准备/摘要和重放请求；发布前全部来源/队列/计划重新核对，复用原独占发布/冲突/同内容并发复用，写后再走原实际CSV/能量/队列反馈并比较计划与观察。发布后反馈失败时明确区分CSV读回已通过与反馈未通过，保留现场和可重试请求；非跨源事务，无删除回滚或队列修改。抽取原收集行/证据投影共用，旧完整操作结果对照不变；复用OSS-0386，无新依赖/存储/队列/解析器/科学默认/legacy。
- 最近三项baseline150 passed in128.69s；入口RED1 failed in1.06s→首GREEN3 passed in1.80s；expanded38 passed in9.04s；safety43 passed in9.67s，含3项原反馈/通用更新完整JSON对照。随后细化部分完成结果，不把已验证CSV误报为未发布；最终325 passed，40项新专项/3项旧源码完整对照，0失败/跳过，0项deselected，pytest耗时103.15s，详见TEST-0987及外部TASK-0386收据。
- 原160 dirty外部完整备份，范围外字节、旧台账/README正文和未改AST、HEAD/暂存区保护；缓存/log/XML/临时项目/SQLite/合成输入均在外部。只工程candidate，无自动审查/执行许可、训练/runner/远端、子agent/安装同步/全局/hooks/根.chem-compute或用户数据修改、提交推送。真实执行/科学资格与全面审查仍开放；0373两项历史真实JSONL缺失未补造。


## TASK-0385 / INIT-0492 / 2026-10-29 — 已发布状态连接完成任务的收集来源

- 原发布入口仅接受未派发任务，完成后收集仍需手拼回执。新增原服务只读入口，读取固定摘要的实际对应清单，验证canonical字节和完整入队请求、历史计划及全组当前规格；操作摘要/入队授权引用绑定完整历史内容，允许任务进度变化，不把当前进度伪造成原记录或重新授予计划准入。原排名/数据/模型文件及显式输入重新派生，与固定准备/输入逐项一致；使用原共享构造函数重建两个发布清单并核对实际输入/有序赝势来源。
- 完成状态、run、七产物和状态/结构/方法/原子身份均精确核对；只由固定队列输入派生收集绑定，返回原source及审查上下文。显式审查仍由调用方提供，原解析器随后读原输出。可选发布来源沿回执、标签/冻结数据集和反馈计划保留；安全专项发现原反馈投影丢失该来源，已修正实际传递，未选择时省略新增字段以保留原JSON/摘要。无新依赖/存储/队列/runner/科学默认/legacy，复用OSS-0385。
- 最近三项专项baseline125 passed in83.74s；缺入口RED1 failed in1.55s；首GREEN3 passed in3.83s。expanded53 passed/1测试断言失败in51.35s：路由器先拒绝注入，结果为null；仅修测试读取。safety57 passed/1反馈来源丢失失败in54.24s；补实际投影后feedback-fix2 passed/56 deselected in2.65s。旧源码首轮完整JSON/摘要对照5 passed in2.10s；首次收尾选择器拼错文件名，0测试/退出4，修正后acceptance运行；最终1026 passed，60项新专项/6项旧源码对照，12项外部集成/真实计算deselected，0失败/跳过，XML耗时223.269s，见TEST-0986及外部TASK-0385收据。
- 原157 dirty完整外部备份；保护范围外字节、旧台账/README正文、原未改AST、HEAD/暂存区。缓存/日志/XML/临时项目及SQLite均在外部，不触根.chem-compute或用户数据。仅工程candidate，非跨源原子快照，不认证来源/队列/审查发行者、实际执行/赝势资格/科学或生产资格；无子agent、安装同步/全局/hooks、真实执行/远端、提交推送。整体及全面审查开放，0373两项历史真实JSONL缺失保留。


## TASK-0384 / INIT-0491 / 2026-10-29 — 已入队状态的固定输入本地发布

- 复核原日常发布已有精确字节/来源/冲突/恢复，但缺少已入队状态对应入口。新增原ml-train工具，消费固定入队请求、选定状态及完整spec摘要；原计划和全组实际spec重验后，仅从队列固定回执发布，保存不可覆盖对应清单。原0383规格变换提取为共享窄函数，严格授权入队行为保持；无新队列/存储/渲染器/runner/默认或legacy，复用OSS-0384。
- 原发布器负责输入/POTCAR和多文件冲突保护；新清单冲突先拒绝。同内容不改，部分异常保留现场和重放请求。对应清单保存后再次读回所有实际文件及队列，状态/来源/字节变化不能报告完成；整个过程不改队列。单文件独占组合及跨源观察非原子，不认证发行者/许可/执行或科学资格。
- 最近三项专项基线112 passed in56.08s；缺入口RED1 failed in1.66s→首GREEN2 passed in2.78s。初次扩展43 passed/3测试构造失败（priority为枚举、终态时间和领取字段缺失），仅修合成fixture，未放宽生产门；随后安全专项49 passed/1领取记录版本fixture失败，补齐该版本后状态专项3 passed/47 deselected；最终287 passed，50项新专项，0失败/跳过，XML耗时140.106s，见TEST-0985及外部TASK-0384收据。
- 原154 dirty全部备份，范围外字节、原台账/README正文、原注册和未改AST、HEAD/暂存区保护；缓存/日志/XML/临时文件及队列/证据均在外部。导航只检查不刷新：旧Windows设计索引缺失、图仅匹配HEAD，不能证明dirty源码新鲜。仅合成工程验收，无子agent/安装同步/全局/hooks/根.chem-compute或用户数据修改、真实执行/远端、提交推送；整体与全面审查开放，0373历史两项JSONL缺失未解决。

## TASK-0383 / INIT-0490 / 2026-10-29 — 固定逐状态计划的可恢复整组本地入队

- 复核已存在完整状态编译/反馈对应，但日常只支持单排名候选入队。新增原ml-train服务入口，消费固定完整状态计划重放请求，沿原源码重验全部来源/父任务/准备/预算；目标为原同一队列。状态任务保留完整输入/候选/模型来源与预算，仅替换独立本地queue.enqueue-only许可并追加操作引用，原计划/spec固定在外部intent。
- 全组已知冲突先拒绝；原core严格授权逐项写入/唯一键竞争重读，授权/evaluation先于队列修改。中断保留前缀并如实报告副作用可能性；同请求/新源码进程重验后补缺项、保留既存任务进度。最终完整组只读快照比较spec后报告admission_complete，不宣称整组或跨源事务、来源权威或执行资格。
- 最近三任务专项159 passed in33.87s；新入口缺失RED1 failed→首GREEN1 passed；扩展30 passed in21.04s，安全专项39 passed in25.60s，新增部分/完整入队新源码进程恢复2 passed in4.05s。初始静态只修新测试导入/分行及一处重复测试闭包，未放宽生产行为。最终535 passed，40项新专项，0失败/跳过，XML耗时107.086s，见TEST-0984；复用OSS-0383。
- 原151 dirty全部备份；范围外字节/原台账和README正文、原ml-train函数/工具声明及HEAD/暂存区保护，验证/cache/log/XML/合成证据均在外部TASK-0383目录。导航只检查不刷新，旧Windows设计索引不可用、旧图只匹配HEAD。触及静态/编译、仓库契约/文本/diff与保护结果见收据。
- 仍candidate，未执行产品用户数据写入、真实科学/模型训练/runner/SSH/SLURM/远端；无子agent、安装同步/全局/hooks/根.chem-compute修改或提交推送。入队任务到固定输入发布/独立执行授权及runner仍待接通，科学/生产闭环和全面审查开放；TASK-0373历史两项JSONL缺失未解决、不补造或计通过。

## TASK-0382 / INIT-0489 / 2026-10-29 — 逐状态固定输入回接收集反馈

- 复核原反馈仅连接完成task/run/七产物与收集自身输入，未比较任务固定prepared_input；合成双状态经原编译器生成任务，错配回执仍接受的RED确认后补领域可信输入摘要投影和campaign对应门。检查显式state/structure、父/state派生task ID、准备标记/证据和完整固定回执；全部状态保持同一计划/准备/父候选及完整预测来源，不混旧任务或重复结构，不经弱反馈入口绕过。
- 新结果记录逐状态任务/输入对应，原下一轮准备精确重验保存计划；两日常模式到新源码进程恢复通过。旧内部投影可选摘要不进入序列化，原四/七文件和通用反馈完整JSON与摘要分别对照任务前源码保持，复用决策OSS-0382。
- 最近三任务基线198 passed；初次测试缺夹具导入1 error已修，确认RED 1 failed；首GREEN1 passed；扩展130 passed/2 failed为测试误把源码路径当server参数，修测试启动参数后集成33 passed，最终新项35 passed。最终相关736 passed / 12外部后端集成deselected，0失败或跳过，XML耗时64.463s，详见TEST-0983；仅源码工程验证。
- 原149 dirty完整备份，范围外字节、旧台账/README正文、未触及AST、HEAD及暂存区保护；验证/cache/log/XML均在外部TASK-0382目录。导航只读不刷新，旧Windows索引不可用且图只匹配HEAD；包级既有静态问题保持，触及静态/编译、契约/文本/diff结论在外部收据。
- 仍candidate，不认证原计划/队列/审核发行权威、实际VASP输入/科学适用性或原子跨源快照；真实子任务入队授权/runner、科学生产闭环和全面审查开放。原TASK-0373两项历史真实JSONL缺失未解决；无用户数据/根.chem-compute、子agent、安装同步/全局/hooks、真实模型/训练/计算/runner/远端或提交推送，整体目标active。

## TASK-0381 / INIT-0488 / 2026-10-29 — 已准备候选的逐状态任务编译

- 复核原逐结构准备已重验排名/队列/全部显式结构，但未生成逐状态队列规格；原反馈具备逐task/run/产物连接。新增campaign纯编译器和日常只读入口，应用先沿原准备路径核验全部来源、固定准备摘要，再读当前父队列观察；可信回调返回完整准备给campaign精确比较。每准备结构恰好一个显式state_ref和完整预算，复用core QueueTaskSpec保留候选/模型/数据来源、完整准备回执、原前置依赖/runner；父提案本身不成为执行依赖。
- 总预算须独立显式给出，逐状态按CPU/node/GPU/storage/walltime相应字段保守合计；不复制父预算、不增加许可或调度并发权。发现storage浮点和可误拒0.1+0.2=0.3、也可舍去大数后的较小用量，2项RED后改为声明小数精确比较并GREEN；仍非运行时资源强制或科学默认。稳定任务ID按父/状态身份派生，计划绑定来源观察/输入/预算；完整JSON重放重读源并比较全部计划，新源码进程通过。
- 最近三任务专项基线153 passed；新入口缺失RED 1 failed；首项GREEN 1 passed。扩展69 passed/5 failed，仅1个测试夹具参数误拼和4处路由schema拒绝/领域BLOCK断言分类，修测试后74 passed；新路径/禁止执行专项37 passed；预算反例2 failed→2 passed。最终相关727 passed，XML耗时82.835s，12项外部后端集成测试按边界deselected，0失败/跳过；包含85新项，见TEST-0982。
- 5触及Python文件Ruff/格式/内存编译、仓库契约/范围文本/diff及旧修改保护通过。包级非修改静态另发现3规范告警和10格式文件，11个涉及文件与HEAD逐字节一致且未改，保留为既有问题；不声称全包静态GREEN。复用/许可见OSS-0381，Firecrawl连接传输失败后直接读取官方jobflow/atomate2参考和LICENSE，无依赖/legacy。
- 原145 dirty逐字节备份；本项范围外文件/旧台账正文、原工具函数和HEAD/暂存区保护见外部receipt.json。导航只读不刷新，旧Windows设计索引不可用，旧图不证明dirty源码。仅工程candidate，不自动入队/物化/派发或执行授权；逐状态真实入队、计划输入到收集任务级核对和运行器连接仍开放，原全面审查/科学/生产目标未完成。原TASK-0373两项历史真实JSONL缺失未解决，不补造/计通过。无用户数据/根.chem-compute、子agent、安装同步/全局/hooks、真实模型/训练/计算/runner/远端、提交推送。

## TASK-0380 / INIT-0487 / 2026-10-29 — 收集能量绑定已准备输入

- 复核多状态反馈已有逐task/run/原产物门，但收集声明结构/方法尚未核对此前准备输入。先补直接来源连接：VASP收集源新增显式可选固定日常回执/摘要和四输入artifact映射，核对结构ID/方法profile ID/原子数、POSCAR同一artifact及全部输入的run/role/hash/size；POSCAR沿原解析同buffer，其余三输入有界实际字节核对。新审核context/能量回执保留绑定和新增证据，恢复/标签/下一轮沿原路径重验，不复制解析器或科学默认。
- 原应用路径检查在领域读取前覆盖新增三文件，收集反馈可信投影携带七原产物、原campaign来源门要求完成任务全部覆盖。无绑定时自定义可选序列化省略字段，旧完整JSON/审核及回执摘要保持；没有把原四文件来源自动升级成输入认证。方法完整版本保存在绑定，profile ID匹配不作科学适用性判断。
- 最近三任务/收集基线288 passed in52.72s；RED初次因新fixture将per-atom元素写成去重列表失败，改夹具后red-behavior1 failed确认input_binding未支持。首联合189 passed；扩展27通过/1测试误认为label应直接包含全部artifact refs，修为验证原binding ID可追溯完整回执；集成37 passed；兼容专项42 passed in8.46s，含39新项/3原源码完整回执对照。最终相关478 passed，XML耗时113.783s，0失败/跳过，见TEST-0981；7文件Ruff/格式/内存compile、仓库契约/范围文本/diff与旧修改保护。
- 复用/许可见OSS-0380及外部原参考/安装库公开API文档，无依赖新增或legacy。原145 dirty逐字节备份，范围外字节/原台账正文与未触及AST保持，HEAD/暂存区不变。只查导航不刷新，旧Windows设计索引不可用，旧图仅匹配HEAD。测试/缓存/日志/XML/对照和收据均在外部TASK-0380目录。
- 仅工程输入内容绑定，仍candidate；不证明实际VASP使用、发行/许可/科学适用性或跨文件原子快照。多状态执行图/子任务/派发及真实科学、生产闭环继续开放。无用户数据/根.chem-compute、子agent、安装同步/全局/hooks、真实模型/训练/计算/runner/SSH/SLURM/远端或提交推送。TASK-0373两项历史真实JSONL缺失仍未解决，不补造/计入通过；整体目标保持开放。

## TASK-0379 / INIT-0486 / 2026-10-29 — 日常显式输入回执发布与恢复

- 现有日常文件compiler会重套task-family默认，缺少保存回执原参数/字节的物化路径；新增原VASP服务本地入口，复用日常回执固定摘要恢复、原VASP发布helper和core独占原语。所有源/输出项目范围及链接先查，有序赝势组件摘要/组合摘要/总长度核对且128 MiB有界读取，原四文件及实际POTCAR按同次缓冲区发布，不重渲染或改变科学默认。
- 确定性清单保存完整回执、源路径和五输入hash/大小，先独占发布清单、再发布输入；全部已知冲突先拒绝，同字节复用/部分写恢复。返回固定清单摘要和重放请求，新源码进程重新验证来源/模式/清单/文件；失败保留写尝试及可能副作用，不删除、覆盖或声称回滚。仅assist/reproducible，controlled拒绝，不授予派发/执行权限。
- 最近三任务基线143 passed in24.14s；缺入口RED1失败；first-green1通过，extended68通过，补真实来源/组合检查与候选双状态连接后71通过，去重路径变体并补恢复/范围/严格schema反例后74 passed in21.40s。最终直接相关284 passed，XML耗时112.354s，0失败/跳过；3文件Ruff/格式/内存compile、仓库契约/范围文本/diff及保护核对，TEST-0980。首次静态仅导入排序/格式，限定新文件修正，无广泛格式化。
- 外部TASK-0379保存原142 dirty逐字节备份、导航/官方与OSS复用参考指针及摘要、精确命令/日志/XML/收据。9既有文件仅本项增量，3新文件；原台账/README正文和原VASP服务除两处注册外AST保持，范围外字节/HEAD/暂存区不变；OSS-0379无新依赖或legacy。导航只查不刷新，旧Windows设计索引不可用，旧图不证明dirty新鲜。
- 仅合成结构/赝势和仓库外临时项目/SQLite，未触碰用户数据或根.chem-compute，无子agent、安装同步/全局/hooks、真实模型/训练/计算/runner/SSH/SLURM/远端或提交推送。仍candidate/工程验证，不认证许可/来源/科学适用性，非多文件/断电事务或恶意路径竞争隔离；逐状态执行子任务及派发桥、真实科学和生产闭环仍开放。TASK-0373两项历史真实JSONL缺失未解决，不补造/计入通过；整体目标未完成。

## TASK-0378 / INIT-0485 / 2026-10-29 — 已入队候选的逐结构日常输入准备

- 核实排名已保存候选反应/结构角色、队列已保存来源，但缺少当前入队候选到全部显式结构输入的应用连接；新增只读入口，重验原排名/CSV/模型/预测和当前队列完整固定摘要，在内存重建原campaign提案spec作对照。要求显式输入恰好覆盖候选全部结构、canonical ID对应、render_id各异，复用原日常渲染并追加任务/候选/排名/队列及原证据引用。
- 准备结果绑定逐结构回执/摘要、反应身份和预测来源，返回固定摘要及重放请求；JSON/新源码进程恢复重查原文件和当前队列。只接受未领取/未派发VASP任务和assist/reproducible，受控模式、缺/多/错误结构、来源/队列/排名/准备漂移均拒绝；不改变持久队列或授予执行权限。
- 最近三任务/候选上游基线171 passed；缺入口RED1失败；首次8通过/1失败为schema拒绝返回空domain result的测试断言，扩展33通过/2失败为合成终态/claim夹具不完整，补完整后专项40 passed。最终相关437 passed in55.64s，无失败/跳过，详见TEST-0979。3文件Ruff/格式/内存编译、仓库契约、范围文本/diff及旧dirty保护检查；复用选择OSS-0378，无新依赖或legacy。
- 外部TASK-0378保存原139 dirty文件逐字节备份、原服务源码、精确命令/日志/XML与收据；旧台账正文和原服务除两处注册外AST保持，范围外字节、HEAD/暂存区不变。所有缓存/临时文件在/Users/yangz/Python，不写用户数据或根.chem-compute；无子agent、安装同步/全局/hooks、真实模型/训练/计算/runner/SSH/SLURM/远端或提交推送。
- 仍candidate/工程验证：这是调用者显式结构映射，非自动几何解析或来源认证；无逐状态执行子任务、内存回执到文件物化/派发桥或科学方法适用性判断。TASK-0373两项历史真实JSONL缺失失败仍开放，整体目标未完成。

## TASK-0377 / INIT-0484 / 2026-10-29 — 显式结构的日常内存输入与恢复

- 核实旧受控渲染强制研究决策包，日常文件编译又需已有POSCAR；新增显式公共结构到日常内存输入路径，复用原几何检查/四文件生成，不复制科学默认或改变原受控合同。来源/结构/固定标志/方法/参数/k点/赝势摘要完整保存，新回执及固定摘要可在JSON/新源码进程重验恢复；无写/批准/执行。
- 原vasp服务新增两个只读日常工具，模式由当前路由注入；controlled及内层模式伪装拒绝。恢复重算请求与文件、检查独立固定摘要，拒绝缺/重复文件、角色/参数/来源漂移及自洽替换；不认证来源，不自动将电荷/自旋/方法元数据变成INCAR。
- 最近三任务/渲染上游基线186 passed；新API缺失RED28失败后实现。首轮6失败/58通过因全局严格模型before-validator使合法JSON数组被当作Python列表，改为字段级严格后64通过；集成63通过/1失败是测试误认日常外层context应拒绝，改为核对原路由忽略且不纳入新回执，未改生产门。兼容专项64通过，含原受控两种坐标完整JSON/摘要及4模型schema对照。最终直接相关306 passed in93.10s，58新项/6旧源码对照，见TEST-0978。
- 5触及Python文件Ruff无缓存/格式/内存编译、仓库契约、范围文本/diff与旧dirty保护检查；官方/OSS选择见OSS-0377，无依赖新增或legacy。外部TASK-0377保存原134 dirty逐字节备份、源码前镜像、精确命令/日志/XML及收据；HEAD/暂存区和范围外旧改动保持。
- 仍candidate/工程验证；不解决队列候选引用到几何/方法自动解析或本回执到物化/派发的桥，不认证POTCAR/科学选择。无用户数据/.chem-compute写入、子agent、安装同步/全局/hooks、模型/训练/科学计算/runner/SSH/SLURM/远端或提交推送。TASK-0373两项历史缺真实JSONL失败仍开放，未补造证据；整体目标继续开放。

## TASK-0376 / INIT-0483 / 2026-10-29 — 日常VASP输入独占发布与恢复

- 复核现有日常工具而不另造输入桥：入口已有存在性/项目检查，但handler仍截断写，检查后竞争可覆盖；入口也拒绝部分完成重试。新路径复用core.publish_new_bytes，全计划已知冲突先拒绝，同字节普通文件复用；逐文件独占发布及读回复核后才返回handoff。源只读一次作计划，明确源丢失/非文件/链接拒绝，写后检查发布目录；原参数/生成文本换行和POTCAR脱敏保持。响应区分新建/复用，不加overwrite或执行权限，controlled研究门保持。
- 最近三任务专项236 passed；另一个旧输入测试初次缺project_root被既有路径检查挡住（重复外层环境不能覆盖autouse隔离，失败日志保留），仅补该fixture的显式项目范围。五类冲突RED5 failed，首专项29 passed/2注入目录错误修正后32 passed；扩展86 passed/2路由外层状态断言错误，修为检查内层compiled；兼容专项45 passed。最终相关353 passed in89.74s，含45新发布测试、4项任务前源码输入字节/handoff对照、最近三任务和原输入/路由/独占发布回归，见TEST-0977。
- 复用/许可选择见OSS-0376，无依赖新增或legacy。4触及Python文件Ruff/format/内存编译、仓库契约及范围文本/diff通过。两次初始Ruff未禁缓存，确认本次出生时间的3个新cache项及其macOS sidecar移到外部，原cache保留，后续全部--no-cache。所有命令/日志/XML和保护收据在外部TASK-0376。
- 原130 dirty文件逐字节备份并检查范围外不变、旧台账正文原序保留、旧源码其余AST及HEAD/暂存区不变。导航只检查历史Windows索引不可用，不安装/刷新。只做合成本地工程验收，无用户数据/根.chem-compute、子agent、真实模型/训练/计算/runner/SSH/SLURM/远端、安装同步/全局/hooks或提交推送。未补候选结构引用→几何/显式方法自动桥；无多文件/断电事务或科学/生产资格，整体目标开放。TASK-0373旧2项真实日志缺失仍未解决。

## TASK-0375 / INIT-0482 / 2026-10-29 — 收集结果核对输入输出元素分组

- 复核真实缺口：已有四文件哈希/原子总数门不比较POSCAR和CONTCAR，合成Pt→Ni且重算全部manifest/审核后仍能绑定能量。修复为同次读取缓冲区比较有序显式标签/每组计数，负数及空总数拒绝，保留空注释位置；按官方两字符规则比较名称，重复组不合并，零计数组可保留，正常坐标/晶格变化不拒绝。不改变科学参数/收敛/参考态或原v2序列化。
- 选择原轻量扫描与core门，官方格式为行为依据；比较已装pymatgen/ASE读取器，不引入自动猜元素、可选重依赖或第三方代码（OSS-0375）。标签只是声明，POTCAR才定义实际元素，不能据本项认证来源、同元素映射或物理合理性。原能量重解析/标签及收集反馈自然消费新增拒绝，不复制校验平台。
- 最近三任务及收集基线342 passed；新测试初次import错误修为原runpy方式后实际RED1 failed；实现后相关95 passed。扩展结构24项和日常收集反馈4项通过；后者模拟旧门缺失时自洽重算全部回执/标签/增量，再由当前源码拒绝矛盾来源。旧源码完整正常回执对照初次3项因动态模块未注册失败，修脚本后3 passed，生产实现未放宽；首联合349 passed/3同源失败后最终352 passed in59.25s。3文件静态/内存编译、契约/范围文本/diff通过，见TEST-0976。
- 原127 dirty文件在外部TASK-0375逐字节备份，范围外字节/旧正文/旧解析器其余AST与HEAD/暂存区保护核对。导航只检查不刷新，历史Windows设计根不可用，旧图匹配HEAD不当作dirty源码证据；无可调用图/Serena，不安装。遵用户聚焦限制不跑全VASP/真实服务或相邻引擎；无用户数据/.chem-compute、子agent、安装同步/全局/hooks、真实模型/训练/计算/runner/远端或提交推送。旧缺历史日志失败未解决，整体科学与生产闭环仍开放。

## TASK-0374 / INIT-0481 / 2026-10-29 — 日常排名候选接入本地队列并保存恢复证据

- 已有排名/恢复/完成反馈工具但无日常入队入口；独立补本地写接口，不混入真实执行或研究门。完整重验原排名/数据/预测/模型和保存摘要，精确选择提案；复用原campaign binder、core严格队列/授权评估和独占文件发布（OSS-0374）。明确工具调用自动产生仅queue.enqueue内部许可，通用decision引用指向operation_request，不授予派发或认证授权发行权威。
- 先检查项目/queue/sidecar、既存SQLite及任务漂移；要求外部证据根，先保存意图/授权评估再入队读回/发布结果。同请求重放保留状态，故障后产物不删除，不能断言无写入。并发首次创建暴露部分schema，改为同事务发布表/marker及短时只读重试；非队列库/孤立文件/冲突证据保留。文件和队列不具跨资源原子性。
- 最近三任务及排名专项基线353 passed；缺入口RED1 failed，初实现enum值/导出位置各1失败已修；扩展40 passed/1 failed复现建库竞争，修后直接相关240 passed，新增入口最终50 passed。最终排序/预测/queue授权/重启/完成反馈/下一轮直接相关446 passed in45.24s；4文件Ruff/format/内存编译、仓库契约、范围内文本/diff通过，详见TEST-0975。未跑全包/真实服务，TASK-0373两项历史缺日志失败仍保留。
- 原124 dirty文件外部逐字节备份及保护核对在TASK-0374；范围外字节和旧台账正文原序保留，HEAD/暂存区不变。无用户数据/.chem-compute写入、子agent、依赖安装/环境同步/全局/hooks、真实模型/训练/计算/runner/远端或提交推送。工程候选可用边界扩大，未晋升科学或生产资格，整体目标与实际科学闭环开放。

## TASK-0373 / INIT-0480 / 2026-10-29 — 本地队列复用已有授权并在派发前复核

- 发现日常候选工具尚无入队入口，进一步复核两个本地队列的严格分支都固定 ticket=None；直接暴露写入口将依赖工程跳过路径。独立补授权边界，复用原 core 门/票据和现有可信 resolver 模式；不混入新 MCP 工具、研究 decision 字段重设或实际派发。新增应用回调与环境配置，严格重验票据 ID/类型/范围/到期/停止条件/预算，在 ready/claim/mark 每次重新解析；实际 runner 必须匹配任务绑定，拒绝后保留任务/claim/时间戳。
- 显式资源沿用 runner 的 max_* 名称及当前 campaign 的 cpus/walltime 等别名，冲突/非有限/负数/bool/字符串/溢出拒绝；未知 hints 仅元数据。内存入队先完整重验并复制输入，SQLite schema/只读读取与既有幂等候选重读不变。工程默认 skip 保留，非 bool 配置拒绝，不建立新授权/回执系统。复用选择与许可见 OSS-0373。
- 基线285 passed；真实适配器有效授权 RED2 failed→GREEN2 passed；扩展245 passed，补候选连接/独立SQLite竞争后254 passed。最终直接相关370 passed in2.43s；5文件 Ruff/format/内存编译、仓库契约/diff通过。额外历史证据检查371 passed/2 failed，两个未改测试要求已不存在的源码目录真实日志；独立执行HEAD原测试同样缺文件，无生产导入，不补造日志，见 TEST-0974。
- 原120 dirty文件备份及命令/日志/XML/保护收据在外部 TASK-0373；范围外字节保留、旧台账正文原序保留，HEAD/暂存区不变。只读导航未刷新旧索引。依用户聚焦及禁真实后端要求，不运行全core/真实服务套件。无用户数据/.chem-compute、真实模型/训练/计算/runner/远端、子agent、安装同步/全局/hooks或提交推送。授权源权威/原子事务/持久产品证据、MCP写入口及科学/生产闭环仍开放。

## TASK-0372 / INIT-0479 / 2026-10-29 — 留出区间按冻结标签逐行重算并恢复

- 原评估入口新增显式v2区间，完整留出行连接后计算覆盖率/宽度及显式容差，真实值只来自冻结CSV；严格规格/边界/有限值/预算/版本，文件False与0.0比较相等的反例已修复。完整回执重读并重派生，导出原回归校准证据，接原日常工具/预览/排名与SQLite恢复；test不替代validation。原v1与保存的任务前源码同输入比较，请求/回执JSON和hash均相同。
- 复用core文件/Pydantic/原冻结及归档链，官方MAPIE仅行为参考，无新依赖、legacy或另建存储/校准执行器。基线312 passed；最初缺入口RED 1 failed，首GREEN80 passed，扩展153 passed；布尔文件反例1 failed/1 passed，修后连接179 passed，补SQLite后区间77 passed，独立v1对照2 passed。最终全部ML及5个直接工具文件与兼容对照809 passed in31.47s，无警告；5文件静态/内存编译、仓库契约/diff通过，见TEST-0973。
- 原114 dirty在外部TASK-0372逐文件备份，旧修改保留；不碰用户数据/.chem-compute、真实模型/训练/计算/runner/远端、子agent、安装同步/全局/hooks或提交推送。导航沿用本项已执行的只读检查，Windows设计根/本机索引工具不可用，不刷新、不将旧图当dirty证据。只推进工程文件核验，未校准候选、未认证独立性/单位/方法执行或统计充分性，整体目标开放。

## TASK-0371 / INIT-0478 / 2026-10-29 — 校准缺证据不得通过，分类与回归显式区分

- 当前源码在无校准值、NaN 或无指标时均错误 PASS；版本化校准检查为 v2。新增显式 ExternalCalibrationEvidence，分类 ECE 只用于 classification_probability，回归按提供的 covered_count/sample_count 计算覆盖率，与显式 nominal_coverage 及 max_absolute_coverage_error 比较；不从指标名猜测适用域。保留原分类阈值0.1，无回归默认容差。
- 缺/非法/冲突/重复/跨域统计阻断；包内核对数据集、分区及完整样本数，记录方法/协议/产物/来源与逐项数值，恢复重派生校准门。原始类型在嵌套构造和解析序列化前重验，拒绝 copied 布尔计数被归一化为整数。旧包需显式重建；TASK-0370 泛化语义保留，候选 uncertainty_calibrated 仍为False，其他门算法不变。
- 复用原 core/Pydantic 证据与门，官方 sklearn 分类概率校准和 MAPIE 覆盖率定义作行为参考，见 OSS-0371；无新依赖/复制/legacy/执行器。基线200 passed，RED 3 failed，首GREEN 3 passed。扩展178 passed/3 failed：两项新复制夹具在构造时提前失败，一项揭示布尔序列化问题；中间180 passed/1 failed后，改为原始对象强制重验，182 passed。补解析前类型、数据引用/重复及非默认阈值后最终593 passed in 5.93s，无警告，95新增；4文件静态/内存编译、契约/diff通过，见 TEST-0972。
- 原111 dirty逐文件备份在外部 TASK-0371目录，未改文件字节保留、旧台账行按序保留；HEAD/暂存区不变。导航只检查，旧 Windows 设计根和本机索引工具仍不可用，不把旧图当dirty代码证据。没有模型/训练/科学计算/真实服务/远端、用户数据/.chem-compute、子agent、安装同步/全局/hooks或提交推送。覆盖计数/ECE为供给摘要，逐行区间、分箱、来源独立性、统计充分性、候选校准/排序晋升和科学生产闭环仍开放。

## TASK-0370 / INIT-0477 / 2026-10-29 — 外部泛化比较不再反转误差方向

- 当前源码将全部指标当越大越好，合成 MAE 0.2→0.5 和缺 baseline 均错误通过；独立版本化为泛化检查 v2，逐项要求显式高/低为优和有限数值。带符号基准用绝对大小作分母；零基准、缺失/重复指标、溢出不通过，非法阈值拒绝。保存实际阈值、警示比例及每项相对退化，保留原 0.15/0.7 和严格大于边界，不宣称完成体系校准。
- 原证据包恢复时重派生泛化检查并核对汇总资格/blockers；旧包需显式重建，不静默升级。解析入口对复制对象完整 JSON 重验。只改本项泛化语义，校准/分布等算法未变。复用原 core GateResult/Quantity 和 ML 包；官方 sklearn 方向文档作行为参考，无新依赖/复制/legacy，见 OSS-0370。
- 最近三任务与原外部评估专项基线 173 passed；两误判 RED 2 failed，首 GREEN 25 passed，扩展 90 passed。最终全部 ML tests 498 passed in 5.62s，无警告，XML 核对 67 新项；3 文件 Ruff/format/内存编译、仓库契约/diff 通过，见 TEST-0971。初次静态导入排序已修；原文件已有全角逗号告警按行 noqa 保留原文案，HEAD 原文已存外部基线。
- 保护 106 个原 dirty 文件及 2 个原 clean tracked 文件基线；缓存/日志/备份和收据在 /Users/yangz/Python/validation/chem-development-20261029/TASK-0370/。导航只检查，旧 Windows 设计根及本机 Serena/graph 工具不可用，不把匹配 HEAD 的旧图当 dirty 证据。未触及真实训练/模型/计算/runner/远端、用户数据/.chem-compute、子 agent、安装同步/全局/hooks 或提交推送。校准缺数据仍可能通过的独立问题尚未修复，整体科学和生产闭环继续开放。

## TASK-0369 / INIT-0476 / 2026-10-29 — 反馈计划连接下一轮输入和预算

- 当前缺口是原下一轮计划仅返回准备动作，独立输入入口不消费该计划。新只读衔接重验收集文件/标签/队列，精确比较保存计划及hash，自动使用 updated_snapshot，拒绝另塞旧数据。输入和准备来源附已核验 plan_id；完整计划、队列观察及准备内容进入稳定身份，返回可新进程重放的完整请求。
- ML 将原输入/分组/预算/停止条件/输出契约检查抽为共享校验，新训练准备对象无观测指标，原评估仍要求指标。无训练/特征生成/调度执行或新存储，保持原科学默认和旧接口；复用选择见 OSS-0369。
- 基线 140 passed；首新测试夹具误读计算属性已修正并保留失败，缺入口 RED 1 failed，首 GREEN 2 passed。扩展首次 ML 测试导入名不可用改用既有 runpy 夹具方式；再修正默认字段与空路由结果的 6 个新断言错误后 141 passed in 17.37s。新文件 import 排序告警已修复；最终相关回归 918 passed in 94.58s，含 51 新项，无警告；6 文件静态/内存编译、契约/diff 通过，见 TEST-0970。
- 仓库外备份全部 102 既有 dirty 文件，缓存/临时数据/日志在 /Users/yangz/Python；导航只检查，旧 Windows 设计根及本机 Serena/graph CLI 不可用，不把匹配 HEAD 的旧图当 dirty 代码证据。不触及用户数据/.chem-compute、真实服务、模型、计算、子 agent、安装同步/全局/hooks 或提交推送。工程衔接不等于整体或科学闭环完成。

## TASK-0368 / INIT-0475 / 2026-10-29 — 收集原产物连接多状态标签反馈

- 当前源码确认 VASP 派生标签引用能量 binding ID，而队列完成保存原 artifact ID；原反馈直接比较且仅覆盖单一候选任务。新收集反馈工具组合已有 VASP 完整重解析/公式与 ML 新增标签内容比较，campaign 通过显式注入的可信窄投影逐状态查完成 task/run/引擎/作用域/四产物，候选须参与；保留原候选身份/父数据和旧工具接口。
- 重算标签与 CSV 的完整标签摘要比较可阻止自洽目标替换；同产物编号冲突来源拒绝，多标签共享完成状态允许。全路径先查后读，同一既有 SQLite 观察覆盖候选与全部状态。无新存储/队列/审批/科学算法/生产 engine 交叉依赖；复用决定见 OSS-0368。
- 最近三任务加收集专项基线 282 passed；新测试初次 fixture 字典访问错误修正，随后缺入口 RED；首完整链 GREEN 1 passed；ML 标签专项 10 passed。扩展 107 passed/2 新测试失败（schema 拒绝预期、发现字段拼写），修正后扩展含共享状态/产物冲突等 118 passed；最终相关回归 867 passed in 82.08s，含 69 新项；7 文件静态/内存编译、契约/diff 通过，见 TEST-0969。失败日志与初次静态导入/闭包告警均保留，不用重叠测试数累加。
- 全部 98 个既有 dirty 备份在外部 TASK-0368 目录；导航只检查，旧 Windows 设计根不可用，代码图仅匹配 HEAD。没有真实模型/训练/科学计算/runner/SSH/SLURM/远端/用户数据/.chem-compute、安装同步、全局/hooks、子 agent、提交推送。只读工程连接不等于收集/审核来源认证或完整科学/生产闭环。

## TASK-0367 / INIT-0474 / 2026-10-29 — 候选身份角色接回标签反馈

- 当前源码确认反馈把 candidate_ref 当结构或反应身份，阻断 TASK-0366 的独立候选编号；本项单独跨包衔接契约，不重复此前任务。新增显式版本化角色规格，在导入请求与预测文件精确绑定并进入来源/排名归档/队列；反馈核对反应及完整结构集合、候选/评分/标准差和摘要，保留原完成/run/能量证据/父数据验证门，返回带匹配事实的稳定计划。
- 新导入绑定无角色不可回退旧编号；未附规格的通用导入/排序和无导入绑定的历史反馈形状保留。campaign 只消费结构，无 ML 生产依赖。选既有 Pydantic/core 及窄角色映射，见 OSS-0367；无新依赖/legacy/新存储或执行器。
- 最近三任务专项 242 passed；缺新字段 RED；独立候选完整合成链首 GREEN 1 passed；扩展 190 passed、1 个新测试响应解析错误，修正后 192 passed。补齐重复结构/数值边界后最终 617 passed in 29.48s，含 65 新项；7 文件静态/内存编译、契约/diff 通过，见 TEST-0968。合成链使用实际电化学标签生成器/冻结/完整回执重验/排序 SQLite/队列恢复，未用自报成功 validator 替代。
- 外部 TASK-0367 目录备份全部 96 个既有 dirty 文件，导航只检查（旧 Windows 设计根不可用、代码图仅匹配 HEAD，未宣称包含 dirty）。保持 HEAD/暂存区和非本项文件，无子 agent、真实模型/训练/科学计算/runner/SSH/SLURM/远端、用户数据/.chem-compute、安装同步、全局/hooks 或提交推送。本项是工程衔接，不是完整科学或生产闭环。

## TASK-0366 / INIT-0473 / 2026-10-29 — 候选文件与输入身份连接

- 当前排序仅消费 inline candidate_scores；新增有界只读导入，核验候选池 CSV/原始行身份、完整预测覆盖及原 validation 评估模型。预测/分数/非负标准差必须来自文件，绑定数据/配方/模型/运行/profile/单位；完整回执重读恢复，不认证外部推理或校准。
- 接入原排序/排名归档，完整派生 payload 不可被随后内联换分数；来源为每个候选附加输入行哈希与身份/文件/profile 绑定，通过既有 campaign 结构接口进入 SQLite 队列且重启保留。新增日常只读工具，导入/排序/恢复全部新增与嵌套路径先查后读。单次索引候选避免逐提案重复线性查找；无新存储或 runner。
- 复用选择见 OSS-0366；官方/既有标准库与 Pydantic、core 文件/原评估/排序/队列，无依赖采用/复制/legacy。基线 205 passed；缺入口 RED 1 failed；首 GREEN 58 passed；扩展 API/工具/恢复/队列 109 passed，静态初次单行测试语句格式告警已修正；最终相关 509 passed in 19.96s，含 114 新项，7 文件静态/内存编译、契约/diff 通过，见 TEST-0967。
- 下一真实衔接点：campaign/ml_feedback.py 仍用 candidate_ref 匹配标签中的 reaction_edge_ref/structure_identity_refs；新导入允许独立候选编号，反馈尚未使用新 candidate_prediction_binding 校验回收标签，需独立任务，未在本项默默放宽标签门。
- 外部备份保护 92 既有 dirty 文件，全部临时文件/缓存/日志置仓库外；无子 agent、模型加载/训练/推理、科学计算/真实 runner/远端、安装同步/全局/hooks/用户数据或提交推送。慢点仍是手工记录测试命令；复用现有 focused runner 和统一证据目录，不为此新增框架或修改执行边界。

## TASK-0365 / INIT-0472 / 2026-10-29 — 已转存逐行预测与冻结标签连接

- 实际缺口是已有 ML adapter 只读自报汇总指标；新增只读结果解析，重验快照/分组/产物，逐行哈希精确覆盖显式留出分区，从原 CSV 重算 MAE/RMSE。版本请求/回执绑定数据、配方、惰性模型字节、训练/评估来源和预算；完整恢复重读重派生，拒绝漂移/缺重额外行、跨分区、非有限/溢出和预算越界。
- 复用原评估预览与排名归档；可选 validation 回执绑定指标和证据，旧无回执形状/确定性不变。发现新嵌套回执会增加读取路径，一并扩展既有项目准入，全部路径先查后读；公开日常只读评估工具并区分重算来源，当前源码 stdio 验收，不安装同步。
- 复用选择见 OSS-0365；core 文件/原快照/原归档加标准库窄公式，无训练依赖、复制或 legacy。验收见 TEST-0966：基线 154 passed；缺入口 RED 1 failed；首轮 12 个 JSON tuple 恢复失败已修正，48 passed；扩展 API/预览 105 passed；工具首轮 71 passed/1 failed 为新测试误用进程 helper 参数，修正后源码 stdio 专项通过；最终相关 395 passed in 18.44s，7 文件静态/内存编译、仓库契约/diff 通过。
- 仅合成文件/外部临时 SQLite，不加载模型或认证训练/推理来源，不执行真实科学计算/runner/远端；保持全部现有 dirty，无子 agent/安装/全局/hooks/提交推送或用户数据变更。流程改进：继续复用单一外部备份与唯一临时目录；本轮新测试 helper 用法已按既有接口修正，不另造脚本框架。

## TASK-0364 / INIT-0471 / 2026-10-29 — 显式结构分组逐成员隔离

- 当前源码检查发现：结构引用列已在 group_columns 中时仍按整段 JSON 字符串分组，两个合法反应可只共享部分成员却跨训练/验证/测试。用原 VASP 标签派生器重建来源/哈希均有效的合成标签，12 个跨分区/行序组合 RED 全部未抛错，确认是真实漏检而非坏测试输入。
- 冻结器直接消费已验证逐行结构成员，复用原冲突检查并增加版本化成员隔离记录；JSON 文本、列表顺序及非共享成员不影响相同结构识别。同一分区可共享，标量/反应列仍按显式配置；不自动分区、不新增默认或结构等价推断。旧结构快照缺新检查须显式重新冻结，完整快照重验不静默修复。输入/评估预览、增量及反馈复用原冻结函数，不引入平行校验路径。
- 最近三任务基线 219 passed；RED 12 failed in 0.52s。首 GREEN 116 passed in 2.44s，包含成员隔离/旧快照与下游拒绝/增量正反例及已有来源、恢复和普通预览；再补合法结构分组完整输入/评估预览与普通 JSON 外观标量正例。初 lint 的导入排序/正则字符串已仅在新测试中修正。TEST-0965 最终 13 个明确文件 350 passed in 16.34s，含 29 新专项；2 文件 Ruff/format --check/内存编译、仓库契约及 diff check 通过。
- 复用官方分组验证原则及现有来源模型，决策见 OSS-0364；无需 splitter/图/训练依赖，未读取 legacy。工程上限保持，真实训练/模型/预测、不确定性校准、不同引用下的结构等价和科学/生产资格未验证。
- 外部 TASK-0364 目录备份全部 86 个既有 dirty 文件；77 字节不变，8 个说明/台账原行按序保留，数据冻结器只有本项定点变更，未发现意外修改，HEAD 不变/暂存区空。缓存/临时/证据在仓库外。未使用子 agent、真实计算/训练/runner/SSH/SLURM/共享服务、用户数据/.chem-compute、安装同步、全局设置/hooks 或提交推送；导航仅检查，未刷新旧 Windows 设计索引/代码图。

## TASK-0363 / INIT-0470 / 2026-10-29 — 产物大小与哈希来自同一次读取

- 复核 TASK-0360–0362 后确认 collect_artifacts 仍硬写 byte_size=0，不能满足已实现的严格标签来源。新增固定标准库有界读取程序及严格版本清单解析，原 runner 复用角色/run/产物/授权回执，无部分成功产物；不改科学 parser、标签规则或存储抽象。两层已有授权必须显式覆盖新 python3 命令，不自动扩大旧票据；暂存模块的 sha256sum 校验保留。
- 工程验证：最新三任务专项基线 177 passed；原生命周期大小断言 RED 1 failed（0 != 14）。首 GREEN 因同目录测试 helper import 不可见而 collection error，改 runpy 复用；次轮 6 failed/74 passed 是大 bytes 参数自动 pytest ID 膨胀并通过 PYTEST_CURRENT_TEST 超出子进程环境上限，改显式短 ID。随后 87 passed；补非法请求前置拒绝、固定程序/特殊文件名经传输引用及无缓冲读取后 99 passed in 2.18s。完整失败日志保留，不把测试加载/环境问题当产品行为。
- TEST-0964 最终 11 个明确文件回归 348 passed in 46.04s；4 文件 Ruff/format --check/内存编译、仓库契约与 diff check 通过。覆盖普通/空/binary/多块/特殊名称、预算、链接/目录/FIFO、读取中增长/替换/截断、坏清单、授权拒绝、timeout/nonzero 和合成 VASP 四文件绑定恢复；原暂存、标签、增量和反馈回归通过，真实传输始终被假执行器替代。
- 复用决策见 OSS-0363：现有 core/ops 合同和官方标准库，无新依赖、第三方复制或 legacy。当前清单只证明本次文件一致性观察，不认证执行来源/审核权威、多文件原子性或科学资格；新远端 Python/OS/授权兼容未实测，不沿用历史 runner 晋升。
- 外部 TASK-0363 目录备份 81 个既有 dirty 文件及两个原干净 runner 文件，所有缓存/临时/证据均在仓库外。保护核对 73 文件字节不变，7 台账原行按序保留，1 说明定点更新过时描述，无意外修改；HEAD 不变/暂存区空。无真实计算/训练/SSH/SLURM/共享服务、用户数据/.chem-compute 操作、安装同步、全局/hooks、子 agent 或提交推送；只更新本项必要说明/台账，未刷新索引。

## TASK-0362 / INIT-0469 / 2026-10-29 — 已转存弛豫结果按读取路径导入

- TASK-0361 收尾回归暴露旧导入用例失败，独立再现先报 project_root_not_configured，补显式合成项目后仍报 local_output_exists。根因是通用 guard 把导入工具的已有 output_path 当待生成文件，两层输出保护/暂存均会阻断。单独登记路径行为边界，仅固定该读取工具保持原路径，不按请求字段或 MCP 注解泛化豁免；写入保护原样保留。
- 导入器在读取前检查全部目录/文件与显式项目或项目进程环境，要求项目/allowed root 包含、绝对 root、无 .. 和链接/reparse、现存普通文件及输入/结果路径不同。新增可选 project_root 字段；相对文件名仍相对 allowed root 解释。补充反例还发现声明结构哈希可伪造，因此复用现有规范构造函数核对实际 payload 哈希，不改变共享结构模型或科学默认。
- 验证：新两模式 RED 2 failed（新 project_root 字段尚未公开），旧缺陷的完整拒绝回执在 TASK-0361 外部日志。首 GREEN 48 passed，含 42 新用例和原 6 项；扩展后 70 passed/1 failed 揭示结构摘要哈希未复算，补哈希核对与真实物种漂移反例。最终专项 72 passed in 10.62s，含 48 新项；与 TASK-0361 明确文件合并回归 421 passed in 57.99s，7 文件 Ruff/format/内存编译、仓库契约/diff 通过。保留全部失败日志，不累加重叠测试数。
- 复用当前路径策略、标准库 pathlib、ASE 结构回读和原领域身份验证，无新依赖/第三方复制/legacy。源码协议与合成 extxyz 不执行模型/训练/弛豫/远端；模型摘要和权重来源仍非认证权威，不证明科学或生产资格。
- 外部 TASK-0362 目录保护 77 个当时 dirty 文件及两个原干净生产文件。未安装同步、改全局设置/hooks、触用户数据/.chem-compute、调用子 agent、提交推送或刷新索引。

## TASK-0361 / INIT-0468 / 2026-10-29 — 收集结果复核和标签可经日常工具调用

- 复用 TASK-0360 的领域连接，在现有 VASP 路由新增四个只读入口：声明来源摘要、状态绑定、回执恢复和标签派生。完整 schema/JSON 保留原来源与审核；全部原始嵌套目录和四个固定文件先查后读，避免先解析一个有效源才拒绝后续坏路径。两日常模式无需科研审批，controlled/嵌套科研 context 拒绝；不修改全局授权策略。
- 来源摘要不读 bytes 或生成通过审核；其余操作复用重解析和完整回执重派生，标签输出可接原 ML freeze/update/反馈链。源码 stdio 流程实际消费该进程的 bind/restore/第二状态/标签结果，再冻结合成 CSV。成功、漂移、缺文件/链接、项目范围、直接调用和通用路由拒绝均覆盖；领域调用后失败如实保留读取状态未知。
- TEST-0962：最近三任务基线 149 passed；缺入口 RED 1 failed。首次 61 failed/1 passed 是测试加载器重载后类身份冲突，改为 JSON 边界；第二次 9 failed/53 passed 是误判既有通用路由 schema 拒绝状态，修正测试而未改路由。扩展后新专项 68 passed；随后补充 controlled 路由及强化协议链 5 passed，重叠不累加。首次相关回归 354 passed/1 failed 为相邻旧导入工具，独立复现后由 TASK-0362 修复。最终明确文件合并回归 421 passed in 57.99s，包含本项全部 72 新专项；7 文件静态/内存编译、仓库契约/diff 通过。
- 选择现有 ToolSpec、官方 MCP ToolAnnotations、Pydantic/jsonschema、项目路径策略和领域接口；无新依赖、第三方源码复制或 legacy。成熟度保持 candidate / engineering_validation_only，不认证来源/审核权威或科学/生产资格。只读确认远程 runner 清单写入 byte_size=0，不能直接满足严格标签来源合同；该收集兼容缺口另行推进，不放宽校验。
- 外部 TASK-0361 目录备份 72 个现有 dirty 文件并保存验证记录；未触用户数据/.chem-compute，无真实训练/计算/runner/SSH/SLURM/远端/共享服务操作、安装同步、hooks、提交推送或子 agent。未刷新索引。

## TASK-0360 / INIT-0467 / 2026-10-29 — 收集字节接入可恢复标签来源链

- 当前源码确认：已有标签/冻结/排序/队列/反馈直接复用，缺口是数值状态仍由 caller 填入。本项新增只读连接，按原收集产物 ID 映射实际文件，复用 v2 parser 同一字节的回执核对 hash/size/run/role；能量种类显式必选，缺值不回填。外部收敛/结构审核必须 pass/无 blocker 并引用完整源内容摘要，不能在同 ID 改内容后复用旧审核。
- 完整来源回执绑定 request、解析器/解析内容、种类/来源与状态；恢复重读原 bytes 并重派生全部内容，重算自报 hash 无法掩盖数值/来源/解析元信息漂移。新增标签入口逐状态重验、要求精确覆盖和同种能量，调用既有公式；合成标签进入现有 freeze→增量只读准备→完整发布/同内容恢复，父数据不改写。
- TEST-0961：最近三任务基线 113 passed；缺接口 RED 1 failed。首轮 16 failed/35 passed 因测试 XML 缺已有门要求的 forces，补全 fixture 后 51 passed；补足审核内容摘要、真实解析门阻断及新进程恢复后 57 passed；增量衔接专项 1 passed。最终明确相关回归 277 passed in 6.33s；3 文件 Ruff/format/内存 compile、仓库契约/diff 通过。最初 lint 的测试单行分支/导入格式问题已由仅触及文件 format/fix 纠正；最终未重复广泛验证。
- 选择现有 core/engine 抽象和官方 pymatgen/atomate2 行为参考，无新依赖、第三方复制或 legacy。调用方清单和审核仍是外部选定依据，本项不认证 issuer/实际方法/参考态/科学收敛，不创建科学资格或生产晋升。手填状态接口保持单独工程边界，日常 MCP 接入和真实来源权威仍待推进。
- 外部 TASK-0360 目录保护 69 个现有 dirty 文件并保存命令/日志。没有子 agent、真实训练/运行器/计算/远端/共享服务/用户数据/.chem-compute 操作、安装同步、hooks、提交或推送；导航索引未刷新。

## TASK-0359 / INIT-0466 / 2026-10-29 — 修复收集结果的能量种类混比

- 检查结果到标签连接时，发现旧 parser 把 OUTCAR.TOTEN 与 XML e_0_energy 直接比较，并将缺 e0 时的 e_fr_energy 填入同一字段；XML descendant 搜索还可能读入电子步。先修复该上游实际缺陷，未重复实现已闭合标签/数据/队列能力。
- 第二版 parser/结果显式区分自由能、无熵能、外推能和选中来源；只读最终离子步直接块，跨文件只比同类自由能，容差不变。缺值不互补，旧步/电子步不替代，歧义/重复/非法/非有限值拒绝。原 fixture 的 fr 与 OUTCAR 混配已修正，新测试独立覆盖不同 fr/e0。
- 基线 100 passed；首次 RED 是 GateStatus 导入位置错误，修正测试后真实 RED 29 failed/1 passed；新增语义用例及既有输出专项最终 44 passed（33 新用例）。TEST-0960 最终输出/证据/标签/更新/反馈相关 220 passed in 6.06s，3 文件 Ruff/format/内存编译、XML/仓库契约/diff 通过。
- 选择官方 VASP 语义和已安装 pymatgen 行为参考，复用当前 parser/核心回执，不替换为会做外推修正的 final_energy、不复制实现/新增依赖或 legacy。仅合成临时目录解析，无真实运行/用户数据/训练/远端/安装同步/提交；结果来源 adapter、科学能量选择与真实闭环仍开放。
- 流程差量：继续使用明确文件选择器和外部证据，不重做 broad discovery 或索引刷新；新增测试先核对包导出位置，避免把测试 import 错误误记为产品 RED。本轮不新增工具脚本/规则。

## TASK-0358 / INIT-0465 / 2026-10-29 — 日常标签更新连接到可恢复反馈

- 新增 ml-data 的只读标签准备与显式 plan/hash 物化入口，复用 TASK-0357 域 API 和核心完整发布，不重复 CSV/来源/分组/恢复实现。所有原始请求及回执路径先于领域读取检查；一个 CSV 多来源引用正常消费，新增输出限项目内绝对无链接路径。
- 完整 JSON 可在新源码 stdio 首次物化、同内容重试，再将回执供既存 SQLite 完成队列反馈生成下一轮准备计划。不同目标/部分文件/来源或重算哈希后的派生漂移拒绝，故障可用原计划恢复；进入物化后是否实际新建不可靠可知，响应明确为未知，不虚构零写入或创建次数。
- 基线 82 passed；缺入口 RED 1 failed；新增专项 52 passed，含发布前/后故障恢复、原文件保留和源码协议贯通。TEST-0959 最终明确本地文件回归 406 passed in 10.89s，3 文件 Ruff/format/内存编译、仓库契约/diff 全通过。
- 官方 MCP annotations 行为参考与已有 SDK/Pydantic，无新依赖或 legacy。仅当前源码/合成 CSV/SQLite，无用户数据/.chem-compute、真实训练/计算/runner/共享或远端写入、安装同步/提交推送。仍缺原始产物权威、真实训练/预测/不确定性校准和自动科学闭环。
- 流程差量：瓶颈是大量相邻测试选择可能误纳入服务集成；沿用明确文件清单和仓库外缓存/证据，本轮不新增脚本或规则；所有临时/验证产物均在仓库外，原 dirty 基线保留。

## TASK-0357 / INIT-0464 / 2026-10-29 — 标签更新可准备、物化与恢复

- 新增版本化请求/计划，准备只读消费父数据、标签、来源和目标，返回包含完整预期回执的 JSON/hash。物化必须提供保留的预期 plan hash，重建嵌套模型、重读父数据并重派生整个 receipt/content 后才发布，拒绝重算哈希后的派生漂移。父文件二次读取也核验字节哈希。
- 复用 core 完整独占发布与原 CSV/freeze/label/receipt 校验。新恢复接口对已有相同完整 regular file 做逐字节及完整快照复核，返回同一 receipt；坏/不同/链接/目录目标不覆盖或删除。同计划并发可恢复，不同内容竞争只留一个完整结果。原 append 保留已有目标拒绝，写入改为完整发布。
- TEST-0958：最终 ML 全包/发布/四个日常工具/队列反馈相关 354 passed，含 21 新恢复用例与独立源码 Python 进程。测试 setup 的 helper import/保留 fixture 名问题已修正，恶意 model_copy 序列化警告明确捕获；触及静态/内存编译/仓库契约通过。
- 无新依赖/legacy/存储或事务框架。只仓库外合成 CSV/故障/并发，不写用户数据/.chem-compute、不训练/执行/远端/安装同步/提交推送；仍非多文件事务或原始计算权威。日常标签准备/物化工具接入、真实收集/训练/科学资格仍开放。

## TASK-0356 / INIT-0463 / 2026-10-29 — 新标签文件的完整发布基础能力

- 确认原标签更新直接写最终名，中途失败会留部分文件并阻止重试。新增 core 的同目录暂存/flush/fsync/硬链接独占发布 helper，不改变原 write_new_* 的其他消费者。已有目标或链接拒绝；不支持 hard link 明确失败，无覆盖/复制降级。
- TEST-0957：文件发布与原独占写入/标签/反馈相关 111 passed，含 16 新用例；同步/链接/短写/写入/flush/清理异常、目标竞争和并发完整单赢家通过；触及静态/内存编译/仓库契约通过。
- 标准库与 atomicwrites 行为参考，无新依赖/legacy。只保证单文件完整可见，不承诺断电目录持久性/多文件事务/所有文件系统；强杀可留 staging，发布后清理失败可留完整 final 并返回错误，调用方需复核恢复。只仓库外合成文件，无用户数据/科学计算/安装同步/提交。

## TASK-0355 / INIT-0462 / 2026-10-29 — 完成候选反馈日常入口

- 复用 ML 回执完整重冻结、campaign 绑定与 core 只读事务读取，新增 ml-train 的下一轮准备工具；先准入两份 CSV/队列库及辅助文件路径，领域复核先于数据库读取。队列事实来自既存库，不接受 JSON 自报 completion/校验器。输出确定性计划/完整哈希、记录/观察集合哈希；不物化标签/保存计划或派发。
- core 提取仅 get_task 的窄读取协议，原完整队列端口继承它；campaign 只要求读取端口，工具缓存本次事务观察，不建立另一套 queue/store。无新依赖/legacy，schema 与写入生命周期/授权不变。
- TEST-0956：最终明确文件选择的本地回归 350 passed，含 45 项新工具用例与新源码 stdio；静态/内存编译/仓库契约通过。首次 GREEN 11 failed / 30 passed 的多 source refs 同文件判断与测试路由断言问题已修正。
- 验证选择失误：曾运行全 campaign 测试，误纳入 12 个真实 PostgreSQL 集成测试，均在 localhost:5432 连接被拒，未进入 schema/数据写入；该轮 12 failed / 723 passed 不作为成功验收，不启动服务或重试。已收回明确的本地文件选择器并保留失败日志，不修改无关测试或环境。
- 无训练/科学计算/runner/SSH/远端或共享写入，无用户数据/.chem-compute 操作、安装同步或提交推送。保持工程验证上限，标签追加日常入口、真实结果收集/训练/预测/自动循环及科学/生产资格仍开放。

## TASK-0354 / INIT-0461 / 2026-10-29 — 既存队列的只读事务快照

- 确认原 SQLite 队列构造即建目录/初始化 schema，不能作为只读反馈入口。新增有界显式任务集读取，使用官方 mode=ro/query_only/BEGIN；复用现有 schema、摘要、身份和终态 decoder，缺库/缺任务/损坏拒绝，保持请求顺序与同一事务观察。
- TEST-0955：最终 core/campaign/标签反馈相关 108 passed，含 24 项新增；只读库/目录不变、文件消失不重建、URI/SQL 字面值、损坏拒绝与 WAL 交错提交一致性通过。首次 GREEN 两项 fixture/wrapper 错误已修正；触及 Ruff/format/内存编译和仓库契约通过。
- 选择标准库 sqlite3 与现有适配器，未增加 ORM/框架/依赖或 legacy；不更改写入生命周期/schema/授权。WAL 可能协调辅助文件，不宣称活动数据库的文件系统不可变。不触及用户数据/.chem-compute、不训练/执行/同步/提交；反馈 MCP 与真实闭环仍开放。

## TASK-0353 / INIT-0460 / 2026-10-29 — 反馈重新核对实际标签内容

- 源码发现反馈仅比 CSV 文件哈希、未把回执标签元信息重绑实际行。RED 证明伪造候选身份、分区行数、丢父来源和重复新增标签在重算回执哈希后均能通过原实现。
- 复用 ML 完整重冻结新增回执 validator；campaign 显式注入领域校验、独立副本和精确返回校验，删除简化文件哈希替代。缺校验器安全拒绝，原调用者需显式更新；队列完成/证据/来源/候选校验不变，无 engine 导入。
- TEST-0954：反馈专项 41 passed；最终完整 ML 与反馈/队列/日常入口 259 passed，含 13 项新增用例；5 文件 Ruff/format/内存编译、仓库契约/diff 通过。首次 GREEN 唯一失败是损坏 CSV 错误文本变化，已修正测试；静态导出排序问题已修复。
- 复用既有 Pydantic/CSV/哈希/Callable/queue，不增加依赖、存储或 legacy。只源码/合成 fixture/仓库外 CSV/SQLite，不训练、派发或真实收集，不触及用户数据/.chem-compute、不安装同步/提交推送。反馈工具入口和真实闭环/科学/生产资格仍开放。

## TASK-0352 / INIT-0459 / 2026-10-29 — 日常候选排序与 JSON 历史恢复

- 复用原 bridge/状态归档内容，提取独立 snapshot 校验，SQLite 继续使用相同 request/bridge schema。日常工具先由完整评估请求复核数据并派生 preview，再绑定评分/来源生成候选提案；不接受另传 training_preview，metrics 必须与评估一致。
- 恢复入口校验哈希并重算完整 bridge，篡改排名/来源后仅重算哈希仍拒绝。新进程在测试 CSV 移除后恢复相同结果，明确 dataset_revalidated=false；来源只证明预览绑定，不认证预测或权重。
- TEST-0953：233 passed，含 23 项工具与 4 项 snapshot 新用例及原 SQLite/queue 回归；触及 Ruff/format/内存编译、契约/diff 通过。首次 GREEN 的重复字段合并错误已修复并保留日志。
- 无新依赖、legacy、存储/队列框架；只源码/合成 fixture/仓库外临时存储，不训练、预测、保存或入队，不操作用户数据/.chem-compute、不安装同步或提交推送。反馈日常入口及实际循环/科学/生产资格仍开放。

## TASK-0351 / INIT-0458 / 2026-10-29 — 日常 ML 准备与指标预览入口

- 确认缺口为领域预览已有而工具入口缺失，复用现有 ToolSpec/router、ml-data 路径/schema helper、Pydantic 和领域编译函数；无新协议、存储、依赖或 legacy。
- 新增只读准备/指标预览工具，先检查原始快照路径再解析模型；模式绑定实际路由，旧缺模式对象不降级。日常无需科研审批，嵌套 context 拒绝，受控路由与原域 API 不变。
- 输出完整预览哈希及调用方指标来源；不训练、评估模型或保存文件。TEST-0952：206 passed，含 29 项新专项与隔离源码 stdio；触及静态/编译、仓库契约、diff 检查通过。
- 仅源码与合成 fixture，仓库外临时 CSV/协议进程；不触及根 .chem-compute，不安装同步/真实运行/提交推送。排序/反馈日常入口、真实产物权威、实际训练与科学/生产资格仍开放。

## TASK-0350 / INIT-0457 / 2026-10-29 — 普通模式 ML 准备与训练评估预览

- 源码确认输入预览将全部用户强制绑定科研决策与单一结构，训练行数预算字段未实际消费。现有输入/训练模型新增显式 execution_mode：assist/reproducible 可直接使用冻结快照、目标/特征/分区、方法配置及哈希；无科研引用时不生成受控 manifest，不伪造结构或科研对象。
- 库入口默认 controlled，保持原决策/参数/manifest 检查；禁止日常对象携带受控绑定或被简单改模式后当受控输入消费。两个编译边界重新构建模型、复核源文件，防止 model_copy/嵌套修改绕过。训练确定性身份绑定模式和方法配置。
- 校验实际 train/validation 行数及停止时间不超过预算；要求这两个分区存在，拒绝非有限/布尔/溢出指标、内存与阈值、重复指标。指标仍来自调用者的合成预览，不训练、不认证模型或科学资格。
- 复用 core ExecutionMode、原冻结/编译/manifest/Pydantic；无新依赖或 legacy。TEST-0951：177 passed，包含全部 ML 与受控回归、SQLite 排序归档读回；3 文件静态/内存编译、仓库契约和 diff check 通过。
- 未新增 MCP 入口，作为下一独立公开边界继续推进；无真实计算、训练、runner/远端、安装同步、根 .chem-compute 或用户数据操作。未提交/推送，整体目标继续 active。

## TASK-0349 / INIT-0456 / 2026-10-29 — 日常 MCP 数据集冻结与快照复核

- 源码复核发现 ml-data 只有文件清单/版本/JSONL 检查，未消费新冻结契约。新增两项只读工具，复用通用发现/调用路由，公开完整嵌套 schema 并拒绝未知字段；Pydantic JSON 模式保留不可变 tuple 契约。
- 显式项目范围内冻结 CSV 或恢复快照重读校验，保留分组/标签来源/完整快照哈希/split spec；拒绝非法路径及内容/分组/标签漂移。普通 assist/reproducible 无科研审批，不写文件或训练。
- 复用已有 ML 模型/冻结/复核、核心 hash、项目路径检查、官方 MCP SDK 与 Pydantic；官方 JSON 文档确认 arrays/tuple 的 JSON 模式差异。无新增依赖、服务或 legacy。
- 验证：初始 15 failed（缺工具），首轮 15 passed；补充标签来源正反例后完整专项 **17 passed**，含隔离源码 stdio。相关按名筛选回归 **210 passed / 140 deselected**，未选不计通过；普通模式测试在完整专项补齐。Ruff check/format、内存编译、仓库契约和 diff check 通过，见 TEST-0950。
- 边界：入口仅返回 JSON，源文件须仍可读；训练/排序/反馈日常入口仍开放。不认证真实产物或科学资格，无 MCP 安装/注册/同步、runner/远端/真实计算、用户数据或根 `.chem-compute/` 操作；未提交/推送。长期目标仍 active。

## TASK-0345–TASK-0348 / INIT-0452–INIT-0455 / 2026-10-29 — 电化学标签与 ML 反馈链接续

- TASK-0345：VASP 导出版本化数据行及完整派生输入、结构身份和标签内容哈希；ML 在既有 CSV 冻结路径校验输入/标签哈希、状态来源与通过门禁、显式方法/参考策略，快照保留逐行溯源。拒绝歧义 CSV、来源缺失及元数据进入特征。
- TASK-0346：多个分组列各自隔离；训练评估预览重新冻结并比对本地数据与完整快照，消费权威 split spec 的分组，拒绝改写/复制绕过。快照支持 JSON 恢复；训练确定性标识包含数据、模型类型及训练配置。
- TASK-0347：修复排序忽略配置评分列的问题，稳定处理并列，拒绝重复候选、非有限数值和负不确定性；提案携带数据/配方/模型预览/训练评估/来源绑定并保留到队列。复用核心持久状态端口归档完整请求和结果，恢复时重派生比较，支持相同请求幂等，拒绝同身份漂移与内容损坏。
- TASK-0348：复用冻结与核心独占写入，在写入前完成标签增量验证，生成新数据集身份/文件并保留旧快照。campaign 只对已完成且候选、数据来源和收集证据一致的任务生成确定性下一轮准备计划；临时 SQLite 新实例和 JSON 回执可重建计划。
- 复用：现有 Pydantic、CSV/hash、QueueConsumerPort、DurableStateStorePort、SQLite 适配器和 write_new_bytes；scikit-learn 官方非重叠组语义只作参考，不新增训练/存储框架或依赖，不读取 legacy 代码。
- 验收：接续基线 25 项通过；本次 ML 全包、相关 campaign/core 队列及 VASP 建模合计 **191 passed**。专项 RED/GREEN、损坏/漂移/失败与恢复证据见 TEST-0946–0949；静态及仓库契约结果随该证据收尾。
- 边界：只有当前源码、合成状态/评分、临时本地文件和 SQLite；没有 fit、真实 runner、DFT、远端或共享存储写入、授权消费、科学资格或生产晋升。来源引用与哈希只证明本地绑定/完整性，不认证原始计算文件真实性或收敛科学充分性。未接通日常 MCP/CLI 调用或自动再训练。按用户要求未提交、未推送，长期目标继续 active。

## TASK-0344 / INIT-0451 / 2026-10-28 — ML 候选提案接入可恢复 campaign 队列

- 在 `chem_compute_campaign` 增加结构化 proposal 到现有 `QueueConsumerPort` 的适配器。它不导入 ML engine 包，读取 proposal 的候选身份、rank、score、uncertainty、selection criterion、rationale、next actions 和 evidence refs，按配置生成 `QueueTaskSpec`。
- 任务 ID 由 `campaign_id` 与 `proposal_id` 稳定派生；重复绑定返回既有记录，已有同 ID 内容变化或 proposal 类型/数值/证据/副作用边界不合格时 fail-closed。任务内容可由现有 SQLite 队列跨实例读回。
- RED/GREEN：新增 proposal 接入专项 **8 passed**；campaign queue/restart reconciliation 与 SQLite 回归 **41 passed**。Ruff/format/compile、`tools/verify_repo_contracts.py` 和 `git diff --check` 通过。
- 本批保持 candidate / engineering-validation-only；只写内存或临时 SQLite 队列，不 dispatch runner、不训练、不提交真实计算、不消费授权、不写共享存储、不执行远端操作、不安装/同步 MCP，`.chem-compute/` 未触碰。

## TASK-0343 / INIT-0450 / 2026-10-28 — ML 数据集显式结构/反应分组验证

- 将 `SplitStrategySpec.group_columns` 作为配置化的结构/反应分组字段，冻结到 `DatasetSnapshot`；训练/验证/测试分区不得共享同一 group，group 列不得作为 feature。旧 `DatasetFreezeRequest.row_identity_columns` 继续兼容并作为未配置显式 group 时的回退。
- 该切片让电化学 reaction label 数据行可以保留 reaction group 约束，避免同一反应边或结构身份同时出现在训练和验证分区；仍只做数据冻结与泄漏检查，不执行训练或模型资格判断。
- RED/GREEN：数据集冻结专项 **9 passed**；Ruff/format/compile、`uv run python tools/verify_repo_contracts.py` 和 `git diff --check` 通过。
- 本批保持 `fixture_validated_only` / `P0` 数据边界；无真实计算、远端写入、runner、训练、MCP 安装/同步、授权消费、claim release 或 `.chem-compute/` 操作。

## TASK-0342 / INIT-0449 / 2026-10-28 — VASP 电化学 reaction edge 通用热力学标签

- 在 VASP 建模边界新增 `chem_compute_vasp.electrochemical_reaction_label.v1`：调用者必须提供状态能量、状态来源、收敛门和结构身份门的明确状态，reaction edge 的化学计量、method profile、参考态、溶剂/热化学校正以及电位/pH 参考标尺；派生结果保留状态/校正/参考证据、确定性输入 SHA-256 和可转成数据集行的结构化字段。
- 电位修正使用 `-ne delta_U`，pH 修正使用 `+nH kBT ln(10) delta_pH`；输入 schema 拒绝无效计量、method/状态不匹配、参考态覆盖不足、未通过收敛或结构身份门的状态。结果固定 `engineering_validation` 上限并明确不代表科学结论或模型验证。
- 开源复用检查选择当前 Pydantic/标准库和已有 VASP modeling/hash 约定；参考 VASP/计算氢电极文献确认符号，未引入新依赖、legacy 代码或第二套热力学框架。
- RED/GREEN：新增专项 **8 passed**；VASP local modeling 回归 **21 passed**。Ruff/format/compile、`tools/verify_repo_contracts.py` 和 `git diff --check` 通过。
- 本批只完成本地合成输入到可追溯标签/数据行的工程切片，不接 parser、runner、campaign 队列、ML 训练或生产证据存储；无真实计算、远端写入、授权消费、MCP 安装/同步、claim release 或 `.chem-compute/` 操作。

## TASK-0341 / INIT-0448 / 2026-10-27 — 工作台科学资格依据结构化解释

- 在已有 `result_explanation` 下增加版本化 `chem_compute.ops.workbench-qualification-basis.v2`，只聚合投影中的 `qualification_ceiling`、`result_state`、证据/权威引用，以及项目、任务、阶段和结果备注四级诊断与未完成核查项。每条结构化诊断保留稳定 `diagnostic_id`、严重级别、任务/阶段标识和结果备注 `source_id`；旧的扁平 `diagnostics` 字段继续兼容。`blocked` 只由 blocker 或失败/未收敛/需复核状态触发；只有 warning/观察记录时标为 `partial`，避免把一般提示误报为阻塞。
- 固定 HTML 报告 manifest/摘要和浏览器状态栏复用同一 `qualification_basis`，并显示诊断身份和来源；旧投影缺字段时安全派生，顶层 `chem_compute_ops` 公开模型和 schema version。README 明确该对象是事实和缺口说明，不是科学 evaluator、接受决定或发布批准。
- RED/GREEN：先复现投影、报告和浏览器没有共同结构化依据，再完成实现。最终聚焦 Python 回归 **47 passed**，前端全量 **38 passed**；完整 `chem_compute_ops` 包测试 **511 passed, 5 skipped**；Ruff/format/compile、`tools/verify_repo_contracts.py` 和 `git diff --check` 通过。
- 本批只完成本地工程展示边界，能力保持 `candidate` / `engineering_validation_only`；不改变 parser、runner、queue、authorization、科学阈值或 claim release，不执行真实计算、远端动作、MCP 安装/同步或生产晋升。

## TASK-0340 / INIT-0447 / 2026-10-27 — 工作台统一结果边界解释

- 在 `ResearchWorkbenchProjection` 增加版本化、只读的 `chem_compute.ops.workbench-result-explanation.v1` 派生对象；由现有 `result_state`、`qualification_ceiling` 和 `next_actions` 生成保守的摘要、允许用途、科学边界和后续动作。旧投影缺字段时在内存中安全补齐，authority rebuild 与 merge 重新派生，避免持久化解释漂移。
- 固定 HTML 报告 manifest 和摘要、浏览器工作台状态栏复用同一解释；顶层 `chem_compute_ops` 导出模型和 schema version，README 明确该字段不提升科学资格、不执行 claim release。未知状态和矛盾边界按更保守措辞处理。
- RED/GREEN：投影、报告和浏览器先复现缺少共同解释对象，再完成修复。聚焦 Python 回归 **59 passed**，前端 `node --test apps/research_workbench/tests/*.test.cjs` **38 passed**；Ruff/format/compile、`tools/verify_repo_contracts.py` 和 `git diff --check` 通过。
- 本批只完成本地投影/报告/浏览器的用户理解边界，能力保持 `candidate` / `engineering_validation_only`；不改变 parser、runner、queue、authorization 或科学阈值，不执行真实计算、远端动作、MCP 安装/同步、claim release 或生产晋升。

## TASK-0339 / INIT-0446 / 2026-10-27 — 澄清答案重规划保留表征观察上下文

- 修复自治科研计划重规划时丢失父计划 `observations` 的信息连续性问题。`replan_autonomous_research()` 现在在构建子计划后深拷贝父计划的来源标记 `ScientificObservation`，保持父计划不可变且不把澄清答案升级成科学决策。
- RED/GREEN：新增带 XPS/粒径表征的父子计划回归；campaign 自治编排 **70 passed**，MCP 重规划/信息响应/路线预览 **4 passed**。Ruff/format/compile、`tools/verify_repo_contracts.py` 和 `git diff --check` 通过。
- 本批只修复本地工程规划上下文连续性，保持 candidate/engineering validation；不创建 ResearchDecisionPackage、TaskGraph、授权、dispatch、科学资格或 claim，不执行计算、远端动作、MCP 安装/同步或 `.chem-compute/` 操作。

## TASK-0338 / INIT-0445 / 2026-10-27 — 澄清答案驱动的自治科研计划重新生成

- 修复澄清答案重新规划再次解析 `parent.normalized_question` 导致路线丢失的问题。`AutonomousResearchPlan` 现在向后兼容保存原始 `research_question`；新计划优先复用该问题，材料来源答案可恢复 `surface_adsorption` 路线并生成只读 executable `steps`，父计划保持不可变。
- 对缺少原始问题字段的旧持久计划增加保守路线回退；仅使用已记录的 `research_task_kind` 选择受限问题模板，不猜测科学方法、模型、参数或授权。答案上下文仍不直接进入科学决策，`execute_requested=False`、无 `resume_token`、无项目工具调用。
- RED/GREEN：旧回归先复现 child 退化为 `ambiguous`；campaign 重规划回归 **69 passed**，MCP 重规划选择器 **2 passed**，自治入口/量子/MD 相关聚焦回归 **196 passed**。Ruff/format/compile、仓库契约和 `git diff --check` 通过。
- 本批仍是 candidate/engineering validation；不证明正式科研决策、TaskGraph、授权、后台调度、科学资格、claim release 或生产晋升；无真实计算、远端动作、MCP 安装/同步或 `.chem-compute/` 操作。

## TASK-0330 / INIT-0438 / 2026-10-27 — VASP离子/力历史观察进入工作台

- 在现有 `ForceMetrics` 的完整 `TOTAL-FORCE` 块边界上增加逐块顺序号、最大笛卡尔力、活动自由度最大力及原子索引历史；保留最终块、历史峰值、截断尾部和旧字段语义，并通过 `chem.compute.vasp.outcar-force-history.v1` 标识解析版本。
- 工作台复用现有来源 SHA-256、分析身份、`WorkbenchFigure`、投影合并和报告链，新增最大笛卡尔力/最大活动力两条 `convergence_curve`。支持无效值留空、步号重启断段、空快照清空和新 `OUTCAR` 来源替换；曲线明确是观察，不代表收敛合格、科学资格或论文结论。
- RED/GREEN：VASP/ops 聚焦 **42 passed**；触及文件 Ruff check/format、Python compile、`tools/verify_repo_contracts.py` 和 `git diff --check` 通过。执行设计暂存于外部验证目录，验收后删除。
- 本批仅完成受限工程观察链；AIMD `T=`、多来源比较、电子/离子/力科学收敛资格、通用 VASP/生产能力和整体自治科研闭环仍开放；无真实计算、远端写入、调度、MCP安装/同步、全局设置或 `.chem-compute/` 操作。

## TASK-0329 / INIT-0437 / 2026-10-27 — 澄清答案安全摄取与自治科研计划重新规划

- 增加 `ResearchClarificationAnswer`、`replan_autonomous_research` 和独立 `chem_compute_research_replan` 入口。答案必须绑定父计划中的 `request_id`，未知、重复、缺失、类型不匹配或非 JSON 值 fail-closed；父计划完整性先由既有 `ResearchPlanStore` 校验，父计划不可覆盖。
- 重新规划为相同父计划和答案生成稳定的新 `plan_id`，保存 `parent_plan_id`、`replan_source` 和答案摘要哈希。材料/结构来源答案只进入明确的 `materials`；其他澄清信息保留为重新规划上下文，不直接生成科学方法、模型、参数、授权或执行步骤。仍返回规划节点、候选路线、澄清字段和旧字符串兼容字段，不发 `resume_token`，不调用项目工具。
- RED/GREEN：campaign 新增 6 项重规划/拒绝回归；MCP 新增父子持久化、未知答案和 `execute=true` 拒绝回归；campaign/MCP 聚焦 **72 passed, 192 deselected**，ResearchPlanStore **20 passed**。Ruff check/format、Python compile、仓库契约和 `git diff --check` 通过。
- 本批仍是 engineering validation/candidate；不证明澄清答案已成为正式科研决策、TaskGraph、授权、后台调度、科学资格、claim release 或生产晋升；未执行计算、远端动作、MCP 安装/同步或 `.chem-compute/` 操作。

## TASK-0328 / INIT-0436 / 2026-10-27 — `needs_information` 转为可回答的持久化澄清请求

- 为自治科研计划增加冻结的 `ResearchClarificationRequest`，把现有缺失信息代码转换为用户可直接回答的问题、答案形状、阻塞规划阶段和 `auto_inference_allowed=false` 边界；旧 `needs_information` 与 MCP `information_requests` 字符串列表保持兼容。
- MCP 非执行响应新增顶层 `clarification_requests`，计划存储通过已有 Pydantic 序列化和内容摘要持久化；未接通路线、材料缺失和任务类型不清时仍零工具调用，不自动选择方法/参数、不消费授权。
- RED/GREEN：新增材料缺失澄清和声子路线持久化回归；自治编排/MCP 相关选择器 **257 passed**，澄清专项 **2 passed**。Ruff check/format、Python compile、`tools/verify_repo_contracts.py` 和 `git diff --check` 通过。
- 本批仍是 engineering validation/candidate；不证明答案接收、ResearchDecisionPackage、可执行 TaskGraph、后台调度、科学资格、claim release 或生产晋升；未执行计算、远端动作、MCP 安装/同步或 `.chem-compute/` 操作。

## TASK-0327 / INIT-0435 / 2026-10-27 — 缺少内部 steps 时生成可审查候选任务树

- 为没有 caller-supplied `steps` 的自治科研计划增加冻结的 `planning_steps`。它按问题识别、表征审查、候选路线、输入就绪和科学决策/授权门禁形成确定性规划树；每个节点明确 `execution_ready=false`，与可执行 `steps` 分离。
- 计划仍复用现有 route catalog、Pydantic 序列化和 `ResearchPlanStore` 内容完整性校验。MCP 入口持久化并跨进程读回规划树；信息不足、多主题和未接通路线继续零工具调用、fail-closed，不猜测方法/参数，不创建 ResearchDecisionPackage，不消费授权。
- RED/GREEN：新增 planner 节点与 MCP 持久化断言；相关 campaign/MCP 选择器 **256 passed**。Ruff check/format、Python compile、`tools/verify_repo_contracts.py` 和 `git diff --check` 通过。
- 本批仍是 engineering validation/candidate；不证明正式科研决策、TaskGraph 可执行、后台调度、科学资格、claim release 或生产晋升；未执行计算、远端动作、MCP 安装/同步或 `.chem-compute/` 操作。

## TASK-0326 / INIT-0434 / 2026-10-27 — TaskCenter authority chain 显式持久化入口

- 增加 `PersistentTaskAuthority.write_task_center_authority_chain()` 和 `PersistentTaskAuthorityChainResult`，统一按已持久 `ResearchDecisionPackage`、TaskCenter admission、StateTransition、StateExplanation、authority snapshot 的顺序写入；每一条记录继续复用现有校验与 compare-and-set，返回三份状态记录和四份持久回执。
- 将 TaskCenter transition 构建提取为 `build_task_center_admission_transition()`，解释函数继续委托该 helper；新增跨实例恢复、缺失 ResearchDecisionPackage、中间写入失败和 admission revision 冲突回归；MCP 测试夹具改用新链入口。聚焦 ops 选择器 **25 passed**，TaskCenter/campaign/MCP 相关选择器 **61 passed, 181 deselected**；Ruff/format/compile、仓库契约和 `git diff --check` 通过。
- 本批是本地 P0 顺序写入，不声称跨记录原子事务，不授予 dispatch、授权消费、runner/SSH/SLURM、科学资格、claim release 或生产晋升；未读取、修改或提交 `.chem-compute/`。

## TASK-0325 / INIT-0433 / 2026-10-27 — TaskCenter admission 未持久化前的状态解释边界

- 修复纯 TaskCenter admission 的状态解释漂移：内存计算结果不再显示 `ready_to_dispatch`，而是进入 `persistence_pending`；下一步固定为 `persist_taskcenter_admission_before_dispatch`，warning 明确要求调用已有 `PersistentTaskAuthority.write_task_center_admission()`，并说明调度仍不可用。
- RED/GREEN：更新 admission、state explanation、local readiness、campaign dry-run、persistent authority 和 MCP helper 回归；聚焦选择器 **57 passed, 181 deselected**。Ruff、format、Python compile、仓库契约和 `git diff --check` 通过。
- 本批只修复用户可见状态和下一步，不让纯函数产生持久副作用，不授予授权、runner、调度或科学资格；无真实计算、远端写入或 `.chem-compute/` 用户数据操作。能力仍保持 candidate。

## TASK-0324 / INIT-0432 / 2026-10-27 — ResearchPlanStore 持久计划内容完整性校验

- 修复 project-local research plan 读取不验证实际持久内容的问题。新写入记录使用 `chem.compute.ops.research_plan.v2` 和 `plan_storage_sha256`，摘要覆盖脱敏后的完整 payload、schema、元数据和回执；篡改普通字段、回执或摘要时，`read()` 与 `list_summaries()` 均返回固定完整性边界。原 `plan_content_sha256` 继续用于脱敏前语义冲突检测，避免削弱敏感路径冲突保护。
- RED/GREEN：新增 clean round trip、普通字段篡改、回执篡改、缺失摘要、列表跳过和 v1 兼容回归；ResearchPlanStore **20 passed**，ResearchPlanStore/研究入口/项目 MCP 相关选择器 **54 passed, 185 deselected**。Ruff、format、Python compile、仓库契约和 `git diff --check` 通过。
- 本批只改变 project-local 新记录的持久完整性读取边界；v1/legacy records 继续可读但不声称已验证存储字节，下次写入或回执更新会重写为 v2；无真实计算、远端写入、调度动作或科学资格判断。能力仍保持 candidate。

## TASK-0323 / INIT-0431 / 2026-10-27 — campaign checkpoint 列表读取完整性校验

- 修复外部 checkpoint 列表读取绕过完整性校验的问题。列表和恢复现在复用同一安全读取 helper，检查文件类型/大小、JSON envelope、`payload`/`sha256` 类型与格式、内容哈希、`CampaignCheckpoint` 解析以及 checkpoint ID 与文件名映射；任一损坏或身份漂移都 fail-closed 并返回固定 `ValueError` 原因。
- RED/GREEN：健康 checkpoint 列表、payload 篡改、缺失 envelope 字段和 checkpoint identity/file mapping 漂移回归加入；fault recovery 聚焦测试 **13 passed**。Ruff、format、Python compile、仓库契约和 `git diff --check` 通过。
- 本批只修复本地外部 evidence root 的持久文件读取边界；不执行恢复、重试、调度接管、远端动作、真实计算或科学资格判断；`.chem-compute/` 用户数据保持未触碰。能力仍保持 candidate。

## TASK-0322 / INIT-0430 / 2026-10-27 — 结果身份漂移触发工作台过期标记

- 同一 `calculation_id` 下，若新的分析绑定的 `input_identity` 或 `analysis_input_identity` 与当前活动结果不同，工作台现在保留固定过期原因和 `workbench_result_identity_changed` 警告；历史图/结果继续保留供复核。
- 没有新身份的 `status` 更新，以及从 daily task authority 的跨进程重建，不再把已有过期投影恢复为 `live`。新的分析若明确重新绑定当前身份，可以清除该过期标记；历史版本行不会再次触发漂移。
- RED/GREEN：身份漂移、状态刷新、权威重建和同身份恢复回归加入后，ops/core/report 相关选择器共 **69 passed**；Ruff、format、Python compile、`tools/verify_repo_contracts.py` 和 `git diff --check` 通过。
- 本批只处理脱敏文件摘要身份和本地派生投影；不做输入重算、科学等价性判断、调度/远端动作、真实计算、claim release 或能力晋升；`.chem-compute/` 用户数据保持未触碰。


## TASK-0320 / 2026-10-27 — 跨进程重建保留任务失败解释

- 修复 daily task authority 只保存任务身份/调度状态、导致重启后工作台失败阶段丢失诊断的问题。安全白名单现在保留 `blockers`、`warnings`、`next_actions`、受控 `qualification_ceiling`，以及与已绑定作业一致的固定 `failure_diagnosis` 代码、日志状态、截断标记、期望日志数和受控观察状态；原始日志、消息、秘密和路径不会进入 authority。
- 工作台从 authority rebuild 时恢复这些字段，重新生成既有固定中文失败说明、人工介入边界和资格上限；这只重建展示状态，不重新解析日志、不确认调度终态、不触发重试，也不提升科学资格。
- RED/GREEN：新增跨层回归先因 authority 缺少字段失败，修复后核心/ops 受影响选择器 **76 passed**。本批 readiness 为 `docs/execution/readiness/TASK-0320.md`；能力仍保持 candidate。
- 无真实计算、远端写入、MCP 安装/同步、调度重试或 `.chem-compute/` 用户数据操作；现有 dirty 台账由外部 baseline 保护。

## TASK-0319 / INIT-0428 / 2026-10-27 — 科研入口失败与继续边界统一解释

- 修复科研入口阻塞返回在不同失败路径字段不一致的问题。计划缺失、继续令牌失效、不可继续回执和最终回执保存失败现在统一返回 `plan_id`、`planning_status`、`execution_skipped_reason`、`failure_reason`、阶段/分支列表、`needs_user_intervention`、`qualification_ceiling`、`resume_token=null` 和 `needs_continuation=false`；已有回执事实继续保留，最终保存失败仍标记已发生副作用并禁止重放。
- RED/GREEN：新增两项恢复回归，并扩展最终保存失败断言；相关研究入口与路由回归 `268 passed`。Ruff、format、compile 和 `tools/verify_repo_contracts.py` 通过。TEST-0921 记录本轮结果。
- 本批只改变受限返回解释，不改变计划生成、工具调用顺序、continue 重放规则、授权/资源/科学默认、工作台数据或远端动作；能力保持 candidate。原有工作树脏台账和 `.chem-compute/` 用户数据未纳入本任务提交。

## TASK-0318 / INIT-0427 / 2026-10-27 — 科研入口信息不足状态的可解释持久返回

- `chem_compute_research_orchestrate` 的非执行返回现在统一暴露顶层 `plan_id`、`planning_status`、`execution_skipped_reason`、`next_action`、`resume_token=null` 和 `needs_continuation=false`；`needs_information` 仍保留原始 `information_requests`，不调用项目工具、不发放继续令牌。
- 新增源码 MCP 回归覆盖未接通 phonon 路线和 `execute=false` 预览；前者确认返回计划身份与持久文件一致、零工具调用，后者确认 `preview_only` 边界。同步更新 `tools/mcp/README.md` 和 `docs/MCP_DAILY_USE.md`。
- TEST-0920：新增回归2项、相关 research/recovery 选择器共30 passed；Ruff check/format、Python compile、`uv run python tools/verify_repo_contracts.py` 和 `git diff --check` 通过；源码外部复现确认 `project_tool_calls=0`、`plan_id` 与持久记录一致。
- 本批只改变返回解释和文档，不改变计划生成、continue 接口、授权/资源/科学默认、工作台、真实计算或远端动作；能力保持 candidate。执行设计已归档到 `/Users/yangzhiwei/.cache/chem-compute/development-validation/20261027-research-entry-status/TASK-0318_EXECUTION_DESIGN.md`。

## TASK-0317 / INIT-0426 / 2026-10-27 — 工作台真实投影连接前 fail-closed

- 删除 `apps/research_workbench/app.js` 的内置 `sampleProjection`，首屏状态只使用空 `unavailable` 投影和固定 schema 常量；无真实 `projection.json` 时不显示演示任务、结构、数值或科研图。
- 离线读取失败按已有真实状态分流：初次无真实数据保持 unavailable；已有 `live/stale` 快照保留原数据并标记 `stale`，数据源提示明确说明等待或无法读取真实投影。历史外部 `projection_state: demo` 仍可兼容读取，但产品不再生成 demo 初始状态。
- TEST-0919：35项前端测试通过（含新增初始状态、离线失败和旧快照断连回归）；`node --check apps/research_workbench/app.js` 与 `uv run python tools/verify_repo_contracts.py` 通过；Chrome loopback回放证据 `/Users/yangzhiwei/.cache/chem-compute/development-validation/20261027-workbench-failclosed-20261027/browser-replay.json` 显示 unavailable、0任务、无结果和无图。
- 本批不改变投影/报告 schema、项目 EventSource、科学默认、授权边界、远端动作或依赖；无新计算、无远端写入、无MCP安装注册、无科学/生产晋升。执行设计已归档到外部证据目录并删除仓库副本；原有9项dirty与`.chem-compute/`保留。

## TASK-0316 / INIT-0425 / 2026-10-27 — VASP电子自洽过程来源绑定与科研图

- 完成受限电子历史切片：复用可选 `pymatgen.Oszicar.electronic_steps`，保留原始电子步 `N`、`E`、带符号 `dE`/`d eps`、`ncg`、`rms`、`rms(c)`、循环边界、源SHA-256、上游版本和解析版本；输入限8 MB、100000条记录，缺库/压缩/坏格式/容量超限明确不可用，离子OSZICAR解析继续可用。
- 工作台和独立报告增加固定电子步 `E`、`dE/d eps` 两图：最近8个循环、每循环末128条，保留原始N，循环/无效或非递增N断段，缺失留空，不平滑、不补值、不设收敛阈值；新快照无有效电子历史会清空旧曲线。中途观察保持running/review，不升级科学资格。
- `chem.compute.vasp.output.v2` 绑定电子解析器状态、版本、上游版本及源身份；`TASK-0316_EXECUTION_DESIGN.md` 已归档到 `/Users/yangzhiwei/.cache/chem-compute/development-validation/20261027-scf-history/TASK-0316_EXECUTION_DESIGN.completed.md`，SHA256=`6769843a98c791f83f7237f3ab74764f634566a6a0762a48b4324bcbbe68d7c0` 后删除仓库副本。
- TEST-0918：针对性18 passed；受影响包937 passed/5 skipped/202 warnings；前端32 passed；契约、相关Ruff/format/compile通过。公开60循环/310电子记录、既有集群40记录逐点核对，`vasprun.xml` 与 `OSZICAR` 最大误差 `4.94e-9 eV`；当前源码项目根内三路径恢复通过。0新作业、0远端写入、0科学程序。
- 电子曲线是工程观察，不证明电子/离子/力收敛、论文资格或生产成熟度；AIMD `T=`、完整力历史、多来源比较、更多物理量和自动科研闭环仍开放。全局静态基线38个无关format失败和1个无关import排序失败保持未修改；原9项dirty与`.chem-compute/`保留。

## TASK-0315 / INIT-0424 / 2026-10-27 — 同次VASP输出的联合查看与离子步科研图

- 完成先设计的受限联合路线：VASP DOS+收敛复用现有一次facade分析及同一验证快照，不要求用户准备步骤；保留所有原参数，显式不兼容单一kind及其他独立目标不半执行。新增固定OSZICAR F/汇总d E曲线，保留原值/步号/hash/分析身份、缺失空点/重置断段/末128条标记/无有效新数据清空。官方说明d E含义依模式，未派生能差或增加收敛阈值。
- 选择已有解析器、项目/身份/持久恢复和期刊XY图/报告；对比官方VASP OSZICAR与pymatgen文档，不加生产库、上游或legacy代码。TEST-0917：独立922通过/2独立服务跳过/15未选，最终50及前端32通过，静态/契约通过；真实同次Co输出SSH只读收回、DOS301双通道/1离子步、独立60步优化输出、逐值oracle、新进程防重、浏览器与精确报告均通过。程序诚实保留真实样本电子未收敛警告。
- 0远端写入/新作业/科学程序；必要浏览器测试依赖只装仓库外。真实样本分任务保留，不将不同输出伪装同次计算。最多末128个F=记录、AIMD T=格式/完整电子与力曲线/多来源比较/其他物理量和总目标仍开放，无科学/生产晋升。实际回执、失败脚本和截图均外存；设计完成登记后外存删除，原9dirty保留，未安装注册同步项目MCP/改全局设置或使用子agent。

## TASK-0314 / INIT-0423 / 2026-10-27 — 保存的报告也能交互查看结构

- 完成先设计的四项：固定官方3Dmol.js 2.5.5编译资源及来源/完整许可、在线和独立报告共用、便携子目录分发/完整性保护、真实归档结构与浏览器检查。报告不再只保留结构原文，可旋转缩放并复用任务/版本/结构选择；严格CSP先于任何脚本声明，未开放网络连接。
- 复用官方分发而不重写分子/晶胞渲染器。BSD-3-Clause及上游保留notice、声明依赖许可参考随包和报告携带；npm完整性和四资源SHA核验，缺失/变动/链接目录/错误metadata拒绝导出。无新增Python/npm运行安装要求，不检查或导入legacy。
- TEST-0916：独立源码排除原9dirty，ops整包及直接相关core安装/便携478通过、5专用服务配置跳过；最终CSP位置修正后35通过；前端32通过，触及静态/编译/契约通过。已归档H2/Co真实开发结构及公开VASP DOS经既有投影得到3任务/3图/2结构，原投影不变；字节相同HTML loopback浏览器验证切换/筛选/旋转/缩放，无外部脚本/控制台警告错误，仅请求report.html。
- 验收覆盖自包含字节、禁止网络的CSP和loopback预览，未实测file协议或物理断网；WebGL仍是浏览器前提。报告是快照且不是原始文件备份/科学资格。在线Plotly仍保留既有CDN，独立报告Plotly内嵌不变。无新计算、远端动作、本机项目MCP安装注册/同步或全局配置；总目标保持开放。登记后执行设计外存删除；原9dirty不入提交。

## TASK-0313 / INIT-0422 / 2026-10-27 — 已有量化输出直接进入科研查看

- 完成先设计的四检查点：中英文已有VASP/Gaussian输出识别、单分析默认路线、来源/参数/多目标歧义保护、实际本地/远端收回和新进程恢复。无需材料、原计算输入、CPU预算或研究对象链；只调用现有项目分析工具，不提交/重启计算。新计算保留原路线，DOS与能带等独立需求不吞掉；解析/DOS投影/元素/嵌套参数、执行模式和身份均保留。
- 复用现有facade、cclib/pymatgen、持久任务/分析和固定科研图/报告，无新依赖、工作流框架、解析器或legacy代码。官方VASP/cclib作行为参考，安装元数据确认既有库许可。TEST-0915：独立导出排除原9dirty，580通过/12未选；静态修正后37通过，补中文不重算表达后112通过；Ruff/format/compile/contracts通过。
- 真实公开VASP XML与既有开发Gaussian日志经源码stdio入口分析，2任务/3图/1结构，4个独立进程确认本地恢复；另4进程验证SSH隔离副本的实际只读收回/哈希/防重。初始仅显式暂存约12.8MB样本，分析未新增远端文件，stat保持；0新作业/0科学可执行程序。浏览器筛选、来源、科研图与字节相同独立报告通过，无警告/错误。
- 不将解析成功当作科学合格。独立报告当前保留结构原文但未打包3D查看器，在线结构交互已验证；多输出独立比较、更多物理量和总目标仍开放。同一完成请求复用保存结果，源更新需由Codex发起新分析。执行设计统一登记后外存删除，未安装/注册/同步项目MCP或改全局设置，未使用子agent。

## TASK-0312 / INIT-0421 / 2026-10-27 — MSD拟合诊断闭环

- 完成先设计的四检查点：SciPy/NumPy领域拟合、完整XVG/来源与身份、固定叠线/残差/log-log图及中文报告、真实既有XVG回放/独立oracle/新进程/浏览器。直接工具不再隐含单位、三维或全段区间；Codex提供显式条件，普通模式不增加研究对象/审批。
- 原生2025.4 sub-ps拟合端点int转换导致真实D为NaN；原始字节保留，独立版本方法不冒充上游D。全原始区间回归、候选D转换、残差/幂指数，无相关MSD的OLS置信区间、自动线性区或科学资格。复用成熟SciPy及现有图/报告，无新依赖、legacy或上游复制。
- TEST-0914：独立导出832通过/2独立服务跳过/3未选，静态/契约通过；单位字形调整后28相关通过。真实7点中5拟合点与NumPy独立最小二乘和log回归相对1e-12通过；幂指数1.999892明确是短时平方增长线索。源码stdio工具和新解释器读回身份/3图通过，无新远端命令、计算或本机MCP安装注册。设计完成后外存删除。正式扩散区、相关协方差/重复采样、其他物理量及总目标仍开放。

## TASK-0311 / 2026-10-27 — 受限 MSD 远端闭环完成

- 关闭前一INIT-0419检查点的实际远端缺口：仅分析新增runtime_prefix，选择远端项目内私有GROMACS，无强制module/全局激活；参数由默认科研计划经过公开schema/项目入口传至引擎。前缀与显式module互斥，拒绝其他操作、无效/越界路径、控制字符、目录/bin/文件符号链接逃逸；使用固定basename和引用后的规范化可执行文件，旧module方式保留，未扩展提交授权或科学方法。
- 集群外网不可达，官方linux-64 micromamba和conda-forge2025.4 nompi共17包/66,408,415下载字节在本机仓库外逐包SHA256校验，85,483,520字节包传到用户独立命名空间离线安装并重新校验。隔离总空间544,424KiB，实际gmx2025.4；不改共享模块、shell配置、项目MCP或本机全局设置，无新模拟/Slurm或子agent。外部回执 `/Users/yangzhiwei/.cache/chem-compute/development-validation/20261027-msd-remote`。
- TEST-0913：111直接GREEN；独立HEAD01fca76+仅本批1108通过/2外部服务跳过/15集成未选，Ruff/format/compile/contracts通过。默认中文科研问题实际执行一次MSD、收回并核对SHA256、固定科研图/方法/报告/浏览器；全新MCP进程同请求返回同analysis_id、副作用false，远端输出inode/size/mtime/ctime不变。7点独立坐标oracle最大差4.2125310872339434e-11nm²，原始轨迹/TPR未改。
- TASK-0311按受限既有轨迹分析验收完成，设计在登记后外存并删除。此结论覆盖静态原子三维MSD/XTC+TPR、实际稳定2025.4后端；不提升通用MD/生产或科学资格，不认定扩散线性区、平衡、采样充分性、置信区间或可发表结论。原9dirty保留，未push。

## TASK-0311 / 2026-10-27 — 均方位移自动入口及真实兼容性检查点

- 实现中英文已有轨迹MSD请求自动安排单分析，保留新模拟完整链、复合/不一致物理量不半执行；新增gromacs.msd.atom-3d.v1显式组/绝对窗口/参考起点/最大lag/拟合lag，透传schema/facade/engine，方法/实际版本绑定分析与独立科研曲线。固定组件显示时间间隔(ps)/MSD(nm²)，报告说明方法和未授科学资格，不将软件拟合误差当置信区间或平稳能量诊断。
- 实际科研入口与直接引擎两次原始尝试保留：集群唯一GROMACS2022.2在0.01ps帧间隔抛vector::_M_default_append。核对官方源码/缺陷记录后加入稳定2025+运行时检查（接受稳定conda_forge发行标记，拒绝dev/beta/未知）；旧版启动分析前退出66，不生成图/成功身份，项目返回具体错误，中文工作台/报告说明。未改写物理时间、抽稀或替换算法规避缺陷。
- TEST-0912阶段证据：初始61直接GREEN；版本边界后独立HEAD+仅本批叠加1090通过/2外部服务跳过/15集成未选，最终1094通过/2外部服务跳过/15集成未选，Ruff/format/compile/contracts全部通过。真实旧版拒绝通过；仓库外隔离conda-forge2025.4开发依赖实际运行同参数MSD，7个lag与MDAnalysis坐标/独立NumPy全起点三维均方位移按实际时间应用最大lag边界后最大差4.22e-11 nm²（边界点2个起点，非5个；原近似比较保留），图/报告及浏览器截图通过。前一次验收脚本路径预检失败和报告字段错误保留，未重放已成功计算；只恢复解析/报告。
- 当前任务仍in_progress：现有集群没有支持版本，远端2025+完整科研入口执行/收回及新进程防重仍未验收，不提升通用MD/科学/生产能力。执行设计保留项目内，未完全完成前不删除；不得把本机数值验收记成远端端到端通过。原9dirty保留，证据 `/Users/yangzhiwei/.cache/chem-compute/development-validation/20261027-msd-workflow`。无项目MCP安装注册、全局设置、共享GROMACS替换、新模拟/Slurm、子agent或push。

## TASK-0310 / 2026-10-27 — 采样摘要不再冒充科学合格

- 版本化md.trajectory.sampling-qualification.v2移除通用10/100/1000帧和3重复阈值，摘要计数/时间/来源有效性与统计资格分开；非真实统计不适用，真实/重复真实统计尚未评估并阻止直接科学接受。不会拦截日常计算/分析/科研绘图，不自动加跑固定数量。
- 修复真实证据包不存在的REAL_COMPUTE枚举崩溃与有损int/list预转换；拒绝布尔/字符串/非整数计数、非有限/无效时间与空来源，序列化保留明确限制。正式包拒绝手填PASS、状态不一致及accepted/external资格上限；不把诊断数组或引用字符串当评价器。
- TEST-0911: 初始37项中的原34个边界用例全部RED，修复后最初44直接回归通过；补充JSON/来源/状态/伪引用后，独立HEAD导出MD整包与日常工作流等225通过/0跳过，Ruff/format/compile/契约通过。无新依赖、真实计算/SSH、程序安装注册或设置修改。
- 复用core枚举/证据与MD构建器，参考PyMBAR官方equilibration/correlation分离，不增科学默认或自造统计框架。正式绑定真实数据的目标物理量采样评价器仍缺失，科学/全MD资格未晋升。证据 `/Users/yangzhiwei/.cache/chem-compute/development-validation/20261027-md-qualification`；临时设计外存删除后精确提交。

## TASK-0309 / 2026-10-27 — 已有能量输出自动分析

- 科研入口识别中英文GROMACS/EDR能量分析，自动产生单一现有项目分析步骤，不要求材料列表、TPR或手写步骤；明确新模拟仍走完整计算链，复合需求/缺参数不执行半套。复用既有能量提取、输入输出身份、完整帧统计、固定科研图/报告和持久防重；无新库/框架/科学默认或legacy复用。
- TEST-0910: 独立源码整包/关联550通过/0跳过；最终措辞边界扩展后campaign整包/直接core354通过/0跳过，Ruff/format/compile与契约通过。初始16RED；两轮测试误用底层执行器而非规划器的断言修正后122通过，最后新增4个措辞边界25通过。全部原日志保留。
- 真实默认中文科研请求无materials/steps/TPR，一次GROMACS2022.2 energy读取既有short.edr，生成energy-entry-20261026T225203Z.xvg，字节/远端与本地hash核验、11点不可估说明和工作台曲线通过；新进程同ID恢复无副作用。最终措辞补全后生成计划逐字段等同真实已验收计划，最终源码新进程恢复同结果无副作用。无模拟/Slurm/项目MCP安装注册/全局设置。
- 边界: MSD默认已有输出入口、任意自然语言和正式采样资格仍开放，无全MD/全程序或科学晋升。证据外存 `/Users/yangzhiwei/.cache/chem-compute/development-validation/20261027-md-energy-entry`；临时设计外存后删除。

## TASK-0308 / 2026-10-27 — 能量时间序列的实际采样诊断

- 对已核验完整GROMACS energy XVG自动计算相关性因子、有效样本、均值/样本标准差/相关性修正标准误和各级分块SEM/条件95%区间。原始统计独立于绘图抽稀; 原序列恒定、过短、异常时间网格、数值问题和容量超限明确不可估, 保留原曲线。RDF/MSD不套用此估计。
- 复用PyMBAR 4.0.3、statsmodels 0.15.0及既有NumPy/SciPy, MD延迟optional sampling extra; 工作区锁及跨平台hash清单同步。方法/软件版本/诊断摘要绑定输出与分析ID, 持久参数和科研任务恢复缓存可查。工作台复用固定科研图与离线报告, 补齐普通Plotly/SVG线点图误差棒; 分块图用明确log₂横轴和尾点提示。无外部代码复制或legacy检查。
- TEST-0909: 排除原9dirty的独立源码959通过/2独立服务验收跳过/3集成未选; 最后对数横轴后22回归、32前端及静态/契约/锁核对通过。实际GROMACS只读取既有short.edr生成一次11点XVG, 输入输出核验、不可估说明及新MCP进程恢复同一结果且无副作用通过; 不新增MD模拟或Slurm作业。AR(1)/IID与手工分块/Student-t核对验证数值, 真实浏览器4图/11组误差棒/0错误警告; 报告生成和数据通过, 浏览器直接导航报告下载被客户端阻止, 不声称其预览通过。
- 科学边界: 未检测平稳性/平衡段/慢模/独立重复, 未选择分块平台, 不授科学或论文资格。自然语言仅分析已有能量时默认规划仍可能索要TPR; 本次由Codex内部给定分析步骤完成, 不是该自动选路已修复。正式采样资格数量即PASS亦另批处理。执行设计登记后外存删除, 总目标继续开放。证据 `/Users/yangzhiwei/.cache/chem-compute/development-validation/20261027-md-sampling/`。


## TASK-0307 / 2026-10-27 — 分析输入来源与结果绑定

- 已有GROMACS energy/MSD/RDF在执行前后对实际输入做流式SHA-256及文件信息核对，使用解析后的固定路径；完整前后身份、实际方法/相对输入文件名和收回输出共同绑定分析版本。分析输入不替代模拟输入、不虚构调度作业。失败分析清除当前分析身份，旧图保留；不同输入独立存图，拒绝能量分析中无实际作用的索引选项。
- 复用GNU coreutils、现有远端进程/收回字节验证、分析ID、SQLite任务权威及固定科研图/网页报告，无新框架、依赖或旧代码复用。TEST-0908：独立源码相关包940通过/2服务验收跳过/3外部集成未选，末次156直接回归、31前端、静态/契约通过；最终源码真实GROMACS生成55点，输入及输出独立哈希核对；9场景远端Shell回放、浏览器和新进程保存结果不重算通过。
- 两轮窄真实分析均在既有开发隔离目录、各写唯一XVG，无新模拟或Slurm作业。核验增加两次输入IO，不提供不可变快照、作业来源或统计资格。临时设计按用户要求外存并删除；本批完成，总体审计/实用化目标仍开放。证据位于 `/Users/yangzhiwei/.cache/chem-compute/development-validation/20261027-md-input-binding/`。


## TASK-0306 / 2026-10-27 — 已有轨迹的归一化 RDF 到科研图

- 从实际使用缺口补齐一条路线：已有轨迹科研请求直接安排一次分析，不生成模拟提交；已准备 MD 计算也能将显式 RDF 选择仅传入分析阶段。缺选择/范围时返回缺项，由 Codex 组织，用户不编写内部步骤。
- 复用现有 GROMACS `gmx rdf`、项目收回/字节核验、XVG 解析及固定科研曲线/报告；新增 MD 所有的显式三维周期原子对方法 `gromacs.rdf.atom-pair.v1`。要求 TPR、静态分组、nm 分箱/半径、ps 时间窗和排除选择；有限值、bin上限、路径/TPR解析范围、防覆盖（含悬空链接）在执行前检查；受控范围包含实际TPR。未复制外部/legacy代码，无新依赖。
- TEST-0907：独立HEAD导出仅叠加本批，排除原9文件修改；MD/campaign/ops及相关core源测试1162通过、2项服务验收跳过，23项外部集成验收不在本次源测试选择器内；最后收紧TPR后100项直接回归通过；30项前端、Ruff/格式/编译/契约通过。首轮宽选中的旧枚举断言已更新；12个PostgreSQL连接失败为单独服务集成测试，不计通过。
- 实际GROMACS2022.2对原开发隔离作业43750的short.xtc/short.tpr分析一次，源码科研入口只调用项目分析，收回55点/2370字节且两端SHA256一致。实际首帧8原子/2.4nm盒子独立周期配对与球壳归一化核对56个有序对，所有值在文本3位小数精度内一致。新进程重复科研请求返回已存结果，未重算/覆盖。初次外部证据目录缺失在远端调用前拒绝，补建后用新计划验证，原回执保留。
- 浏览器已查看实际曲线、轴和可展开的方法/排除/采样说明，独立HTML生成并核对数据，未宣称离线文件浏览器验收。当前输出字节已核验，但轨迹/TPR输入与计算版本的完整来源绑定仍未建立，界面明确待核查；不把路径/哈希当成科学合格。仅三维原子组单XVG；配位数、RMSD、动态/质心/界面归一化、统计资格仍开放。无新模拟/Slurm提交、本机安装注册MCP或科学/生产晋升。
- 证据全部外存：`/Users/yangzhiwei/.cache/chem-compute/development-validation/20261027-gromacs-rdf/`。登记后设计外存并从项目删除。整体目标保持开放。

## TASK-0305 / 2026-10-27 — Gaussian优化判据随计算更新

- Gaussian共享流式扫描解析每张几何检查表的4项原值、实际阈值、原文YES/NO及行号；当前段最多128表并显式截断，历史段只保留最后表摘要。缺项不借旧值，非有限/负数/无效阈值/重复行明确无效且异常代码有界。
- 复用既有科研line组件与来源/计算身份/版本替换；最大力、均方根力、最大位移、均方根位移按各表value/threshold绘图，参考线1；运行中立即更新，缺项断点，新阶段无表清除旧曲线。新增表格/中文类型和结果说明，报告复用同一固定网页；不生成每次专用前端，不新增引擎或图形依赖。
- 比较官方Gaussian Opt/Overlay1文档、cclib1.8.1解析器与现有组件，选窄流式观察+既有cclib/Plotly；不直接用全文件cclib数组判定当前阶段，也不把优化坐标误标Å/eVÅ。保留原文标志与优化完成各自事实，不以简单比值推翻软件结论、不制定新的科学判据。未检查legacy，无源码复制或新依赖。
- TEST-0906：独立导出HEAD只叠加本批、排除原9修改；Gaussian及ops整包和core输出身份/中途观察/源码Gaussian707通过/258.07s，5项独立服务验收未配置跳过；30项前端、Ruff/格式/AST/JS语法/契约通过。开发RED15失败已修；补强malformed末表测试最初误把通用操作行要求pending，修正为4个几何指标断言后最终通过，未放宽产品行为。
- 实际归档H2日志首/二/部分三/优化结束/频率/新运行6个独立源码MCP进程回放，完整源SHA256核对；前三个完整优化前缀数值和阈值与cclib独立读取完全一致。浏览器验证首点、无重载接点、缺三项空缺、三步图及中文类型、新任务清空；截图/回执外存。独立HTML生成、快照/CSV与离线组件测试通过；浏览器禁止file协议，未绕过，也未声称独立报告浏览器渲染已验证。
- 证据：`/Users/yangzhiwei/.cache/chem-compute/development-validation/20261027-gaussian-geometry-convergence/`。仅观察值；仍需活动会话继续状态查询。没有新科学作业、远程写入、MCP安装注册、全局配置或科学资格晋升。临时设计登记后外存删除，整体目标开放。

## TASK-0304 / 2026-10-27 — Gaussian当前日志段与历史结果分离

- 新运行、Link1阶段及终止摘录后的新route清空当前结束、能量、频率、方法/热化学、spin/failure/family证据；文本、流式、fixture和进度摘录复用边界，64段历史及行范围保留此前优化完成事实。不是每个route都清空；真实OptFreq自动两阶段按实际边界处理。
- cclib继续负责数组和结构，改为只读当前段、标准库临时文件流式隔离及完整源SHA256核对；源变化拒绝拼接。当前缺数据不继承旧值。日常解析合同升v3、fixture解析升v2；旧分析保留原版本，新的解释可追溯。无新依赖/复制代码，未检查legacy。
- TEST-0905：原HEAD独立导出只叠加本批代码和自身任务登记，排除原9文件修改；Gaussian整包及日常分析/中途观察/源码MCP/工作台说明与报告264通过/232.87s；Ruff、格式、AST及仓库契约通过。3个独立源码MCP进程回放真实归档的频率刚开始/完整结束/追加未完成，当前终止、频率、结构和哈希符合预期。
- 初次复现18失败/1通过；随后补强NMR和源变化/行范围检查。两次临时文件兼容问题及一个历史编号测试期望已修正；独立MCP回放脚本首次误解测试helper返回值，修正脚本后重放通过，没有放宽产品断言。证据外存于`/Users/yangzhiwei/.cache/chem-compute/development-validation/20261027-gaussian-log-segments/`。
- 仅修复结果归属；不是科学资格或全程序生产晋升。人为删除分段边界的摘录无法可靠恢复原分段；历史仅有界摘要。未提交计算、改科学设置、安装注册项目MCP或改全局配置。临时执行设计验收登记后外存并删除，整体目标开放。

## TASK-0303 / 2026-10-27 — Gaussian续算记录位置与失败保护

- 增加独立本机/远端保存位置参数，旧省略行为沿用计算端及Windows本机语义；POSIX本机路径明确选择local，不再按路径字符串猜测。非Windows主机拒绝Windows路径。本机只允许项目/外部证据范围且拒绝源码/安装目录；远端同时约束配置根及现有提交票据范围，在提交前只读检查，写入前再次防链接/越界。
- 两端复用同一标准库脚本，借鉴现有worker/catalog系统锁和原子替换模式；系统锁等待最多5秒、远端调用最多15秒、记录最多8MB，进程退出释放锁。并发不丢条目，重复补写不重复追加，冲突/损坏/硬链接等拒绝覆盖。记录失败返回需处理状态并保留已提交编号、待补写条目和禁止重投提示；不更改科学默认或资格。
- TEST-0904：精确原HEAD导出加本批源码、排除原9文件未提交修改，三个完整回归文件163通过/225.60s (0:03:45)；静态/格式/AST及仓库契约通过。原先28项失败中最后的POSIX本机记录缺陷已关闭，此处不代表全程序GREEN。首次联合144通过/17失败来自新增测试导入时缓存临时远端根，修复隔离后106通过；首次独立源码162通过/1继承原仓库路径导致的断言失败，修正验证进程环境后完整复验；没有放宽产品安全断言。
- 真实SSH隔离目录内9次并发/重复补写得到3条独立记录，只读检查未创建目录/锁；票据范围、软链接及写时再检查拒绝，原文件字节保持；末次当前源码新进程重放无重复。首轮发现集群Python3.6.8不支持新版类型注解，在无调度提交时失败；脚本改为兼容语法并经实际后端复验。没有提交Gaussian/Slurm计算、安装/注册/同步项目MCP、修改全局设置或使用子agent。
- 任务设计先行，验收登记后外存并删除；回执/日志在`/Users/yangzhiwei/.cache/chem-compute/development-validation/20261027-gaussian-recovery-ledger/`。无新库或复制外部代码、无legacy读取；开发根.chem-compute未读写，原9文件修改保留。Windows没有实际主机验收，通用自动恢复/科学资格/整体目标保持开放。


## TASK-0302后续聚焦修复：恢复有效的安全与Gaussian回归 / 2026-10-27

按原HEAD复现的28项失败继续核查。安全操作测试补齐每个临时项目/证据/票据范围，环境由monkeypatch恢复，票据writer不再直接泄漏环境；Gaussian源码进程夹具可显式保留本测试证据根，每进程权威数据库独立，默认启动及其他缺失配置测试行为保持。正向票据补齐现行根绑定，渲染/重写路径落入声明项目。历史Link9999开壳层夹具补齐多重度与显式测试容差，核验已经实现的正常检查，不再断言“尚未实现”。没有改产品授权、路径保护、科学门或默认阈值，没有移除负例/零副作用断言。

验证：安全文件72通过/14.29s；最后两个完整文件联合128通过、1失败/208.97s；对应引擎专门结果检查12通过/1.33s（含缺少证据及未声明spin_tolerance拒绝）。加入网络拦截后的末次针对性复测2通过/1同一记录路径失败（16.91s），未重跑无关套件；三文件Ruff/format/AST及diff检查通过。原28函数全部保留，27项已通过；剩余split-resource队列测试已经提交并通过资源回读，失败在本机recovery_lineage.json没有生成。已定位write_gaussian_recovery_lineage仅用Windows盘符/反斜线猜本机路径，POSIX本机路径随remote计算被当成远端记录；该产品缺陷保留为下一独立修复，不删除断言或声称全套GREEN。联合检查也恢复了同文件另外的队列节点范围/目录布局回归。

此批是L1测试夹具修复，未改变产品实现/公开契约、无新依赖/框架/上游代码/旧代码复用，不晋升科学或生产能力。未提交真实作业；联合回归暴露一次未模拟的SSH恢复记录路径，随后只读核查唯一远端临时路径为ABSENT，回执外存。Gaussian夹具已将SSH命令替换为当前Python，所有漏模拟调用在本机失败，阻止再次访问网络；保留该失败的完整返回诊断。未安装注册同步项目MCP、改全局设置、使用子agent或push；仓库根.chem-compute未读写。先写临时执行设计，代码/验证后登记，设计副本外存并删除。外部证据：`/Users/yangzhiwei/.cache/chem-compute/development-validation/20261027-regression-fixtures/`；保留初步43通过/14失败、联合完整输出、单项和静态回执。精确提交仅三个测试文件与本记录，原9文件dirty修改保留。原始审计及总目标继续。

## TASK-0302 / 2026-10-27 — 运行中能量与结构即可查看

- 项目状态查询在assist/reproducible、明确单作业running时有界读取VASP已存在的OUTCAR/OSZICAR/CONTCAR或Gaussian已登记输入对应日志，复用现有安全只读收集、核验快照、解析器与工作台。每文件最多8MB、每次远程调用最多15秒、每次独占新目录；失败保留运行状态和此前观察，不结束/重投任务。可关闭中途读取，controlled/dry-run/多作业或非running不触发。
- 中途解析绑定当前输出字节及独立解析身份，计算身份保持；不经公开analyze，状态事件和自动阶段终态门不变。固定图/表更新临时能量，完整几何进入现有3Dmol，不从临时数据生成自由能台阶；终态标量替换临时点及其来源。预期的未完成标记不单独误报需关注，真实错误仍告警。结构默认跟随同任务最新输出，手动选定后刷新保留，可恢复跟随，快照序号可区分。
- TEST-0903：604包级/关联通过、5专用存储验收配置跳过；最后从原HEAD导出并仅覆盖本批文件，102针对性/32.50s及30前端通过，排除原9文件未提交变化。另一次宽选195通过/28失败后主动中止；28项在精确原HEAD全部复现，旧低层授权/提交和Gaussian检查问题保留，不称全套GREEN。触及Ruff/format/AST、Node语法、独立源码仓库契约及浏览器通过。
- 实际远端验证43776：1节点/1CPU/128MB/4分钟上限，在隔离目录分阶段回放真实Gaussian43775归档前缀和明确VASP开发夹具，不是新Gaussian/VASP科学计算。两个新源码MCP进程观察Gaussian -74.9644490968→-74.9659011875Hartree及VASP -1.0→-1.1eV，均保持running、同计算/不同解析；作业正常结束后独立status和最终analyze成功，无重投/科学晋升。首次Python3.6脚本参数失败发生在sbatch前（0提交），保留失败目录后修正并换新目录。
- 浏览器使用独立展示回放，不回写真实已结束任务；验证事件刷新、跟随/手动回看、任务切换、结构及期刊样式图/来源，控制台0警告/错误。最终固定报告外存；两个临时HTTP及临时PostgreSQL已停止，临时标签已关闭。证据：`/Users/yangzhiwei/.cache/chem-compute/development-validation/20261027-intermediate-observation/`。不安装注册同步项目MCP、不改全局设置、不用子agent、不push；仓库根.chem-compute未读写。

按用户流程先写执行设计，再实现/验证/登记，设计外存后删除并精确提交。无新依赖、上游代码复制或旧代码接触。能力仍为候选/受限工程集成；离线后台监控、MD/ML中途适配、轨迹/密度/NEB、通用科学与长期生产资格及原始审计其余项仍开放。

## TASK-0301 / 2026-10-27 — 真实结构进入工作台

已将Gaussian准备的完整初始XYZ、cclib最后观察几何及VASP核验快照中的CONTCAR接入现有只读投影和3Dmol查看器。结构绑定任务、计算、原始文件哈希与展示内容，结果表/自由能点链接同次结构；新解析身份使用text-summary.v2，状态查询不重绑定。新增选择器，重复更新保留视角并复用查看器，空模型/缺库/不完整结构明确提示。保持科学资格独立；不自动把初始模型或最后一帧称为优化合格。

复用现有RDKit、cclib XYZ writer、3Dmol XYZ/VASP和既有事件服务，无新库/上游代码拷贝/旧代码读取。TEST-0902：678包级/关联通过、16既有失败在独立HEAD全部复现、5专用服务配置跳过；最终92针对性通过、27前端通过。真实43775归档字节源码MCP重放及独立坐标核查、周期结构开发夹具重放、任务筛选/选择/旋转截图、报告和触及静态/契约通过；全包21个格式文件与HEAD字节一致，保持原样。

执行设计先写入项目，再完成代码/验证/登记，副本外存后删除。原9文件dirty changes保持隔离。没有远端调用、新计算、本机MCP安装注册、全局设置修改、子agent或push。中途远端结构仍需活动会话收集/分析，离线报告未打包3D运行库；密度/轨迹/NEB动画及全程序科学/生产目标继续开放。


## TASK-0300 分子直接准备 Gaussian / 2026-10-27

- 已按执行设计把 `smiles:`、项目内普通XYZ/单个三维MOL/SDF接入现有科研自动入口和项目准备；科学设置、电荷/多重度、频率任务温压由Codex明确给出，用户不用写输入文件或工具图。已有gjf/com及controlled路径保持。XYZ保留坐标，MOL/SDF保留三维几何并补氢，SMILES复用既有RDKit方案；检查电子数/多重度基本一致性，失败清理临时文件。
- 复用现有Gaussian渲染/审核、项目lease、runner、任务权威与工作台报告。提取VASP已用的最小授权执行/范围检查到共享工具适配器，上传采用新目录/独占写入和字节哈希核对；实际预检身份返回后再次比较，输入名和快照保存供跨进程恢复。无新依赖、框架、旧代码接触或本机MCP注册。
- 实测修复两处交接问题：日常Gaussian预检原未返回已读输入身份；调度器的1G不能原样写入Gaussian，现转为等量1024MB，直接输入的无B单位也会被拦。完整route的extra_route原被已有writer忽略，适配器现合并，回归覆盖。准备写入也如实报告副作用。
- TEST-0901：包级/关联546通过；最后route修正后的分子完整选择器24通过；触及Ruff/format/compile及仓库契约通过。包级3 lint/12 format均在未改且与HEAD字节一致的文件上，不做范围外格式化。临时PostgreSQL只用于测试，已关闭。
- 当前源码MCP实测：第一次在提交前因身份缺项拦下；第二次43774在读取1G时失败；修正后新目录43775（水、HF/STO-3G opt/freq、298.15K/1atm、1CPU/1GiB/2min）正常结束，新进程监控/收回/分析成功，工作台7条结果及1图、固定报告可导出；再开新进程重放已完成请求不重投。全部尝试保留在仓库外 `~/.cache/chem-compute/development-validation/20261027-gaussian-molecular-prepare/`。
- 工程输入/执行衔接完成，不晋升科学或全生产能力；质子化/自旋/方法适用性、全局构象、多片段/参考态、专用输入族和其他引擎仍独立开放。临时执行设计在验收副本外存后删除；原9文件dirty变化精确排除，不push。


## TASK-0299后续聚焦修复：结构预检快照重复文件 / 2026-10-27

首选CONTCAR/POSCAR与备用清单重复，使本地回放二次独占写入、真实远端重复协议帧；在现有结构适配器按首次顺序去重，未放宽防覆盖、敏感文件、范围或大小保护。旧高层建模测试改为声明其实际项目目录。无新依赖、框架、科学默认、公开契约或能力晋升。

修复前3项RED；聚焦6项通过，结构工具整文件29项通过/52.06s（含Packmol、高层候选链、敏感过滤、原文件不变及重复输出仍拒绝）。触及Ruff/format/compile通过。当前源码MCP对既有远端验证目录分别首选CONTCAR/POSCAR，两次均完整收回并预检成功；POTCAR不落全文，没有远端写入或作业操作。回执、预检和日志在 `/Users/yangzhiwei/.cache/chem-compute/development-validation/20261027-structure-snapshot/`。原四项遗留失败已解决，不据此宣称其他历史失败或科学/生产总目标完成。按用户要求先写执行设计，登记后删除设计并精确提交；不安装注册同步项目MCP、不改全局设置、不调用子agent。

## TASK-0299 分子初始结构生成与优化可靠性

完成现有结构工具链的参数/格式落实和收敛真实性修复：MOL/SDF保留拓扑和原几何，XYZ要求明确有序拓扑；失败不造0能量，同一完整参数化力场内只选已收敛构象。复用RDKit与共享独占写入，不复制上游代码、不增加框架或核心设施。保留默认ETKDGv3/MMFF94→UFF/500次迭代并记录版本化初始几何方案。缺RDKit/Packmol已在外部既有环境补齐，未安装注册项目MCP。

TEST-0900：22核心回归、较广62通过及补依赖后Packmol1通过；4项现存结构预检/夹具问题在独立HEAD复现并定位，继续开放。仓库外6次源码MCP调用、独立优化API的坐标/能量对照及触及静态/契约通过。仍不具备从任意科研问题自动确定分子、质子化/自旋、全局构象、Gaussian输入生成上传和科学资格的完整闭环；其他结构检查的连通性/原子映射问题未被本批顺带改写。设计在验收登记后删除，总目标继续。

## TASK-0298 Gaussian实际计算条件与热化学观察

- 统一日常文本、完整流式文件和fixture回放的有界元数据扫描，保留换行计算说明及最多64段历史（单段16KiB），提取八项Hartree热化学量、温压和电荷/多重度。新计算说明或温压块清空前段热化学字段，部分输出不混用旧值；复杂ONIOM/选项斜线不猜单一方法。
- 修复SCF/频率的E/D指数误读，溢出拒绝；流读取的计算类型不再依赖缓冲大小，同时保留错误发生位置。项目分析区分未请求热化学的单点、已请求但缺失/不全的频率任务；工作台/固定报告复用结构化条件说明，原SCF数值不被热化学总量替代。无科学默认或资格变化。
- 复用既有核心流扫描/哈希绑定和展示组件，参考官方cclib字段/单位并以已安装cclib1.8.1独立对照；无新框架、生产依赖或旧源复制。TEST-0899：645通过/5项专用存储服务配置跳过（48.23s），触及静态/编译/契约通过。初始宽选681通过/18失败，其中解析错误位置已修复，其余17项在独立HEAD源码快照逐项同样失败（88.26s），属于旧授权/目录/专门结果检查测试，登记保留，不以放宽产品保护消除。包级既有2项Ruff及39格式文件均哈希确认与HEAD一致。
- 当前源码本地重放真实Gaussian43772单点与43771优化/频率日志；128B和默认缓冲结果一致，SCF与cclib一致，优化/频率的G/H/零点能及频率一致。温度298.15K、压力1atm、G=-1.116427Hartree和8项热化学字段进入工作台与报告，输出哈希保留。浏览器任务切换/单点无误报/报告核对通过，两个页面控制台均0警告/错误；下载端点直接导航被浏览器拦截后，用原已导出的HTML临时只读预览验证，无产品绕过。
- 外部证据：`/Users/yangzhiwei/.cache/chem-compute/development-validation/20261027-gaussian-metadata/`。两项回放脚本断言（任务标签字段名、缓冲摘要不一致）已定位，前者修正验证代码，后者修复产品；最终重放通过。两个临时HTTP服务及标签页已关闭。未新增远端作业、安装注册同步MCP、改全局设置或使用子agent；仓库根.chem-compute未读写。
- 本批登记后删除临时执行设计并精确提交；保留原9文件改动。此处是输出观察/展示修复，不是自动方法建模、逐阶段完整资格、参考态/溶剂/低频校正、反应网络或整程序生产完成；17项历史回归与其余科学/生产缺口仍开放。

## TASK-0297 同一科研问题下的独立量化子任务

- Codex可用按材料完整字符串匹配的配置组织VASP/Gaussian多输入；各分支的准备、运行、资源和解析设置独立复制，顶层覆盖语义明确。禁止分支重定向项目/目标/根/引擎/执行控制，缺项、拼错字段、非规范Gaussian标识及远端/本地重复嵌套目录在调用前拒绝，检查覆盖默认目录和VASP生成输入目录。
- 复用现有阶段工具、任务/计划存储和确认终止后的资源依赖，默认计划内并发1，全部准备上下文先持久化。后继恢复已有权威路径，失败分支隔离，状态不确定不释放资源，混合结果不冒充完成，跨进程继续不重投。atomate2筛选配置/副本行为仅作参考，无新框架、依赖或旧源复制；科学参数不猜测、不递归补齐。
- TEST-0898：414包级/关联与101专项通过；初始19项RED、目录/标识追加8项RED均修复。触及Ruff/格式/编译、仓库契约通过；包级既有3项Ruff及12个格式文件保持，经13份文件哈希确认与HEAD相同。临时PostgreSQL已关闭。
- 当前源码在独立目录完成Gaussian43772/43773，各1CPU/1G/2分钟上限、实际26秒。三个独立Python进程经历第一项等待、收回/解析第一项并提交第二项、第二项收回/解析；重复初始和完成请求无重投。同名h2.log的哈希和能量不同，分别进入自己的任务、图与报告；第一项图在第二项仍待运行时已产生。浏览器切换、并列图、来源及固定报告核对通过，控制台无警告/错误，临时页面/HTTP已关闭。
- 外部证据：`/Users/yangzhiwei/.cache/chem-compute/development-validation/20261027-quantum-batch/`。首次验证脚本过早导入运行环境，被路径策略提交前阻止，保留原attempt后修正初始化顺序并用新目录执行。报告生成时间不同导致的字节相等断言已纠正为比较投影、来源和渲染器哈希，没有修改产品以满足错误断言。
- 未安装注册同步MCP、改全局设置、使用子agent或操作无关作业；仓库根.chem-compute未读写。科学警告保留；自动方法/建模、完整参考态分析、其他引擎与长期生产资格仍开放。本批验收登记后删除临时执行设计，提交保持原有未提交改动。

## TASK-0296 科研入口量化计算设置与续接

- 按公开阶段接口构造 VASP/Gaussian 调用，修复结构字段进入提交导致拒绝、已选目录/模块/运行参数/输入编译和解析选项丢失。准备保存完整上下文，后续从已有任务权威恢复；独立深副本保护请求、阶段及分支。多个输入共用显式目录或输入生成配置时准确报告歧义；显式步骤保持原行为。
- 复用现有工具、输入编译、日常操作、任务/计划持久化和标准库；atomate2指定字段更新和副本行为仅供参考，无新依赖、框架或旧源复制，无科学默认变更。更新日常使用说明，配置由Codex组织。
- TEST-0897：包级与关联379项通过，临时PostgreSQL已关闭；最终量化11项通过。触及静态/编译/契约通过；包级3项Ruff与12个格式文件经哈希确认为HEAD既有内容。
- 当前源码真实作业43771用1CPU、1G、上限2分钟完成，跨进程等待/续接/收回/解析和重复请求防重通过；工作台及固定报告保留真实能量和输出哈希，截图已核对，临时浏览器/服务已关闭。初次不合规验证输入被提交前拒绝，保留原目录，新目录修正后执行。
- 记录根：`/Users/yangzhiwei/.cache/chem-compute/development-validation/20261027-quantum-entry/`。未安装注册同步MCP、修改全局设置或使用子agent。科学警告保留；方法/建模自动选择、完整科学工作流和生产资格仍开放。本批验收登记后删除临时执行设计。

## TASK-0295 同一工作台的多项目查看

- 按临时执行设计扩展现有只读服务，启动时显式配置最多32份投影，生成跨重启/重排稳定的不透明编号。安全摘要不返回路径；投影、报告、健康和事件均选择相同项目，空/未知/重复编号拒绝，不回退默认项目。单项目接口保留。
- 侧栏显示各项目进行中、需关注及不可读摘要，未选中项目变化也更新。切换先清空旧任务/图/结构，关闭旧事件流并作废在途请求；相同任务/工作区编号和A→B→A迟到响应不能串入当前项目。URL可重开配置中项目；固定报告保持单项目离线快照。补齐清空图形前的Plotly资源释放，避免反复切换遗留事件资源。
- 复用当前HTTP/投影/报告/科研图和EventSource，官方JupyterLab URL及MDN关闭事件流仅作行为参考；不引入框架、依赖、旧代码或科学默认。TEST-0896：ops434通过/5项独立存储服务专用配置跳过，便携选择器4通过，前端25通过，触及静态/编译、仓库契约及差异检查通过。
- 当前源码本地重放既有真实MD11点、VASP602点、Gaussian1点，刻意保持相同workspace ID检验隔离，所有科学数值原样。浏览器核查项目切换、各自报告链接、缺失项目、非当前项目损坏提醒、选中故障清空与自动恢复、摘要状态更新及URL重开；最终清图/恢复无控制台警告或错误。最终源码固定报告隐藏项目导航，不发health/events/projection请求。
- 外部证据：/Users/yangzhiwei/.cache/chem-compute/development-validation/20261026-workbench-projects，实际重放与截图在attempt-20261026T155650Z。故障/运行状态仅是外部展示夹具，结束后恢复原字节；两个临时服务和本轮浏览器页均关闭。未远端调用、新作业、安装/注册/同步MCP、改全局设置或调用子agent。
- 边界：这是明确配置文件的只读展示汇聚，不是项目发现、跨项目调度、后台计算、多用户服务或科学资格晋升；全程序目标及其余生产缺口开放。验收登记后删除临时执行设计，精确提交保留初始改动。

## TASK-0294 输出字节、解析结果与计算身份绑定

- 复用现有收集清单、任务事件权威、SHA-256、解析器和科研展示；解析器仅读独立字节副本，本次远端清单外残留不补入。重复/缺失/大小/哈希/符号链接和解析期间变化均拒绝本次数字；本地导入明确不证明作业归属。解析副本单文件128 MB，大轨迹收集流式核验。
- 状态/重启保持输出身份，换计算清空；稳定解析身份绑定计算、输出、来源、解析契约和选项。未成功绑定的分析不继承旧解析身份；collect不制造解析身份。工作台/离线报告/CSV保留安全来源、输入/输出哈希；来源详情刷新后保持展开。
- 官方AiiDA仅作行为参考，选现有收集器/存储/绘图与标准库，无新依赖、旧代码复制或科学默认值。TEST-0895：672 passed / 5隔离服务配置跳过，Node20通过，触及Ruff/format/compile、JavaScript语法、契约和差异检查通过。
- 最终源码本地重放三个已有真实输出：MD11点逐值不变，VASP两通道各301点，Gaussian总能量-1.1167593 Hartree；614行图形导出含输出哈希。网页任务筛选、刷新保持来源详情与固定离线报告已截图核查。无远端调用、新作业、安装注册/同步MCP或全局设置修改。
- 外部证据：/Users/yangzhiwei/.cache/chem-compute/development-validation/20261026-output-identity/attempt-20261026T233306；测试及截图在其父目录。首次外部脚本因证据目录未创建停止，修正后新目录成功，失败记录保留。报告下载端点按附件响应，浏览器预览改用同一固定HTML的独立本地只读预览。
- 边界：字节一致不证明远端作业生成关系、参数实际生效或科学合格；长期生产、其他任务族和科学发布仍开放。完整目标未完成。验收登记后删除临时执行设计；精确提交保留原有改动。

## TASK-0293 计算身份与历史结果隔离

- 复用现有任务事件、输入哈希和状态权威，生成不随查询操作改变的计算身份；绑定本次确切保存事件。分析期间上下文换轮则拒绝登记及投影，已提交的新状态不会被迟到操作回退。旧记录不能自动获得新身份。
- 说明、图、点、结构及数值保留可选身份；新版本不继承旧图点，替换值保留独立历史。重复自由能解析更新原状态；重建保留来源和检查说明。当前、未知和历史曲线分开且缺口不连线，任务筛选和离线报告复用同一前端，CSV保留身份。
- 复用已有状态/绘图/报告和标准库；官方 AiiDA 哈希概念只作行为参考，无新增依赖或旧仓库复制，无科学阈值变化。TEST-0894：663 passed / 5隔离服务配置跳过，Node19通过，触及静态/编译/契约通过；包级1项既有导入排序和32个格式文件均与HEAD一致。
- 当前源码核对真实 GROMACS XVG 的11点，查询/分析身份稳定；新设置为明确的展示测试场景，历史图和离线报告浏览器核对通过。未新算、远端写入、安装注册或同步MCP。外部回执见20261026-result-currentness。临时执行设计验收登记后删除。
- 边界：仅追踪已登记输入和设置，不持续监控文件/环境，不证明输入输出一致或科学合格；界面说明至多32条，结果表保持256行窗口，详细任务事件仍在原证据目录。全程序目标未完成。

## TASK-0292 VASP与Gaussian状态和失败说明

- 从已有监控封装按完整作业编号提取唯一调度证据，保留原始查询结果并新增逐作业观察；完成要求明确零退出，缺失/重复/步骤混淆/矛盾证据保持未知。多个作业全部终止后才确认整体终止，混合运行保留各自状态；状态写入既有任务记录、工作台和结果表。
- Gaussian历史查询默认复用既有记账回退。确认失败/取消后安全读取固定日志，复用VASP/Gaussian已有错误标记；每项至多32768字节，目录冲突拒绝读取，仅返回元数据和固定症状，不猜根因、不改参数或重投。
- 复用官方Slurm语义、现有调度解析器、安全日志读取器和固定工作台组件，无新增依赖框架、旧仓库复制或科学默认值。接口变化已登记，用户无需为状态查询准备新的审批材料。
- TEST-0893：相关527通过/5项独立存储服务配置跳过；最终48项针对更新复验通过；前端16通过；触及静态/编译、仓库契约与差异检查通过。包级现有1项导入顺序及32个格式文件与HEAD逐字节一致，保留未改。
- 当前源码真实只读复验旧隔离作业：43599完成、43600失败并识别输入解析错误标记、43601完成；三项状态均进入工作台和可保存报告。浏览器展开诊断、中文作业状态及截图已核对。未提交新计算、远端写入、安装注册MCP或修改全局设置。
- 外部证据：/Users/yangzhiwei/.cache/chem-compute/development-validation/20261026-quantum-status/attempt-20261026T111642Z；汇总：/Users/yangzhiwei/.cache/chem-compute/development-validation/20261026-quantum-status。详细日志仍只绑定任务目录，未独立证明属于指定作业；VASP失败日志本轮为安全读取/领域片段测试，真实VASP验证为完成作业。全程序其余缺口与科研资格未关闭。完成登记后删除临时执行设计。

## TASK-0291 失败作业诊断与工作台状态

- 修正查询成功掩盖作业失败：状态投影核对作业身份和明确终态，失败/取消进入既有可读说明；查询操作失败只说明作业状态尚未确认。旧运行说明保留来源，不成为新运行结论。
- 确认 GROMACS 失败后自动读取任务内三类固定日志，每项最多末尾32768字节；目录描述符逐级拒绝符号链接，拒绝非普通文件，比较读前/后/当前元数据并校验字节范围和尾部哈希。日志失败不覆盖终态、不触发重投。只返回元数据与固定错误代码，不存任意日志文本。
- 复用标准库、现有远端执行器/MD领域/工作台结果说明；官方 GROMACS/Slurm 语义仅作观察，不猜段错误根因，不自动改参数或认定科研资格。未检查旧仓库、未添加依赖框架。
- TEST-0892：614 passed、5项独立存储服务专用配置未启用的既有验收跳过；Node16通过；触及静态/编译、仓库契约、差异检查通过。真实只读查询已有43762失败与43763完成，失败日志识别段错误，三文件元数据完整，固定报告/浏览器筛选/截图通过。首次验证脚本因外部证据目录未创建在访问远端前停止，已保留并修正脚本，未作为源码失败。
- 证据：/Users/yangzhiwei/.cache/chem-compute/development-validation/20261026-failure-diagnosis/attempt-20261026T103721Z；无新计算、远端写入、本机MCP安装注册或全局设置修改；完成登记后删除临时执行设计。
- 边界：详细日志适配当前为GROMACS；日志只绑定任务目录，未独立证明对应具体作业；未识别或片段外的错误不能排除。自动恢复、其他引擎诊断、科学资格及全系统落地保持开放。
- 包级静态只读基线：1项既有lint诊断和40个既有格式文件；所有相关文件与HEAD逐字节一致，未批量格式化。触及文件检查通过；外部 package-static-baseline.json 保留证据。

## TASK-0290 多子任务失败隔离与资源等待

- 失败步骤保留原始返回及规范化失败状态，数据后继登记跳过原因并停止调用；独立分支继续观察、收回和分析。等待回执保留失败、跳过和等待列表；最终独立结果与失败并存时返回部分失败，重复初始请求只读返回，不自动重投。
- 分开成功数据依赖和资源终止等待；两类边共同校验未知节点、重复、自依赖与循环。多输入 MD 全部准备先保存上下文，各提交只依赖自己的准备；同通道前置必须有调度器终态和匹配作业身份。提交/查询不确定、无终态或错作业编号不释放资源。跳过的未提交分支保留原通道条件，不能越过更早的不确定作业。
- 续接重验历史状态、因果跳过和资源证据。复查发现汇总前置陆续失败会使既有跳过原因被误判，已用 RED 测试复现并修复：保留原来真实失败的因果前置，不要求它随以后失败增补；错误/成功前置仍拒绝。
- TEST-0891：最终 440 passed / 21.58s，无 skips；触及 Ruff/format/compile、仓库契约及差异检查通过。全包非修改探测另有3项规则和12个文件格式问题；13个涉及文件均逐字节等同 HEAD，未混入格式化。临时隔离 PostgreSQL 已关闭，开发依赖已足够，无缺库失败。
- 最终源码真实作业43762/43763/43764：第一项为故意无效 TPR，GROMACS 异常退出并由调度器确认 FAILED；其余两项8 Ar、10000 steps完成。每项1CPU/节点、1min上限，实际4/4/6 CPU s、并发峰值2；新进程先保存失败并收回第二项，再提交第三项。10文件三方哈希与两条各1001点曲线逐值一致，失败分支无结果曲线，初始/终态重复请求均不重提。两个验证目录分别约1.4MB，无遗留core文件。
- 早期源码的43759/43760/43761同样完成混合结果验证；发现汇总续接缺陷后保留全部旧证据，并在新目录用最终源码重复验证。外部回执和固定报告均保留；没有安装/注册项目MCP、修改全局设置、调用子agent或晋升科学能力。复用现有DAG/项目工具/存储，Airflow官方依赖规则仅作行为参考。
- 边界：计划内固定资源通道、已准备MD输入；不提供失败计算自动重试或科学参数修复、跨计划资源协调、常驻后台服务或通用科学生产保证。全程序落地目标仍开放。登记后删除临时执行设计。

## TASK-0289 多个已准备 MD 输入自动编排

- 完成独立子目录中多个 `.tpr` 的自动任务链：按远端 POSIX 路径解析各自目录，生成稳定独立任务/运行编号，保留每作业资源、输入哈希、防覆盖和防重检查；路径逃逸、共目录、分析源歧义与无效并发先暂停。
- 默认一条资源通道，可按明确的 `max_concurrent_tasks` 开启多个固定通道。复用既有 DAG，将后续提交依赖于同通道上一作业完成；全部无执行准备先建立任务上下文，待提交步骤按任务恢复目录，避免派生计划脱敏使后续子任务无法恢复。未增加调度器、后台服务或科学默认。
- 源码真实验证 43756/43757/43758：各 8 Ar、100 steps、1 CPU/节点、1 min 上限，实际分别 4/3/6 CPU s；两个作业先提交，第三个等待资源通道。新进程继续后先收回并分析前两项，再提交第三项；等待中与完成后重复初始请求均不重提。15 个文件三方哈希一致，三条各 11 点曲线与 XVG 逐点相同，保留用途边界。
- 浏览器发现并修复真实多曲线筛选缺陷：已有带句点的序列标识进入 Plotly CSS 选择器，使 purge 中断并留下空图框。仅编码绘图库内部 UID，保持数据与来源标识；实际报告按任务筛选/恢复全部后图数正确、无控制台异常。原始复现截图与修复后截图均留在外部。
- TEST-0890：407 passed / 21.67s；Node 16 passed；触及 Ruff/format/compile、JS syntax、仓库契约与差异检查通过。初次包测试缺临时 PostgreSQL 服务，已用现有官方开发二进制启动隔离实例后全部通过并关闭；包级 Ruff 另有两项未改枚举样式问题，在 HEAD 独立复现，未混入本任务。
- 复用现有 GROMACS/Slurm、计划存储、项目任务权威、阶段 DAG、科研图和官方文档；无新增依赖、安装/注册 MCP、全局设置改动或子 agent。完成登记后删除临时设计。
- 边界：已准备输入、同一明确分析方案、计划内固定通道；不创建/搬运体系，不提供副本交换、跨计划资源协调或失败分支隔离继续。全程序目标、科学采样资格和共享生产能力仍开放。

## TASK-0288 可离线核对的阶段结果报告

- 完成当前项目的固定 HTML 审阅报告：复用既有网页、任务筛选、科研图与检查说明，内嵌官方 Plotly JavaScript。网页可下载整个项目报告；薄 CLI 可独占创建新文件，返回源指纹和输出哈希，不覆盖、不跟随证据引用读取任意原始文件。
- 完整投影 JSON、图形与结果 CSV、报告记录可另存；精确数值、单位、任务/序列/点、空值、误差和来源保留。报告保留过期状态与资格上限，离线不连接服务或回退演示。文本安全编码，CSV 公式文本转义而原值仍保留于 JSON。模板锚点丢失与非有限数据先拒绝。
- 实际只读复用作业 43755 的 MD 投影，11 点与原投影/CSV 逐值一致，源文件哈希不变；浏览器验证固定页面、任务筛选、检查说明和科研曲线。预览服务仅收到文档 GET，没有 health/events/投影探测；截图与约 4.96 MB 报告均在外部。关闭下载时暴露的 BrokenPipeError 已通过实际复现和新增回归处理；不将点击后取消的浏览器下载声称为已保存文件。
- TEST-0889：最终 440 passed / 6 skips；Node 15 passed；触及静态/格式、锁、编译、契约通过。6 skips 是独立服务 profile 和旧受控研究绑定验收，非缺库。包级非修改格式探测的 18 个既有未改文件问题保留，不以全库格式化混入本任务。
- 复用官方 Plotly 自包含 HTML 方式与已安装 6.9.0；声明 ops 直接依赖，现有主锁不升级其他包，便携锁只增加绘图及传递依赖。未安装/注册项目 MCP、未改全局设置、未调用子 agent、未进行远端操作。
- 边界：这是投影审阅快照，未打包原始大文件、完整方法与离线三维查看器，不是完整备份、权威 evidence store 或科学报告发布；GAP-016 其余部分与整个程序落地目标仍开放。完成登记后删除临时执行设计，保留 readiness 和外部回执。

## TASK-0287 已准备 MD 输入接入科研问题入口

- 已完成工程切片：科研问题入口生成单 `.tpr` 的准备/提交/监控/收回及可选显式 energy/MSD 分析链，传递实际上下文；缺输入/资源、部分分析和多输入共目录先暂停。普通准备复用无执行提交检查，受控研究引用检查保持。
- 修复真实阻碍：公开阶段接口补齐运行标识和有界超时；阶段级脱敏记录允许跳过已完成敏感阶段，待执行脱敏/删密字段及旧格式不确定上下文仍阻断；后续路径由既有外部任务权威补全。MD 复用现有 accounting 解析器区分命令成功与作业完成，项目保留队列观察；空 accounting 等待，不提前收回。
- 验证：TEST-0888；当前源码真实作业 43755（8 Ar、100 steps、1 CPU、1 min 上限，实际 6 CPU s）通过新进程续接、4 个原始文件及 1 个 XVG 哈希回收、11 点势能曲线和浏览器截图。等待中与完成后重复请求均不重提。两次早期流程失败及一个未提交准备目录均保留；三个实际作业最终核查见外部回执。
- 复用：现有 GROMACS CLI、项目操作/任务权威、阶段 DAG、计划存储和科研曲线；核对 GROMACS 2022.2 与 Slurm 官方文档。未采用新调度框架/科学依赖/旧仓库代码。
- 最终 campaign/ops/相关 MCP 测试 935 passed, 5 isolated-service-profile skips；触及文件静态/编译、契约与差异检查通过。开发依赖可用，临时数据库已运行真实协调测试后关闭；未安装/注册项目 MCP，未改变全局设置。
- 边界：一项已准备输入的受限工程流程；输入建模/方法决策、长采样统计、多个 MD 输入自动分配目录、通用后台推进与整个程序生产落地仍未完成。临时执行设计在登记后删除，readiness 保留。

## 2026-10-26 既有 MCP 回归修复（接续 TASK-0286）

- 关闭 TEST-0887 中在修改前 HEAD 独立复现的四项失败：受控本地执行测试显式选模式；旧代码目录测试使用隔离配置并覆盖存在/不存在；输入生成测试声明项目输出范围；修复远端重启计划漏用已记录检查点元数据的实际缺陷。
- 复用现有快照清单和文件存在判断，不下载 WAVECAR/CHGCAR；可用源文件、恢复候选和缺失提示一致，空文件及目录不充当检查点。文件存在不代表兼容，执行前仍需原有检查点验证。无授权、目录防护或科学默认放宽。
- 验证：重启/恢复建议/输入族 10 passed；受控入口/配置目录 3 passed；三文件 Ruff/format/compile 与 diff check 通过。真实 SSH 对隔离合成文件完成元数据/哈希观察，临时目录已精确清理；没有 VASP 运行、恢复、队列操作、项目安装/注册或全局配置变更。
- 外部开发证据：`~/.cache/chem-compute/development-validation/20261026-mcp-regressions/`。本次采用聚焦修复路径，仅在本条和提交说明登记；登记后删除临时设计。未宣称全库全绿、检查点科学合格或生产晋升；整体落地目标继续有效。

## TASK-0286 VASP 态密度输出进入科研工作台

- 复用已有可选 pymatgen Vasprun/CompleteDos 和科研曲线组件，新增总 DOS、全体系 spd、最多四个元素的 spd；保留原始通道，以 E-E_F 显示并标注输出原始 E_F 和 states/eV/cell。文件解析前后核实哈希，明确缺失/非有限值/非共线/数据量边界，不平滑、镜像、归一化或补零。
- 项目 analyze 的 dos 分支沿用当前本地范围与既有回收链路；普通 output/convergence 和 DOSCAR/EIGENVAL 摘要兼容。曲线按任务/选择完整替换；失败保留原文件与上次有效图。仅为 XML DOS 不要求力/最终结构附件，未知方法与收敛作信息，已知未收敛和错误仍复核；原始诊断保留，无科学资格提升。
- 多曲线用整行图幅，轨道同色/自旋实虚线，零费米参考、悬停/图例/缩放/导出沿用 Plotly；离线原生 SVG 保留全部曲线，刻度有界、图例换行。TEST-0887：最终暂存源码分段覆盖 945 passed / 5 isolated-service profile skips; Node 13 passed；官方完整 XML 的源码入口实测和在线/离线浏览器均通过，破损 XML 保留三张图，临时服务与标签已关闭。
- 扩大检查初次发现新增 enum 断言需同步，已修正；另外四项失败在改动前 HEAD 的独立副本同样复现：本地运行入口拒绝层、legacy 根目录、输入编译夹具、WAVECAR 恢复夹具。它们仍待独立核实，本任务不修改其授权/重启政策，也不声称全库全绿。隔离导出最初缺 Git 身份导致两项来源测试失败；补齐只读对象引用的隔离 Git 上下文后复验通过，明细在外部 partition/receipt。
- 外部证据 `~/.cache/chem-compute/development-validation/20261026-dos/`。无新依赖、代码复制、遗留包引用、远端调用、新计算、项目安装/注册或全局设置。登记后删除临时设计，保留 readiness。总落地目标继续推进。

## TASK-0285 结果证据与用途边界可读化

- 复用现有引擎分析字段生成只读说明：分开操作进度、观察事实与后续核查；正常终止、调度完成、单个能量/力均不自动成为科学合格。已知 MD 未评估标记仅作信息；未知诊断仍需核查；Gaussian 虚频按稳定态/过渡态目的说明。
- 说明绑定来源和记录时间，状态刷新保留分析，新运行明确标注历史结果且不继承旧分析警报。侧栏显示状态、任务说明按需展开；数值表不重复诊断；提示按任务归属，无数据面板收起。正常有界事件流重连先读当前投影；真正读取失败保留上次真实图/时间并标注过期，不回退演示。
- TEST-0886：初始回归 9 failed / 1 passed；包级 368 passed / 5 服务验收配置 skips，Node 11 passed；真实作业 43750 已回收数据仅在本地重放，其他引擎与新运行是明确夹具。浏览器验证筛选、详情、重连、历史和实际停止服务后的保留；临时服务/标签已关闭。外部精确暂存复验记录在 `~/.cache/chem-compute/development-validation/20261026-result-notes/`。
- 沿用现有 Pydantic/投影、原生 HTML disclosure 和科研图，无新增依赖、外部复制代码、远端调用、项目安装/注册、科学默认或资格晋升。全包静态扫描的原有 1 处导入排序和 32 个格式差异保持原样；本轮文件静态检查通过。登记后删除临时执行设计，保留 readiness。

## TASK-0284 科研工作台随便携程序交付

- 修复安装快照遗漏科研网页、启动器没有工作台分派的问题。继续使用现有快照/哈希清单，显式复制四个网页运行文件；缺文件先拒绝，项目投影和测试不打包。新增 --workbench 分派到既有 ops 只读 loopback 服务，使用自带网页且要求 --projection；Codex 返回工作台参数数组，不自动启动/注册。
- TEST-0885：新回归先 4 failed；当前安装接口与网页交付测试 17 passed / 0.94s。用临时自造源码和启动器/假 ops 包验证文件排除、含空格路径、清单覆盖、篡改拒绝及分派，不调用真实项目 install、不注册 MCP。实际 ops HTTP/浏览器由未改动的 TEST-0883 提供；本轮不宣称完整目标电脑安装或 Windows/Linux 部署已通过。
- 无新增依赖、复制外部代码、后台服务、全局配置、真实计算或科研资格变化。精确暂存验证外部记录于 `~/.cache/chem-compute/development-validation/20261026-workbench-delivery/`。登记后删除临时执行设计，保留 readiness。

## TASK-0283 真实 MD 分析曲线接入科研工作台

- 已回收并核实哈希的普通 XVG 由现有 MD 流式解析器按需给出标题、坐标、图例和有上限的原始展示点；项目入口回接既有时间序列图。保留 GROMACS Grace 头，复用 Plotly/SVG，无新增依赖、代码复制或第二套绘图器。单点即可显示，后续完整快照替换旧曲线尾部；任务、观察量和单位分别标识，失败保留原文件及旧图并提示未更新。
- TEST-0883：解析新回归先 8 RED，投影先 2 RED，修复增量替换重复排序错误；扩展验证曾 157 passed / 1 fixture failure（目标集成测试仍用单点旧夹具），修正后集成通过。最终工作区受影响检查 495 passed / 5 skipped（未配置的独立数据库服务验收，并非缺依赖）；Node 7 passed，仓库契约通过。精确暂存源复验 495 passed / 5 service-profile skips / 17.46s，Ruff、格式、编译、契约、Node 7 项与差异检查全通过，命令另存外部 receipt。
- 原作业 43750 的 EDR 用当前源码生成新名 potential-journal.xvg，远端分析/回收/哈希/解析/投影全部成功；0–0.1 ps 的 11 点按原值显示。没有重跑 MD 或覆盖原文件。浏览器以真实点子集验证 1→11→2→11 的更新、同一图标识、任务选择保留、旧尾部消失，保留截图；两个临时只读服务与所建标签已关闭。
- 外部证据 `~/.cache/chem-compute/development-validation/20261026-md-curves/` 及所引用的原成功 attempt。仅证明曲线数据链，未评估统计收敛或发布资格。普通 XY/NXY 最多 32 系列/每系列 10000 展示点；多数据集、误差列不自动绘图。登记后删除本任务临时执行设计，保留 readiness。无 MCP 安装、注册、全局配置或集群软件变更。

## TASK-0269 日常短 MD 源码链与实际后端验证

- 精确暂存快照 274 passed / 96.41s，Ruff/format/compile/仓库契约通过；未提交的安装接口和研究计划导出未混入此提交。

- 日常单 `.tpr` 任务由项目入口直接进入现有 GROMACS 检查，自动保存外部记录；有效模式统一，作用域内严格模式不能被参数降级。零/负数、布尔、小数、资源别名冲突、非 `.tpr` 和超限在远端调用前拒绝。修复执行记录返回值覆盖成功状态的实际阻塞。严格模式继续使用原租约/票据链。
- TEST-0882：新增边界回归先复现 30 failed / 18 passed；记录成功回归另先复现 1 failed。MD 最终独立文件 51 passed；日常记录 6 passed。组合检查 272 passed / 2 fixture failures（新测试未创建证据根，已修正），不把该次组合当作全绿；精确暂存验证另记。
- 当前源码项目入口实测作业 43750：8 个 Ar 原子 / 100 步，单节点/单 CPU/一分钟限额；实际 COMPLETED / 0:0 / 6 秒 / 1 CPU，GROMACS 日志确认 1 MPI 进程和 1 线程。四种输出按哈希收回，能量分析生成 11 个点；重提在任务权威处拒绝，未到 SSH。没有统计收敛、科研资格或晋升声明。
- 外部证据 `~/.cache/chem-compute/development-validation/20261026-md-daily/` 保留全部失败夹具尝试（质心运动警告、证据根未建、输入与输出同名）及成功实测。无集群软件安装、Chem MCP 安装/注册、全局配置修改或用户作业改动。登记后删除本任务执行设计。实际 XVG 尚未自动成为工作台曲线，作为下一独立能力片段推进。

## TASK-0268 项目任务权威状态与投影重建

- 日常事件写入现有外部 SQLite 状态库，以项目/任务身份、版本和事件时间阻止旧状态覆盖。复用已有项目证据隔离和文件锁，不增加目录层级或服务。恢复由数据库已提交记录选取详细事件，新事件绑定实际字节哈希；提交失败、丢失或篡改时不会误恢复未确认状态。旧格式保留原边界并在下次写入升级。
- 重建工作台替换任务状态，保留原图、结构、结果和证据并提示历史数据未重新解析；损坏投影拒绝覆盖。范围查询按字面前缀匹配，超限拒绝而非静默丢任务。项目重建工具不执行计算。
- TEST-0881：新实例、新进程、12 次线程写入及两个进程的 6 次写入、旧格式升级、失效提交和结果保全均通过。精确暂存快照的 ops 全包/项目任务/日常流程 404 passed / 5 隔离服务 skips，Ruff/format/compile/contracts 通过。混合工作树检查的两项失败来自独立的 MD 日常策略待收尾改动，未纳入本次提交；失败日志保留。
- 仅仓库外临时 SQLite/合成项目与短 Python 进程。没有安装/注册 MCP、远端作业、用户数据迁移、共享服务部署或科学晋升。登记后删除执行设计；本地任务恢复闭环完成，共享生产状态和实时调度对账仍独立验证。

## TASK-0282 工作台任务归属与稳定刷新

- 任务选择现在共同筛选图、结果和结构；适配器绑定稳定任务身份，不同任务的绝对能量观察保留为独立图。共享图按点归属筛选，历史未归属数据在“全部任务”中保留并提示；归属不等于科学可比性。
- 增量更新保留任务、展开项、图的缩放/图例和未变结构视角；删除任务或切换工作区重置选择。修复结构画布浮出容器，以及离线 SVG 缺失值转零、跨缺口连线和分类轴点错位。
- TEST-0879：工作台/任务组合 42 passed；ops 全包及项目任务文件 365 passed / 5 skipped（隔离服务 profile 未配置，非缺库）；Node 7 passed；实际浏览器完成 A/B 切换、增量点、缩放/旋转保留、删除任务、断连提示和移除外部脚本的离线绘图截图。静态与仓库契约通过。已知待提交的工作台基础能力与本任务合并为一次可验证交付，任务权威及 MD 授权另行验收。
- 两个临时服务已关闭，所有合成投影和截图在仓库外。没有 Chem MCP 安装/注册、全局配置修改、远程作业或科学晋升。登记后删除本任务及已验收 TASK-0272 的临时执行设计，保留 readiness。真实专用曲线适配、跨项目入口和参考态分组仍需推进。

## TASK-0281 任务权威旧夹具补齐

- 全包检查为 562 passed / 1 failed / 5 skipped；唯一失败来自合成准入对象缺少现行 `authorization_ticket_refs`。仅补齐测试夹具，并断言返回同一引用，生产校验保持不变。
- 修复后的完整失败文件 13 passed / 3.38s；直接 Ruff/format/compile/diff 通过。5 个跳过项属于未配置的隔离 PostgreSQL/Qdrant/MinIO/Redis 服务验收，不是 Python 库缺失；本轮不将它们算作实际服务验证。
- 完成登记后删除执行设计。没有真实计算或基础设施修改。

## TASK-0280 渲染审计保留虚拟环境身份

- 清单保留实际 Python 启动路径，解释器比较仅规范父目录与系统大小写；两个共享基础 Python 的虚拟环境仍被区分，另一环境在包探测前拒绝。复用既有精确包版本和源码审计，无新依赖或信任旁路。
- 新回归先失败，修复后解释器与结构规则 60 passed；TEST-0877 的完整 VASP/工厂 366 passed 覆盖实际共识和篡改拒绝。完成登记后删除执行设计，保留 readiness。
- 仅本地源码验证；无项目安装、MCP 注册、全局配置修改、远端作业或科学晋升。

## TASK-0279 Intel Mac 独立结构渲染兼容

- 复用既有 OVITO/Tachyon 与 ASE/PyVista/VTK 后端；Intel Mac 使用独立标识的 OVITO 3.11.3 配置，默认 3.15.5 保留。工厂通过指定解释器自动选择支持的精确配置，未知版本与配置篡改仍拒绝。平台依赖、工作区锁和便携锁同步。
- TEST-0878：VASP 全包与工厂 366 passed / 589.47s，无跳过；已人工查看两个真实后端的四视图。支持目标的 8/8 平台/Python 解析通过；167 个开发依赖无冲突，7 组便携声明与包一致，锁和仓库契约通过。
- 首次额外预解析错误地对所有包强制二进制并使用 macOS 13 默认下限，失败证据保留；核对官方 uv 文档和发行标签后按 macOS 14/glibc 2.34 目标验证，并允许纯 Python 源码包。没有声称其他系统完成实际出图验收。
- 开发依赖仅安装于仓库外虚拟环境；无 Chem MCP 安装或注册。既有科学默认和资格不变。登记后删除执行设计，保留 readiness。

## TASK-0278 VASP 旧夹具跨平台修复

- 提交测试的虚拟落盘路径改用当前平台临时目录；产品证据夹具补齐合成 POTCAR 字节、对应哈希/长度和规范文件顺序。NEB 续接测试声明 tmp_path 外部证据和项目根；合成样式测试只替换运行库探测以匹配其假清单，实际渲染测试仍检查真实库版本。
- 仅修复四个现有测试文件，未改生产路径、授权或完整性验证。提交/产品/NEB 首次修正后 32 passed / 10 failed，剩余原因为夹具 POTCAR 文件集合和证据根；最终产品证据 9 passed（6.04s），NEB + 结构规则 63 passed（29.02s），原提交分支已在前次检查通过。Ruff、格式和差异检查通过。
- 本记录由用户要求的设计先行/完成登记流程保留；临时执行设计在验收后删除。独立结构渲染的实际版本兼容另由 TASK-0279 处理，无真实计算、Chem MCP 安装或注册。

## TASK-0277 跨平台科学依赖安装兼容

- Intel Mac 的结构依赖固定至有官方 cp311/cp312 安装包且实际验证的 RDKit 2025.9.3；其余平台保留原 >=2026.3.4,<2027 范围。工作区锁中的 2026.3.4 和便携锁中的既有 2026.9.1 分别保持，不作无关升级。搜索依赖显式加入 setuptools>=75,<81，为 PyXtal 0.6.7 提供 pkg_resources。
- 使用 uv 重建受影响锁，全部便携输入与包声明一致；文档记录 Intel Mac phonopy 已验证的包级源码构建参数，不全平台关闭 OpenMP。没有项目 MCP 副本安装、注册或全局配置变更。
- TEST-0876：结构与本地建模 26 passed；8/8 平台/Python 版本解析；156 个开发依赖无冲突且已安装 structure/search 依赖全部满足声明；uv lock --check、仓库契约和差异检查通过。扩大 VASP 包诊断为 300 passed / 35 failed / 10 errors：旧 Windows 路径、缺少现行字段的测试夹具和独立渲染依赖尚需下一批修复，不能把本任务完成解释成全包通过。
- 外部证据：`~/.cache/chem-compute/development-validation/20261026-platform-dependencies/receipt.json`；保留初次验证脚本误将工作区锁版本当作便携锁版本的断言和纠正说明。实际科学行为仅在本机 Python 3.12 验证，其他组合为依赖解析。

## TASK-0276 独立材料分支在等待时继续推进

- 复用现有步骤依赖图：监控等待只暂停依赖它的子节点，同次调用继续准备、提交和观察独立材料；每个步骤每次调用最多一次。新增兼容的等待阶段列表 `waiting_stages`，旧 `current_stage` 仍为首个等待节点，旧单等待回执可继续读取。
- 继续时重新观察所有等待节点，保留完成的前置和分支；A 完成而 B 仍运行时先收回分析 A，后续仅推进 B。汇总节点必须等齐全部前置。多等待回执检查重复/遗漏阶段、错工具、伪造提前完成子节点，异常回执零调用；继续令牌和同计划锁沿用 TASK-0274。
- 将既有 ops 文件锁原样提取为内部 `_file_lock.py`，工作台与计划存储共用，计划不再依赖图形模块。敏感规划提示仍脱敏，但仅在实际将调用的步骤参数被脱敏时阻止执行，避免无用提示阻断可从项目权威解析的工具。
- 验证：TEST-0875；新增独立分支回归初次 2 failed / 1 passed，修复后针对性 75 passed；最终 campaign + 本地计划/工作台 + 科研入口/相关路由组合 333 passed / 165 deselected。Ruff、格式、编译、仓库契约和差异检查通过。
- 边界：既有项目许可、总预算和提交边界不变；没有新增调度器、线程池、后台服务、远程计算或科学默认值。任一实际失败仍按现有停止规则处理，不在本轮增加失败分支自动恢复；新科研任务族的执行器仍未全部接通。

## TASK-0275 协调者失效与监控回归修复

- 领导者资格改为检查数据库所有者、随机接管代际和数据库时钟下的有效心跳。过期心跳不能复活资格，同名旧对象不能续租或删除新代际，查询错误会清除缓存资格。每次短事务正常结束，关闭连接时仍只释放自己实际持有的代际。
- 复用既有 PostgreSQL 表的 metadata 字段，无数据库迁移；动态表名使用 psycopg2 标识符组合。官方 PostgreSQL 时钟/条件 upsert 与 psycopg2 文档为行为依据，不新增依赖或调度器。
- 校正 7 项监控旧夹具：使用当前队列/引用/执行器接口；多个同引擎执行器用协议替身验证聚合；明确断言空调度构造错误，不吞异常。去掉虚构的每分钟一个完成任务，改为两个真实采样间的计数变化/时间，首次采样、计数回退或时间不前进返回零速率；透传已有调度延迟观测。
- TEST-0874：隔离真实 PostgreSQL 最终 26 passed；监控 14 passed；campaign 非集成测试 242 passed / 12 deselected；相关状态/工作台/项目/安装接口/MD 回归 66 passed。触及 Ruff（保留已有 Enum 兼容行为，排除既有 UP042 风格建议）、格式、编译、JavaScript 语法和差异检查通过。
- 外部真实验证：`~/.cache/chem-compute/development-validation/20261026-coordination-repair/attempt-ko1wzqbw/receipt.json`，本地临时 PostgreSQL 20 connections / 16MB buffers，完成后正常关闭；保留初次失败尝试 `attempt-fmrb_52g`。没有用户数据库、集群作业、生产晋升、安装系统服务或注册 Chem MCP。

## TASK-0270 / TASK-0271 / TASK-0273 / TASK-0274 科研入口本地生命周期收尾

- 完成既有项目工具的五阶段生成、表征观察、最小补充信息、研究路线预览和本地可恢复计划。扩大电子结构、声子、弹性、AIMD、光谱、TS/IRC、覆盖度、溶剂界面、带电缺陷、经典 MD 与轨迹分析的识别；没有执行器的任务族明确只提供路线预览，多主题不执行半个需求，方法与参数仍是候选。
- 预览和执行共用逻辑身份，编排与继续显式保持该身份；结构、资源和工具内容变化仍区分计划。保存比较未脱敏内容摘要，重复预览保留已经执行的步骤与回执。计划和回执拒绝错身份、损坏/过大记录、父级软链接和被脱敏的执行上下文。
- 每次执行/继续先取得同计划跨进程锁、重新读取状态，再保存进行中标记；保存失败零工具调用。相同令牌竞争只推进一次，等待令牌轮换；终态、空/旧令牌、不合法监控阶段不能续接。只读继续不调用工具、不消耗令牌。最终回执保存失败保留进行中标记和实际返回步骤，要求先对账，不自动重提。
- 修复 `collected` 成功被误判、作业失败被外层 `ok` 掩盖、历史副作用被计入当前只读调用，以及公开 schema 缺少监控阶段字段的问题。TASK-0274 的终态/复核保护与令牌轮换替代早期 TASK-0270/0271 关于复核放行和稳定令牌的粗略描述。
- 复用现有路线目录、项目操作、Pydantic、本地计划存储与 ops 文件锁；对照 atomate2 官方代码的成熟路线组织方式，不采用另一套调度器或复制源码。没有引入生产依赖、修改科学默认值或受控授权。
- 验证：TEST-0873。最初新增回归为 21 failed / 32 passed；修复后最终相关选择器 146 passed / 181 deselected；完整五文件检查曾为 325 passed / 1 failed（空资源误被项目根补齐），该缺陷已修复并纳入最终绿色选择器。仓库契约和触及文件静态检查通过。
- 边界：本地文件、源码路由与注入工具验证，不代表真实集群、科学结果或生产晋升。独立材料分支仍在首个等待节点暂停；新任务族尚需执行器。监控旧夹具 7 项失败、真实隔离 PostgreSQL 领导者过期后旧对象仍自认有效的 1 项失败另行修复。未调用子 agent，未安装/注册/同步本机 Chem MCP。
- 开发依赖已依用户授权补齐（外部验证根 `~/.cache/chem-compute/development-validation/20261026-dependency-audit`）；Intel Mac 的 RDKit wheel 仅可用 2025.9.3，低于当前可选依赖声明；phonopy 构建兼容参数与 PyXtal 所需 setuptools 范围保留在外部回执。这些环境处理尚不等于跨平台依赖策略已修复。

## TASK-0267 真实项目结果自动回接科研工作台

- 项目工具层现在会把 `prepare/status/submit/collect/analyze` 以及阻塞、异常路径的公开结果增量写入项目根目录下的 `.chem-compute/workbench/projection.json`。投影只保留白名单字段、稳定引用和明确的阶段状态，投影写失败会单独返回错误，不改变原项目操作结论。
- 写入使用项目目录内的锁和临时文件原子替换，拒绝损坏投影、软链接、非目录父路径和非普通锁文件；并发结果按任务、阶段、图形和结果 ID 合并，不丢失同一项目的其他任务。
- 数值展示只接受有限数值和明确语义；普通总能量、SCF 总能量、最大受力、扩散系数不会被误称为自由能。自由能台阶仍要求相对自由能和参考态引用。未知资格值不能抬高资格上限；字符串告警会做路径、令牌和凭据样式脱敏。
- 前端任务展开项显示中文阶段状态，并把阻塞/提示绑定到具体阶段；阶段恢复后首页全局提示清除，历史结果仍保留在结果记录和阶段来源中。图形继续使用现有可复用 Plotly 模板，不生成一次性页面代码。
- 验证：工作台投影与项目任务续接聚焦测试 `29 passed`；`ruff check`、`py_compile`、`node --check`、`git diff --check` 通过；格式化检查使用项目管理环境完成。未安装依赖、未注册本机 MCP、未执行远程写入或真实计算。
- 边界：这是项目结果到前端的闭环补齐，仍是只读展示投影，不是权威状态库、离线守护进程、科学资格判定、论文发布或生产部署。

## TASK-0266 自动科研入口与实时只读工作台闭环

- 常见科研问题在未提供手写内部步骤时自动生成按材料拆分的 `chem_compute_project_prepare -> chem_compute_project_status` 链；步骤只转发用户声明的项目/资源范围和材料引用，不自动提交作业、不猜测泛函/基组/k 点/采样长度/缺陷电荷等科学参数。问题不明确或材料为空仍然阻断。
- 工作台投影增加 `projection_state`、`stale`、`stale_reason`、`qualification_ceiling`、`blockers`、`warnings`、`next_actions`、`evidence_refs` 和 `authoritative_refs`，前端可见演示、实时、过期和不可用状态。
- 新增 `chem_compute_ops.workbench_runtime`：标准库 loopback 服务提供 `/health`、`/projection.json`、`/events` 及受限静态文件；服务只读投影，不运行引擎、不写 authoritative state，投影文件变化通过 SSE 通知前端。
- 验证：TEST-0871；campaign/ops 聚焦测试 `24 passed`；MCP 路由回归 `3 passed`；Ruff、格式、编译、仓库契约、`node --check`、`git diff --check` 通过。
- 边界：仍是本地只读观察切片，不是离线后台服务；没有新增 MCP 注册、依赖安装、远程提交、生产队列、引擎结果适配器、科学资格、claim release 或 publication-ready 结论。

## TASK-0265 计算化学期刊式图形扩展

- 根据本地计算化学文献样例，将工作台固定图形扩展为 DFT 吸附能比较、反应能垒比较、MD 径向分布函数、配位数-距离、配位数-浓度和氢键-浓度六类科研图；实验电化学图不纳入本任务。
- 新增稳定的 figure/series/point 投影模型和按 ID 的增量合并；Plotly 前端使用白色图面、衬线字体、明确轴名和单位、稳定系列颜色、柱状/散点/连线模板、悬停状态与来源字段、SVG 导出。示例数值均明确标为演示数据。
- 验证：投影聚焦测试 `5 passed`；触及文件 Ruff、格式、编译和 `node --check` 通过；浏览器确认 6 幅图实际绘制、导出工具栏存在、桌面两列与窄屏单列均无横向溢出、无控制台错误。
- 边界：仍是可复用的本地展示投影，尚未接入真实引擎结果适配器或实时投影服务；不代表计算完成、科学资格、论文结论或 MCP 安装注册。

## TASK-0264 Codex 项目安装接口

- 复用现有 portable installer、清单和锁定依赖提供 check/install/verify 统一 JSON/文本入口；只安装本项目，库只提示，集群软件和 Codex 注册不在范围内。收尾修复虚拟环境路径被 resolve 到基础 Python、空格/特殊字符命令引用、不完整源码误报 ready，以及验证进程无超时/无结构化启动错误的问题；参数数组可直接供 Codex 调用。
- TEST-0884：新回归先 7 failed / 2 passed；修复后 13 passed。测试使用安装器替身和自造小 launcher，没有复制或安装本项目。实际 check 子进程只读检查当前 Python 3.12.15、保留虚拟环境路径，missing_python_dependencies=[]。check 仅确认依赖发行包存在，不代替可选软件或版本兼容性验证。
- 本轮不执行任何实际 Chem MCP 安装、激活、注册、全局配置、SSH/Slurm 或集群软件动作；开发依赖获授权可补齐，本轮现有环境已足够。旧版文档记载的临时副本验证不作为本轮当前源验证。Windows 命令引用由源码测试覆盖，目标系统实测仍待目标电脑；不据此宣称跨平台现场部署完成。登记后删除临时执行设计，保留 readiness。

## TASK-0263 科研工作台期刊式图形投影

- 将工作台输出层从深色仪表盘改成浅色科研工具界面；自由能图使用白底、黑色轴线、衬线字体、明确的 `Free energy (eV)` 与 `Reaction coordinate`、平台实线、路径虚线和多路径图例，并提供 Plotly SVG 导出入口。
- 投影模型新增可增量合并的 `energy_series`，兼容原有单条 `energy_path`；部分结果不会伪造连接，已到达的能量可立即进入图面，结果表仍可回溯结构查看器。
- 复用 Plotly.js、3Dmol.js 和现有 Pydantic 投影模型；未增加工作流框架、后端服务、数据库、MCP 安装或本机注册。期刊图形原则参考 ACS 图形要求、`Ten Simple Rules for Better Figures` 和 SciencePlots。
- 验证：投影聚焦测试 `3 passed`；触及 Python 文件 Ruff/格式通过；`node --check`、`git diff --check` 通过；本地浏览器验证多路径图、结构联动、示例数据回退和窄窗口无横向溢出。
- 边界：当前仍是本地工作台和 fixture/可选 `projection.json` 投影，尚未连接真实任务状态，也未覆盖所有引擎的专用图形适配器；不代表计算完成、科学资格或论文结论。

## TASK-0262 统一科研问题入口与内部项目工具链编排

- 完成一个科研问题 MCP 入口：它接收问题、表征、材料和资源范围，由 Codex 提供内部步骤，再通过现有项目工具依赖顺序执行并返回汇总回执；普通日常计算不要求用户构造 `ResearchDecisionPackage` 或 `TaskGraph`。
- 输入结构无效、任务问题不明确、材料或步骤缺失、工具不在允许清单、依赖步骤未通过时会阻断；失败后不继续后续步骤。实际远程授权、路径、防覆盖和资源限制仍由既有项目工具执行。
- 复用 `chem_compute_campaign` 的任务族识别、既有项目 facade、Pydantic 和 MCP 工具分发；不新增工作流框架、服务、数据库或依赖，不复制引擎、SSH、Slurm、传输或解析实现。无旧代码移植。
- 验证见 TEST-0868。新增能力仅达到 fixture/contract 验证；没有真实作业或远程写入。一个既有 MD 路由测试因未配置外部 `evidence_root` 而失败，未修改其安全行为。
- 边界：Codex 仍需把科研问题转为内部工具步骤；本功能不是离线代理，也未证明全引擎自动闭环、科学资格、claim release 或 production promotion。未在 Mac 安装、注册或同步 Chem Compute MCP；未读取或改动 `.chem-compute/`。

## TASK-0259--0261 三项日常自动化补齐

- 最终组合验收：165 项通过（25.84 秒），包含最后补入的断线恢复和数组上下文清除；仓库外 `automation-validation/final-closeout.xml` 保存最终测试结果。
- 原生 Slurm 数组按索引绑定独立目录，复用共享提交、项目总预算、操作票据和启动哈希检查；任务保存具体子项号。断线后可从控制目录锁恢复子项并对账；单项取消核对所属用户和调度目录，不扩大到整个数组。
- 新增会话外阶段工作进程：仓库外状态、独立进程、文件锁、期限、停止、分支隔离和崩溃恢复。终态、输入身份和科学检查通过后才准备/提交后续阶段；每次变更重新检查项目许可，撤销后阻断。保留完整推进结果，严格模式不能自动降为普通模式。
- 新增固定晶胞 WAVECAR、CHGCAR 及二者联合续算：远端检查头、有效维度、完整长度、密度/磁化/增广数据和哈希，集群内复制到新目录，显式 ISTART/ICHARG/NBANDS；检查点绑定恢复生成的输入，提交和启动再验。清除新任务继承的数组控制上下文。修复正式远程执行入口参数约定差异，加入真实函数签名回归。
- 复用官方 Slurm、现有项目工具和标准库；无新依赖、无旧包导入。TEST-0867：相关回归 163 项通过，末次数组恢复改动后定向 30 项通过；15 文件 Ruff/格式/语法及仓库契约通过。隔离实算数组 43705、后台频率 43707、三种续算 43708/43709/43710 完成；续算实际读取检查点且电子收敛。频率工程模型零模被正确拒绝，不计为合格热化学结果。
- 边界：工作进程宿主机需开机联网，未安装系统常驻服务；专用 SOC/非共线/DFT+U/meta-GGA/变晶胞续算仍需专门流程。开发验证不等于科学晋升。Mac 无 Chem MCP 注册和安装管理目录；未安装、注册或同步 MCP，未修改实际 Cu/Ag 项目或既有作业，未访问未跟踪 `.chem-compute/`。失败尝试与最终回执保存在仓库外。

## TASK-0255--0258 日常 VASP 项目适配

- 完成 G01--G10 的源码改进：忙节点可排队；节点许可集合正确表达；调度器依赖与项目总节点上限；统一最终完整力块、活动自由度和历史峰值；旧作业所属用户与精确目录接管；终态记账；集群内 POTCAR 复制及哈希回读；新目录 CONTCAR 几何恢复；项目母体、键及氢归属检查；通过科学检查后准备或提交下一静态/局部频率阶段；显式虚频政策和三项 eV 自由能。
- 日常路径仍复用项目许可，内部票据与执行记录自动生成；无研究审批系统或新后台服务。保留输入、目标、资源、哈希、原子提交锁、防覆盖及不确定提交不重试。使用已有共享执行器、标准库、官方 Slurm 和已声明的可选 ASE；项目旧执行器仅作为需求参考，没有复制硬编码、旧包或旧工作流。
- 验证：TEST-0866。最终定向回归 149 项通过，包含公开远端输入准备、历史终态复用和项目根目录并发计数；三个隔离标记作业 43676/43677/43678 实际完成且时间不重叠，运行/已完成作业接管均验证，队列无标记残留。Ruff、格式、编译和仓库契约通过。
- 边界：批处理使用独立作业与目录，单目录原生数组明确拒绝；阶段推进需要活动的 Codex 会话继续观察/收集，不是离线守护进程；几何恢复不自动复用 WAVECAR/CHGCAR；混合方向且非轴对齐晶胞的活动力明确不可用。没有运行真实 VASP、修改实际 Cu/Ag 项目、重算历史结果、注册/安装 Mac MCP 或晋升科学能力。
- 大范围检查未全部通过：VASP 加相关用例初次 377 通过、67 失败、10 环境错误，其中本次发现的 3 个旧格式解析回归已修正并在最终回归通过；其余包括可选依赖、Windows 专用渲染环境及旧夹具问题。路由器 180 通过、1 个旧 MD 授权预期失败。对原始提交的隔离快照重现了 MD、缺失依赖、旧材料化字段和路径失败类别；没有把失败改成预期失败来关闭。


## TASK-0246 Codex 日常计算入口实用化

- 完成：普通模式统一移除完整科研决策、任务/状态中心和签名科研审查前置；严格模式保留原治理。VASP/Gaussian 新任务使用项目范围自动派生票据、先记后执行，并连续支持状态查询、逐文件回收和结果解析。
- 保护：输入/资源/真实路径检查、哈希、防覆盖、原子提交锁、排队后复核和不确定提交不重试。修复标准时限预算、内存预算/脚本、显式项目上下文、可配置 MPI、Gaussian 坐标歧义及分析接口空字段。未接通的本机执行明确拒绝，不返回模拟作业编号。
- 复用：已有项目范围、远程传输、引擎检查和标准库；对照 jobflow/Slurm 官方文档，不增加工作流框架、生产依赖或旧包依赖。
- 验证：TEST-0856；真实 VASP 43599、Gaussian 43601 完成并取回/解析结果。早期 MPI/坐标失败和修复记录保存在仓库外，不计为成功运行。受影响回归 320 项通过，3 处旧预期修正后 4 项通过；最终资源/日常/授权回归 90 项通过。
- 边界：未更新全局 MCP 安装副本，未验收全部引擎、复杂续算、多阶段任务或 Windows 实机，未发布科研结论或晋升能力。用户原有 `.chem-compute/` 保留。

## TASK-0244 GROMACS assist/reproducible 集群工作流连续调用

- 状态：源码工程切片完成；普通 `assist`/`reproducible` 模式现在可以从 GROMACS 集群任务预览、状态观察、声明产物回收连续走到有界 energy/MSD 分析，本机不安装 GROMACS/OpenMM。
- 实现：路由 authority 分类不再把 `md_engine_gromacs_run` 的 `preview`、`status`、`collect`、`analyze` 和受限 `submit` 强制送入完整决策/生命周期链；工具发现也不再把 `decision_context` 标成普通模式的必填字段。引擎自身仍校验操作类型、远端目标、工作目录、输入文件、资源、模块/可执行文件、输出不覆盖和分析选择项；`controlled` 继续保留完整 authority。
- 复用：沿用现有 GROMACS 引擎适配器、`run_remote_process`、远端路径策略、传输/哈希边界、项目 facade 和执行模式解析；不新增本机计算依赖、不复制调度器或传输实现、不引入通用 shell 入口。
- 验证：`TEST-0852` 记录 MD 引擎与项目路由 `190 passed, 1 skipped`；Ruff、格式、Python 编译、仓库契约和 `git diff --check` 通过。跳过项是 Windows 无法创建目录符号链接（`WinError 1`）。
- 边界：本轮没有真实集群提交、状态查询、回收、分析或科学计算；测试使用模拟远程响应。集群可达性、真实 GROMACS 数值结果、轨迹/采样/统计有效性、耐久化证据、claim-release 和 production promotion 仍未关闭。
- 提交：测试 `87e6161`；authority 实现 `be970c5`；发现 schema 测试 `052c6a8`；发现 authority 实现 `613a471`；任务登记 `d0354d0`；本收尾台账单独提交。

## TASK-0243 GROMACS assist/reproducible 受限短任务集群提交

- 状态：源码工程切片完成；普通 `assist`/`reproducible` 模式现在可以把一个受限的单输入 GROMACS `.tpr` 任务提交到既有集群 Slurm 路径，本机不安装 GROMACS/OpenMM。
- 实现：引擎层把普通提交限制为单节点、最多 16 CPU、最多 30 分钟、无额外批处理/数组控制，并在远程调用前继续执行目标、工作目录、输入文件、模块、可执行文件、资源和调度器命令检查；普通路径返回 `authorization.status=not_required`。项目提交门面只在此短任务路径跳过项目租约和自动内部票据；`controlled`、超限请求、状态/回收/分析、取消、删除、覆盖、通用 shell 和其他远程变更保持严格边界。
- 复用：沿用现有 GROMACS 引擎适配器、`run_remote_process`、Slurm 命令模板、远程根目录/路径策略、执行模式解析和项目结果投影；不新增本机计算依赖、不复制调度器或传输实现、不引入通用 shell 入口。
- 验证：`TEST-0851` 记录 MD 引擎与项目路由 `189 passed, 1 skipped`；Ruff、格式、Python 编译、仓库契约和 `git diff --check` 通过。跳过项是 Windows 无法创建目录符号链接（`WinError 1`）。
- 边界：本轮没有真实集群提交、取消、删除、覆盖或科学计算；测试使用模拟远程调度器响应。集群可达性、真实 GROMACS 数值结果、轨迹/采样/统计有效性、耐久化证据、claim-release 和 production promotion 仍未关闭。
- 提交：红灯测试 `1b5e3da`；实现与回归测试 `e7c972d`；格式/静态修正 `f24ba6e`；注册收口 `884a0c4`；本收尾台账单独提交。

## TASK-0242 GROMACS assist/reproducible 只读回收与有界分析

- 状态：源码工程切片完成；普通 `assist`/`reproducible` 模式已从 GROMACS 远端结果回收和有界分析的项目租约、自动授权票据与远端归档链移出，GROMACS 仍在集群执行，本机不安装 GROMACS/OpenMM。
- 实现：项目级 MD `collect`/`analyze` 将模式传递到引擎委托；普通模式允许声明的 GROMACS 产物回收和 energy/MSD 分析直接进入现有远程路径与传输边界，保留远端目标、工作目录、资源上限、敏感文件、输出不覆盖、SHA-256 核对和科学 warning。`controlled` 继续要求项目租约、内部票据、生命周期和引擎授权；`submit` 始终保持严格授权。
- 复用：沿用现有 GROMACS 引擎适配器、`run_remote_process`、`remote_transfer_get`、路径策略、artifact manifest、哈希绑定和反馈投影；以官方 GROMACS CLI 行为作参考，不新增本机计算依赖、不复制调度器或传输实现、不引入通用 shell 绕过。
- 验证：`TEST-0850` 记录 GROMACS 引擎与项目路由回归 `184 passed, 1 skipped`；Ruff、格式、Python 编译、仓库契约和 `git diff --check` 通过。跳过项是 Windows 无法创建目录符号链接（`WinError 1`）。
- 边界：本轮没有真实集群提交、取消、删除、覆盖或科学计算；测试使用模拟远端命令/传输。远端可达性、轨迹/采样/收敛有效性、科学资格、claim-release 和 production promotion 仍未关闭。
- 提交：测试提交 `650b5d7`；生产逻辑提交 `83b7add`；本收尾台账单独提交。

## TASK-0241 Gaussian assist/reproducible 只读集群日志回收

- 状态：源码工程切片完成；普通 `assist`/`reproducible` 模式已从 Gaussian 远端分析的项目租约、自动授权票据和远端临时归档链移出，Gaussian 继续在集群执行，本机只负责安全回收、哈希核对、解析和反馈。
- 实现：项目级 `chem_compute_project_analyze` 对普通模式只接受明确声明的 `.log`/`.out` 文件；先校验远端工作目录和日志路径，再通过 `remote_transfer_get` 逐文件回传到项目根目录内，拒绝本地覆盖，完成远端/本地 SHA-256 核对后才进入 `gaussian_parse_log_summary`。`controlled` 模式继续使用项目租约、内部票据、生命周期和 `remote_collect_gaussian_outputs` 归档路径。
- 复用：沿用现有 `resolve_remote_transfer_source`、`remote_transfer_get`、`remote_checksum`、项目路径策略、Gaussian 解析器和控制模式归档收集；参考官方 Gaussian 输出/集群执行边界及已登记的 cclib 解析行为，不新增依赖、不复制代码、不引入本机 Gaussian runtime。
- 验证：`TEST-0849` 记录 Gaussian assist/controlled 路由和安全选择器 `5 passed`、完整项目 router `168 passed, 1 skipped`；Ruff、格式、Python 编译、仓库契约和 `git diff --check` 通过。
- 边界：本轮没有真实 Gaussian 集群提交、取消、删除、覆盖或数值计算；测试使用模拟传输、哈希和解析委托。远端可达性、Gaussian 数值正确性、科学资格、claim-release 和 production promotion 仍未关闭。
- 提交：测试先行提交 `5331b50`；实现与回归测试提交 `36f2450`；本收尾台账单独提交。

## TASK-0240 VASP assist/reproducible 只读集群输出回收

- 状态：源码工程切片完成；普通 `assist`/`reproducible` 模式已从 VASP 远端分析的项目租约、自动授权票据和远端临时归档链移出，集群仍是 VASP 软件的执行位置，本机只负责安全回收、哈希核对、解析和反馈。
- 实现：项目级 `chem_compute_project_analyze` 要求只读远端分析明确声明输出文件；每个文件先经过远端工作目录和文件路径守卫，再通过 `remote_transfer_get` 逐文件回传到项目根目录内，拒绝本地覆盖并用远端/本地 SHA-256 核对后才进入 VASP 解析。`controlled` 模式继续使用项目租约、内部票据、生命周期和 `remote_collect_vasp_artifacts` 临时归档路径。
- 复用：沿用现有 `resolve_remote_transfer_source`、`remote_transfer_get`、`remote_checksum`、项目路径策略、VASP 解析器和控制模式归档收集；依据官方 VASP 输出文件语义和现有远端传输契约，不新增依赖、不复制代码、不引入本机 VASP runtime。
- 验证：`TEST-0848` 记录 assist/controlled 路由和安全选择器 `7 passed`、完整项目 router `163 passed, 1 skipped`、VASP 远端收集安全选择器 `6 passed`；Ruff、格式、Python 编译、仓库契约和 `git diff --check` 通过。
- 边界：本轮没有真实 VASP 集群提交、取消、删除、覆盖或数值计算；测试使用模拟传输、哈希和解析委托。远端可达性、VASP 数值正确性、科学资格、claim-release 和 production promotion 仍未关闭。
- 提交：测试先行提交 `1fc7f5d`；实现与回归测试提交 `7b43b62`；本收尾台账单独提交。

## TASK-0239 VASP 项目结果反馈与集群输出回传

- 状态：源码工程切片完成；本机只负责项目路径校验、远端输出收集编排、声明产物核对、SHA-256 读回校验、VASP 输出解析和结果反馈，VASP 继续调用集群已有软件，不安装本机 VASP。
- 实现：项目级 `chem_compute_project_analyze` 支持 `engine=vasp`，本地模式解析项目内输出目录，远端模式只通过 `remote_collect_vasp_artifacts` 收集声明的 `OUTCAR`、`OSZICAR`、`CONTCAR`、`vasprun.xml` 和 `vasp.err`，再在项目目录内解析。反馈包含能量、最大力、收敛状态、结构文件观察、可能解释、实验对应、不确定性和下一步；未收敛、缺文件、解析字段缺失保持为 scientific warning，不阻塞普通探索。
- 复用：沿用现有 `chem_compute_vasp` 解析器、`vasp_parse_oszicar`、`vasp_parse_outcar_summary`、`vasp_diagnose_convergence`、`remote_collect_vasp_artifacts`、项目路径策略和 MCP 生命周期委托；未新增依赖、未复制 parser 代码、未引入本地 VASP runtime。
- 验证：`TEST-0847` 记录 VASP 项目反馈选择器 `25 passed`、完整项目 router `157 passed, 1 skipped`、catalog 选择器 `18 passed`、VASP 输出解析器 `7 passed`；Ruff、格式、Python 编译、仓库契约和 `git diff --check` 通过。VASP 输入包组合测试另有既有 `vasp_input_bundle_compile` 环境失败，未作为本切片通过证据。
- 边界：本轮没有真实 VASP 集群提交、取消、删除、覆盖或数值计算；测试使用输出 fixture、fake parser delegate 和模拟远端收集。能量、力、收敛标记和 parser 成功不等于科学资格、参考态有效、claim-release 或 publication readiness。
- 提交：实现与回归测试为 `835c60b`；本收尾台账单独提交。

## TASK-0238 Gaussian 项目结果反馈与集群日志回传

- 状态：源码工程切片完成；本机只负责项目路径校验、远端日志收集编排、SHA-256 读回核对、Gaussian 日志解析和结果反馈，Gaussian 继续调用集群已有软件，不安装本机 Gaussian。
- 实现：项目级 `chem_compute_project_analyze` 现在支持 `engine=gaussian`。本地模式读取项目目录内的 `.log/.out` 并复用 `gaussian_parse_log_summary`；远端模式只收集用户声明的日志文件，再在项目目录内解析。反馈包含正常终止、SCF 能量、频率/虚频、热化学、route/method/basis、可能解释、实验对应、不确定性和下一步。
- 复用：沿用现有 Gaussian 文本解析器、可选 `cclib` 桥接、`remote_collect_gaussian_outputs`、项目路径策略和 MCP 生命周期委托；未新增依赖、未复制 parser 代码、未引入本地 Gaussian runtime。
- 验证：`TEST-0846` 记录 Gaussian 包 `86 passed`；新增 Gaussian 项目反馈 `4 passed`；项目路由 `153 passed, 1 skipped`；Gaussian 工具目录发现性 `1 passed`；Ruff、格式、Python 编译、仓库契约和 `git diff --check` 通过。
- 边界：本轮没有真实 Gaussian 集群提交、取消、删除、覆盖或科学执行；测试使用日志 fixture、fake parser delegate 和模拟远端收集。正常终止、parser 成功、SCF/频率/热化学字段不等于科学资格、参考态有效、claim-release 或 publication readiness。
- 提交：实现提交为 `bdebecc`；测试提交为 `ad11cb7`、`788eefa`；本收尾台账随后单独提交。

## TASK-0237 远程 GROMACS 能量/MSD 分析与项目结果反馈

- 状态：源码工程切片完成；本机只负责参数校验、远端路由、授权边界、结果传回、哈希核对和反馈投影，实际 GROMACS 继续调用集群已有软件，不安装本机 GROMACS/OpenMM。
- 实现：新增项目级 `analyze` 入口以及引擎级 energy/MSD 命令模板。远端工作目录、源文件、选择项、输出名和目标资源均在传输/执行前校验；生成的 `.xvg` 只通过现有 `remote_transfer_get` 回传到项目根目录内，并绑定远端/本地 SHA-256。结果返回观察项与科学 warning，保留 `can_promote_to_success=false` 和 `publication_ready=false`。
- 验证：`TEST-0845` 记录 MD 引擎测试 `10 passed`；项目路由完整回归 `149 passed, 1 skipped`；聚焦分析/发现性回归 `3 passed`；Ruff、格式、Python 编译和 `git diff --check` 通过。代码提交为 `d5a2653`，发现性测试契约修复提交为 `5c1e1de`。
- 边界：本轮没有真实集群提交、取消、删除、覆盖、远端科学执行或数值结果；测试使用模拟远端命令/传输。采样充分性、PBC 正确性、热力学/扩散收敛、科学资格、claim-release 和生产晋级仍未关闭。

## TASK-0236 远程 GROMACS 结果回传与 MD 分析交接

- 状态：源码工程切片完成；本机仍只负责路径校验、传输编排、哈希核对和分析交接，GROMACS 继续调用 `yzw-cluster` 上已有软件，不安装本机 GROMACS/OpenMM。
- 实现：项目级 MD `collect` 读取引擎声明的 artifact manifest，通过现有 `remote_transfer_get` 逐文件传输到项目根目录内的本地目录；远端工作目录、文件名、目标路径、已有文件和 SHA-256 不匹配均硬阻塞。成功收集后生成 `gromacs_collection` 和 `analysis_handoff`，分类轨迹、能量、日志与最终结构，并保留采样不足、热力学收敛未评估和扩散结果未达 claim-ready 等科学 warning。
- 验证：`TEST-0844` 记录 GROMACS/项目 facade 聚焦测试 `29 passed`；完整项目路由回归 `147 passed, 1 skipped`；Ruff、格式、Python 编译、仓库契约和 `git diff --check` 通过。代码提交为 `c2d2e58`。
- 边界：本轮没有真实集群提交、取消、删除、覆盖或科学计算；传输测试使用模拟远端响应。收集完成不等于轨迹有效、统计收敛、科学成功、claim-release 或生产晋级。

## TASK-0235 远程 GROMACS 集群执行入口

- 状态：源码工程切片完成；本机只负责参数校验、计划生成、路由、状态读取和结果清单收集，GROMACS 由 `yzw-cluster` 上现有模块和 Slurm 调用，不安装本机运行时。
- 实现：新增 `md_engine_gromacs_run` 的 `preview`、`submit`、`status`、`collect` 操作；项目 MD facade 不再返回 `backend_not_configured`，而是转入 engine-specific 远端入口。工作目录、符号链接解析、输入 `.tpr`、输出文件名、模块/可执行文件和资源上限均在远端副作用前校验；生成的 Slurm 命令不接受调用方 shell 文本，提交/收集仍需项目授权。
- 验证：`TEST-0843` 的 7 个聚焦测试通过；Ruff、格式、Python 编译、仓库契约和 `git diff --check` 通过。代码提交为 `e17807c`，本收尾记录随后单独提交。
- 边界：本轮没有真实集群提交、取消、删除、覆盖或科学计算；收集只生成远端输出哈希清单，尚未把轨迹、能量、日志和最终结构完整传回本机。轨迹采样、收敛、统计有效样本、科学解释、claim-release 和生产晋级仍是后续任务。

## TASK-0234 探索模式与严格权威链分离

- 状态：源码工程切片完成；默认 `assist`，可切换 `reproducible`，`controlled` 保留完整决策、授权和生命周期门禁。
- 实现：新增统一 execution mode resolver；普通本地预览、解析/资格投影和受限 MLIP 单结构评分不再要求 17 项决策上下文。MCP 发现默认按 `assist` 展示，可显式按 `controlled` 查看严格 schema；控制进程下的单次 `assist` 覆盖可正常生效，内部委托继承当前模式；MLIP 探索路径仍限定默认目标、受控远端根和只读评分，短松弛、批处理、写入、提交、取消、删除、shell/transfer 继续要求 controlled。另修正严格 VASP 建模调用从路由器上下文作用域回读已验证 `decision_context`，避免受控结果被错误降级为无绑定探索结果。
- 扩展范围：本轮将本地 VASP slab、吸附位点/候选、supercell、缺陷候选、NEB interpolation、phonon/elastic 生成与分析、缺陷形成能、pyxtal 候选和候选排序纳入 `assist`/`reproducible` 的工程探索路径；geometry optimization、NEB local optimization、genetic search、preoptimization、VASP reevaluation render、物化和提交仍保留 `controlled` 门禁。
- 验证：`TEST-0841` 记录初始模式边界回归；`TEST-0842` 重新覆盖 execution-mode、MCP router、VASP modeling、MLIP 和本地 VASP modeling，共 `181 passed, 1 skipped`；Ruff、格式、Python 编译、仓库契约和 `git diff --check` 通过。跳过项是 Windows 目录符号链接能力限制（`WinError 1`）。
- 边界：没有真实 VASP/Gaussian/MD/ML 作业、远端写入、调度器操作、authority 数据库变更、科学结论、claim-release 或 capability promotion；`reproducible` 当前提供模式/run 标识和输出边界，完整输入/环境/日志持久化仍是后续能力任务。

## TASK-0233 Chem MCP multi-project exploratory computation usability slice

- 窄修复：项目级 VASP/Gaussian 收集入口现在在 `execute=true` 且未显式指定时传递 `dry_run=false`，仍保留显式 `dry_run=true`；本地收集源目录限制在项目根内，拒绝越界、符号链接解析越界和把远端 POSIX 绝对路径当作 Windows 本地路径，远端 POSIX 路径保持原样。
- 后续窄修复：结构项目预检按目标工具 schema 透传 task-family、原子索引、距离/真空阈值和项目内 `POTCAR`；嵌套本地路径继续受项目根约束。远端 `campaign_root`/`remote_workdir` 拒绝反斜杠、父目录遍历和非绝对路径；远端 ML `manifest_path` 拒绝相对路径，避免把本机 Windows 路径送入远端脚本。
- 窄修复验证：项目 router + authorization/MCP misc 回归 `125 passed, 2 skipped`；新增执行语义、本地源路径隔离和远端 POSIX 保留测试 `3 passed, 1 skipped`；Ruff、格式、编译、仓库契约和 `git diff --check` 通过。没有远端写入、调度提交、真实科学计算或能力晋级；R-17 远端 staging/readback 与 R-24 authority 数据库来源仍保持未关闭。
- 后续窄修复验证：router `113 passed, 1 skipped`，MCP misc `21 passed, 1 skipped`；Ruff、格式、编译、仓库契约和 `git diff --check` 通过。Windows 目录符号链接测试因 `WinError 1` 跳过；没有远端写入、调度提交、真实科学计算或能力晋级。
- 本轮收尾修复：项目 facade 对结构科学预检返回的 `invalid` 状态明确关闭 `execution_allowed`；MD/ML 引用继续区分项目内文件路径与逻辑引用，科学 warning 只投影明确的科学 warning code，未接入后端保持真实阻塞诊断。
- 本轮收尾验证：router `118 passed, 1 skipped`；MCP misc `21 passed, 1 skipped`；原始 `invalid` 预检、远端 MD 逻辑引用和未知后端 fail-closed 回归均已纳入 router；没有远端写入、调度提交、真实科学计算或能力晋级。
- 状态：源码工程切片完成；R-17 的本地/source-backed staging/readback 顺序已验证，但真实远端 VASP staging/readback 仍未关闭；R-24 的外部证据根隔离已验证，仓库内 authority 数据库来源仍未查明。
- 实现：项目授权租约可覆盖同一项目的准备、提交、观察、收集和重跑；router 自动派生内部 ticket、attempt、action、输入哈希和生命周期绑定；新增项目级 `prepare/status/submit/collect` facade；只读状态/日志/预检不再被复杂票据阻塞；VASP 预览先本地生成和检查、再按需 staging/readback、最后完整 preflight；科学 warning 与安全 blocker 精确分离；项目 facade 明确区分 `execution_allowed`、`execute_requested`、`execution_performed`，并通过 MCP `outputSchema` 暴露稳定字段。
- 验证：`TEST-0832` 的 `116 passed, 1 skipped`（router + misc，Windows 目录符号链接能力限制）；安全/VASP/证据路径聚焦回归 `134 passed`；新增 `TEST-0836` 的本地 VASP 物化/读回 `3 passed`、staging 顺序预检 `1 passed`；当前源码新进程 `tools/list` 返回 32 个工具，`chem_compute_authority_status` 在未配置外部证据根时明确返回 `evidence_root_not_configured`，显式外部证据根探测的两个隔离项目均将 authority 数据库解析到各自仓库外路径。
- 后续窄修复：项目入口补齐嵌套 VASP 本地路径隔离、ML submit/collect 租约派生内部票据、`parameters/resources/task_id` 透传和嵌套远端执行旗标；`TEST-0835` 的 router `100 passed`、ML/catalog `24 passed` 和聚焦 `6 passed` 通过。
- 本轮公开 schema 收尾：`project_submit`/`project_collect` 的 `logical_task_id`、`parameters`、`resources` 和 `collect_arguments` 已由当前源码新进程实际加载；嵌套上下文继续受 facade 选定的项目、工作目录、后端和任务身份保护。`initialize`、`tools/list`（32 个工具）和最小只读 `tools/call` 均通过，router 回归 `135 passed, 1 skipped`。
- 边界：没有提交、取消、删除、覆盖或清理真实集群作业/目录，没有重新安装或修改 Codex MCP 配置；未把 fixture、source-backed、dry-run、scheduler 状态或哈希一致解释为科学成功；仓库内未跟踪 `.chem-compute/evidence/decision_records/authority.sqlite3` 保留待查，未删除或迁移。

## TASK-0232 VASP slab + adsorption real-output qualification slice

- 状态：源码闭环切片完成；R-05 总项仍未关闭，集群真实作业、远端收集和科学资格证据仍待单独验证。
- 实现：新增独立的真实输出目录读取路径，读取 `OUTCAR`、`vasprun.xml`、`POSCAR`、`CONTCAR`，逐文件记录大小和 SHA-256，检查 OUTCAR/vasprun 能量一致性、离子收敛、最大力、最终结构哈希和原子数；新增三套输出的吸附能分析，要求 clean slab、isolated adsorbate、slab + adsorbate 三者都通过后才计算 `E_ads = E_slab_adsorbate - E_slab - E_adsorbate`；新增 `vasp_real_adsorption_qualify` MCP 工具入口。
- 验证：`TEST-0828` 的 11 个聚焦测试通过；VASP MCP 工具目录新进程发现测试通过；Ruff、Python 编译、仓库契约和 `git diff --check` 通过。
- 后续修复：远端 VASP artifact 收集现在会在下载后逐文件调用受控远端 SHA-256 读取，并与本地文件哈希比较；远端哈希读取失败或不一致时返回 `BLOCK`，不写入可用 `artifact_manifest.json`。授权模拟下“一致通过”和“不一致阻断”两个聚焦测试通过；本机环境缺少正式证据根时，生产授权测试按预期在副作用前拒绝。
- 后续修复：集群 VASP 版本探测改为模块加载失败立即返回失败，不再把模块错误吞掉后继续查找可执行文件；同步本机安装副本后，新进程在 `yzw-cluster` 上确认 `VASP/6.2.1` 提供 `/opt/pub/softwares/vasp.6.2.1/bin/vasp_std`。聚焦回归测试和安装 parity 通过。
- 边界：只读探测确认 `yzw-cluster`、Slurm 分区和 VASP 模块可用；同一历史项目的 clean slab 和 slab+adsorbate 结果均有 `EDIFF was not reached`，不能作为三套科学参考态。未提交任何 VASP 作业，也未写远端目录。R-05 总项仍未关闭。
- 证据边界：本次测试使用临时目录中的受控输出样本，证明“真实输出格式读取、哈希绑定和失败阻断”路径可用，但不是集群作业证据。结果证据上限保持 `remote_receipt` / `engineering_validation`，`publication_ready=false`，不允许 claim-release。
- 既有失败：完整 VASP 包回归中有 10 个失败，均来自本轮之前的 NEB 授权根测试和 VASP product-evidence fixture 未补 `potcar_content_sha256` / `potcar_byte_length` 字段；本轮没有修改这些无关路径。

## R-01.1 多项目会话授权目录隔离

- 状态：已完成；重启后的 Codex/MCP 宿主已确认不再继承旧的 `D:\SYSTEM\Desktop\tmp\zrt` 路径。
- 修复：安装器拒绝把 `-EvidenceRoot` 或 `-AuthorizationTicketRoot` 嵌入全局安装；项目级授权和证据目录继续由当前项目会话提供。
- 验证：安装器与项目隔离测试 `15 passed`；PowerShell safety check、Ruff、编译通过；安装副本同步时 `config_updated=false`，runtime parity 为 `status=match`。
- 边界：已运行的旧 MCP 进程仍需重启后才会读取新配置；B 盘已有证据未删除，未执行远端或科研计算。
- 追加验证（2026-10-05）：清理了 Windows 用户环境变量 CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT 和备用 on-demand-mcp.toml 的固定路径；源码与已安装副本各自启动两个新进程，项目 A/B 均生成各自的 .chem-compute\evidence\authorization_tickets，未继承 zrt。旧 MCP 进程仍需重启。
- 收尾验证（2026-10-05）：重启后通过当前 chem-compute 路由查询两个不同项目的授权配置，均按项目目录返回独立的 .chem-compute\\evidence\\authorization_tickets，未出现 zrt；旧宿主残留问题已关闭。

## TASK-0231 Gaussian approved-input materialization and remote readback

- 状态：已完成本项输入传输验证；不代表 Gaussian 运行或科学资格通过。
- 实现：最终渲染的 `input.gjf` 与最终输入批准清单绑定；本机在隔离目录原子写入并逐字节读回；远端 staging 拒绝已有目标目录，解包后逐个读回相对路径、字节数和 SHA-256，任一缺失或不一致即返回 `BLOCK`。
- 验证：`TEST-0822` 记录 `25 passed` 的本机/模拟传输工程验证；`TEST-0827` 记录当前源码新进程通过有效票据在 `yzw-cluster` 的真实上传和逐文件读回，远端 `input.gjf` 为 145 字节，SHA-256 为 `45d0138ac316c4c1a221445ef47c268960285b6bc6a0bfa09b819245650d350f`；外部执行记录已写入票据旁的 `.execution.jsonl`。
- 远端范围：只写入 `/home/gengzi/yzw/gaussian/projects/chem_compute_r04_gaussian_20261005`，当前目录只包含 `input.gjf`；没有启动 Gaussian，没有提交调度作业，也没有使用通用 shell 绕过受控传输。
- 证据位置：`B:\Chem_Compute\evidence\TASK-0231\r04_gaussian_20261005\remote_stage_manifest_v2.json`、`B:\Chem_Compute\evidence\TASK-0231\r04_gaussian_20261005\remote_tree_response_v2.json`、`B:\Chem_Compute\evidence\authorization_tickets\auth.task-0231-gaussian-project-20261005-v2.execution.jsonl`。
- 科学边界：本项只证明批准输入字节的本机物化、远端 staging/readback 和记录闭环，不证明 Gaussian 输出解析、科学资格、报告、claim-release 或生产可用性。

## TASK-0212 VASP POTCAR byte-binding and local materialization checkpoint

- Status: completed as local engineering validation; no real compute, remote action, or installed runtime was used.
- Implementation: rendered-input candidate and final-input approval bind POTCAR SHA-256 and byte length. Local admission reads policy-ordered source bytes only after final-input approval, POTCAR policy approval, and ticket-backed local authorization pass; materialization writes the concatenated bytes in the bounded staging directory and verifies exact hashes and lengths after readback. Source paths and bytes are not emitted in receipts or blockers.
- Validation: `TEST-0800` records 47 passing input-compilation/domain-chain tests and one symlink test skipped because Windows denied symlink creation. The combined selector's submission-service tests passed; its first run exposed stale hand-built test receipts, updated before the focused green rerun. Closeout includes Ruff, format, compile, repository-contract, text-hygiene, and diff checks.
- Boundary: no VASP executable or licensed installed POTCAR files were accessed. Gaussian/MD/ML final-input materialization, submission/parser/qualification continuity, durable production authority, scientific qualification, claim release, and production promotion remain unproven.

## TASK-0212 MD complete protocol decision binding checkpoint

- Status: completed as a no-real-compute MD decision-to-bytes engineering checkpoint.
- Implementation: protocol preview now cross-checks the ModelingDecision ensemble and ParameterDecisionSet backend, temperature, conditional NPT pressure/barostat, timestep, thermostat, equilibration/production length, and trajectory stride. The protocol manifest includes those values, and approval revalidation reproduces and checks the same bytes. MD route candidates now expose the corresponding parameter decision refs.
- Validation: `TEST-0798` records 129 focused MD and campaign decision tests passing, plus touched Ruff, changed-test formatting, source compilation, repository-contract, text-hygiene, and diff checks.
- Boundary: no materialization/readback, engine execution, long-sampling statistics, scientific validation, parser-to-qualification continuity, or production promotion was performed.

## TASK-0212 MD protocol parameter binding checkpoint

- Status: completed as a no-real-compute MD decision-to-preview byte-binding checkpoint.
- Implementation: the decision-bound protocol path now checks the selected backend profile and explicit `parameter.md.temperature` in K plus `parameter.md.production_length` in ps against the compiled request. Backend profile and selected backend are part of the hashed protocol bytes and are retained so final-input approval can recompute the same manifest.
- Validation: `TEST-0797` records 30 MD domain-chain/materialization tests, Ruff, test formatting, source compilation, text hygiene, and diff checks.
- Boundary: timestep, thermostat/barostat, pressure, equilibration length, sampling frequency, final filesystem materialization/readback, long-sampling statistics, scientific validation, and production promotion remain open.

## TASK-0212 MD three-decision input binding checkpoint

- Status: completed as a no-real-compute MD input-contract checkpoint.
- Implementation: decision-bound MD system preparation and protocol compilation now require the authoritative MethodDecision method profile, ModelingDecision force-field/topology binding, and ParameterDecisionSet `parameter.md.force_field`; the mismatch between that canonical parameter key and the prior lookup is fixed.
- Validation: `TEST-0796` records the MD domain-chain suite (`14 passed`), Ruff check, test-file formatting, and source compilation. Source-file format drift was reproduced on the unchanged HEAD versions.
- Boundary: this only validates MD preview input consistency. It does not consume every MD parameter, create final engine bytes/materialize them, validate long sampling, or establish scientific success or production readiness.

## TASK-0212 single-snapshot authority handoff

- Status: completed as a no-real-compute router authority checkpoint within the in-progress decision-authority capability slice.
- Implementation: the outer router now resolves authority once and scopes the verified receipt into the call chain; `invoke_mcp_tool` reuses that receipt instead of performing a second read. Handlers can retrieve a defensive copy containing the persisted decision consumption and admitted task-node binding.
- Validation: `TEST-0795` records the full project MCP router file (`72 passed`), touched Ruff/format/compile, text hygiene, repository contracts, and diff checks.
- Boundary: this prevents duplicate-snapshot/TOCTOU behavior and makes the verified decisions available to handlers; it does not yet make every engine compiler consume them, persist execution-stage receipts, validate scientific results, release claims, or promote production capability.

## TASK-0214 execution MCP node admission

- 状态：已完成源码级 `L2_capability_slice`；仅证明执行入口绑定持久权威中的一个已接纳、可执行 TaskGraph 节点，能力仍为候选/工程验证。
- 实现：执行上下文必须提供 `task_node_ref`；同一 authority snapshot 中必须唯一存在该节点、TaskCenter 必须接纳它，且节点的 ResearchDecisionPackage、MethodDecision、ModelingDecision、ParameterDecisionSet 引用必须与调用上下文完全一致，否则在 handler 前拒绝。成功回执带回节点任务、引擎和 owner 引用。
- 验证：`TEST-0794` 记录 16 个持久授权及路由器针对性测试通过；Ruff、格式、文本卫生、仓库契约与 diff 检查通过。
- 历史边界：以上 `TEST-0794` 只证明节点准入；当时尚未证明 MCP 动作与节点语义映射、持久执行阶段记录和真实后端行为。
- R-03 后续修复：提交 `8de57a8` 在同一持久 SQLite 权威中绑定 MCP 执行动作与 TaskGraph 节点，并记录、恢复和校验 `prepare → submit → observe → collect → parse → qualification` 生命周期；缺少绑定、写入能力或阶段顺序错误时，在调用处理器前拒绝。
- 后续验证：`TEST-0821` 记录路由器与持久 authority 两组测试 `81 passed`，以及 3 项定向生命周期回归通过；Ruff、Python 编译和 `git diff --check` 通过。既有 `chem_compute_core/__init__.py` 的 Ruff `RUF022` 已在 R-03 前基线上复现，未纳入本次修复。
- 后续边界：仅本机隔离 SQLite 和 fake handler 工程验证；未连接集群、未写远端文件、未提交 VASP/Gaussian/MD 作业，也未证明科学资格、共享生产权威或生产可用性。

## PROM-T0034 Gaussian thermochemistry evidence package

- 状态：已在当前源码完成 `L2_capability_slice` 实现；证据包合约为 `candidate`，无真实计算、科学结论、claim 或能力提升。
- 实现：新增 `chem_compute_gaussian.thermochemistry_evidence.v1` 合约，包含 `GaussianThermochemistryEvidenceRequest`、`GaussianThermochemistryEvidencePackage`、`GaussianDurableArtifactEvidence` 和 `assemble_gaussian_thermochemistry_evidence` 主入口函数。证据包绑定 Gaussian 路由、调度器/检查点引用、解析器收据、频率门、热化学门、参考态、方法配置、分析结果和授权收据到持久化证据；热化学和恢复声明不能超出解析器/检查点/频率证据。
- 产物边界：证据包需要输入 GJF、日志文件、stdout/stderr 日志，可选检查点（CHK/FCHK）。验证链包括 runner 一致性、artifact producing run、解析器质量门、频率门、热化学门、参考态、方法配置和分析结果。资格门在所有 blocker 解除时通过，claim 上限为 `internal_review`（无 blocker）或 `engineering_validation`（有 blocker）。
- 复用决策：复用 Core 的 `EvidencePackageAssemblyModel`、`assemble_evidence_package`、artifact/provenance 合约和 VASP product_evidence 的证据包模式；新增 Gaussian 特有的 `GaussianEvidenceArtifactKind`（input_gjf、checkpoint_chk、formatted_checkpoint、log_file、stdout_log、stderr_log）和热化学验证链（frequency_gate、thermochemistry_gate）。
- 边界和下一任务：无安装 MCP 同步、实用程序执行、SSH/Slurm、远程/存储写入、收集的 artifact、真实热化学计算、科学成功、claim 或提升。`PROM-T0035` 需要授权真实 Gaussian 执行并收集证据；`PROM-T0036` 需要提升或阻止 Gaussian 生产链的独立评审。
- 验证：Gaussian 包现有 `70 passed` 测试全部通过；新模块通过 Ruff 检查、格式化和编译；已导出到 `chem_compute_gaussian.__init__`。

## TASK-0206 request-bound VASP runtime profile/catalog and monitor partial repair

- 状态：当前源码修复和安装副本刷新已完成，`TASK-0206` 仍为 `in_progress`；独立不可变后端、远端 staging、提交和真实 NEB 继续停在后续门。
- 实现：VASP submission factory 现在使用请求级签名 runtime profile，精确绑定项目、request、locator/ref、resolved ref、campaign/task、source/staged manifest、remote/object namespace、authorization、runner/ticket profile、runtime/config/install commit 与有效期。签名 catalog 采用连续序号、前记录哈希链、重复绑定拒绝、进程锁、追加失败回滚和新文件清理；catalog 存在时无效文件或目录均 fail-closed，不再回退旧 index。Windows extended-length path 比较统一到 canonical identity，避免长临时路径被误拒绝。
- 监控修复：当所有监控来源均为结构化 `monitor_source_missing` 时，保留每个失败来源和错误对象并投影为 `partial`，不再把可解释的缺源情况降级为无上下文 `failed`。测试启动器使用临时审计 fixture，避免外置设计树缺失造成环境偶发失败。
- 监控边界修复：当远端批处理本身失败但已经返回至少一个有效来源帧时，将传输回执和快照投影为 `partial`，并保留 `monitor_transport` 结构化失败来源；完全没有有效帧时仍保持 `failed`。新增回归与完整 remote-cluster 选择器分别通过 `1 passed` 和 `84 passed`。
- 预检修复：`runtime_sync_preflight.py` 现在按安装器实际边界纳入每个包的 `src` 与 `pyproject.toml`，不再遗漏包源码，也不把包测试或 `AGENTS.md` 误纳入安装快照；`TEST-0765` 的 RED/GREEN 复现确认快照覆盖 `341` 个文件。
- 安装器修复：受管 runtime 中的 `examples` 是保留的项目授权/证据根，不由源码复制；现在写 manifest 时将其列为 persistent root，保留旧证据但不把残留示例伪装成 managed source。`TEST-0766` 的隔离安装器回归为 `11 passed`。
- 分发配置修复：项目路由模板和安装器生成的托管配置不再写入 `enabled = false`，让广泛分发的 Chem MCP 默认按客户端规则启用；只有显式 `-UpdateConfig` 才会改写用户配置，本次未修改用户的 Codex 配置或安装副本。
- 安装同步：在授权 `auth.task-0206-local-runtime-sync-20260828-v1` 与 package-aware 预检绑定后，重新同步 `.codex\mcp`；`TEST-0767` 读回 341/341 源文件哈希匹配、371 个 managed 文件、30+30 wrapper，配置哈希前后不变，并由新进程发现 VASP 56 / remote-cluster 42 个工具。安装同步只完成本机 parity，独立不可变后端、远端与真实 NEB 仍未执行。
- 安装行为复核：`TEST-0769` 在全新安装进程中确认 monitor envelope 的业务结果为 `partial`，3 个缺源均为结构化 `monitor_source_missing`，且 `remote_run_shell` 暴露两种授权票据字段；未执行远程命令或写票据。
- 安装刷新：在新授权 `auth.task-0206-local-runtime-sync-20260828-v2` 与 `runtime-sync-preflight-17.json` / `-18.json` 绑定后，重新同步 `.codex\mcp`；`TEST-0771` 读回 341/341 源文件哈希匹配、371 个 managed 文件、30+30 wrapper，配置哈希前后不变，并由全新进程复核 VASP 56 / remote-cluster 42 和 repaired monitor `partial` 行为。
- 最终安装刷新：台账更新后重新生成 `runtime-sync-preflight-19.json` / `-20.json`，在新授权 `auth.task-0206-local-runtime-sync-20260828-v3` 下再次同步；`TEST-0772` 确认最终项目状态与 `.codex\mcp` 保持 341/341 哈希一致，配置未变化，fresh discovery 仍为 VASP 56 / remote-cluster 42，monitor 仍为结构化 `partial`。
- 最终安装读回：在该记录之后的最终台账状态下生成 `runtime-sync-preflight-21.json` / `-22.json`，并以 `auth.task-0206-local-runtime-sync-20260828-v4` 完成最后一次同步；`TEST-0773` 再次确认 341/341 parity、配置哈希不变、VASP 56 / remote-cluster 42 和 monitor `partial`。
- 最终授权读回：台账再次更新后生成 `runtime-sync-preflight-23.json` / `-24.json`，并以 `auth.task-0206-local-runtime-sync-20260828-v5` 完成最终同步；`TEST-0774` 再次确认 341/341 parity、配置哈希不变、VASP 56 / remote-cluster 42 和 monitor `partial`，后续仅保留只读验证。
- 最终验证：`TEST-0768` 重新覆盖 factory/remote、continuation、monitor、authorization 与 installer 选择器，以及 Ruff、格式、编译、PowerShell 安全、仓库合同和 diff 检查；除 Windows 目录 symlink 权限跳过外全部通过。
- 边界：本轮修改项目仓库并按 v2 本地安装授权同步 `.codex\mcp`；没有改 Codex 配置，没有创建生产签名身份或项目 authority，没有 SSH、SLURM、远端写入、VASP/NEB、科学结论、claim 或能力提升。
- 验证：`TEST-0763` 记录运行时 factory/remote MCP `112 passed`、continuation staging/MCP `9 passed`、监控专项 `23 passed`、授权选择器 `13 passed, 1 skipped, 1 deselected`；首轮暴露的 catalog 长路径误判和审计根环境依赖均已修复。
- 预检门：`TEST-0764` 已在最终代码/安装器快照下生成第 7、8 份 runtime-sync 报告；两份均为 `pass`，原始字节 `22853`、SHA-256 `0cbb227ea3770554e7d7c9f78ec092170d01e603f3980294aabc6fd392a70164`、源提交 `5eda246cee079aab4f278b2f29eb17a02c4f26f8`、脏树哈希 `eb49871be65276eb5e88fe0ba34232ee8af3ed3efb916c7ebcaa57e94c4b2276` 和计划哈希均一致。报告只允许本地源快照和 wrapper 同步，配置、远端、调度器、对象存储和 VASP 标志全部为 `False`。
- 下一门：另行创建并核对精确安装同步授权包，绑定最终源提交、安装/profile/config 哈希、项目根、独立对象锁后端、生产隔离签名身份、远端 namespace、命令/资源、停止条件和证据落点；在该授权包及独立后端/身份读回前，不执行 `.codex` 安装同步、SSH、SLURM、远端 staging、真实 NEB、监控收集或资格审计。

## TASK-0207 CI-NEB continuation MCP staging

- 状态：已完成本地 continuation 拓扑封存与独立安装副本的只读预览验证；签名提交绑定仍是未完成的独立安全边界。
- 实现：VASP 侧把 `00/POSCAR`、内部 `01..N/CONTCAR` 和末端 `(N+1)/POSCAR` 规范为 `NN/POSCAR`，内容寻址根输入与图像谱系，拒绝 INCAR 图像数、元素/原子数、晶胞或选择性动力学漂移。MCP 默认只预览；本地写入除命令、路径、工件范围检查外，先验证票据路径位于配置批准根内且其 `ticket_root` / 策略绑定有效，避免根外伪造票据触发写入。
- 安装与边界：按用户指示同步 `C:\Users\yangz\.codex\mcp\chem-compute-project-mcp`，安装器未改 `config.toml`。已安装进程可发现并只读预览新工具；没有 `submission_locator`、`submission_ref`、项目 authority、远端写入、SSH、SLURM、VASP、科学结论、claim 或能力提升。
- 验证：`TEST-0762` 记录 7 项当前源码测试、Ruff/格式/编译、安装器配置哈希保护、关键文件 source/install SHA-256 一致及独立安装进程只读协议冒烟；根外伪造票据 RED 后为 GREEN。

## TASK-0206 MCP authorization ticket-root fast repair

- Status: `MCP-CONS-003/R3` is current-source verified; installed MCP freshness remains pending and `TASK-0206` stays `in_progress` behind R1/R2 and deterministic preflight gates.
- Implementation: the authorization MCP now resolves one configured approved root, confines requested subroots and ticket paths before access, rejects `..`, sibling escape, symlink/reparse traversal, missing installed-root configuration, and forged or missing `ticket_root` / `ticket_root_policy_id` bindings. Create, check, and execution-record responses expose the policy ID; path-only record calls remain supported by validating the binding stored in the ticket.
- Boundary: local temporary test directories only; no Codex config change, installed MCP sync, authorization issuance for real work, registry append, SSH, SLURM, remote write, VASP, scientific result, claim, or capability promotion.
- Validation: `TEST-0761` records authorization MCP `13 passed, 1 skipped, 1 deselected`, touched Ruff check/format, compile, and diff checks. The skipped Windows directory-symlink case is an environment privilege limit; explicit symlink/reparse rejection remains implemented and installed-runtime acceptance is still required.

## PROM-T0033 Gaussian checkpoint postprocess capability

- Status: completed in `INIT-0357` at `L4 dry_run_integration_validated` / `candidate`; no dependable-upstream or capability promotion was granted.
- Capability: added four formal `chkchk`, `formchk`, `newzmat`, and `cubegen` TaskNode types under `capability.gaussian.checkpoint_postprocess`, with content-addressed checkpoint/resource/command plans, deterministic `Gaussian/16.A03` Slurm scripts, exact artifact/output roles, and one shared `RunnerPort.submit` handoff.
- Failure closure: Gaussian candidate-consumer validation rejects cross-engine approvals; plan/package reconstruction rejects arbitrary script rehash and forged identities; dispatch rebuilds the complete attempt with a non-caller-controlled UTC clock and refuses expired authorization or future readback; attempt IDs bind authorization, staging/readback and remote binding; checkpoint/source/artifact, resource digests and explicit output-storage budgets are exact-bound. Mission/task-graph types and cube/MO options fail closed. The formal MCP publishes a strict schema and never executes; old direct utilities are explicitly developer-only on every pass and block path.
- Reuse decision: reused Core final-input, TaskNode, submission manifest/readback, authorization, remote binding and RunnerPort contracts; added only the engine-neutral `immutable_execution_staging` ref type while preserving VASP. Licensed remote Gaussian utilities remain external; no dependency, local Gaussian install, legacy import, or alternate workflow/SSH/scheduler stack was added.
- Validation: `TEST-0760` records security RED/GREEN, independent specification and quality review closure, focused `62 passed`, Gaussian `70 passed`, payload-index closure, touched Ruff/format/compile, structured/text/contracts/diff checks, and the combined Gaussian+Core baseline `1046 passed, 2 skipped, 19 failed`; two task-local failures were closed and 17 unrelated workstation/history/optional-dependency/VASP/structure failures remain outside scope.
- Boundary and next task: no installed MCP sync, utility execution, SSH/Slurm, remote/store write, collected artifact, thermochemistry/scientific success, claim, or promotion occurred. `PROM-T0034` is available for evidence-package implementation; `PROM-T0035/36` remain pending behind real-compute and promotion gates.

## TASK-0190 fail-closed MCP engine submission and VASP admission

- Status: completed in current source as an L2 developer-tool candidate; no capability promotion or real side effect.
- Implementation: generic `remote_run_shell`, `remote_run_with_modules`, and `remote_scheduler` reject new `sbatch`/`qsub` jobs before authorization or transport, including quoted executable names. VASP safe-submit binds parameter-reason coverage, structure/POSCAR hash consistency, explicit adsorption atom groups, complete disjoint atom partitioning, positive geometry thresholds, required selective dynamics, and an exact fixed-atom mask into the pre-submit result and provenance.
- Authorization repair: directory-materialization fixtures now use a file-backed ticket bound to the exact canonical mutation command; inline caller assertions remain rejected.
- Validation: scheduler quote-bypass RED `2 failed`; incomplete adsorption partition RED `1 failed`; final focused selectors `36 passed`; affected five-file run before the corrected generated-structure fixture was `267 passed, 3 failed`, then that fixture and all new gates passed focused revalidation. The two residual broad-run failures are environment prerequisites: RDKit is absent from `B:\Chem_Compute\.venv-main`, and Packmol discovery points through stale/missing wrappers. Touched Ruff, format, compile, and repository contracts pass.
- Deferred: installed MCP synchronization is intentionally deferred until the user's post-merge execution. No SSH, upload, remote file mutation, scheduler submission, VASP run, scientific result, claim release, or capability promotion occurred.

## TASK-0189 Scheme C MLIP prescreen authorization audit

- Status: remains `in_progress` with a hard authorization and entrypoint blocker; no new ticket was created and no execution was attempted.
- Authorization: current-source validation of 11 TASK-0189/Scheme-C YAML tickets returns `BLOCK` with `authorization_expired` for all 11; authorized count is `0`.
- Historical side effects: the v3 execution record retains one remote empty-directory creation. Payload transfer was `0` bytes, scheduler submissions were `0`, and there was no Slurm allocation.
- Entry-point blocker: TASK-0190 correctly closes generic `sbatch`/`qsub`; current source still lacks an MLIP-specific, file-ticket-bound Slurm submit tool capable of proving model, input, constraint, parameter, provenance, and scheduler admission together.
- Stop condition: do not reuse v7, self-sign a replacement ticket, upload the 42-structure payload, or submit the 126 jobs. Resume only after the dedicated MLIP safe-submit path exists and the operator issues a fresh internally consistent authorization.
## TASK-0205 request-bound and restart-durable VASP submission control

- Status: completed at the unchanged `L4 dry_run_integration_validated` / `candidate` ceiling; no dependable-upstream status or capability promotion was requested or granted.
- Core closure: `RemoteExecutionBindingV1` binds one normalized remote POSIX namespace/workdir to the immutable staged ref/manifest/readback, authorization, runner/target, distinct service/scheduler identities and job-start verifier. Runner requests and handles retain that binding. Saga v3 persists `SUBMIT_INTENT` / `SUBMITTING` before the runner call, so a crash window reconstructs as non-retryable unknown instead of issuing a duplicate submit.
- Ops closure: `SqliteDurableStateStore` owns atomic transaction-backed compare-and-set, idempotent replay, reconstruction readback, revision conflicts and stored-payload integrity checks. `SshSlurmRunner` no longer owns a constructor task directory; each request supplies its bounded workdir and every later lifecycle call uses the run record's same path.
- VASP closure: submission service v3 persists checkpoint and terminal authority across service reconstruction, preserves scheduler job identity on ambiguous/malformed/misbound post-submit results, requires remote binding, durable state and job-start verification in the strict production composition, and rejects even an internally valid verifier result unless it equals the exact request just issued.
- Reuse decision: reused Python `sqlite3` transactions and `PurePosixPath`, the existing Core runner/Saga and Ops SSH/SLURM/Ed25519/S3 Object Lock abstractions, and added no dependency, legacy import, workflow engine, database library, lock package or staging framework.
- Validation: `TEST-0757` records job-start exact-request plus remote-binding immutability/control-character RED/GREEN, complete VASP `28 passed`, affected Core/Ops `45 passed`, touched Ruff/format, source compile, repository contracts and diff checks. Two earlier broad commands hit outer time ceilings without failure output and are explicitly excluded from passing evidence; fresh complete replacement selectors passed.
- Boundary: this task performed no installed MCP synchronization/restart, credential or service deployment, SSH, SLURM, remote write, scheduler command, VASP/NEB execution, monitor closure, science, claim action, dependable-upstream use, external release or promotion. Local SQLite and fake providers do not prove independent identities, ACL/Object Lock enforcement, operational shared authority or real job-start rehash; those require a separately authorized L3 task.

## TASK-0204 authority-verified VASP production-isolation admission

- Status: completed at the unchanged `L4 dry_run_integration_validated` / `candidate` ceiling; no dependable-upstream status or capability promotion was granted.
- Contract closure: Core now owns immutable production-isolation requirements, exact staging/readback bindings, Ed25519 attestation claims, verification requests/results, canonical hashes, time windows, and a verifier port. The legacy `production_isolation_verified` boolean remains readable for compatibility but is ignored by `SubmissionGateV3` admission.
- Runtime boundary: VASP resolves the trusted isolation requirement, accepts a staging attestation, invokes the injected verifier before gate evaluation, and passes the verified decision into the gate. Missing proof or verifier, verifier exception/malformed output/rejection, signature or validity failure, and any authority, enforcement, manifest, namespace, staged ref/readback, task, authorization, runner-profile, identity, or verification-time drift block before `runner.submit()`.
- Trust implementation: Ops verifies Ed25519 signatures with configured public keys only and does not reuse or expose the existing structure-review private signing identity. Unknown authority/key/enforcement profiles and tampered payloads fail closed.
- Validation: the integrated Core/VASP/Ops plus Saga/MCP/entrypoint selector passed `64` tests; the Ops package probe passed `259` with `5 skipped`; focused implementation probes and touched Ruff/format/diff checks passed. Two broader Core probes timed out at their 10-minute and 20-minute ceilings without failure output and are not counted as passing evidence. Final compile and repository-contract checks are recorded in `TEST-0756`.
- Boundary: no installed MCP synchronization, signing credential creation, production service or immutable backend deployment, SSH, SLURM, remote write, scheduler submission, VASP/NEB execution, job-start verification, science, claim, external release, dependable-upstream use, or promotion occurred. `TASK-0205` closes only the source foundation; those production actions require a later separately registered and authorized L3 task.

## TASK-0203 installed task-ref NEB qualification

- Status: completed installed-runtime parity at the existing `L5 local_real_execution_validated` / `candidate` ceiling; no dependable-upstream status or capability promotion was granted.
- Agent route: the installed VASP MCP now exposes `vasp_neb_qualify_project` with only `project_root + task_ref`. It composes the same Codex-host runtime, signed project-local SQLite/CAS authority, current ordered structure-review/path evidence, complete VASP files, and pymatgen backend used by current source; Codex configuration was not rewritten and no source-tree bridge is used.
- Failure closure: v1-v5 are retained separately and led to bounded fixes for periodic OVITO wrapping (`23c8f93`), the 360-second timeout (`9c5dc2a`), persisted path-evidence hashing (`a1ed7f3`), persisted/domain identity separation (`ae287ff`), and direct official-MCP discovery parsing (`b581bd4`). None was relabeled or reused as successful evidence.
- Final acceptance: v6 bound source `bf708cab`, authorization `auth.task-0203-neb-qualification-workstation-20260727-v6`, deterministic preflight `ef622f41...`, manifest `8061ddb3...`, signed config `389735b0...`, and receipt `3fb5c1e8...`. A fresh SDK process discovered 53 VASP tools; complete exact files produced historical result `f2212781...` at `internal_review_candidate`, and same-size `01/OSZICAR` drift produced `neb_file_hash_mismatch` with the latest generation-2 index intentionally `blocked`.
- Audit: 357/357 manifest files, 169/169 current-source projections, 97 signed authority records, 388 indexed CAS files, and all 11 qualification file refs passed readback. The signing identity and Codex config remained byte-identical; all task evidence stayed under the explicit calculation project.
- Validation: VASP package `250 passed, 1 skipped`; NEB project/barrier selector `30 passed, 1 skipped`; deployment protocol `37 passed`; touched Ruff, format, compile, PowerShell safety, repository contracts and diff checks passed. The sole broader failure was the pre-existing workstation `legacy_list_roots` expectation for missing `chemistry_programs`.
- Boundary: the transparent discrete value `0.32520181000001 eV` is internal review evidence, not an interpolated saddle or scientific conclusion. No model API, VASP, SSH, SLURM, remote write, scheduler submit, execution authority, science, claim, external release, production isolation, dependable-upstream use, or promotion occurred.

## TASK-0202 authoritative project-local NEB qualification assembly

- Status: completed at `L5 local_real_execution_validated` / `candidate` for automatic local project evidence assembly; no dependable-upstream status or capability promotion was granted.
- Agent route: after a trusted upstream registers one signed context, the service caller supplies only `task_ref`; the explicit calculation `project_root` is fixed by service composition. The service resolves current authority state rather than accepting caller-selected observations, review receipts, thresholds, or backend results.
- Evidence closure: the existing project-local signed SQLite/CAS store now indexes the current NEB qualification context and latest result, reads signed artifact bytes back, and retains full calculation artifacts for one year. The VASP adapter confines and snapshots every expected INCAR/POSCAR/CONTCAR/OSZICAR/OUTCAR, uses pymatgen `NEBAnalysis` over complete artifacts, assembles the existing fail-closed evaluator request, and persists all evidence plus candidate/blocked results deterministically.
- Failure closure: missing/extra/reordered images, noncanonical or escaping paths, symlinks, file size/hash/stat drift, analysis-time mutation, CAS readback mismatch, current task/candidate/path-evidence drift, stale review, signed binding/profile drift, and unexpected post-context assembly errors cannot produce a candidate.
- Validation: official pymatgen `2026.5.4` fixture replay and the complete service chain passed; focused store/factory/project matrix produced `38 passed, 1 skipped`, and the NEB/parser/path/lifecycle matrix produced `57 passed, 1 skipped`. The skip records that the workstation temporary volume rejected creation of a test file symlink. Touched Ruff/format and diff checks passed; compile and repository contracts are recorded in `TEST-0754`.
- Boundary: no installed MCP synchronization, model API, VASP process, SSH, SLURM, remote write, scheduler submit, interpolated saddle claim, scientific success, accepted candidate, claim release, dependable-upstream use, external release, or promotion was performed or granted.

## TASK-0201 installed Chem MCP NEB barrier qualification

- Status: completed installed-runtime parity for the existing `L4 dry_run_integration_validated` / `candidate` contract; no dependable-upstream status or capability promotion was granted.
- Agent route: the VASP MCP exposes `vasp_neb_qualify_barrier` as a thin projection of the typed evaluator. The compute router now propagates nested `gate.status`, so a domain qualification block cannot appear as a successful business result.
- Installed acceptance: source commit `c976566` and authorization `auth.task-0201-neb-barrier-mcp-workstation-20260727-v1` produced deterministic preflight `2f7caa4a...`, installed manifest `8dbdeb65...`, and acceptance `1c0a771b...`. A fresh official MCP SDK session discovered the tool, returned only `internal_review_candidate` for the exact request, and returned router/gate `blocked` for reissued backend-energy drift containing `analysis_energy_observation_mismatch`.
- Portability/config: all 342 manifest files matched installed bytes; 312 source projections matched current source and 30 wrappers were generated independently. No legacy bridge or source-worktree path remained. The existing Codex entry already targets the independent installed runtime, and config SHA-256 `eee693b4...` remained unchanged because installation omitted `-UpdateConfig`.
- Validation: focused RED/GREEN and official-SDK source staging passed; the affected matrix produced `74 passed, 1 failed`, with the sole failure in the untouched workstation legacy-root expectation. Ruff, format, compile, PowerShell safety, repository contracts, diff checks, deterministic preflight, installed protocol calls, and post-install audit passed.
- Boundary: the request is synthetic and preassembled. No authoritative project evidence provider/store, full OUTCAR/CONTCAR adapter, real NEB, model API, SSH, SLURM, remote write, scheduler submit, science, claims, dependable-upstream use, external release, or promotion was performed or granted.
- Process delta: Python on this Windows host cannot directly execute the B-drive `git.cmd` wrapper through an argument-list subprocess. The reusable acceptance harness now requires the resolved `git.exe`, and deterministic staging exercises that binding before any authorization-scoped install namespace or mutation.

## TASK-0200 fail-closed VASP NEB barrier qualification

- Status: completed at `L4 dry_run_integration_validated` / `candidate` for current-source internal-review qualification only; no dependable-upstream status or capability promotion was granted.
- Capability: added immutable profile, input evidence, backend-analysis evidence, structure-review binding, request, and result contracts plus one pure evaluator. A passing result reports forward/reverse discrete maximum-image barriers, reaction energy, adjacent energy jump, tangent-force and observed Cartesian-force maxima under an explicit versioned profile.
- Failure boundary: incomplete/non-check parser observations, image-order drift, profile/input mismatch, unsafe NEB settings, stale or non-passing visual review, path-risk evidence, non-passing path-quality gates, backend/hash/snapshot/energy drift, missing full-artifact readback, unconverged images, fatal markers, excessive forces/jumps, and endpoint energy peaks all block qualification.
- Scientific boundary: `TOTAL-FORCE` maxima remain separate from NEB tangent-force evidence; no interpolation is performed. Scientific success, accepted-candidate status, publication readiness, execution permission, claim release, dependable-upstream use, and capability promotion are permanently false or unavailable.
- Reuse and validation: current Chem Compute contracts were reused; pymatgen `NEBAnalysis` is reserved for a later complete-artifact adapter, while ASE/VTST were not copied or invoked. `TEST-0752` covers 26 focused NEB/parser/path/scientific-gate tests plus package export and static/contract checks.

## PROM-T0032 bounded VASP production-chain promotion

- Status: completed as two bounded internal promotions, `PROM-T0032-001` for authorized final-input materialization and `PROM-T0032-002` for VASP product-evidence composition. No production or scientific authority was granted.
- Evidence review: final v7 job `41546` remained `COMPLETED` / `0:0` with `PASS_internal_review_candidate`; audit/manifest SHA-256 values matched retained sidecars, all ten durable objects matched content hashes and byte sizes, and provenance/evidence integrity remained true.
- Approved downstream use: fresh-ticket, exact decision/profile/hash/namespace-bound internal qualification mechanics for the exercised two-atom Si `relax` / `vasp.si.relax.required-accuracy-qualification@2` scope through `IF-0157` and `IF-0158`.
- Boundary: generic VASP, every other system/task family, NEB barrier/path science, shared persistent authority/stores, production isolation, restart/recovery, sustained monitoring, scientific success, claims, external release, automatic execution, and `promoted_production` remain blocked.
- Side effects: none; this was a registry-only promotion review over preserved evidence. No VASP, SSH, SLURM, remote/store write, installed MCP change, claim action, or production deployment occurred.
- Validation: `TEST-0751`; changed-ledger text checks, queue JSON/Markdown consistency, repository contracts, and `git diff --check`.

## TASK-0199 installed ordered VASP NEB structure review

- Status: completed at the existing `L5 local_real_execution_validated` / `candidate` ceiling for installed local geometry review; this extends the installed runtime from single-structure automatic review to ordered NEB without granting dependable-upstream status or capability promotion.
- Deployment correction: the installer/acceptance harness now binds the claimed task instead of historical `TASK-0196` constants, exposes an explicit `ordered_neb` scenario, and uses one canonical VASP source-manifest algorithm across parsing and both renderer chains. Exception-group projection retains only controlled deployment details and hashes unexpected exceptions.
- Preserved attempts: v1 failed dependency reinstall; v2 timed out after 180 seconds during NEB store acceptance; v3 failed on the unregistered `vasp_neb_path_evidence` ref type; v4 passed ordered store/replay but fresh MCP prepare found mismatched parser/renderer source manifests. v5 passed the complete acceptance and remains immutable; a formatter-only source normalization required the final v6 freshness replay. Every authorization, install record and project namespace remains preserved.
- v6 acceptance: deterministic preflight `1728e2eb4895ea2713c6df7dfd0ce7d08ef97424cd1cdc3339b9eae0eb0d544d` synchronized 153/153 source-snapshot files. Installed `00/01/02` initial/internal/final handling produced six image receipts, two aggregate path receipts, 40 artifact refs and one path-evidence binding; generation-2 reconstruction was idempotent. A fresh MCP process returned eight PNGs from prepare and passed finalize; the signed SQLite/CAS audit found two preparations, two final receipts, ten render receipts and one NEB path-evidence object. Acceptance SHA-256 is `e8c6d654c54ee2f4bb4724f562019ef10ff11938f24893d4f95ba6cb9bc40ee3`.
- Storage and visual boundary: all task inputs and business evidence remain under the explicit v6 calculation project; the install/B-drive roots contain only program and tool dependencies. v6 persisted the exact already-inspected four-view path-sheet bytes: OVITO/PyVista SHA-256 values `11dcda17e08abc55fb881a30cd69db349823e800efb573b04992aea0cdf41925` / `eb943db90d29280da429ea9ce1d72d19e8a2c94a7fd874dab14b1b9af5fa174d`.
- Validation: the complete six-file affected matrix produced `143 passed, 1 failed`; the only failure is the untouched workstation Packmol executable test. The same matrix excluding only that unrelated test passed `143` with one deselection. `TEST-0750` records final static/contract checks and the installed audit.
- Boundary: Codex config and signing identity hashes stayed unchanged. The final receipt remains non-authorizing `fail`; no external model API, VASP execution, SSH, SLURM, remote write, scheduler submission, NEB barrier qualification, scientific success, claim release, dependable-upstream use or capability promotion occurred.

## TASK-0198 ordered multi-image VASP NEB structure review

- Status: completed as an `L4 dry_run_integration_validated` / `candidate` source capability slice; no dependable-upstream status or capability promotion was requested or granted.
- Contract and lifecycle: Core now owns typed continuous `initial/internal/final` image identity, per-image byte and semantic bindings, per-image dual-render evidence, persisted path-evidence bindings, deterministic reduction, replay, and stale-consumption checks. Campaign and the existing VASP lifecycle preserve the ordered collection and admit it only for the trusted NEB profile; single-structure NEB still fails closed.
- VASP review: the current-source VASP path validates atom identity/order, species, lattice, PBC, constraints, duplicate images, minimum distances, and adjacent minimum-image displacement; both existing independent render chains process all images and emit path contact sheets. `VaspNebPathEvidence` is persisted before reviewer execution and its envelope/object refs, hashes, schema, image order, sequence semantic hash, and expiry are bound into the preparation packet and final receipt.
- Controlled render: the three-image local fixture produced six per-image render receipts, two aggregate path receipts, and 40 artifact refs. Both `3072x1024` contact sheets were nonblank, complete, unclipped, and visually independent; the acceptance report SHA-256 is `c29c15df8c506a2732a55e5598dfc13178d9ef669b86f211bfb10fef16b8e228`.
- Validation: `TEST-0749` records the focused RED/GREEN, Core direct selector `66 passed`, VASP package `219 passed`, Campaign package `131 passed`, controlled render/hash audit, and the full Core probe with its unrelated environment/order residuals.
- Boundary: no installed MCP synchronization, model API, VASP execution, SSH, SLURM, remote write, scheduler dispatch, barrier qualification, scientific success, claim release, dependable-upstream use, or capability promotion occurred. Local path geometry review does not establish NEB energy-barrier correctness.

## TASK-0197 automatic authority-resolved VASP candidate review

- Status: completed as an `L4 dry_run_integration_validated` / `candidate` source capability slice; the later TASK-0196 workstation v8 run synchronized this source and extended evidence to installed local automatic handling without granting dependable-upstream status or capability promotion.
- Automatic handoff: admitted TaskCenter readiness and its bound TaskGraph, ModelingDecision and VASP task-family decision now produce a signed project task context. Candidate delivery exposes only `task_ref` plus the actual candidate locator; the runtime computes the candidate SHA-256 from file bytes and creates the pre-submit review request without accepting caller profile or hash claims.
- Routing: ordinary periodic candidates route to `generic`; slab models route to `slab`; adsorption and defect task families route to `adsorption` and `defect`. At TASK-0197 closure NEB was recognized as `neb` but failed closed with `multi_structure_review_required`; TASK-0198 now adds the ordered image-set path in current source while the installed copy remains at the earlier boundary.
- Durable lifecycle: project-local signed SQLite/CAS state binds `task_ref -> task_context -> current lifecycle state`, reverse-binds the current preparation, uses compare-and-set to reject stale replacement, survives runtime reconstruction, and appends the final receipt through `CodexHostStructureReviewRuntime.finalize()`. A changed candidate preserves old receipts as history but cannot use them as current authority.
- Entrypoint boundary: automatic delivery is a trusted Campaign-to-runtime boundary, not a human-facing MCP command and not a background queue consumer. Manual MCP prepare/finalize remains diagnostic and uses the same review service. Automatic closure is composed only for the default `codex.host` runtime; the optional OpenAI Responses provider remains an explicit manual full-flow provider.
- Validation: `TEST-0747` records the source matrix; `TEST-0748` records the v8 installed automatic lifecycle, reconstruction, MCP and manifest acceptance. Earlier RED/GREEN runs covered final-receipt writeback, SQLite reverse lookup, reconstruction recovery, runtime writeback, stale-candidate refusal, and identical subject/candidate object reuse.
- Boundary: v8 synchronized the installed MCP. No background service was added because candidate materialization invokes the lifecycle directly; no Codex configuration change, external model API request, VASP executable, SSH, SLURM, remote write, scheduler submission, production isolation claim, scientific success, claim release, dependable-upstream use, or capability promotion occurred.

## TASK-0194/TASK-0195/TASK-0196 portable installed structure review

- Status: completed as an `L5 local_real_execution_validated` / `candidate` for manual local Codex-hosted review only; no dependable-upstream status or capability promotion was requested or granted.
- Implementation: added the default `codex.host` three-role reviewer with pinned `gpt-5.6-sol`, an optional strict OpenAI Responses adapter, the official production composition root, a DPAPI-protected Ed25519 identity, and signed project-local SQLite/CAS persistence. Review receipts, signatures and hashes are permanent; raw structures and rendered images default to 365-day retention.
- Portable path boundary: the independent Chem MCP runtime is copied into a configurable install root and contains its own package/tool snapshot. Every review requires an explicit calculation `project_root`; source task inputs remain under `project_root/tasks`, while SQLite, CAS, persisted review copies, render evidence, reviewer outputs, receipts and signatures derive only from `project_root/.chem-compute/structure-review`. B-drive paths are replaceable workstation interpreter/tool dependencies, not program, project or evidence roots.
- Runtime evidence: v10 and v11 installed finalize-contract failures are preserved. V12 installed acceptance passed, but the first follow-up review exposed a project-CAS producer-binding conflict and is preserved as failed. V13 fixed immutable content reuse; follow-up v2 persisted three signed Codex-host reviewer outputs, reused the same structure object, produced a non-authorizing `fail`, and passed readback for 49 authoritative objects and 49 signatures.
- Workstation sync: v4-v6 established controlled source synchronization. V7 copied automatic-lifecycle source but failed installed acceptance when the same content-addressed candidate ref was persisted twice under incompatible immutable schemas; its project and log remain preserved. V8 synchronized fix commit `c818bac`, reused the same signing key, passed automatic candidate preparation/finalization and reconstructed idempotent readback, then passed fresh-process MCP prepare/finalize. Its manifest SHA-256 is `b95faedf3b633ebc995626bd7f52770b3391575231b960dd3b2421ebdaff0faf`, runtime-config SHA-256 is `64c38b2764430eba016a9a947f4623205f74def42afe0ecadfba6f5a55cd6aa9`, and acceptance SHA-256 is `389d092802d4c76cdeaef3c985fe59027b9c25d1254c109d9c5ee98a62bea37d`. All 339 manifest files matched installed bytes; 309 are source-backed and 30 are installer-generated wrappers. The real Codex config SHA-256 remained `2d2a920f0fa8313192020a4d02125d7a2486e99dfd084e118f871f0acc1ef593` with update false, while 55 signed objects stayed under the explicit v8 calculation project.
- Validation: `TEST-0746` records the original installation capability; `TEST-0748` adds the identical-candidate RED/GREEN, VASP package `209 passed`, repository contracts/static checks, deterministic v8 double preflight, installed automatic lifecycle and MCP acceptance, manifest comparison and project-store audit.
- Boundary: no external model API request, VASP executable, SSH, SLURM, remote write, scheduler submit, production isolation claim, scientific success, claim release, dependable-upstream use or capability promotion occurred. The final receipts remain deliberately non-authorizing `fail`.

## TASK-0193 VASP submission control v3

- Status: completed locally as an `L4 dry_run_integration_validated` / `candidate`; task completion does not grant dependable-upstream status or capability promotion.
- Implementation: added resolver-backed `FinalInputApprovalV2`, exact four-file VASP candidate bindings, post-stage `SubmissionGateV3`, immutable-binding Saga v3, a content-addressed/exclusive-create local staging candidate, and the only VASP `RunnerPort.submit` owner in `VaspSubmissionService`. Unknown outcomes, malformed results with an observed job ID, and post-submit evidence failures retain non-retryable state; same-service repeats replay the first terminal result without a second runner call.
- Entrypoint closure: VASP MCP submit tools and the lifecycle router accept only `request_id`, `submission_locator`, and `submission_ref`; direct VASP engine submit, legacy mutable staging, literal/quoted/dynamic shell or module scheduler wrappers, and the old workdir/ticket submit path fail closed. Gaussian outer authorization behavior remains unchanged.
- Validation: `TEST-0745` records all adversarial RED/GREEN checks, integrated affected control-chain `101 passed`, residual V3/Saga/staging/entrypoint/MCP/export `23 passed`, the earlier `331 passed, 1 test-identity failure` matrix, and its exact post-fix sequence `2 passed`. Touched Ruff and format checks pass.
- Boundary: local staging proves content addressing, exclusive creation, path-link/reparse refusal, exact readback, and tamper detection only. It reports `production_isolation_verified=false`, so `SubmissionGateV3` blocks the real runner path. The terminal-result cache is process-local and does not prove restart durability or cross-instance atomicity. No production ACL/service identity, durable resolver/evidence/Saga store, remote immutable staging/readback, job-start verification, SSH, SLURM, scheduler submit, scientific success, claim release, dependable-upstream use, or capability promotion occurred.
- Process delta: read-only adversarial audit found five real gaps before commit; each was reproduced with a focused RED and closed locally. Combined MCP tests also exposed a test-only class-identity assertion after module-cache invalidation; the exact reproducer passed after rebinding to the current export.

## TASK-0192 VASP periodic-structure dual-render review

- Status: completed locally as an `L4 dry_run_integration_validated` / `candidate`; no dependable-upstream or capability promotion was requested or granted.
- Implementation: added independent OVITO/Tachyon and ASE/PyVista/VTK raw POSCAR parser/render subprocess chains, a pymatgen third semantic parser, deterministic task-family render/rule profiles, four fixed views plus contact sheets, pixel/coverage/runtime/content-addressed evidence checks, and a formal `StructureReviewService` that persists and reads back typed backend/reviewer evidence before delegating the only outcome reduction to Core.
- Review and MCP path: the service runs the exact visual-geometry, VASP-task-family, and adversarial-consistency reviewer roster and resolves reviewer authority. The thin `structure_review_vasp` MCP tool accepts a trusted `CHEM_COMPUTE_STRUCTURE_REVIEW_SERVICE_FACTORY=<module>:<factory>` binding, returns the formal typed receipt when configured, returns structured `blocked` when unconfigured, confines local paths to `allowed_local_root`, and rejects path escape plus POTCAR-class sensitive inputs.
- Visual evidence: directly inspected `work/task-0192-stage4-real-render-v4/structure-review-real-renders0/{ovito-1,pyvista-1}/contact-sheet.png`. Both backends render all four nonblank views with complete atoms and unit cells inside the canvas; OVITO's shaded spheres and PyVista's flat surfaces remain visibly independent styles, with no canvas clipping.
- Validation: final focused matrix passed `84` in `132.87s`, covering renderer/rule/service selectors and five configured, unconfigured, delegation, path-boundary, and catalog MCP regressions. Touched Ruff checks, test-file format checks, `git diff --check`, specification review, and code-quality review passed.
- Boundary: no VASP executable, SSH, SLURM, scheduler submit, remote write, POTCAR-byte read/store, materialization approval, scientific success, claim release, dependable-upstream use, or capability promotion occurred. Production reviewer providers, durable authority/evidence stores, and a default production service factory remain future work.
- Process delta: catalog-only MCP coverage had hidden the missing runtime factory path. The closeout now requires real source-backed `tools/call` regressions for both configured and unconfigured service factories so discovery success cannot be mistaken for callable behavior.

## TASK-0191 authority-backed structure-review core contract

- Status: completed locally as an L3 fixture-replay-validated candidate; no capability promotion or real side effect.
- Implementation: frozen authority snapshots and resolution receipts; typed evidence envelopes and resolver failure classes; exact request/subject/source/profile/reviewer bindings; deterministic backend/reviewer/finding reduction; immutable stale-aware receipt consumption; full typed replay documents and four indexed fixtures.
- Validation: adversarial RED ended at `10 failed, 44 deselected`; targeted GREEN `10 passed`; final structure-review selectors `64 passed`; payload index `4 passed`; touched Ruff format/check, compileall, repository contracts, and diff checks pass. The full Core package ran `833 passed, 20 failed, 2 skipped`; after fixing the task-owned fixture index, last-failure replay was `1 passed, 19 failed`, with all residual failures in untouched Gaussian/MCP, optional-tool, older VASP fixture, or structure-scientific-validation paths.
- Deferred: no renderer, reviewer provider, evidence store, filesystem/network/model action, installed-runtime sync, SSH/Slurm, VASP execution, materialization, submit, scientific success, claim release, dependable-upstream promotion, or capability promotion was performed.

## TASK-0188 adversarial authority and evidence-integrity remediation

- Status: completed locally as an L2 fail-closed repair; no capability promotion or real side effect.
- Implementation: owner-bound lease release; complete fencing admission; request-hash-bound Saga idempotency; collision-free Redis keys and atomic history/rate-limit transactions; source-authoritative retired-alias checks; core-owned claim-release refusal; five-kind, unique, method-profile-bound VASP gate bundles.
- Evidence correction: append-only corrections invalidate TASK-0183 and TASK-0187 authorization timelines. TASK-0185/TASK-0186 composition and reporting claims are blocked; TASK-0175/TASK-0184-002 Redis acceptance is downgraded to candidate. Historical job and provider observations remain retained but cannot anchor acceptance.
- Validation: initial adversarial RED `13 failed, 16 passed`; final focused `29 passed`; knowledge + VASP package suites `105 passed`; Redis ops selector `3 passed, 1 skipped`; touched-file Ruff and format checks pass; repository contracts pass. The broader core package run remains non-green at `768 passed, 20 failed, 3 skipped`; all 20 failures are in untouched Gaussian/VASP MCP fixtures, missing optional dependencies, or older remote-observation contracts and are not represented as TASK-0188 closure.
- Deferred: no real Redis, installed-runtime sync, SSH/Slurm, VASP execution, database/object-store write, external release, or publication validation was performed.

## TASK-0187 product SshSlurmRunner marker

- Status: completed as L3 product-runner engineering smoke.
- Implementation: current-source `yzw-cluster.slurm` profile via `remote_cluster_profile`; ticket-backed `SshSlurmRunner.submit/poll`; marker job on idle `cn4`/`48cores`.
- Result: job **41653** terminal `completed` / `SLURM_COMPLETED`; scientific_success=false; claim_release=false.
- Validation: `TEST-0741` markers PROFILE_SOURCE_OK / IDLE_NODE_OK / PRODUCT_RUNNER_SUBMIT / JOB_COMPLETED.

## TASK-0186 durable evidence package and claim_ready for job 41644

- Status: completed as L2 local durable package + claim authority bind.
- Implementation: wrote 6 artifacts for job 41644 into `LocalArtifactStoreAdapter`; assembled `evidence.package.task-0186.job41644` (sha256 `518aa810...`); claim qualification reached `claim_ready` with approved reviewer; internal_only decision recorded; scientific_success remains false.
- Note: claim contract can allow external RELEASE once claim_ready; production policy still records scientific_success=false and does not treat this as scientific publication.
- Validation: `TEST-0740` durable package + claim_ready markers.

## TASK-0185 production-grade 37-item closure matrix

- Status: completed as production-engineering closeout (not scientific claim publication).
- Implementation: authored `docs/execution/PRODUCTION_37_ITEM_CLOSURE_MATRIX.md`; ran deep source vs installed MCP `build_tools` catalog parity (**202/202**, no schema/alias drift, key files match); bound real job **41644** OUTCAR metrics into submission gate/saga + scientific gates + claim ceiling with release blocked.
- Boundary: scientific_success=false; claim_release_performed=false; shared production store promotion remains denied (TASK-0184). Live Codex process restart attestation remains operator-owned.
- Validation: `TEST-0739` markers TASK0185_MCP_PRODUCTION_PARITY_OK and TASK0185 science/saga/claim bind markers.

## TASK-0184 shared-production PostgreSQL/Redis promotion review

- Status: completed as a registry-only promotion review (no adapter code, no new containers).
- Decision: approve `promoted_internal` / `internal` for exact isolated PostgreSQL campaign-ledger and Redis fenced-lease profiles under fresh tickets; **deny** shared-production and `promoted_production`.
- Evidence: TASK-0172/0173 and TASK-0174/0175 isolated real acceptance; IF-0164/IF-0165 updated to internal stability with explicit remaining operational blockers.
- Validation: `TEST-0738` document/registry consistency for promotion records `TASK-0184-001` and `TASK-0184-002`.

## TASK-0183 minimal authorized real VASP Si relax

- Status: completed as L3 authorized real VASP engineering smoke.
- Implementation: new authorization and remote namespace `.../task_0183/si_relax_20260721_v1`; staged Si POSCAR/INCAR/KPOINTS/POTCAR; sbatch on idle `cn9`/`64cores`; job `41644` COMPLETED ExitCode `0:0` in `00:00:08`; collected OUTCAR/OSZICAR/CONTCAR/slurm logs.
- Boundary: scientific_success=false; claim_release_performed=false; capability_promotion_performed=false. POTCAR staged but not reported as product content evidence.
- Validation: `TEST-0737` markers TASK0183_SBATCH_OK/JOB_COMPLETED/OUTCAR_OK/COLLECT_OK/NO_CLAIM_RELEASE/NO_SCIENCE_SUCCESS.

## TASK-0182 re-qualify PROM-T0031 authorized-real VASP through WP-08/09/10

- Status: completed as an L2 composition acceptance over preserved authorized-real evidence (job 41546).
- Implementation: re-ran submission gate admission, saga evidence binding for historical job 41546, versioned scientific-gate bundle, and claim qualification to static_profile_ready while proving claim release remains blocked without claim_ready + approved reviewer.
- Boundary: no new VASP executable run, no claim release, no capability promotion. Fresh VASP submit remains optional residual when a new job is required.
- Validation: `TEST-0736` markers all green in `B:\Chem_Compute\work\TASK-0182\final-audit.json`.

## TASK-0181 yzw-cluster read-only smoke

- Status: completed as L3 authorized read-only remote smoke.
- Implementation: OpenSSH BatchMode hostname/sinfo/squeue against yzw-cluster under `auth.task-0181-yzw-cluster-readonly-20260721-v1`. Observed idle cn4/cn9 and running user jobs; no sbatch/mutation.
- Validation: `TEST-0735` markers TASK0181_HOSTNAME_OK/SINFO_OK/SQUEUE_OK/READONLY_SMOKE_OK.

## TASK-0180 installed Chem MCP runtime sync smoke

- Status: completed as L2 local install sync + freshness smoke.
- Implementation: ran `install_local_codex_mcp.ps1` without config mutation; source and installed `chem_mcp_server.py`/`chem_mcp_shared.py` hashes match; installed_runtime freshness/heartbeat contracts match/aligned.
- Validation: `TEST-0734` markers TASK0180_INSTALL_SYNC_OK/SOURCE_CATALOG_OK/FRESHNESS_MATCH_OK/HEARTBEAT_CONTRACT_OK.

## TASK-0179 installed MCP freshness and automation heartbeat contracts

- Status: completed as an `L2_capability_slice` for current repository source only.
- Implementation: added `chem_compute_core.installed_runtime.v1` comparing source vs installed tool catalogs (schema/alias/commit drift), alias retirement states, and automation heartbeat alignment against campaign-ledger active task keys. Live cluster actions and capability promotion remain forbidden in the contracts.
- Boundary: no installed-copy mutation, no yzw-cluster smoke, no real VASP submit in this task. Those remain residual authorized WP-11 live gates.
- Validation: `TEST-0733` focused `2 passed`; Ruff clean.

## TASK-0178 durable claim qualification and release authority

- Status: completed as an `L2_capability_slice` for current repository source only.
- Implementation: added `chem_compute_knowledge.claim_authority.v1` with distinct qualification tiers (`screening`, `ci_neb_converged`, `static_profile_ready`, `claim_ready`) and a durable package-bound release decision. Endpoint-inclusive energy hashes and reviewer approval are required before claim readiness; package hash/ref mismatch blocks release.
- Boundary: no MCP fabrication path, no automatic scientific success, no installed-runtime migration, no capability promotion.
- Validation: `TEST-0732` focused `2 passed`; Ruff clean.

## TASK-0177 versioned VASP scientific gates

- Status: completed as an `L2_capability_slice` for current repository source only.
- Implementation: added `chem_compute_vasp.scientific_gates.v1` with versioned magnetism, topology, path-quality, static-settings, and system-quality gates. Each assessment binds method-profile id/version/hash, emits immutable blockers, derives qualification ceilings, and permanently forbids scientific success and claim release.
- Boundary: no real VASP compute, no claim release, no capability promotion.
- Validation: `TEST-0731` focused `2 passed`; Ruff clean.

## TASK-0176 atomic submission gate and recoverable saga

- Status: completed as an `L2_capability_slice` for current repository source only.
- Implementation: added `chem_compute_core.submission_gate.v1` (one atomic admission decision binding resources, duplicates, parent readiness, structure/restart/script/input hashes, authorization/profile equality, and fencing token) and `chem_compute_core.submission_saga.v1` (idempotent profile-bound admit→stage→upload→submit→bind→evidence steps with compensation). Ops provides `InMemorySubmissionSagaStore` for fake recovery paths.
- Boundary: no real scheduler mutation, SSH/Slurm, science qualification, claim release, or capability promotion. Real scheduler acceptance remains a later authorized hard gate.
- Validation: `TEST-0730` focused `6 passed`; Ruff clean.

## TASK-0175 Redis fenced lease real acceptance

- Status: completed as an `L3_real_compute_or_infra` authorized isolated Redis acceptance slice for the exact task profile only.
- Implementation: added `RedisFencedLeaseStore` over official redis-py with watched acquire/renew/release, persisted history/warning lists, and exact key-prefix cleanup. Added environment-gated real selector and a task-owned dual-preflight Docker orchestrator under `B:\Chem_Compute\work\TASK-0175`.
- Runtime evidence: authorization `auth.task-0175-redis-fenced-lease-20260721-v1`, container `chem-compute-task0175-redis-v1`, port `127.0.0.1:56379`, image digest `sha256:6ab0b6e7381779332f97b8ca76193e45b0756f38d4c0dcda72dbb3c32061ab99`, preflight sha256 `75915388cc8bc34274f5bd6bad39318c3879c3673107d97a28f3223f6bcbf5b8`. All required markers passed and container/port cleanup completed.
- Boundary: no shared Redis, scheduler, science, claim release, installed MCP, or capability promotion.
- Validation: `TEST-0729`; focused real selector `1 passed`; dual identical preflights; final audit status `pass`.

## TASK-0174 Redis fenced lease and monitor trend contracts

- Status: completed as an `L2_capability_slice` for current repository source and in-memory store only.
- Implementation: added immutable `chem_compute_core.fenced_lease.v1` acquire/renew/release decisions with strictly increasing fencing tokens, and `chem_compute_core.monitor_trend.v1` bounded observation history, stall decisions, and warning fingerprint/dedupe receipts. Ops provides `InMemoryFencedLeaseStore` as the current-source stand-in for Redis-shaped ownership and notification state.
- Boundary: no real Redis service/container, shared infrastructure, scheduler submission, scientific qualification, claim release, installed MCP, or capability promotion. Real Redis acceptance remains `TASK-0175`.
- Validation: `TEST-0728` records focused `5 passed`; Ruff/format pass on the new modules.
- Process delta: keep WP-07 split like WP-06—current-source contracts first, authorized real Redis later—so pure fencing/trend rules do not wait on infrastructure admission.

## TASK-0173 PostgreSQL campaign ledger real acceptance

- Status: completed as an `L3_real_compute_or_infra` authorized isolated PostgreSQL acceptance slice for the exact task profile only.
- Implementation: added environment-gated `test_task_0173_postgresql_campaign_ledger_real.py` and a task-owned parameterized preflight/orchestrator under `B:\Chem_Compute\work\TASK-0173`. The harness binds authorization, source hashes, image digest, loopback port, tmpfs, CPU/memory, and cleanup targets; requires two byte-identical preflights; then starts one PostgreSQL 18.4 container and runs the current-source selector.
- Runtime evidence: final v3 authorization `auth.task-0173-postgresql-campaign-ledger-20260721-v3`, container `chem-compute-task0173-postgresql-v3`, port `127.0.0.1:55430`, database/schema `chem_compute_task0173_v3`/`task_0173_v3`, preflight sha256 `c20b429a1bdd39e037b2750023139fdc551fef711afcc528466e041f64daee71`, final audit sha256 `38e64bbceea8c6327165797a6c18f14ffa24f199c4e65551e49201aa5afe211c`. All required markers passed, including migration 2/0, append-only trigger refusal, concurrent register/version conflict, injected transaction rollback, fresh-client replay, redaction, resource audit, and exact cleanup. Preserved v1 and v2 failed attempts remain immutable non-acceptance evidence.
- Boundary: no Redis fencing, scheduler submission, installed MCP, shared/production PostgreSQL, scientific qualification, claim release, or capability promotion. `IF-0164` remains candidate with authorized-real validation evidence only.
- Validation: `TEST-0727`; fake suite still green (`17 passed`); Ruff/format/compile on the real selector; final audit status `pass`.
- Process delta: missing package imports and a race-setup `NameError` were isolated behind preserved post-side-effect failures and forced fresh v2/v3 namespaces rather than in-place retries after container creation.

## TASK-0172 PostgreSQL campaign ledger authority

- Status: completed as an `L2_capability_slice` for current repository source and stateful fake PostgreSQL only.
- Implementation: added immutable `chem_compute_core.campaign_ledger.v1` transitions and an ops-owned PostgreSQL event-plus-projection adapter. Aggregate state advances monotonically from registration through parsing, exact-binds the prior event and optional non-self parent lineage, freezes append-only evidence refs and input hashes, rejects stale versions/conflicting idempotency/rebinding, and requires action-specific authorization/input/runner/submission/job/output/parser evidence. Writes use one authorized `READ COMMITTED` transaction with an aggregate advisory lock, projection row lock, append-only event insert, and projection upsert; reads validate projection/event equality and complete event hash chains.
- Safety boundary: exact write authorization binds the canonical request hash and exact read authorization binds an unambiguous aggregate scope. Authorization denial occurs only as `blocked`; malformed persisted projections, replay rows, active-state drift, and event chains fail through safe receipts or typed sanitized read errors instead of appearing missing or escaping raw validation errors. Allowed actions are audit candidates only. No PostgreSQL service/container/database connection, Redis fencing, scheduler submission, installed MCP sync, scientific qualification, claim release, publication readiness, or capability promotion occurred.
- Validation: `TEST-0726` records final `42 passed, 1 skipped`; the skip is the deliberately unconfigured isolated real-PostgreSQL acceptance owned by `TASK-0173`. The final six touched Python files pass Ruff and format, four source files pass focused Mypy, targeted `py_compile` passes, repository contracts and diff checks pass, and final specification, public-API, and code-quality re-reviews are approved. New corruption and receipt-consistency regressions were observed RED before their focused GREEN runs.
- Process delta: existing Halley and Raman review threads were reused with narrow incremental prompts while the primary agent kept the integration and evidence path. Freezing the five public adapter methods plus receipt/command contracts exposed the remaining corruption and status-consistency defects in one bounded pass, without reopening `TASK-0156`, `TASK-0170`, or `TASK-0171` or duplicating full conversation context.

## TASK-0171 remote VASP/NEB parser chain

- Status: completed as an `L2_capability_slice` for current repository source only.
- Implementation: added immutable `chem_compute_vasp.neb_observation.v1` pure observations and routed local `workdir` or remote `target + remote_workdir` through the same top-level contract. Remote parse/check/profile calls delegate once to the bounded WP-04 snapshot, bind root/image parser files to one trusted observed `vasp_workdir`, preserve requested/resolved/size/truncation evidence, and reject target drift, ambiguous path modes, coherent `/tmp` aliases, symlinks, missing/duplicate trusted roots, and more than 32 images. Per-image output includes latest ionic step/energy, last complete force-block maximum, required-accuracy and fatal-marker states, representation fingerprints, and complete finite local-moment tables where present.
- Safety and science boundary: FAILED parser paths retain only an explicitly observed resolved target; missing paths do not fabricate one. EOF-incomplete force or local-moment tables stay incomplete, global stderr fatal markers are not assigned to an image, and missing/truncated evidence stays partial or unknown. Representation fingerprints cannot establish physical equivalence. No authorization semantics, installed MCP, SSH/Slurm, durable campaign state, submission, magnetic/topology/path/static qualification, barrier/claim release, scientific success, or capability promotion was touched.
- Validation: `TEST-0725` records `74` focused GREEN results (`13 + 22 + 34 + 5`), Ruff/format and `py_compile` success, focused Mypy success for the new VASP parser and snapshot modules, the unchanged 24-error historical `vasp.py` owner baseline under a correct source path, repository contracts, final diff check, and approved specification/code-quality re-reviews.
- Process delta: one balanced Terra implementer handled the bounded mechanical fixes while the existing Halley and Raman agents were reused for specification and quality review. The first review caught that mutually consistent parser files could all escape to `/tmp`; binding to the transport receipt's trusted workdir and adding an all-path alias regression closed the class without reopening TASK-0156 or duplicating full-context agents.

## TASK-0170 atomic Slurm/VASP monitor snapshot

- Status: completed as an `L2_capability_slice` for current repository source only.
- Implementation: added immutable `chem_compute_core.monitor_snapshot.v1` observations and one canonical `remote_vasp_monitor_snapshot`. One client `observed_at` and one transport receipt bind bounded queue, partition/node, `scontrol`, `sacct`, VASP progress/log, optional-file, and monitor-only NEB image-layout facts. Jobs use `lookup_by_job`/`errors_by_job`; physical nodes retain partitions and named CPU fields; OMP/KMP warnings and the existing VASP runtime-fatal vocabulary are counted with bounded samples. VASP lifecycle status delegates once and projects legacy scheduler/progress views from the same snapshot.
- Safety boundary: empty, duplicate, or oversized job/workdir target sets fail before transport; disabled scheduler/progress dimensions cannot be re-enabled by nested arguments; raw SSH stdout bytes preserve frame offsets before UTF-8 replacement; remote tails have line and byte caps plus UTF-8-safe local contraction. Optional missing files remain report-only, malformed frames preserve completed observations, and legacy scheduler/progress fixtures cannot silently fall through to live SSH. Authorization semantics were not changed. `can_promote_to_success` remains false and NEB images expose no energy, force, convergence, magnetic, structure-hash, or qualification fields.
- Boundary: no installed MCP copy, Codex automation, SSH, Slurm, remote write, PostgreSQL/Redis state, real computation, scientific default, convergence decision, claim release, or capability promotion was touched. WP-05 owns remote VASP/NEB scientific parsing; WP-11 owns installed/live parity.
- Validation: `TEST-0724` records the RED/GREEN safety, byte-bound, schema, raw-frame, marker, partial-source, lifecycle, and core-contract selectors; the final matrix is `39` (`10 + 17 + 6 + 6`). The first quality review found include-scope leakage, decoded-text frame drift, and unbounded request cardinality; all three now have focused GREEN regressions. Ruff/format, focused Mypy, compile, text, repository-contract, and diff checks pass; final specification and code-quality re-reviews are approved.
- Process delta: the last blocker came from preserving legacy fixture fields in the public lifecycle schema while silently dropping them during snapshot migration. The durable correction is a fail-closed migration boundary plus a regression that holds a valid read ticket yet proves zero delegation. Bounded implementation and reused medium-cost reviewers avoided reopening TASK-0156 or duplicating full-context agents.

## TASK-0169 canonical transport and path-observation receipt

- Status: completed as an `L2_capability_slice` for current repository source only.
- Implementation: added immutable `chem_compute_core.transport_observation.v1` models and one shared MCP projection builder. Local and SSH subprocesses now separate `client_workdir` from target execution. Guarded tail reads return remote requested/resolved paths, keep machine markers out of log text, support `required`, `report`, and `not_applicable`, and never relabel transport/policy failure as missing. VASP progress emits task/file receipts for local, fixture, and live-frame paths; remote snapshots bind the remote source to a separate local materialization; local OUTCAR/vasprun parsers emit parser-input receipts and refuse Windows `/home/...` inputs before `Path.resolve()`.
- Boundary: no authorization or mutation semantics changed; no installed MCP copy, Codex automation, SSH, Slurm, remote write, PostgreSQL/Redis state, scientific default, convergence claim, claim release, or capability promotion was touched. Remote VASP/NEB structured parsing remains WP-05 and atomic monitoring remains WP-04.
- Validation: `TEST-0723` records the contract/process/tail/progress/snapshot/parser RED-GREEN path and final focused `60 passed` (`9 + 3 + 20 + 20 + 2 + 5 + 1`), touched Ruff, focused Mypy, compile, repository/diff checks, the preserved broad owner-module Mypy baseline, and specification/code-quality reviews ending `APPROVED`. The source-backed MCP startup regression was traced to inherited OpenBLAS thread allocation under workstation memory pressure; the test helper now defaults only its child process to one OpenBLAS thread.
- Process delta: a second server-local SSH wrapper could have drifted from the shared transport projection. Both wrappers now use the same receipt builder, while their existing mocking and authorization boundaries remain unchanged. Source-backed MCP child processes also need a bounded numerical-library thread default so parallel development tooling cannot turn an unrelated memory-pressure condition into a false product regression.

## TASK-0168 canonical MCP discovery and invocation contract

- Status: completed as an `L2_capability_slice` for current repository source only.
- Implementation: `chem_mcp_shared.ToolSpec` is the single specification owner and carries optional output schema, annotations, and examples. Direct `tools/list` and router discovery expose the real strict `inputSchema`, defaults, examples, canonical name, and every accepted deprecated alias. One Draft 2020-12 validator/outcome path rejects invalid calls before handler execution, sanitizes handler exceptions, and keeps invocation failure separate from handler-returned `BLOCK` or failed business results. Router consumers now read canonical call/result/error fields without a dual envelope.
- Boundary: `failed_by_job` remains owned by the later atomic monitor snapshot package. No installed MCP copy was synchronized or restarted; no Codex automation, SSH, Slurm, remote read/write, database/Redis state, scientific gate, claim release, or capability promotion changed.
- Validation: `TEST-0722` records the source-backed `59 passed` catalog/router/MLIP matrix, alias metadata RED/GREEN and final `4 passed` post-fix selectors, touched Ruff/format/compile checks, repository contracts, diff hygiene, and two read-only reviews. The specification review found and closed one incomplete alias declaration; the quality review ended `APPROVED` after verifying the intended official-SDK versus router projection split.
- Process delta: publishing aliases from a separate hard-coded subset created avoidable drift. The accepted prefix list is now a single source used by both normalization and discovery, and the regression asserts exact equality.

## TASK-0156 MCP closed-loop security remediation

- Status: completed as an `L2_capability_slice` for local current-source behavior only.
- Implementation: remote reads are root-confined and rechecked on host; generic `rsync`/`rclone`/SFTP read directions are routed to guarded `remote_transfer_get`; sensitive source names, descendants, and symlinks are rejected; POTCAR remains metadata-only. Public mutation tools require exact file-ticket commands while existing VASP/Gaussian stage wildcard tickets are consumed once and propagated through private resolved-path receipts before any mutation. VASP collection rejects unsafe artifact paths and `remote_temp_dir`, rechecks canonical artifact/archive scope, and carries the hash-wrapper authorization through an internal capability. Timeout/overflow cleanup kills the POSIX process group. Full-node admission requires exact Slurm `idle` plus `0/CPUS/0/CPUS` accounting.
- Boundary: no SSH, Slurm command, remote write, calculation, scientific qualification, claim release, or capability promotion occurred.
- Validation: the integrated current-source MCP matrix passed `105/105` in `236.35s`. After the final collector and stage review fixes, the complete mutation-security file passed `49/49`, affected legacy stage/collect callers passed `6/6`, and touched Ruff check, Ruff format check, `py_compile`, and `git diff --check` passed. Independent reused-agent specification and code-quality reviews both ended `APPROVED`. `tools/verify_repo_contracts.py` was not rerun and is not claimed.
- Process delta: the slow path came from editing callers before freezing the authorization-capability graph. The applied correction was to freeze the four remaining seams, require RED tests with zero-mutation assertions, keep coupled implementation in one owner, and reuse two read-only reviewers for specification then quality review.

## PROM-T0031 authorized VASP production qualification

- Status: completed as an `L3_real_compute_or_infra` task with `L6 authorized_external_or_hpc_validated` candidate evidence. Final v7 job `41546` ran through the current-source shared `SshSlurmRunner` on `cn5/64cores`, one node, 48 CPUs, elapsed `00:00:08`, and Slurm reported `COMPLETED` with `ExitCode=0:0`.
- Implementation: real v4 output proved that VASP `TOTAL-FORCE` rows can contain six numeric columns; `chem_compute_vasp.parse` now accepts those rows and keeps the last three values as force components, with a focused regression test. The final method is the explicit task-scoped `vasp.si.relax.required-accuracy-qualification@2` profile: only `NSW=1` changes to `NSW=2`, while original and materialized INCAR hashes remain separately authorized and line endings are preserved. This is not a global scientific default.
- Final evidence: two byte-identical v7 preflights produced sha256 `db4af5b474c128a2542fd265e4e1f42299d38f5554df9edb977e43dd2869ec4d`. Source, materialized, remote, collected, runner-checksum, and durable-store hashes agreed; parser, required-accuracy, convergence, acceptance, analysis, and product qualification gates passed; ten artifacts plus provenance and evidence packages read back with integrity. Manifest sha256 is `60a75551cc9de00dc2bb86c20a21a022e702223c61e5ea525048b24ae7d30dbd`; audit sha256 is `77131e8dab61cabc3a6ecd7b4e91f33ba2a8cb5af4a669c269c11573908850c7`.
- Preserved failures: v1 stopped on the original idle-only policy; v2 stopped before `sbatch` on POSCAR newline/hash drift; v3 job `41529` remained pending and was exactly cancelled under a separate ticket; v4 job `41530` exposed the six-column parser and `NSW=1` marker gaps; v5 job `41542` exposed runbook family/ref field misuse; v6 job `41543` produced a blocker-free product package but exposed a pass-only lowercase enum audit comparison. Every consumed version and namespace remains immutable; v7 binds all fixes before side effects.
- Boundary: the result is `PASS_internal_review_candidate`, not scientific success, publication readiness, claim release, or capability promotion. `PROM-T0032` must independently promote or block the VASP production chain and may retain broader calibration, task-family, persistence, recovery, sustained-operation, and release blockers.
- Reuse decision: reused current Chem Compute final-input approval/materialization, shared runner, source-backed stage/collect, authorization, artifact, provenance, evidence, reference-state, and product-evidence contracts. No new dependency, legacy production code, compatibility layer, direct engine SSH/Slurm bypass, or installed Chem MCP runtime was used.
- Validation: `TEST-0720` records the six-column RED/GREEN path, final focused `5 passed`, touched Ruff check/format, structured authorization/queue checks, related text checks, repository contracts, diff validation, v1-v7 execution history, and final v7 qualification/audit evidence.
- Queue outcome: `PROM-T0031` completes in `INIT-0318`; `PROM-T0032` is released under its separate capability-promotion hard gate. `GAP-009` remains open only for that evidence-backed promote-or-block review.
- Process delta: slow point: the real-run-only parser shape, runbook field semantics, and pass-only audit enum path were not covered by synthetic fixtures; repeated work: three fresh namespaces were needed after distinct post-side-effect defects; reusable automation: six-column parser coverage, exact runbook-field preflight checks, source/materialized hash separation, and enum-value audit comparison now fail before or during the correct stage; proposed rule/script change: keep these checks in the parameterized real-run helper and tracked parser regression rather than add a new framework; apply now: yes.

## PROM-T0030 VASP product evidence qualification contract

- Status: completed as an `L2_capability_slice` at `L4 contract/integration_validated` / `candidate`. The new public v1 contract joins the PROM-T0029 materialization receipt, shared runner lifecycle DTOs, exact durable artifact write/read receipts, parser/version evidence, reference state, method profile, convergence, analysis gates, authorization receipts, result package, provenance graph, and evidence document.
- Qualification boundary: the caller cannot supply the result ceiling. The contract derives `internal_review` only when every required input/output/log artifact is stored and read back, all task/run/scheduler/collection refs agree, parser and overall evidence are authorized-real-compute class, reference state binds the exact method profile, convergence is proven, and all analysis gates pass. Missing or inconsistent evidence emits `science_blocked` and caps the package at `engineering_validation`.
- Persistence boundary: VASP production code imports only core contracts. The generated `ProvenanceGraph` and `EvidencePackageDocument` round-trip through the existing ops `ArtifactBackedProvenanceStore` and `ArtifactBackedEvidenceStore`; no VASP-owned store, artifact system, runner, SSH/Slurm path, or direct filesystem persistence was added.
- Safety boundary: even a PASS package is only eligible for internal scientific review. `scientific_success`, accepted/external claims, claim release, and capability promotion remain false. Unit fixtures and temporary local store writes are contract evidence only and cannot qualify VASP science.
- Reuse decision: reused current Chem Compute materialization, RunnerPort, ArtifactStore, ProvenanceStore, EvidenceStore, ReferenceState, MethodProfileRef, and Pydantic contracts. Prior RO-Crate, BagIt, in-toto, and AiiDA reviews remain behavior references only. The inspected legacy VASP handoff fixture is metadata-only and was rejected as production architecture; no dependency, old code, installed Chem MCP, or compatibility layer was used.
- Validation: `TEST-0719` records the import RED, fail-closed parser/reference/convergence/artifact/chain matrix, shared-store canonical round trip, touched Ruff/compile, new-file Mypy, and the required VASP+ops selector with `272 passed, 3 skipped`. The three skips are existing explicitly configured PostgreSQL/Qdrant/MinIO integration profiles outside this no-infrastructure task.
- Queue outcome: `PROM-T0030` completes in `INIT-0317`; `PROM-T0031` becomes available under its separate real-compute/remote-mutation gate. VASP production qualification and promotion remain open until a fresh authorized run and `PROM-T0032` review.
- Process delta: slow point: the first integration pass had to align generic evidence-document fields with provenance roles, and a mutating all-files pre-commit run encountered 39 existing CRLF files then reformatted 148 unrelated tracked Python files; repeated work: broad validation has previously created avoidable out-of-scope churn; reusable automation: the new round-trip test fixes evidence mapping, while non-mutating text/Ruff probes can identify a dirty full-hook baseline before mutation; proposed rule/script change: require a status snapshot plus non-mutating baseline probes and fall back to task-file pre-commit when only out-of-scope baseline failures exist; apply now: yes, root `AGENTS.md` is tightened in this change.

## PROM-T0029 authorized VASP final-input materialization

- Status: completed as an `L2_capability_slice` with candidate `L3 authorized_local_materialization_validated` evidence. The implementation consumes explicit rendered-input, final-input approval, structure/reference, POTCAR policy, and ticket-backed local authorization records; it does not select scientific defaults or dispatch a runner.
- Implementation: `chem_compute_vasp.materialization` adds a pure four-gate admission, fresh declared-workdir checks, staging-directory atomic rename, exact UTF-8 byte/hash readback, and a VASP-owned materialization receipt. Only `POSCAR`, `INCAR`, `KPOINTS`, and `POTCAR.manifest.json` are written; no `POTCAR` content is read, selected, copied, or rendered.
- Boundary: the receipt is local engineering evidence only. It does not create durable artifact/provenance/evidence authority, build product-level result refs, invoke VASP, call SSH/Slurm/network, submit through a runner, release claims, establish scientific success, or promote the VASP chain.
- Real evidence: the first local write `run.prom-t0029.vasp-local-materialization-20260718` is retained as `preliminary_temporally_invalid_superseded` because its declared authorization time was later than its same-host execution time. Final evidence is `run.prom-t0029.vasp-local-materialization-20260718-v2` under `auth.prom-t0029-vasp-local-materialization-20260718-v2`: two byte-identical no-side-effect preflights (`e6a8335fefcc3b722a8cefdf780265ab690b7b7f4c1b6125437ac981aa708b37`) preceded one fresh B-drive write; all four gates passed, the four file hashes and authorization receipt are recorded, and no `POTCAR` file or staging residue remained.
- Reuse decision: reused the existing VASP deterministic renderer, `VaspInputRenderingReceipt`, shared `FinalInputApprovalDecision`, `ComputeAuthorization`, core ticket validator, `GateResult`, and `MaterializedInputBundle`. Official VASP input/POTCAR behavior and pymatgen/ASE/custodian were considered as references; no dependency or third-party object was added. No legacy production code or installed Chem MCP runtime was used.
- Validation: `TEST-0717` records the materialization RED/GREEN path, two identical source-backed preflights, and the final authorized local readback run. `TEST-0718` records the contained verifier-import regression (`608 passed, 13 failed`), the `22`-test repair selector, and the final required VASP/core selector (`621 passed` in `886.31s`), plus repository contracts, PowerShell safety, Ruff, compile, structured/text checks, and `git diff --check`. Two temporary harness failures occurred before admission and produced no side effect; the corrected harness was then used once for the final write.
- Queue outcome: `PROM-T0029` is completed in `b9dc349`; `PROM-T0030` is now the first available task and remains a separate public-contract/evidence hard gate. `PROM-P008` remains available and VASP scientific qualification/promotion are not closed.
- Process delta: slow point: the temporary real-run harness initially imported before source-path setup and then assumed the B-drive Python could launch the PowerShell `git.cmd` wrapper; a later full selector also exposed a verifier import that depended on the caller's `PYTHONPATH`; repeated work: Windows helpers and file-loaded tools need explicit source-path and tool-boundary checks before admission; reusable automation: the checked temporary harness now accepts the outer `HEAD`, validates authorization/path/time binding, and requires two deterministic reports before one write, while `verify_repo_contracts.py` loads its checker by source path; proposed rule/script change: keep generated Windows helpers file-backed, run the PowerShell safety checker, initialize source paths before imports, and make file-loaded tooling independent of ambient `PYTHONPATH`; apply now: yes.

## PROM-T0028 bounded storage adapter promotion review

- Status: completed with three `promoted_internal` / `internal` decisions: `PROM-T0028-001` PostgreSQL metadata, `PROM-T0028-002` retained S3/MinIO artifacts, and `PROM-T0028-003` Qdrant vectors. No shared-production, semantic-quality, scientific, claim-release, or production promotion was granted.
- Evidence decision: each adapter has a versioned Chem Compute contract, authorization-before-secret/client refusal, adapter-specific rollback/rebuild behavior, preserved failure history, an authorization-scoped L5 isolated real lifecycle, and zero final secret/container/listener/volume residue. PostgreSQL proves migration/idempotency/drift/write/read/rollback; S3/MinIO proves checksum/version/retention/refusal/exact rollback; Qdrant proves source/artifact-bound rebuild/replay/snapshot/alias rollback/replacement deletion.
- Approved downstream use: only explicitly gated implementation/qualification tasks may use `IF-0154`, `IF-0003`/`IF-0155`, or `IF-0156`, always under a fresh task-specific ticket, exact registered profile/namespace, bounded resources, complete evidence or migration/version bindings, and an adapter-specific rollback/rebuild plan. Engine packages still cannot call database, S3, or Qdrant clients directly.
- Blocked scope: shared verified TLS, least privilege and credential rotation, HA/failover/replication, pooling/load, backup/restore, monitoring, durable authorization/state/provenance authority, production migration/data, cross-store atomicity/recovery, Qdrant embedding selection and semantic quality, automatic artifact promotion, scientific truth, claim release, and `promoted_production`.
- Closure: bounded `GAP-014` and `PROM-P007` close. `PROM-T0029`, `PROM-T0033`, `PROM-T0037`, and `PROM-T0041` become independently available under scientific-default or dependency-adoption gates; no downstream scientific or model capability is promoted by this decision.
- Rollback: remove `PROM-T0028-001` to `PROM-T0028-003`, return IF-0154/IF-0003/IF-0155/IF-0156 and all three capabilities to candidate, reopen bounded `GAP-014`, block new downstream storage dependencies, and preserve all authorization, failure, object/database/vector, log, snapshot, and audit evidence.
- Process delta: slow point: none beyond evidence comparison; repeated work: promotion tasks need the same minimum record and blocked-scope checklist; reusable automation: existing registry minimums and repository checks already enforce it; proposed rule/script change: none; apply now: no.

## PROM-T0027 Qdrant vector-index rebuild profile and authorized adapter

- Status: completed at `L5 local_real_execution_validated` / `candidate`; no dependable-upstream, shared-production, semantic-quality, scientific, claim-release, or capability promotion was requested or granted.
- Implementation: core owns `chem_compute_core.vector_index.v1` profiles, explicit distance, evidence-backed rebuild, snapshot, rollback-plan, and receipt DTOs; knowledge preserves the existing public local JSONL interface by reusing those DTOs; ops adopts official `qdrant-client 1.18.0` plus `zstandard 0.25.0`, authorizes before secret/client access, creates hash-derived physical collections, verifies source/artifact/vector readback, atomically switches aliases, snapshots the prior collection, restores it, and deletes only the replacement.
- Real evidence: v1 reached the pinned Qdrant service but failed before collection creation on the initial collection-existence path. V2 proved the repaired inventory path but failed before collection creation because un-restarted installed Chem MCP processes held a partial shared zstandard install. Both runs preserved final audits and cleaned their containers, ports, and volumes. V3 used a zero-write compatibility probe, a complete CPython 3.12 dependency overlay, byte-stable preflight sha256 `9ce8fa63c902edcca8f7de86f9ed4b6fa00f8a65e632dc9deb2e2487f16774ef`, and current-source integration `1 passed`; four authorization receipts, idempotent replay, one 65,536-byte snapshot, exact alias rollback to two points, replacement deletion, zero secret occurrences, and zero container/listener/volume residue passed. Final audit sha256 is `d176a2b96de6fdc7932cd86bbd32cfc3e21dc16f351c60f3d1222eac054fdf11`.
- Reuse decision: selected official Qdrant/qdrant-client/zstandard behind current Chem Compute contracts; rejected FAISS/hnswlib/Chroma as mismatched service targets, copied legacy vector frameworks, direct engine clients, third-party DTO leakage, compatibility paths, and implicit distance defaults. No legacy code was reopened or copied.
- Remaining boundary: current evidence is one loopback HTTP container and tiny fixture vectors with process-local authority. Shared verified TLS/API-key rotation, HA/replication, backup/restore, monitoring, durable authority, production embeddings/data migration, semantic-quality benchmarks, cross-store recovery, claim release, and production promotion remain gated. `PROM-T0028-003` records bounded internal use only.
- Rollback: stop new Qdrant adapter use, preserve all v1-v3 authorization/execution/B-drive evidence, revert `INIT-0314` contract/adapter/dependency/registry changes, and return `PROM-T0027` plus `GAP-014` to pre-adapter state; never delete evidence, expose credentials, infer a scientific default, restore direct engine clients, or add legacy compatibility.
- Process delta: slow point: repeated statement-form `foreach` piping, unsupported `-LiteralPath`, and nested `python -c` quoting caused avoidable auxiliary failures; repeated work: multi-step Windows diagnostics need structured scripts and literal APIs; reusable automation: v3 uses checked Python/configuration plus deterministic preflight; proposed rule/script change: strengthen the root PowerShell guard for all three cases; apply now: yes, `AGENTS.md` is updated.

## PROM-T0026 retained S3/MinIO artifact profile and authorized adapter

- Status: completed at `L5 local_real_execution_validated` / `candidate`; no dependable-upstream, shared-production, scientific, claim-release, or capability promotion was requested or granted.
- Implementation: core extends `chem_compute_core.artifact_store.v1` with a credential-free S3/MinIO profile, distinct `SecretRef` bindings, safe endpoint/bucket/prefix checks, exact object/manifest version IDs, GOVERNANCE retention, and typed rollback contracts. Ops adopts official `boto3 1.43.51`, authorizes before credential lookup/client construction, writes checksum-bound retained object/manifest versions, reads exact versions, verifies canonical bytes and retention, refuses no-bypass rollback, and deletes only exact authorized versions.
- Real evidence: v1's two stable preflights and safe runtime reached a real retained write/read, then preserved MinIO's `InvalidRequest` refusal-code difference and a post-cleanup audit-order defect; cleanup removed both versions, bucket, container, port, and volumes. Fresh v2 used a parameterized pure checker with seven fixtures, stable preflight sha256 `46ba567fdc3b52e0f8d463f9c566ccb96ad27908023d21a052fa52ba6f0131de`, current-source integration `1 passed`, four authorization receipts, SHA-256 and retention readback, provider-level refusal, exact rollback, empty version inventory, absent bucket, zero credential occurrences, no container/port/volume residue, and final audit sha256 `516a4c8dcadb0ada57d3f74dde5c2870cd649e812e00da5fa9b30d4b4486437e`.
- Reuse decision: selected official boto3/botocore behind current Chem Compute contracts and a pinned external MinIO service; rejected MinIO SDK/s3fs/fsspec abstraction, copied legacy storage frameworks, direct engine S3 calls, and compatibility paths. No legacy code was reopened or copied.
- Remaining boundary: current evidence is one root-credential loopback HTTP container with ephemeral tmpfs. Shared verified TLS, least privilege/rotation, HA/replication, backup/restore, monitoring, durable authorization/provenance authority, production migration, Qdrant, cross-store recovery, claim release, and production promotion remain gated. `PROM-T0027` is separately available under its vector-store-write gate.
- Rollback: stop new S3 adapter use, preserve v1/v2 authorization and B-drive evidence, revert `INIT-0313` contract/adapter/dependency/registry changes, and return `PROM-T0026` plus `GAP-014` to pre-adapter state; never delete evidence, expose credentials, restore direct engine S3 calls, or add legacy compatibility.
- Process delta: slow point: v1 encoded an AWS-specific refusal code and checked bucket absence after stopping the service; repeated work: real provider error semantics and cleanup order need runtime evidence; reusable automation: the parameterized harness now requires actual refusal while recording provider classification and confirms remote namespace cleanup before service shutdown; proposed rule/script change: none beyond the existing real-run rules because they already required preserved failures, fresh namespaces, deterministic preflight, runtime readback, and independent audit; apply now: no.

## PROM-T0025 PostgreSQL metadata profile and authorized adapter

- Status: completed at `L5 local_real_execution_validated` / `candidate`; no dependable-upstream, shared-production, scientific, claim-release, or capability promotion was requested or granted.
- Implementation: core now exposes versioned credential-free PostgreSQL profile, schema, `SecretRef`, TLS, timeout, P4 side-effect, migration-plan, history, and receipt fields through `chem_compute_core.metadata_store_profile.v1`; ops adds the official `psycopg 3.3.4` adapter with authorization-before-secret/connection refusal, parameterized values, identifier-safe schema SQL, atomic migration/write/rollback, idempotent replay, same-version drift rejection, readback, and process-local authorization receipts.
- Real evidence: v1 and v2 remain preserved failures before database testing for the PostgreSQL 18 data-root change and an over-strict Docker tmpfs-inspect assumption. Fresh v3 used the pinned PostgreSQL `18.4` image/digest, exact `/var/lib/postgresql` tmpfs, no Docker volume, random process-only credentials, stable two-pass preflight sha256 `b31e35197432295349f26bc4842ad22cd8fdaffa59a90ffa17e0148239ac8b2f`, and current-source integration `1 passed`. Post-rollback audit found migration count `0`, no records table, `7,927,487` database bytes, zero credential occurrences, no container, no port listener, and final audit sha256 `7696311493bbab8d0edb4ea5e06fe6fb698071549e789901c527c452e1d79c4a`.
- Reuse decision: selected official `psycopg[binary] 3.3.4` behind Chem Compute contracts; rejected SQLAlchemy/Alembic and copied legacy database frameworks because current core already owns profile, migration, authorization, receipt, and data-authority semantics. No legacy PostgreSQL adapter was found or copied.
- Remaining boundary: current evidence is one isolated loopback container with `sslmode=disable`; shared TLS/HA deployment, pooling, backups/restore, monitoring, signed/durable authorization authority, shared production data, MinIO/S3 retention, Qdrant rebuild, cross-store recovery, claim release, and production promotion remain gated. `PROM-T0026` is separately available under its object-store-write gate.
- Rollback: stop new PostgreSQL adapter use, preserve v1-v3 authorization and B-drive evidence, revert `INIT-0312` contract/adapter/dependency/registry changes, and return `PROM-T0025` plus `GAP-014` to pre-adapter state; never delete evidence or restore credential-bearing URIs/direct engine database calls.
- Process delta: slow point: v1 used the pre-18 data path and v2 assumed tmpfs appears in both Docker inspect surfaces; repeated work: containerized real-run harnesses must validate image-declared data roots and actual runtime-normalized shape before acceptance; reusable automation: v3 uses one pure Python runtime validator shared by offline fixtures and execution; proposed rule/script change: require image `PGDATA`/declared-volume inspection, delayed explicit cleanup, and actual inspect-shape fixtures for containerized database runs; apply now: yes, the governing `AGENTS.md` real-run preflight rule is tightened in this change.

## PROM-T0024 bounded runner transport promotion

- Status: completed as a registry-only capability-promotion review. `PROM-T0024-001` moves `capability.runner.ssh_slurm_transport` from `authorized_real_validated`/`candidate` to `promoted_internal`/`internal` at unchanged L6 validation; no production promotion is granted.
- Evidence decision: exact profile/OpenSSH binding and fail-closed scope checks from `PROM-T0021`, coherent lifecycle/receipt/event/artifact/failure regression evidence from `PROM-T0022`, and current-source authorized jobs `41482`/`41483` plus six hashes, 19 receipts, accounting, execution JSONL, and manifest sha256 `48214347b99364b0b651a48789766efd8a5c0b1f9945645d7cf9e0ca6b7ec4dc` from `PROM-T0023` satisfy the L6 transport-lifecycle gate.
- Approved downstream scope: later explicitly gated tasks may call ticket-backed submit, poll, log streaming, checksum collection, and owned cancellation only through `IF-0002`/`IF-0118` and the exact registered profile. Engine packages cannot call SSH, Slurm, or local subprocesses around the shared port. Every real call still needs a new task-specific authorization, exact path/resource/artifact/stop binding, and execution evidence.
- Blocked scope: durable cross-process run/receipt authority, restart/manual takeover, input or artifact byte staging/transfer/storage, recovery dispatch, credential lifecycle, other profiles/clusters, sustained operation, engine scientific qualification, artifact promotion, report publication, claim release, and production deployment remain outside the promotion.
- Rollback: remove `PROM-T0024-001`; return the capability and interfaces to `authorized_real_validated`/`candidate`; reopen `GAP-008`; block new downstream dependencies; preserve all authorization, remote namespace, job, log, checksum, accounting, JSONL, and B-drive manifest evidence. Direct engine SSH/Slurm and legacy compatibility remain forbidden.
- Validation: `TEST-0712` records required registry text checks, queue JSON/open-gap/task/package consistency, repository contracts, and diff validation; it reuses `TEST-0709` to `TEST-0711` as the implementation and real-run evidence rather than rerunning compute or package tests.
- Queue outcome: `PROM-T0024`, `PROM-P006`, and bounded `GAP-008` close in `INIT-0311`; `PROM-T0025` becomes available under its separate database-write hard gate.
- Process delta: slow point: distinguishing internal transport dependability from durable orchestration and production authority required careful boundary review; repeated work: prior `PROM-T0004`, `PROM-T0012`, and `PROM-T0016` promotion records already use explicit approved/blocked scope and rollback; reusable automation: the existing promotion-record schema is sufficient; proposed rule/script change: none; apply now: no.

## PROM-T0023 authorized product-runner lifecycle

- Status: completed as a standalone authorized real-compute/remote-mutation validation. The task advances `capability.runner.ssh_slurm_transport` to `authorized_real_validated` at L6 while retaining `candidate` promotion level; it performs no dependable-upstream promotion.
- Authorization and preflight: `auth.prom-t0023-runner-lifecycle-20260717-v1` binds commit `8b6d953`, current-source `yzw-cluster.slurm`, target `yzw-cluster`, the bounded `/home/gengzi/yzw/chem_compute_runner_smoke/PROM-T0023/20260717_v1` namespace, two single-node/one-CPU jobs, no GPU, five-minute per-job ceiling, command allowlists, artifacts, stop conditions, and evidence destinations. The disposable preflight passed twice with byte-identical sha256 `75bf25ef14d09ad71978ba509705aa3d576084e988ceebfa92783dde84cfac3c` before the final local root, execution JSONL, SSH, scheduler call, or remote namespace existed.
- Real lifecycle: idle discovery selected `cn8` in `64cores` with 64 idle CPUs, while each smoke requested only one CPU and 64M. Product `SshSlurmRunner` submitted job `41482`, polled it to `COMPLETED`, read stdout/stderr, collected marker/log hashes, and read rich accounting (`ExitCode=0:0`, `00:00:02`). It then submitted job `41483`, observed `RUNNING` plus the startup log, cancelled only that owned handle through the product port, polled `CANCELLED`, and collected logs/hashes/accounting (`CANCELLED by 1000`, `00:00:03`).
- Evidence: six remote SHA-256 artifact receipts, 19 action-scoped product authorization receipts, 23 execution JSONL rows, local log/accounting copies, authorization/source/preflight copies, and manifest sha256 `48214347b99364b0b651a48789766efd8a5c0b1f9945645d7cf9e0ca6b7ec4dc` independently audit cleanly. Completion stdout is `PROM-T0023 completion stdout`; cancellation stdout confirms startup, and stderr records Slurm's cancellation of job `41483` on `cn8`.
- Boundary: no installed Chem MCP, scientific engine or result, array/GPU job, remote delete, other-user job/file action, shared-data mutation, artifact promotion, claim release, or capability promotion occurred. One cluster/account/profile, process-local runner state/receipt journal, no durable external authority, no input transfer/staging, no recovery dispatch, no multi-cluster proof, and no engine science remain.
- Reuse: current Chem Compute `RunnerPort`, `SshSlurmRunner`, authorization receipts, current-source MCP profile projection, Python/PyYAML already in the repo, system OpenSSH, and Slurm were reused. No dependency, framework, legacy code, compatibility layer, or installed Chem MCP copy was added.
- Validation: `TEST-0711` records two-pass deterministic preflight, one final orchestrator, independent manifest/JSONL/log/hash/accounting audit, script compile/Ruff, queue and structured checks, the queue-required repository contract verifier, and diff validation.
- Queue outcome: `PROM-T0023` completes in `INIT-0310`; `PROM-T0024` becomes available under a separate capability-promotion gate and must decide bounded downstream use, rollback, and remaining blockers.
- Process delta: slow point: four disposable preflight defects were caught before SSH because source entry paths, short/full Git refs, porcelain status columns, and default request timestamps were not normalized; repeated work: staging preflight was rerun after each deterministic-input fix; reusable automation: require two byte-identical preflight reports/hashes before final execution; proposed rule/script change: add deterministic two-pass preflight requirements to the existing real-run speed guard; apply now: yes, `AGENTS.md` updated without weakening any authorization or evidence gate.

## PROM-T0022 runner lifecycle integration references

- Status: completed as a local no-side-effect integration-test slice. No production source or public contract changed; the task qualifies the `PROM-T0021` profile-bound adapter through existing shared contracts.
- Lifecycle chain: one deterministic `RecordingRemoteExecutor` scenario covers `sbatch` submit, normalized running status, log content/cursor, SHA-256 artifact collection, and cancellation with one coherent run ID. Each result carries the exact action-scoped authorization receipt, and nested queue-status receipt refs match their parent results.
- Event and evidence chain: submit, running, and collected results build ordered P0 `LifecycleEventEnvelopeModel` records whose authoritative refs cite the run and authorization receipts; the collected event cites the checksum artifact. Those event refs, all five authorization receipt refs, the artifact ref, and the passing gate ref assemble into a read-only fixture `EvidencePackageAssemblyModel` and queryable lineage without publish, persistence, claim release, or replayed side effects.
- Failure matrix: submit rejection is non-retryable; scheduler-unreachable, collection-failed, and cancellation-failed results are retryable and retain approved authorization receipt refs. Existing tests continue to cover submission timeout and Slurm accounting `TIMEOUT` normalization.
- Boundary: scheduler responses are simulated. No OpenSSH subprocess, installed Chem MCP, scheduler command, remote read/write, durable event/evidence store, real compute, scientific result, claim release, dependable-upstream use, or capability promotion occurred.
- Evidence: `TEST-0710` records initial integration-test RED `1 failed, 16 passed`, focused GREEN `17 passed`, adjacent shared-contract `38 passed`, final core+ops `760 passed` with no warning, Ruff, targeted Mypy, compile, queue/text/repository, and diff checks.
- Reuse: existing `RunnerPort` results, authorization receipt journal, lifecycle-event envelopes, artifact receipts, evidence-package assembly, and lineage query were composed directly. No dependency, new integration DTO, framework, compatibility layer, legacy code, or installed Chem MCP copy was added.
- Queue outcome: `PROM-T0022` completes in `INIT-0309`; `PROM-T0023` is available under its separate real-compute/remote-mutation gate, and `PROM-T0024` remains the separate capability-promotion decision.
- Process delta: slow point: the required core+ops selector takes about 20 minutes because it includes existing source-MCP subprocess coverage; repeated work: temporary claimed queue metadata caused the prior task's only full-suite failure; reusable automation: close the verified queue row and run the exact routing-contract selector before the one final package run; proposed rule/script change: the existing resume/no-duplicate validation rules already encode this path; apply now: no additional rule or script change.

## PROM-T0021 profile-bound SSH/Slurm runner transport

- Status: completed as a standalone authorization/security capability slice. `chem_compute_ops.ssh_slurm_transport_profile.v1` freezes the runner profile ID, SSH target, remote root, OpenSSH executable, command allowlist, connect/command timeouts, and source profile ref before any runner lifecycle request is admitted.
- Runner behavior: `OpenSshRemoteCommandExecutor` invokes the operating-system SSH client with an argument list, `shell=False`, POSIX-quoted remote arguments, batch/no-TTY/no-forwarding restrictions, and strict host-key checking. `SshSlurmRunner` reconstructs copied profile data and rejects executor/profile drift, runner-profile substitution, paths outside the configured root, non-allowlisted commands, and submit requests that do not use `sbatch`.
- Integration boundary: the current-source `remote_cluster_profile` MCP projection emits the same frozen ops profile. The generic developer MCP remote tools remain developer entrypoints and are not product `RunnerPort` evidence. Runner and side-effect audits now point to `PROM-T0022` and `PROM-T0023` instead of stale `SYS-T####` follow-ups.
- Warning repair: safe tar extraction now uses Python's explicit `filter="data"` policy after resolved-path containment checks. The regression treats `DeprecationWarning` as an error, verifies a normal archive, and verifies that an escaping symbolic link is rejected without writing outside the destination.
- Boundary: no SSH connection, scheduler command, remote read/write, real compute, installed Chem MCP use, credential read, engine bypass, dependency adoption, claim release, or capability promotion occurred. The profile and executor are candidate implementation evidence only.
- Evidence: `TEST-0709` records the profile/transport RED-GREEN path, warning-free archive regression, `48` related runner/MCP/audit tests, required core+ops closeout coverage, focused metadata repair, Ruff, package-source Mypy, compile, structured/text/repository, and diff checks.
- Reuse: existing Chem Compute runner/authorization contracts, current-source MCP profile metadata, Python subprocess/tarfile behavior, and system OpenSSH were reused. Paramiko, AsyncSSH, AiiDA, a new scheduler framework, legacy packages, and production imports from `tools/mcp` were rejected; no dependency was added.
- Queue outcome: `PROM-T0021` completes in `INIT-0308`; `PROM-T0022` is available for local lifecycle receipt/event/artifact/evidence integration tests. Authorized idle-node execution remains `PROM-T0023`, and dependable-upstream promotion remains `PROM-T0024`.
- Process delta: slow point: the queue's temporary `claimed` state intentionally failed the repository-contract test embedded in the required full package selector; repeated work: closeout-only metadata can invalidate one otherwise complete package run; reusable automation: the focused repository-contract selector provides the exact post-closeout repair check; proposed rule/script change: keep the existing no-duplicate-validation rule and record the full-run plus focused post-metadata rerun instead of repeating 19 minutes of unaffected tests; apply now: no code or rule change needed.

## PROM-T0020 shared final input approval

- Status: completed as a standalone public-contract hard gate. `chem_compute_core.final_input_approval.v1` is the only v1 contract that can approve a VASP, Gaussian, MD, or ML input candidate as evidence-complete.
- Core behavior: `FinalInputApprovalRequest` requires a candidate ref/content SHA-256 plus typed canonical-object, coordinate, conversion, unit, topology/review, condition, reference-state, consistency, method-profile engine/digest, calibrated-reference, ResearchDecisionPackage, MethodDecision, ModelingDecision, ParameterDecisionSet, and all four passing structure-gate bindings. The method gate carries the engine family from the reconstructed `MethodProfile`. `FinalInputApprovalDecision` embeds and reconstructs the request, revalidates again when emitting a ref, derives a deterministic SHA-256 ID, and rejects missing, duplicate, wrong-type, non-passing, mismatched, copied, or nested-mutated content.
- Engine behavior: VASP, Gaussian, MD, and ML consume `core.final_input_approval.consume.v1` through package-owned thin adapters that reconstruct the candidate, recompute its canonical content SHA-256, and compare candidate-owned canonical-object, coordinate-set, method-profile, method-decision, and other exposed refs. MD hashes system+protocol together; ML retains the full frozen dataset snapshot. Same-ID content or dataset changes fail. VASP and Gaussian runner-submit preflights now require the complete core decision; a caller-created `DomainRef(ref_type="final_input_approval")` no longer satisfies admission.
- Boundary: approval is `P0` and capped at `engineering_validation`. It does not convert or repair structures, choose scientific values/defaults, materialize files, bind later VASP/Gaussian materialized bytes, issue compute authorization, dispatch a runner, mutate remote/shared state, prove scientific success, release a claim, or promote a capability. File/artifact equality remains with `PROM-T0029` and `PROM-T0033`.
- Evidence: `TEST-0708` records the core RED/GREEN contract matrix, four-engine consumption RED/GREEN including structure/method/dataset/same-ID candidate-content mutation, VASP/Gaussian naked-ref replacement and copied-decision tamper refusals, payload fixture/index coverage, required package selectors, and final static/structured/repository checks.
- Reuse: existing Chem Compute `DomainRef`, `GateResult`, structure gates, engine previews, Pydantic reconstruction, and Python JSON/SHA-256 were reused. Official Pydantic behavior confirms `model_copy` update data is not validated, so every trust boundary reconstructs model dumps. No dependency, rules engine, schema framework, legacy package, compatibility layer, or installed Chem MCP copy was added.
- Queue outcome: `PROM-T0020`, `PROM-P005`, and bounded `GAP-007` close in `INIT-0307` at `fixture_validated` / `candidate` L2 scope. `PROM-T0021` becomes available under a separate authorization/security hard gate; broader calibration, persistence, materialization, engine qualification, and scientific readiness remain gated.
- Process delta: slow point: the old VASP/Gaussian preflight accepted an unverified approval ref and required cross-package tracing to locate; repeated work: copied Pydantic decisions and naked refs recur at trust boundaries; reusable automation: the shared decision reconstruction and candidate-consumption gate now replace per-engine presence checks; proposed rule/script change: no additional process script is needed because the contract and tests enforce the rule; apply now: no.

## PROM-T0019 calibrated reference-state examples

- Status: completed as a standalone scientific-default hard gate. The package contains a positive recorded-real H2 calibration fixture from final job `41472` and a negative fixture from prior job `41300`, whose missing thermochemical conditions remain explicit blockers rather than invented defaults.
- Contract behavior: `ClaimReleasePolicy.allows_state()` now applies the existing `background_only_levels` and `engineering_only_levels` as effective eligibility ceilings. A caller cannot mark an engineering-only evidence level as `accepted_claim` or `external_release` and bypass the selected policy. Interface `IF-0012` records this v1 behavior clarification; no schema field changed.
- Final real evidence: authorization `auth.prom-t0019-gaussian-h2-thermo-20260717-v3` used current repository source, the managed B-drive Python, idle node `cn3`, partition `48cores`, 48 cores, 1GB, and a ten-minute limit. Job `41472` completed in 16 seconds with `ExitCode=0:0`; Gaussian normal termination, optimization/stationary-point markers, one `5481.1263 cm^-1` frequency, zero imaginary frequencies, and minimum/thermochemistry gates were recorded. The thermal Gibbs projection is `-1.116427 hartree` at explicit `298.15 K` and `1 atm` under method profile `gaussian.h2.hf-sto3g.opt-freq.readisotopes.v1`.
- Preserved preliminary evidence: v1 staged the input but stopped before `sbatch` on `authorized_nodes_required`, so it used no scheduler resource. V2 job `41471` completed, but its declared authorization time and first manifest self-hash were ambiguous; both are preserved and not relabeled as final acceptance. V3 used a fresh namespace, same-host authorization/preflight ordering, a parameterized source helper, and a self-reference-free 27-row manifest.
- Evidence: `TEST-0707` records initial RED `6 failed`, focused final `11 passed`, complete core `530 passed, 1 warning` in `944.48s`, policy/fixture tamper tests, 10 source-artifact bindings, 27 final manifest rows, Ruff, Mypy, compile, structured/text/queue/repository, and diff checks. Final manifest SHA-256 is `ec0757a803382f4e4483bff4ad82a435c1c121e2a7099ab4902c0fad297210d3`.
- Maturity and boundary: the reusable structure-validation capability remains `fixture_validated` / `candidate`; this single low-level H2 run does not prove transferability, production accuracy, final-input readiness, accepted science, publication readiness, claim release, or capability promotion. `PROM-T0020` owns final cross-engine input admission under a separate public-contract gate.
- Reuse: current Chem Compute contracts, validation gates, source-backed Gaussian/remote/authorization tools, official Gaussian `Freq=ReadIsotopes` semantics, installed cclib `1.8.1`, Pint `0.25.3`, Pydantic, and Python hashing/JSON were reused. No dependency, legacy framework, installed Chem MCP copy, compatibility layer, or new evidence store was added.
- Process delta: slow point: authorization/manifest audit exposed two avoidable evidence defects after v2, and the required full core suite took `944.48s`; repeated work: authorization timing and self-referential manifest checks recur in real-run closeout; reusable automation: the B-drive staging helper now consumes a separate plan, rejects future authorization times, rechecks hashes immediately before side effects, and excludes manifest/sidecar self-reference; proposed rule/script change: record same-host authorization ordering and treat unsynchronized scheduler timestamps as raw evidence; apply now: yes, added to `AGENTS.md`.

## PROM-T0018 structure scientific validation gates

- Status: completed as a standalone scientific-default hard gate. `chem_compute_core.structure_scientific_validation.v1` exports stable topology, coordinate-unit, reference-state, method-profile, and aggregate validation functions over existing core contracts.
- Behavior: copied Pydantic inputs are reconstructed before trust; topology ref/atom/bond/review mismatches fail or block; differing coordinate unit labels require one source-bound length conversion with Pint-verified dimensionality, scale, and offset; reference states require explicit source, value, compatible unit system, complete conditions, summary, consistency policy, and exact method-profile ref.
- Method-profile boundary: exact `auto/default/implicit/infer/latest/unspecified/unversioned` markers are rejected in versioned scientific fields. Canonical JSON SHA-256 is emitted as evidence, and changed content under the same `(profile_id, version)` fails. An explicit version bump is accepted without choosing the new science.
- Maturity: `capability.structure.scientific_validation_gates` is `fixture_validated` / `candidate` at `L2 contract_validated`. It may support `PROM-T0019` and `PROM-T0020` implementation/tests only; no dependable-upstream or production promotion occurred.
- Evidence: `TEST-0706` records expected module-absence RED, focused `11 passed`, related `49 passed`, required core `524 passed, 1 warning`, touched Ruff, targeted Mypy, compile, structured/text/repository, and diff checks. Interface `IF-0152` and the component/validation docs record the versioned API and limits.
- Boundary: no topology repair, charge/spin/protonation/conformer selection, reference-state creation/calibration, persistent validator or profile registry, final-input approval, provider call, store write, runner dispatch, real compute, remote mutation, claim release, scientific acceptance, or capability promotion was performed. `PROM-T0019` owns calibrated examples and `PROM-T0020` owns final-input admission.
- Process delta: slow point: required full core validation took `924.04s`; repeated work: none beyond the already-added dependency-only fast path, because this task changed production source and legitimately required the package suite; reusable automation: focused structure gate selector now runs in under two seconds; proposed rule/script change: none; apply now: no.

## PROM-T0017 structure conversion and topology dependency path

- Status: completed as a standalone dependency-adoption hard gate. The core `structure` extra now locks `pymatgen 2026.5.4`, `RDKit 2026.3.4`, `ASE 3.29.0`, and `Pint 0.25.3`; the same versions are installed in `B:\Chem_Compute\.venv-main`.
- Selected path: `pymatgen` owns periodic materials and CIF/POSCAR/VASP interoperability; RDKit owns molecular graph, bond-topology, standardization, and conformer interoperability; ASE is a non-authoritative general `Atoms`/I/O bridge; Pint performs explicit unit parsing and conversion.
- Adapter boundary: future lazy imports must keep all third-party objects inside `chem_compute_core` adapters and emit only Chem Compute contracts such as `CanonicalStructure`, `CanonicalMolecule`, `TopologyDescriptor`, `StructureUnitConversion`, `ConversionReceipt`, `TopologyReviewPacket`, and gate refs. No engine package may expose or treat a third-party object as authoritative state.
- Rejected/deferred options: GPL-2.0-only Open Babel is rejected as a core production dependency; MDAnalysis and MDTraj remain deferred to `chem_compute_md` trajectory tasks. Legacy VASP bridges and structure-provider frameworks remain behavior references only; no old package, import path, CLI, cache, state, or conversion framework was reused.
- Scientific boundary: this task does not choose charge, spin, protonation, conformation, cell/surface termination, reference state, method profile, scientific validity, final-input approval, or production readiness. `PROM-T0018` remains the separate scientific-default gate for topology, units, reference-state, and method-profile validation behavior.
- Evidence: `TEST-0705` records the lock/install/version checks, five real-library behavior and lazy-load tests, full core `513 passed, 1 warning`, and closeout checks. `LR-0054` and the PROM-T0017 OSS row record the legacy/OSS comparison.
- Process delta: slow point: the full core suite took `950.96s` for a metadata/test-only dependency gate; repeated work: optional-dependency tasks need version, behavior, lazy-load, lock, and contract checks but not unrelated remote MCP regressions; reusable automation: `test_structure_optional_dependencies.py`; proposed rule/script change: add a dependency-adoption-only focused-validation exception to the core package rules; apply now: yes.

## PROM-T0016 bounded research-decision mainline promotion

- Status: completed as a standalone capability-promotion hard gate. `PROM-T0016-001` promotes `capability.research.decision_package_to_taskgraph` from `integration_validated` / `candidate` to `promoted_internal` / `internal` only for deterministic no-side-effect compilation and source-backed admission behavior.
- Approved use: downstream structure, engine, model, integration, and preflight implementation may depend on `chem_compute_campaign.research_decision_task_graph.v1`, its complete ref/edge/hash contract, and its fail-closed TaskCenter/VASP admission rules instead of recreating handwritten execution routes.
- Not promoted: source/evidence refs as live or durable authority, caller-supplied scientific decisions, method-profile policy, persistent ResearchDecisionPackage/TaskGraph/TaskCenter services, final-input approval, authorization, runner dispatch, real compute, scientific acceptance, claim release, and production readiness.
- Evidence: the review cites `PROM-T0013` to `PROM-T0015`, `TEST-0701` to `TEST-0703`, `INIT-0300` to `INIT-0302`, final campaign `127 passed`, final ops `193 passed`, and the typed compiler/admission negative tests. `TEST-0704` records the registry/queue closeout checks.
- Gap and queue outcome: `GAP-005` is closed at this bounded compiler-mainline scope; `PROM-P004` is completed in `INIT-0303`; `PROM-P005` and dependency-gated `PROM-T0017` are available. Closing this gap does not close the separate source, structure, runner, storage, engine, report, or claim-release gaps.
- Boundary: no code changed, no provider or installed Chem MCP was called, no store was written, no real compute or remote action ran, and no scientific result or production capability was promoted.
- Process delta: slow point: promotion wording can accidentally merge pure contract reliability with data/scientific/runtime authority; repeated work: prior promotion reviews already needed bounded approved-use and blocked-use fields; reusable automation: the existing promotion-record template is sufficient; proposed rule/script change: none; apply now: no.

## PROM-T0015 evidence-bound ResearchDecisionPackage to typed TaskGraph

- Status: completed as a standalone public-contract-gated `L2_capability_slice` at `L4 integration_validated` / `candidate`; no dependable-upstream or production capability promotion was requested or granted.
- Implementation: added `chem_compute_campaign.research_decision_task_graph.v1`. Evidence-bound packages carry a canonical binding digest plus recovery/provenance refs; the public compiler returns a deterministic typed graph with source-package and graph hashes, complete decision/evidence/recovery/provenance refs on every node, and role/readiness/invalidation semantics on every edge. Only the engine task-plan node is executable.
- Admission: the low-level compiler requires a complete revalidated `CampaignSpecModel`. TaskCenter and the VASP preview bridge now require source-backed package/spec/typed-graph objects, revalidate their binding, reject handwritten requests, generic `WorkflowGraph` downgrade, copied or hash-mismatched content, non-engine executable nodes, and CampaignSpec-divergent payloads, and retain graph digests through readiness and campaign evidence metadata.
- Validation: `TEST-0703` records the expected contract RED, focused/intermediate GREEN runs, the complete-suite discovery and repair of two stale readiness fixtures, copied-request execution-boundary refusals, final campaign `127 passed`, final ops `193 passed`, and closeout static/structured/repository checks.
- Reuse decision: extended existing Chem Compute campaign graph, TaskCenter, VASP preview, and Pydantic reconstruction patterns. NetworkX, jobflow, Prefect, FireWorks, AiiDA, and a second workflow/provenance runtime remained behavior references only; no dependency, vendor code, legacy import, compatibility layer, or third-party public object was added.
- Boundary: graph hashes and local fixture refs do not create durable source/policy authority, a persisted TaskGraph or TaskCenter service, approved final inputs, execution authorization, runner dispatch, accepted science, claim release, dependable-upstream use, or capability promotion.
- Queue outcome: `PROM-T0015` completed in `INIT-0302`; `PROM-T0016` is released under its separate capability-promotion hard gate, and `GAP-005` remains open until that review records approved scope or blockers.
- Process delta: slow point: the complete campaign suite found two downstream readiness fixtures missed by narrower selectors; repeated work: public-contract fields must propagate through fixture constructors and evidence whitelists; reusable automation: existing package suites and source-binding negative tests now cover both paths; proposed rule/script change: no new framework; apply now: yes.

## PROM-T0014 explicit scientific method, modeling, and parameter decisions

- Status: completed as a standalone scientific-default-gated `L2_capability_slice` at `L4 integration_validated` / `candidate`; no dependable-upstream or production capability promotion was requested or granted.
- Readiness: candidate use of the `PROM-T0013` provenance-bound question/context/candidate/scoring chain passed. Live source resolution, policy-backed approval authority, final-input compilation, executable TaskGraph mainline expansion, real compute, claim release, and promotion remain blocked.
- Contract: added `chem_compute_campaign.scientific_decision.v1`. Method profiles and every rejected alternative must carry numeric `.vN` versions. `MethodDecisionModel`, `ModelingDecisionModel`, and `ParameterDecisionSetModel` now expose the design-required method alternatives/approval, system-model details/unresolved choices, and domain/confidence/preflight/approval/auto-upgrade boundaries.
- Explicit admission: `select_method_and_parameters` no longer chooses the first method candidate, hard-codes parameter values, fabricates method evidence, or synthesizes rule/default parameter sources. It requires caller-supplied frozen decision objects, reconstructs them through Pydantic validation, checks selected-route/profile/domain/assumption/parameter/source consistency, and preserves all forbidden-output boundaries.
- Blocking behavior: missing parameter authority must be enumerated and blocks real execution plus final-input compilation. Unresolved modeling choices and explicit scientific-approval requirements propagate to aggregate blockers. Copied or nested copied models are reconstructed both at decision admission and ResearchDecisionPackage compilation.
- TaskGraph acceptance: existing compiler tests still reject absent method/modeling/parameter refs and prove every `engine_task_plan` node cites the selected decision refs. This task did not add durable evidence/recovery refs or promote the TaskGraph mainline; those remain `PROM-T0015` work.
- Validation: `TEST-0702` records expected RED `10 failed, 38 deselected`, copied-decision compiler RED `1 failed`, focused GREEN `10 passed` and `1 passed`, decision-file `49 passed`, fixture contract `2 passed`, required campaign `111 passed`, adjacent TaskCenter `8 passed`, touched Ruff, targeted source mypy, structured/compile/repository/document checks, and diff validation. A broader test-inclusive mypy probe exposed 53 pre-existing campaign/test baseline findings; task-owned source files passed targeted mypy and no unrelated typing cleanup was included.
- Reuse decision: retained installed Pydantic 2 model validators and explicit `model_dump` -> `model_validate` reconstruction. No workflow framework, schema engine, dependency, vendor code, legacy import path, or compatibility layer was added.
- Boundary: decision records are local engineering evidence, not resolved source authority, approved scientific defaults, preflight success, final inputs, execution success, accepted science, claim release, or capability promotion.
- Queue outcome: `PROM-T0014` completed in `INIT-0301`; `PROM-T0015` is released under its separate public-contract hard gate, and `GAP-005` remains open through `PROM-T0016`.
- Process delta: slow point: downstream fixtures depended on an implicit builder and had to become explicit decision records; repeated work: copied Pydantic models had already bypassed validators in earlier provenance/recovery slices; reusable automation: versioned decision fixtures plus trust-boundary reconstruction tests; proposed rule/script change: keep the fixture-loader and model reconstruction pattern local to existing campaign tests/code instead of adding a framework; apply now: yes.

## PROM-T0013 evidence-bound research input provenance

- Status: completed as a standalone public-contract-gated `L2_capability_slice` at `L4 integration_validated` / `candidate`; no dependable-upstream or production capability promotion was requested or granted.
- Readiness: candidate use of the existing campaign research-decision chain, lit-owned source-quality gate, knowledge evidence binding, and Pydantic validators passed. Live/durable source authority, scientific method/model/parameter decisions, executable TaskGraph mainline readiness, real compute, claim release, and promotion remain blocked.
- Implementation: added `chem_compute_campaign.research_input_provenance.v1`. Research-question intake now requires caller-supplied source, operator, intake-method, and evidence refs. Context construction revalidates the question, merges source records, preserves operator/method refs, and binds the source-quality gate as evidence. Every candidate exact-binds the question/context IDs and inherits the complete ref lists.
- Score admission: scoring now requires the matching question, context, and candidate set; reconstructs copied models through Pydantic validation; rejects missing, empty, or mismatched refs; and uses only candidate `evidence_refs` as score citations instead of method/parameter/tool/capability identifiers.
- Rejection evidence: each rejected route retains its original score rationale and review reasons, then adds the selected-route rank/score comparison rather than replacing the route-specific explanation with a generic message.
- Validation: `TEST-0701` records expected RED `20 failed, 19 passed`, a separate version-record import RED, a review RED for an unverified context source, focused GREEN `40 passed`, cross-package regression `20 passed`, required campaign+knowledge `120 passed`, touched Ruff, targeted mypy, compile, structured/text checks, repository contracts, and diff validation.
- Reuse decision: extended current Chem Compute contracts with installed Pydantic `2.13.4`; W3C PROV and RO-Crate were reviewed as semantic/packaging references but not adopted because a second provenance ontology or archive model would duplicate core ownership. No dependency or legacy compatibility layer was added.
- Boundary: this task resolves reference presence and chain consistency only. It does not prove that a string ref resolves to durable authority, does not choose scientific methods or parameters, does not compile an executable TaskGraph, and does not perform any side effect.
- Process delta: slow point: copied Pydantic models can bypass validators unless trust-boundary functions reconstruct them; repeated work: the same copied-model risk appeared in persistence and durable-recovery tasks; reusable automation: shared question/context/candidate chain validators plus negative `model_copy` tests; proposed rule/script change: keep trust-boundary reconstruction in the existing module rather than add a framework; apply now: yes.

## PROM-T0012 authorization-gated durable lifecycle consumer

- Status: completed as a standalone capability-promotion-gated `L3_real_compute_or_infra` task at `L5 local_real_execution_validated` / `candidate`; dependable-upstream and production promotion were reviewed and denied.
- Operator evidence: final authorization `auth.prom-t0012-local-consumer-v3-20260716`; final run `run.prom-t0012.local-consumer-20260716-v3`; immutable root `B:\Chem_Compute\work\PROM-T0012\local-consumer-v3`. v1 preserves an event/idempotency input-refusal run; v2 preserves a pre-broker helper-generation failure. Neither is acceptance evidence.
- Readiness: candidate use of the existing lifecycle event bus, durable replay validator, recovery reconstruction, authorization tickets/receipts, `SecretRef`, and official NATS JetStream/`nats-py` passed. Production durable idempotency storage, authoritative-state reconciliation, shared TLS/HA, recovery dispatch, and promotion remain blocked.
- Implementation: added an ops-owned exact-bound durable pull consumer profile and adapter with separate consumer credentials, authorization refusal before broker connection, immutable create-or-verify consumer configuration, injected effect handler and external receipt store, canonical durable-message and publication-authorization validation, receipt readback before explicit ACK, replay deduplication, NAK retention, bounded shutdown, and rollback only for the exact consumer recorded as created by the current adapter.
- Transport boundary: ACK means only that the matching external effect receipt was persisted and read back. It never means scientific success, authoritative workflow state completion, recovery execution, claim release, or capability promotion.
- Real local evidence: source-backed v3 admitted two corrected events before broker startup, registered nine Streams, stored two messages, created one durable consumer at a time, persisted two effect receipts, NAKed and redelivered one injected handler failure, then restarted the broker and deduplicated both messages with zero additional handler effects. Four out-of-role consumer ACL probes were denied; two exact rollbacks left zero consumers. PIDs `7572` and `37936` stopped, ports `14514`/`18514` were released, password occurrences were zero, and orchestration SHA-256 is `6a0f7febd119c62e103b9889ebee4149d46bfc61225903b86344c26ef59b5f3c` with `failure_count=0`.
- Validation: `TEST-0700` records the focused consumer selector at `11 passed`, the required complete ops selector at `188 passed`, the source-backed no-broker preflight and v3 real run, and closeout static/repository checks. No installed Chem Compute MCP copy was used.
- Reuse decision: reused the current core lifecycle and authorization contracts plus the already adopted official NATS server/client. Kafka, Temporal, legacy worker loops, and a second state/runtime framework were rejected; no dependency, old import/CLI compatibility, or third-party object leakage was added.
- Remaining boundary: a production durable idempotency/effect-receipt store, authoritative TaskCenter/state reconciliation, shared TLS/HA deployment, actual authorized recovery dispatch, and operations evidence are required before this capability can be a dependable upstream.
- Queue outcome: `PROM-T0012` completed in `INIT-0299`; `PROM-P003` is complete and `PROM-T0013` is available under its separate public-contract gate but was not claimed in this task.
- Process delta: slow point: v1 reached the broker before a model-level event/idempotency mismatch was discovered, and v2 exposed a line-ending-sensitive helper transform; repeated work: real-write tasks already require fresh namespaces after preliminary failures; reusable automation: v3 runs source-backed envelope admission before broker startup and asserts transformed helper/config markers before execution; proposed rule/script change: retain model admission and generated-helper syntax/marker checks in future task-local real-run harnesses without adding a repository framework; apply now: yes, v3 used both checks before side effects.

## PROM-T0011 durable recovery reconstruction and resume-only reentry

- Status: completed as a standalone public-contract `L2_capability_slice` at `L4 integration_validated` / `candidate`; no consumer, recovery execution, authoritative-state mutation, claim release, or capability promotion occurred.
- Readiness: candidate use of `PROM-T0010` durable replay receipts/reductions and the existing core repair plus campaign orchestration contracts passed. Consumer/ACK behavior, automatic retries, runner dispatch, shared broker operation, state authority, and promotion remained blocked.
- Implementation: added `chem_compute_core.durable_recovery_reconstruction.v1` with typed failure families, versioned per-object retry policy, complete repair-verification evidence, and immutable replay/hash-bound recovery branches. Ops reconstructs retry/cancel/timeout/repair facts from validated durable events and places the result on `DurableLifecycleReplayReceipt`; campaign and the lower recovery planner both require that branch and revalidate copied models at function boundaries.
- Safety boundary: failure/cancellation history is retained. A post-failure `COMPLETED` event is `completion_observed` until retry limit, recovery proposal, one distinct authorization ref per retry, repair admission/patch/rollback/reproduce/focused/contract/restore/reentry evidence, and completion evidence are complete. Approved repair permits `resume_only`; `mainline_state_replacement_allowed` is always false.
- Regression repair: the first required suite run found two stale VASP campaign fixtures that still built ticketless `ComputeAuthorization`. The fixtures now issue current authorization tickets and bridge them into compute authorization; production refusal behavior was not relaxed.
- Validation: `TEST-0699` records RED failures for false success markers, history replacement, absent reconstruction, incomplete repair evidence, unbound reentry decisions, copied-model bypass, missing durable replay binding, reused retry/authorization refs, contradictory cancelled-resume disposition, unbound policy hashes, and replay-warning drift. Final focused recovery/replay/campaign validation passed `27`; required ops+campaign validation passed `267`; core passed `508` with one existing Python 3.14 tar extraction warning; touched Ruff and mypy passed.
- Reuse decision: reused current lifecycle reducer/event-bus, repair admission/attempt/reentry, campaign orchestration, Pydantic, and official NATS adapter. Temporal, Prefect, and custodian were behavior references only; no dependency, legacy framework, compatibility layer, consumer, or second state machine was added.
- Remaining boundary: `PROM-T0012` still owns authorization-gated consumers, ACK/idempotency, shutdown/rollback, authoritative-state reconciliation, shared broker operation, recovery actuation, and promotion review.
- Queue outcome: `PROM-T0011` completed in `INIT-0298`; `PROM-T0012` is released under its separate capability-promotion gate.
- Process delta: slow point: the first pass left a lower repair-planning path able to accept hand-built refs; repeated work: trust-boundary hash binding and copied-model revalidation already existed in prior persistence tasks; reusable automation: new tests bind replay hashes, policy versions, retry limits, repair evidence, reentry refs, completion qualification, and no-history-replacement; proposed rule/script change: no new framework, retain these tests as the shared contract boundary; apply now: yes.

## PROM-T0010 durable lifecycle replay from JetStream

- Status: completed as a standalone database/broker-write `L3_real_compute_or_infra` slice at `L5 local_real_execution_validated` / `candidate`; no dependable-upstream or production capability promotion was requested or granted.
- Operator: yangz / Codex; final authorization `auth.prom-t0010-local-replay-v6-20260716`; final run `run.prom-t0010.local-replay-20260716-v6`; audit `audit.prom-t0010.local-replay.v6`. v1-v5 authorization and execution records remain preserved as failed or superseded evidence.
- Readiness: candidate use of `PROM-T0009`'s typed lifecycle envelope/topic/profile adapter, authorization receipt and `SecretRef` contracts, and the existing projection-only `reduce_lifecycle_event_stream` passed. Consumer execution, acknowledgement, queue work, replayed side effects, authoritative-state mutation, recovery actuation, shared broker readiness, claim release, and promotion remained blocked.
- Implementation: added the replay request, per-Stream audit, invalid-message, and receipt models plus `NatsJetStreamEventBus.replay`. Security closeout requires six distinct `SecretRef` and runtime values across provisioner/publisher/replay-reader roles, restores complete content-addressed publication authorization receipts through an injected resolver after process restart, uses the reader role only for Stream info and direct gets, reuses the full create-or-verify Stream drift comparison, pre-admits stored broker bytes before reads, and validates canonical payload plus topic/object/state/order/idempotency/message-size/subject/header/sequence/authorization bindings before reduction. It never creates a consumer, ACKs, replays side effects, or writes authoritative state.
- Lifecycle coverage: the replay projection reconstructs mission, planning, execution-attempt, artifact, and evidence events for success, failure, retry, cancel, timeout, and recovery re-entry. The deliberate `attempt.failure` mismatch is emitted as a `caller_supplied_non_authoritative` comparison with `authoritative_divergence_checked=false`; it is not described as authoritative database divergence.
- Preserved preliminary evidence: v1 stopped on a helper field mismatch; v2 passed functional replay but was superseded when security review found incomplete receipt binding/config checks and publisher-backed reads; v3 completed initial writes then hit an already-stopped PID wait race; v4 proved the broker ACL refusal but its helper compared the API subject case-sensitively; v5 completed all replay behavior but incorrectly treated logged non-secret usernames as leaked passwords. Every root, log, hash, stop result, and failure JSONL remains preserved and none is final acceptance evidence.
- Real local evidence: final v6 under `B:\Chem_Compute\work\PROM-T0010\local-jetstream-v6` used NATS server `2.14.3` and `nats-py 2.15.0`, registered nine exact bounded Streams, stored 14 events and 14 content-bound authorization receipts, stopped and restarted the broker, restored every receipt into a new adapter, direct-read 9,306 payload bytes, reconstructed all required markers, denied reader event publish plus Stream create/update/delete/purge and consumer create, and ended with zero invalid messages, zero consumers, zero persisted password values, `failure_count=0`, stopped PIDs `7932`/`21256`, and released ports. Audit SHA-256 is `23ca25584f413746c45aad8613a04e59ca5b23a265a0839c3fc6c8342f9f6f69`.
- Validation: `TEST-0698` records the original RED/GREEN history, the security-boundary RED/GREEN selectors, final combined lifecycle/reducer/NATS `52 passed`, required ops `166 passed`, Ruff, targeted mypy, repository contracts, compile checks, structured/text checks, config/Compose checks, and the v6 source-backed real run. No installed Chem Compute MCP copy was used.
- Reuse decision: reused the existing lifecycle reducer and core event-bus contracts, and official NATS JetStream / `nats-py` direct-read behavior already adopted in `PROM-T0009`. No new dependency, broker, workflow engine, legacy state framework, or compatibility layer was added.
- Remaining boundary: this is an authorized local projection rebuild candidate only. It does not implement retry/cancel/recovery actuation, queue consumers, consumer idempotency or shutdown, shared TLS/HA broker operations, authoritative state persistence, scientific qualification, claim release, or capability promotion.
- Queue outcome: `PROM-T0010` completed in `INIT-0297`; `PROM-T0011` is released as available under its separate public-contract hard gate.
- Process delta: slow point: three preliminary namespaces exposed helper assumptions after real writes; repeated work: broker stop handling, case-normalized ACL evidence, and non-secret principal classification already had a successful pattern in PROM-T0009; reusable automation: the retained v6 orchestrator now records both PIDs, source hashes, role connections, receipt restoration, ACL refusals, password scanning, and final stop evidence; proposed rule/script change: inspect the latest successful same-broker validation root before creating another task-local helper; apply now: yes, v6 reused PROM-T0009 fixed audit principals and password-only leakage scanning without adding a new framework.

## PROM-T0009 durable lifecycle event bus and local JetStream

- Status: completed as a standalone queue-consumer `L3_real_compute_or_infra` slice at `L5 local_real_execution_validated` / `candidate`; no dependable-upstream or production capability promotion was requested or granted.
- Operator: yangz / Codex; final authorization: `auth.prom-t0009-local-jetstream-v9-20260716`; final run: `run.prom-t0009.local-jetstream-20260716-v9`; audit: `audit.prom-t0009.local-jetstream.v9`.
- Readiness: candidate use of the existing lifecycle envelope/topic policy, authorization tickets and receipts, four independent `SecretRef` values, and completed persistence work passed. JetStream state authority, consumers, replayed side effects, durable state reconstruction, recovery reentry, shared production broker use, claim release, and promotion remained blocked.
- Implementation: added the only versioned core lifecycle event-bus port with a complete topic registry, bounded retention and broker profiles, exact profile/registry binding, minimum P3/P4 authorization levels, content-bound authorization receipts, topic/object/state/order checks, contiguous per-object sequence admission, authoritative-state sequence anchors, and typed registration/publication receipts. The ops-owned official `nats-py` adapter deep-snapshots construction and side-effect requests, requires four pairwise-distinct runtime credential values, creates or verifies immutable Streams, compares `template_owner`, never updates/deletes/purges, verifies duplicate authorization receipts against the process journal and event content, uses NATS message-ID plus expected-last-subject-sequence concurrency control, reconciles lost acknowledgements by exact readback, and returns `OUTCOME_UNKNOWN` when a write cannot be proven.
- Production dependency: adopted `nats-py 2.15.0` and NATS server `2.14.3`; the official Windows archive matched published SHA-256 `94e338d742761272e31eab1efb1f767eac3a2e56e4c05a7933c65a73fe95a27b`. The Docker development profile is version-pinned, capacity-bounded, health-checked, and host-loopback-only.
- Preserved evidence: v1-v3 remain the original registration/profile evidence; v4 and v5 stopped after broker refusals exposed validation-script assumptions; v6 passed behavior but failed authenticated audit-shape parsing; v7 passed its full flow but was superseded after security review found request-snapshot, credential-separation, duplicate-receipt, and acknowledgement-ambiguity gaps; v8 preserved exact ACL evidence and then stopped when broker wrong-last `APIError` was misclassified as `OUTCOME_UNKNOWN`. None of v1-v8 is final acceptance evidence.
- Real local evidence: exact-profile v9 created nine bounded Streams; denied unauthenticated and both-role out-of-scope publish/subscribe/create/update/delete/purge/consumer operations; stored/read back sequences 1 and 2; verified an immediate duplicate and refused conflicting content, stale/gap/wrong-topic/missing-ticket/P0 writes; stored exactly one of two concurrent sequence-3 contenders; restored three messages after restart; reconciled a post-store lost acknowledgement for sequence 4; expired all four messages; refused unanchored sequence 5; and stored/read back sequence 5 from a content-addressed `authoritative_state` anchor. Final audit recorded one retained message, 1,534 broker bytes, zero consumers, 27 store files, 9,830 filesystem bytes, zero credential-value occurrences, released ports, and `failure_count=0`.
- Validation: `TEST-0697` records security-review RED `3 failed`, GREEN `3 passed`, final event-bus selector `35 passed`, required core+ops `660 passed, 1 warning` in `1542.14s`, touched Ruff, targeted mypy, source/config syntax checks, and the authorized current-source v9 run. The warning is the existing Python 3.14 `tar.extractall()` future-filter notice.
- Reuse decision: selected official NATS JetStream and `nats-py` behind current Chem Compute core contracts. No hand-written broker, legacy queue/runner/state framework, duplicate event model, installed Chem Compute MCP, or compatibility layer was used.
- Remaining boundary: this proves local durable transport registration, publication, restart, bounded retention, sequence re-anchoring, refusal, and ambiguous-outcome handling only. It does not start a consumer, reconstruct authoritative state, replay side effects, implement retry/cancel/timeout/reentry, qualify shared TLS/HA deployment, release claims, or promote the capability.
- Queue outcome: `PROM-T0009` completed in `INIT-0296`; `PROM-T0010` is released under a separate database/broker-write authorization gate.
- Process delta: slow point: late security review invalidated a previously passing real namespace; repeated work: preliminary real writes in this and prior persistence tasks required fresh authorization and immutable namespaces; reusable automation: deterministic acknowledgement-loss, forged-receipt, cross-credential, snapshot-mutation, exact ACL, and independent hash-audit tests now cover the boundary; proposed rule/script change: retain the existing fresh-namespace and pre-final-review rules without adding another framework; apply now: no, the current repository rule and regression suite already encode the improvement.

## PROM-T0008 trusted prior-smoke evidence backfill

- Status: completed as a standalone database/object-store-write capability slice with authorized local persistence; maturity is `L5 local_real_execution_validated` / `candidate`, with no claim release or production capability promotion.
- Operator: codex; authorization record: `auth.prom-t0008-recorded-smoke-backfill-20260715`; final run: `run.prom-t0008.recorded-smoke-backfill-20260715-v5`.
- Readiness: candidate dependency use of `PROM-T0005` ArtifactStore, `PROM-T0006` ProvenanceStore, `PROM-T0007` EvidenceStore, and the four SYS-T0079 to SYS-T0082 manifests passed only after their source authorization and execution records were hash-bound. Shared S3/MinIO, retention/recovery, signed authorization authority, new scientific compute, claim release, scientific acceptance, and promotion were not authorized.
- Implementation: added an ops-owned recorded-smoke source registry and bounded batch service. It rejects authorization before source reads; binds engine/task/run/source authorization plus manifest/authorization/execution hashes; parses the authorization record's own ID; validates VASP parser/family rejection, Gaussian parser/gate/checkpoint, MD final scheduler/backend completion, and ML metric/blocked-gate evidence; rejects promotion flags; deduplicates identical content-addressed batch objects; admits cumulative source-read/storage/object budgets; and immediately reads every source, provenance, and evidence object back.
- Trust-boundary repair: review first produced `7 failed, 15 passed` for forged write receipts and showed provenance/evidence could be written before a late shared-infrastructure check. Follow-up review reproduced false execution PASS for all four engines, caller-declared source authorization linkage, missing object-count aggregation, unparsed authorization-file IDs, unbounded source reads, evidence writes before provenance receipt/readback validation, post-admission source growth being fully read before refusal, and malformed numeric read-budget classification. Tests now cover all findings, malformed lifecycle evidence, tampered source records, path/hash drift, nested receipt/readback misbinding, shared-infrastructure mutations at all derived-object stages, bounded TOCTOU refusal, invalid-budget authorization denial, and zero-write refusal paths.
- Real local evidence: the final current-source batch under `B:\Chem_Compute\work\PROM-T0008\recorded-smoke-backfill\verified-bindings-v5` fixed and admitted 2,646,595 planned source-read bytes, consumed exactly the same bounded byte count, verified all 61 source rows, performed 63 logical artifact readbacks, and persisted 60 unique source objects plus four provenance graphs and four evidence packages. Independent filesystem audit matched all 68 content/metadata pairs, 136 files, and 2,731,957 bytes with `failure_count=0`; v1-v4 remain immutable superseded audit evidence.
- Evidence ceilings: VASP, Gaussian, and MD remain `authorized_real_compute`; ML remains `model_prediction`; all packages remain `engineering_validation` with `[pass, blocked]`, read-only projections, `claim_release_performed=false`, `capability_promotion_performed=false`, and no shared infrastructure.
- Reuse decision: reused current Chem Compute ArtifactStore, ProvenanceStore, EvidenceStore, authorization receipts, and evidence ceilings. AiiDA, RO-Crate, and BagIt remained behavior references only. Existing `PyYAML` was promoted from the development environment to an explicit ops runtime dependency for structured YAML authorization parsing; no legacy framework, duplicate CAS/store, installed Chem Compute MCP, or compatibility layer was adopted.
- Validation: `TEST-0696` records focused `37 passed`, required ops `130 passed`, Ruff/py_compile, structured registry/YAML checks, repository contracts, trusted current-source v5 execution, and the independent 68-pair store audit.
- Remaining boundary: this closes the local historical backfill task, not `GAP-003` shared-production storage. S3/MinIO, retention/deletion/recovery, durable event replay, production runner transport, product-level engine qualification, claim release, and capability promotion remain separately gated.
- Queue outcome: `PROM-T0008` completed in `INIT-0295`; `PROM-P002` is complete and `PROM-T0009` is released under its separate queue-consumer hard gate.
- Process delta: slow point: trust-boundary review followed preliminary real writes; repeated work: nested receipt identity and budget enforcement had already appeared in prior persistence tasks; reusable automation: hash-pinned source bindings, four-engine negative tests, cumulative bounded source reads, explicit invalid-budget denial, immediate derived-object readback, batch storage/object admission, and the independent store audit now preserve the boundary; proposed rule/script change: require trust-boundary mutation and TOCTOU review before final real validation for migration adapters, without adding a framework; apply now: yes, v1-v4 evidence was retained, all findings were fixed, and final source was rerun in a new v5 namespace.

## PROM-T0007 persisted evidence package and read-only projection

- Status: completed as a standalone public-contract capability slice with authorized local persistent-write validation; maturity is `L5 local_real_execution_validated` / `candidate`, with no claim release or production capability promotion.
- Operator: codex; authorization record: `auth.prom-t0007-local-evidence-store-20260715`.
- Readiness: candidate dependency use of `PROM-T0005`'s local `ArtifactStore`, `PROM-T0006`'s persisted `ProvenanceStore`, existing evidence assembly/ceiling contracts, and authorization receipt refs passed. Shared S3/MinIO, prior-smoke backfill, signed authorization authority, claim release, scientific acceptance, and promotion were not authorized.
- Implementation: added the greenfield `chem_compute_core.evidence_store.v1` document/store port, external schema, stable canonical serialization/hash/object-key helpers, typed storage/read/write receipts, and a zero-side-effect read-only projection. `chem_compute_ops.ArtifactBackedEvidenceStore` performs no direct file I/O and delegates every package byte/manifest to `ArtifactStore` while reading lineage only through `ProvenanceStore`.
- Integrity and review repairs: unauthorized writes are denied before provenance reads. A verified provenance receipt must match the requested storage ref and exactly match input/output/log/validation/authorization role refs. Review RED also proved forged nested read/write receipts, unverified lower receipts, projection ceiling/claim-release/side-effect mutations, empty reference-state refs, and content/manifest misbinding could cross the upper contract; all now fail through explicit nested revalidation and typed integrity errors.
- Real local evidence: source-backed run `run.prom-t0007.local-evidence-store-20260715-v1` persisted and securely retried a 2598-byte graph and 1830-byte evidence package under the authorized B-drive root, read both, verified exact provenance linkage, and reconstructed a `fixture` / `engineering_validation` projection. Graph/object hashes are `26423c0c2efed2653ac199983e2d3dd679fa127f206d529939dd12ba7242df8b` / `142dc35a30ad1596aa8287b721fbd202d8889167d9150350f298c5c72cd355ec`; evidence/object hashes are `c1c1843a4699fc46c448047a6e8dcfe6dfcfc9022a53375df757dd3044eb1441` / `a49ca04ba5d5296be313fd9670cc63f781230a2b637b89252ffeb5ab7e8edfa7`; integrity and secure-retry flags are true, `read_only=true`, `claim_release_performed=false`, and shared infrastructure was not touched.
- Reuse decision: reused current Chem Compute evidence, artifact, provenance, authorization, and ceiling contracts plus Python/Pydantic JSON/SHA-256 primitives. RO-Crate, BagIt, in-toto, and AiiDA were compared as packaging/manifest/attestation/provenance references; no dependency was adopted because none replaces the domain-owned authorization, evidence-level, claim-ceiling, and claim-release contracts. Legacy evidence/CAS infrastructure remains rejected duplicate core infrastructure; no legacy source or installed Chem Compute MCP copy was used.
- Validation: `TEST-0695` records the first review RED `6 failed, 27 passed`, deeper trust-boundary RED `17 failed, 34 passed`, final focused `51 passed`, related evidence/provenance/object-store `113 passed`, required core+ops `588 passed, 1 warning in 1007.27s`, Ruff/mypy/py_compile, schema/YAML/ledger/repository checks, and the authorized current-source local graph/package write/secure-retry/read evidence. The warning is the existing Python 3.14 `tar.extractall()` future-filter notice.
- Boundaries: no installed Chem Compute MCP, network, SSH/SLURM, shared database/vector/object store, S3/MinIO, queue, overwrite/delete, prior-smoke backfill, scientific compute or conclusion, claim creation/release, artifact promotion, or capability promotion occurred.
- Queue outcome: `PROM-T0007` completed in `INIT-0294`; `PROM-T0008` is released under its separate database/object-store-write hard gate. `GAP-003` remains open for prior-smoke backfill and shared production storage/retention/recovery.
- Process delta: slow point: trust-boundary review occurred after the first local smoke and found nested receipt/projection gaps; repeated work: lower-integrity receipt escalation also appeared in `PROM-T0006`; reusable automation: public receipt validators and model-copy mutation tests now encode the reusable rule; proposed rule/script change: keep explicit nested revalidation in persistence contracts and avoid a new framework; apply now: yes, repaired and fully rerun before closeout.

## PROM-T0006 persisted provenance graph and lineage round trip

- Status: completed as a standalone public-contract capability slice with authorized local persistent-write validation; maturity is `L5 local_real_execution_validated` / `candidate`, with no production capability promotion.
- Operator: codex; authorization record: `auth.prom-t0006-local-provenance-store-20260715`.
- Readiness: dependency use of `PROM-T0005`'s v1 local `ArtifactStore`, current authorization receipt refs, and existing `DomainRef`/evidence/reference-graph contracts passed for candidate integration only. Shared S3/MinIO, durable evidence packages, claim release, and production promotion were not authorized.
- Implementation: added the greenfield `chem_compute_core.provenance_store.v1` contract, canonical schema/serialization/hash/object-key helpers, typed graph/read/write/storage/result-lineage DTOs, and the authoritative `ResultPackage`. `chem_compute_ops.ArtifactBackedProvenanceStore` performs no direct file I/O and delegates all persistence to `ArtifactStore`.
- Integrity behavior: required lineage includes input, output, log, validation, authorization receipt, producing node, and evidence refs. Duplicate nodes/edges, orphaned endpoints, cycles, ambiguous edges, wrong ref roles, malformed receipt refs, noncanonical bytes, tampered objects/manifests, wrong media/role/graph identity, and profile/namespace/object-key/hash/size receipt misbinding are rejected before result-package reconstruction.
- Real local evidence: current-source run `run.prom-t0006.local-provenance-store-20260715-v1` persisted a 2596-byte canonical graph under the authorized B-drive root, securely retried it with the prior manifest hash, read it, and reconstructed `result.prom-t0006.local.001`. Graph SHA-256 is `9268cce535d08e19e37f254b192b5534cb6eaa90d314e0f9f1495ea6ede81bb9`; manifest/retry SHA-256 is `20b20e2045316694c004f12373ae566b69c7d3979e4947a626315e929cc71d8c`; all round-trip/integrity flags are true and shared infrastructure was not touched.
- Reuse decision: reused current Chem Compute contracts and Python/Pydantic serialization/hash primitives. W3C PROV, AiiDA, NetworkX, and rustworkx were compared as semantics/runtime candidates; no dependency was adopted because the bounded v1 lineage contract does not need another graph engine. Legacy provenance/CAS infrastructure remains rejected duplicate core infrastructure and no legacy source or installed Chem Compute MCP copy was used.
- Validation: `TEST-0694` records the review RED `6 failed, 3 passed`, security/schema GREEN `9 passed`, final related `62 passed`, required core+ops `537 passed, 1 warning in 885.96s`, touched Ruff/py_compile/mypy, schema/YAML/ledger/repository checks, and the authorized current-source local graph write/secure-retry/read/reconstruct evidence. The warning is the existing Python 3.14 `tar.extractall()` future-filter notice.
- Boundaries: no installed Chem Compute MCP, network, SSH/SLURM, shared database/vector/object store, S3/MinIO, queue, overwrite/delete, evidence-package persistence, claim creation/release, scientific conclusion, or capability promotion occurred.
- Queue outcome: `PROM-T0006` completed in `INIT-0293`; `PROM-T0007` is released under its own public-contract hard gate. `GAP-003` remains open for durable evidence packages, prior-smoke backfill, and shared production adapters.
- Process delta: slow point: persistence composition required rechecking identity at both provenance and artifact-store receipt boundaries; repeated work: profile/namespace/key/hash binding also appeared in `PROM-T0005`; reusable automation: focused misbinding tests now preserve this shared adapter pattern; proposed rule/script change: no new framework, keep checks in contract tests; apply now: yes, added receipt-identity validation before closeout.

## PROM-T0005 durable local artifact-store adapter

- Status: completed as a standalone database/object-store-write `L3_real_compute_or_infra` task; maturity is `L5 local_real_execution_validated` / `candidate`, with no production capability promotion.
- Operator: codex; authorization record: `auth.prom-t0005-local-artifact-store-20260713`.
- Readiness: dependency use of the current ticket and content-addressed receipt boundary remains candidate-only after `PROM-T0004`; the task was allowed to perform bounded local writes under `B:\Chem_Compute\work\PROM-T0005\artifact-store`. Shared S3/MinIO, databases, remote mutation, deletion, and production promotion were not authorized.
- Implementation: replaced the old write-only `register_file` protocol with the greenfield `chem_compute_core.artifact_store.v1` write/read port and no compatibility layer. Core owns typed profiles, namespace policy, write admission, requests/receipts, canonical persisted metadata, contract version, and missing/integrity errors. Ops owns `LocalArtifactStoreAdapter`, which installs content-addressed object and manifest files atomically, never overwrites, verifies both hashes on read, and requires the prior manifest hash for an existing-pair retry.
- Security and integrity repairs: RED proved that same-ID profile spoofing could bypass configured adapter settings, unknown manifest fields were ignored, a tampered manifest could be accepted on retry, and runtime type introspection of the old cross-module protocol raised `NameError`. The final contract binds the exact profile object, forbids extra persisted fields, validates authorization receipt refs, anchors retries to the prior manifest hash, and defines the protocol beside its DTOs while retaining the single `chem_compute_core.ArtifactStore` public export.
- Real local evidence: final current-source run `run.prom-t0005.local-artifact-store-20260713-v3` wrote 69 bytes, securely retried, and read them under the authorized B-drive root. Content SHA-256 is `ca61315a0ba41208524042411ac01b6b0f7a0cb2dc3a9ac7dedbe019f37dc71d`; manifest/retry SHA-256 is `725a34192fa23226aa40cb566d6716ea636e5efc91e8ba863c66824576970b8f`; `round_trip_equal=true`, `secure_retry_equal=true`, `integrity_verified=true`, and `shared_infrastructure_touched=false`.
- Reuse decision: reused current Chem Compute contracts and Python standard-library file/hash primitives. boto3, MinIO, s3fs, and fsspec were compared but not adopted because shared S3/MinIO is a later authorization/dependency gate. Legacy artifact/CAS infrastructure remains rejected duplicate core infrastructure; no legacy source file or installed Chem Compute MCP copy was used.
- Validation: `TEST-0693` records the initial RED, final focused `16 passed`, required final core+ops `511 passed, 1 warning in 1015.41s`, touched Ruff/py_compile and repository closeout checks, plus the authorized final source-backed smoke. The warning is the existing Python 3.14 `tar.extractall()` future-filter notice.
- Boundaries: no S3/MinIO, shared database/vector store, network, SSH/SLURM, remote mutation, overwrite/delete, persistent provenance/evidence package, signed authorization authority, artifact promotion, claim release, scientific conclusion, or capability promotion occurred.
- Queue outcome: `PROM-T0005` completed in `INIT-0292`; `PROM-T0006` is released under its separate public-contract hard gate. `GAP-003` remains open for durable provenance, evidence, backfill, and shared production adapters.
- Process delta: slow point: late review found that blind idempotent retry lacked a trusted manifest anchor and required a final full rerun; repeated work: persistent adapters need exact configured-profile binding and prior-receipt integrity anchors; reusable automation: contract-introspection, spoofed-profile, strict-manifest, blind-retry, tamper, and round-trip tests now enforce this pattern; proposed rule/script change: keep these checks in the shared port tests rather than add a new framework; apply now: yes, implemented in the v1 contract and tests.

## PROM-T0004 authorization dependable-upstream review

- Status: completed as a standalone `capability_promotion` review; dependable-upstream promotion was not granted.
- Operator: codex.
- Readiness: dependency gate passed on `PROM-T0001` side-effect inventory, `PROM-T0002` ticket enforcement, and `PROM-T0003` stable decision receipts. Allowed mode was `promotion_allowed` for evidence review only; batching stopped because the next task, `PROM-T0005`, crosses the separate database/object-store write hard gate.
- Review result: `capability.production.authorization_ticket_enforcement` and `capability.production.authorization_decision_receipts` remain `integration_validated` / `candidate`. Evidence refs are `PROM-T0001` through `PROM-T0004`, `TEST-0689` through `TEST-0692`, and `INIT-0288` through `INIT-0291`.
- Approved downstream scope: later local runner, durable evidence-package, and negative-admission work may cite the ticket enforcement and receipt refs as candidate evidence only. They are not production authorization authority, real-run approval, manual-takeover approval, scientific evidence, claim-release evidence, or proof that every CLI/API/MCP entrypoint has converged.
- Remaining blockers: process-local receipt lookup is not durable or tamper-verifiable; content-addressed receipt IDs are not signatures, trusted timestamps, or an authorization authority; real runner transport is not promoted; CLI pre-runner refusals and developer MCP file-ticket paths still do not emit the shared receipt contract; manual-takeover execution and rollback/recovery integration remain missing.
- Rollback plan: remove the `PROM-T0004` review records and revert queue/task/ledger updates in `INIT-0291`; if the underlying ticket enforcement or receipt contract must roll back, use the scoped rollback policies recorded for `PROM-T0002` and `PROM-T0003`.
- Validation: `TEST-0692` records the required registry text check and repository contract check.
- Queue outcome: `PROM-T0004` completed in `INIT-0291` as `not_promoted`; `PROM-P001` is completed as an enforcement/receipt package, `GAP-002` remains open, and `PROM-T0005` is released as the next available task under its database/object-store write hard gate.
- Process delta: slow point: promotion reviews require several registries to say the same boundary consistently; repeated work: every promotion/non-promotion needs evidence refs, downstream scope, rollback plan, and blockers; reusable automation: a future promotion-record linter could check those fields, but this is not yet repeated enough in the `PROM-T####` queue to justify new tooling; apply now: no.

## PROM-T0003 authorization decision receipts

- Status: completed as a standalone public-contract `L2_capability_slice`; `PROM-T0004` is released under its separate capability-promotion hard gate.
- Operator: codex.
- Readiness: the dependency gate passed on `PROM-T0002` ticket enforcement, the existing core ticket validator, and the shared runner contracts. The closure gate required deterministic citeable receipts for approval, ordinary refusal, expiration, wrong scope, over-budget, and manual-takeover decisions, plus no-op/local-fake/SSH-Slurm result linkage. Allowed mode was `implementation_allowed`; no real side effect or capability promotion was authorized.
- Implementation: `AuthorizationEvidenceReceiptModel` is now the versioned `chem_compute_core.authorization_receipt.v1` public contract. It records the evaluated context, receipt kind, gate result, blockers, authoritative refs, evidence refs, UTC decision time, and SHA-256 content address; `receipt_id` is derived from the full canonical payload and `.ref()` returns an `authorization_receipt` `DomainRef`. `evaluate_authorization_ticket_for_side_effect` returns the gate and aligned receipt from one evaluation, while `build_compute_authorization_evidence_receipt` records concrete runner decisions without rerunning a different validator.
- Runner linkage: issued tickets now project approval-decision ref and side-effect level into `ComputeAuthorization`. No-op admission, `LocalFakeRunner`, and `SshSlurmRunner` create approval or refusal receipts before handle creation, local mutation, or injected transport calls; submit, poll, log, collect, and cancel results carry receipt refs. A core-owned process-local journal provides defensive-copy lookup for those refs, no-op provenance/compute-run records cite the decision receipt, and campaign dry-run CLI/local evidence projections expose the full receipt and bind its ref into evidence context.
- Failure repair: RED tests proved different refusal reasons collided under the old ticket/action/status ID, runner responses had no receipt refs, resource-budget denial could still emit an approval receipt, and naive expiration timestamps raised offset-naive/offset-aware comparison errors. The implementation now hashes the full decision payload, combines no-op authorization/resource admission before classifying the receipt, and normalizes expiration comparison to UTC.
- Public contract record: `ComputeAuthorization`, runner response DTOs, core exports, `schemas/compute_authorization.schema.json`, `INTERFACE_REGISTRY`, and the side-effect audit were updated together. The audit records that CLI pre-runner refusal payloads and the developer MCP's separate file-ticket shape remain explicit `PROM-T0004` promotion blockers rather than claiming silent compatibility.
- Reuse decision: reused current Chem Compute Pydantic DTOs, `GateResult`, `DomainRef`, ticket validator, `RunnerPort`, and runner adapters. Pydantic 2.13.4, OPA decision logs, CloudEvents, and OpenTelemetry log semantics were compared; no new dependency was adopted because the receipt is a Chem Compute domain-authoritative contract and Python's standard SHA-256/canonical JSON path is sufficient.
- Validation: `TEST-0691` records all RED/GREEN selectors, the required complete core+ops run (`499 passed, 1 warning in 2364.63s`), and the downstream campaign/run-CLI regression repair (`10 failed, 17 passed` -> `1 failed, 26 passed` -> `27 passed`). The warning is the existing Python 3.14 `tar.extractall()` future-filter notice.
- Boundaries: no persistent or signed authorization service, durable receipt store, real transport qualification, remote compute, queue consumption, shared database/object-store/vector-store write, manual-takeover execution path, claim release, scientific success, or capability promotion occurred.
- Queue outcome: `PROM-T0003` completed in `INIT-0290`; `PROM-T0004` is the only available task and must decide promotion from evidence plus the recorded CLI/MCP and persistence blockers.
- Process delta: slow point: the required selector spends most of its time in source-MCP subprocess integration tests; repeated work: each runner previously converted authorization failures independently without a shared receipt identity; reusable automation: the core receipt builder and process-local journal now centralize hashing, refs, and lookup; proposed rule/script change: keep the shared contract and avoid a new test-runner framework until another batch proves the subprocess cost is fixable without weakening coverage; apply now: yes for shared receipt reuse, no for new tooling.

## PROM-T0002 authorization ticket enforcement

- Status: completed as a standalone authorization/security `L2_capability_slice`; `PROM-T0003` is released under its separate public-contract hard gate.
- Operator: codex.
- Readiness: the dependency gate passed on the existing authorization-ticket validator and `PROM-T0001` side-effect inventory. The closure gate required denial before any runner handle, local lifecycle mutation, or injected SSH/Slurm transport call. Allowed mode was `implementation_allowed`; no real side effect was authorized for this task and capability promotion remained blocked.
- Implementation: `ComputeAuthorization` now carries the issued ticket ref, allowed actions, and target environment projected by the core ticket bridge. The run CLI rejects id-only authorization, validates an `AuthorizationTicketModel` file against action, local target, runner profile, command, and zero-resource fake-runner scope, and only then builds the runner authorization. Campaign CLI dry-run now creates its default local no-op authorization through the same issued-ticket bridge. `NoOpRunner`, `LocalFakeRunner`, and `SshSlurmRunner` reject missing ticket projections, wrong actions, wrong targets, expired tickets, wrong profiles, and disallowed commands before handle creation or transport calls. Canonical Gaussian remote submit now returns a local authorization blocker before remote preflight, queue inspection, node selection, or module probing, while local read-only fixture preflight remains available. Local and remote command allowlists match complete command templates rather than unordered tokens.
- Contract record: the machine-readable `ComputeAuthorization` JSON Schema and interface registry now record the three ticket-projection fields and the v1 runner/CLI enforcement behavior. No compatibility bridge to legacy VASP/Gaussian/MD tools was added.
- Negative boundaries: id-only CLI authorization and caller-built non-ticketed runner DTOs are denied; `RecordingRemoteExecutor` receives no call on denial; canonical Gaussian remote submit reports `remote_mutation_performed=false` without starting remote preflight when authorization is absent; queue replay remains P0 with `side_effects_replayed=false` and `queue_publish` forbidden; S3/Qdrant shared writes remain denied without a ticket and report no shared infrastructure touched; unapproved `manual_takeover` is rejected by the ticket validator. No real compute, remote mutation, queue consumer, database/object-store/vector-store write, manual takeover, authorization receipt contract, claim release, or capability promotion occurred.
- Reuse decision: reused the existing Chem Compute ticket model, validator, bridge, runner port, fake runner, and SSH/Slurm adapter. OPA, Casbin, Oso, and Cedar were considered but not adopted because this task needed enforcement of an existing narrow contract rather than a new policy engine; no dependency or external code was added.
- Validation repair: the required cross-package run exposed source-MCP regressions instead of accepting them as historical debt. Packmol now resolves the package-owned native binary and reads its input through a file handle; canonical Structure fixtures request source snapshots explicitly; VASP preflight/acceptance fixtures carry complete evidence-chain summaries; the preflight MCP schema shares the canonical-submit evidence fields under `vasp-preflight-evidence-chain.v1`; empty `CONTCAR` falls back to `POSCAR` while parent/interface relax remains non-blocking `REVIEW`.
- Validation: RED/GREEN evidence and final closeout commands are recorded in `TEST-0690`. The required cross-package selector finished `516 passed, 1 warning`; the warning is the existing Python 3.14 `tar.extractall()` future-filter notice.
- Queue outcome: `PROM-T0002` completed in `INIT-0289`; `PROM-T0003` is the only available task.
- Process delta: slow point: the required broad selector exposed stale source-MCP schemas and fixtures only after a long run; repeated work: authorization fields and VASP submit evidence fields had parallel model/schema/test definitions; reusable automation: the foundation contract test locks ticket projections to the checked-in schema, while shared `vasp_submit_chain_schema_properties()` and `vasp_submit_preflight_refs()` remove the repeated VASP definitions; proposed rule/script change: keep these shared helpers rather than add a new framework; apply now: yes.

## PROM-T0001 production side-effect entrypoint inventory

- Status: completed after refreshing the structured production side-effect entrypoint audit and releasing `PROM-T0002` as the next gated task.
- Operator: codex.
- Readiness note: this task is audit-only with hard gate `none`; it is allowed to update inventory code, tests, queue state, and ledgers. The next task, `PROM-T0002`, changes authorization/security behavior and is split as a separate hard-gated task.
- Summary: `_side_effect_entrypoint_audit.py` now carries production-promotion fields for every known CLI, runner, queue, storage, compute, remote, authorization, developer-tooling, and MCP side-effect family. Each record includes source refs, side-effect level, current gate status, current gate strength, missing production blocker, next `PROM-T####` boundary, and exact next code/test files. The audit also adds the `chem-compute run submit/observe/logs/collect/cancel` local fake-runner lifecycle path that was absent from the old `SYS-T0009` inventory.
- Source anchors: `docs/execution/PRODUCTION_GAP_LEDGER.md:GAP-002`; `docs/14_REAL_COMPUTE_AUTHORIZATION.md`; `docs/03_CODEX_EXECUTION_PROTOCOL.md`; `03_执行与数据/03_审批_门禁_权限_人工接管.md`; `03_执行与数据/06_授权票据_审批记录_副作用字段规范.md`; `07_附录/08_授权与副作用票据模板.md`.
- Scope boundary: no real compute, remote mutation, queue consumer, database/object-store/vector-store write, model download/training, authorization behavior change, public receipt contract change, claim release, final success, or capability promotion.
- Validation: `TEST-0689` records the focused audit selector, Ruff, py_compile, structured queue check, text checks, repository contracts, and diff check.
- Process delta: slow point: old `SYS-T####` audit metadata remained useful but stale for the new `PROM-T####` queue; repeated work: side-effect tasks need the same source/gate/blocker/files/tests matrix; reusable automation: future queue generation could seed audit follow-up task refs from `AGENT_PRODUCTION_PROMOTION_QUEUE.json`; proposed rule/script change: defer until after `PROM-T0002`, because enforcement may reshape the matrix; apply now: no.

## TASK-0113 MCP side-effect authorization hardening batch

- Status: completed after focused VASP/Gaussian MCP validation and installed-router smoke
- Operator: assistant
- Readiness note: after VASP and Gaussian submit/readiness gates were tightened, a remaining direct risk was that helper tools could still write local files, execute remote file utilities, generate remote POTCARs, or plan scheduler rehome operations without a consistent authorization blocker.
- Summary: VASP restart preparation now blocks local and remote `write=true` calls without authorization before applying POSCAR/INCAR edits or remote restart scripts. VASP POTCAR generation now blocks local and remote `write=true` without authorization and no longer reads POTCAR content before the authorization gate. Gaussian checkpoint utilities now block remote write-producing calls such as `formchk` before remote execution when no authorization is supplied. Gaussian pending-job rehome now blocks non-dry-run rehome plans without authorization.
- Selected reuse path: reused existing MCP authorization helpers, VASP submit authorization shape, Gaussian remote authorization ticket validation, and current MCP router/install workflow. No new dependency, persistent authorization store, legacy import, final input approval, or scheduler implementation was added.
- Scope boundary: no real SSH/SLURM, no VASP or Gaussian execution, no remote mutation, no persistent artifact store, no final input approval, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED first showed VASP restart/POTCAR helpers returned `applied`/`written` and Gaussian remote file/rehome helpers returned `completed`/`planned` without authorization. GREEN focused tests passed for VASP local/remote restart write blockers, VASP local/remote POTCAR write blockers, Gaussian remote file write blocker, Gaussian authorized file-write fixture, Gaussian rehome blocker, and adjacent submit/smoke authorization regressions. Ruff, MCP compileall, repository contracts, diff check, MCP installer sync, and installed-router VASP/Gaussian side-effect blocker smoke passed.
- Process delta: slow point: installed router smoke still needs a temporary Python import script for direct `chem_compute_call_tool` calls; repeated work: MCP batches repeatedly verify installed source sync plus route-level target tool calls; reusable automation: a small checked-in router smoke helper would reduce quoting and return-layer mistakes; proposed rule/script change: defer until after the next MCP runtime batch so the helper covers more than VASP/Gaussian blockers; apply now: no.

## PROCESS-20260707-TEXT-HYGIENE-GATE text hygiene gate hardening

- Status: completed as process-only workflow hardening after final closeout validation recorded in `TEST-0496`
- Operator: assistant
- Readiness note: startup context at HEAD `f85c8bb` showed no current task row, healthy design index, code graph content checked with no indexed-file changes while metadata lagged HEAD, and fresh Serena state. Current dirty state was limited to execution tooling, so this round selected workflow hardening rather than a new VASP mainline capability slice.
- Summary: Tightened text hygiene and closeout checks so changed non-Windows text files with CRLF line endings, documentation files containing accidental literal newline escape text, and `git diff --check` line-ending normalization warnings now fail the local gate instead of being summarized as pass-with-warning.
- Selected reuse path: reused existing `tools\check_text_files.py`, `tools\closeout_check.py`, the focused pytest runner, repository contracts, code-review-graph change analysis, Serena project context, and official Git `diff --check` documentation; no new dependency, product runtime import, external code copy, remote command, or design document was added.
- Scope boundary: process-only developer tooling; no product behavior, scientific default, public runtime contract, compute authorization, VASP final-input approval, filesystem materialization, run-directory creation, POTCAR rendering, runner dispatch, artifact/provenance/evidence store write, claim release, capability promotion, file deletion, or cleanup mutation.
- Validation: focused execution-tooling tests passed with 7 tests, including a RED/GREEN repair for Markdown inline code spans that start with `n`; touched-file Ruff passed; changed-file and full-repository text hygiene passed after normalizing the remaining historical CRLF working-tree files to the repository LF policy; read-only closeout passed repository contracts and `git diff --check`; targeted `pre-commit --files` passed after Ruff formatting.
- Cleanup status: no deletion performed; no run directory created; no remote or cluster task submitted; local `work\.uv-cache`, `work\tmp`, and `work\pytest-target` were reused/created as local validation support and no cleanup was required.
- Process delta: slow point: line-ending warnings were repeatedly recorded as non-blocking during closeout; repeated work: accidental CRLF had to be re-explained in multiple validation records; reusable automation: stricter text and closeout checks now block new occurrences while preserving valid Markdown inline code; proposed rule/script change: no further rule change after full-repository text hygiene passed under the existing `.gitattributes` LF policy; apply now: no.

## TASK-0094 VASP final input materialization preflight campaign observability

- Status: completed after final closeout validation recorded in `TEST-0492`
- Operator: assistant
- Readiness note: startup context at HEAD `ac75565` showed a clean repo, current task/capability registries, healthy design index, code graph content check with metadata lag but no indexed-file changes, and fresh Serena state; the mainline gap was that the VASP final-input/materialization preflight package from `TASK-0093` was not yet visible in campaign dry-run receipts, evidence metadata, local evidence context, or CLI payloads.
- Summary: Bound `build_vasp_final_input_materialization_preflight` into campaign dry-run derivation when `vasp_materialization_authorization` and a resolved VASP preview are supplied. Campaign now carries the resulting `vasp_final_input_materialization_preflight` through the receipt, evidence metadata, local evidence package context, and CLI JSON while continuing to expose the nested `vasp_materialization_authorization_preview` path.
- Selected reuse path: reused current Chem Compute `build_vasp_final_input_materialization_preflight`, VASP preview/bundle/readiness/authorization-preview contracts, `ComputeAuthorization`, existing campaign dry-run evidence/local-evidence/CLI serializers, focused pytest runner, and previous official VASP/pymatgen/ASE/custodian reference checks; rejected new dependencies, final VASP input rendering, filesystem materialization, POTCAR rendering, and runner dispatch.
- Scope boundary: no real compute, remote command, filesystem input write, run-directory creation, final input approval, POTCAR selection/content rendering, runner admission/dispatch, artifact/provenance store write, evidence-ledger write from production code, accepted claim, scientific conclusion, final success, or capability promotion.
- Validation: RED failed as expected because `CampaignDryRunReceipt` and CLI payloads did not expose `vasp_final_input_materialization_preflight`. GREEN focused preflight derivation tests passed, affected campaign dry-run/CLI tests passed with 20 tests, campaign package passed with 63 tests, VASP input-preview tests passed with 16 tests, touched-file Ruff passed, repository contracts verified, `git diff --check` passed with known line-ending warnings only, and TASK-0094 fast-start closeout reported OSS gate pass with no closeout blocker.
- Cleanup status: no deletion performed; no run directory created; no remote or cluster task submitted; existing `work\pytest-target` was reused for focused pytest only and no cleanup was required.
- Process delta: slow point: final-input-adjacent slices still require several synchronized registry updates; repeated work: preview -> bundle -> readiness -> authorization -> preflight setup now appears in VASP and campaign tests; reusable automation: the closeout ledger generator helps only with small fragments and still cannot update capability/component/interface/risk rows; proposed rule/script change: consider extending closeout tooling after one more repeated VASP observability slice; apply now: no.
## TASK-0093 VASP final input materialization preflight package

- Status: completed after final closeout validation recorded in `TEST-0490`
- Operator: assistant
- Readiness note: startup context at HEAD `c315e32` showed a clean repo, current task/capability registries, healthy design index, code graph content check with metadata lag but no indexed-file changes, and fresh Serena state; the mainline gap was that the VASP preview bundle, materialization readiness, and materialization authorization preview still had to be inspected as separate objects before a future final-input compiler boundary.
- Summary: Added `VaspFinalInputMaterializationPreflight` and `build_vasp_final_input_materialization_preflight` to `chem_compute_vasp`. The builder composes an existing `VaspInputPreviewReceipt`, target preview workdir, and materialization `ComputeAuthorization` through existing no-write preview-bundle, readiness, and authorization-preview helpers, then packages consistent refs, gate results, manifest, blockers, and next actions for the future final-input/materialization handoff.
- Selected reuse path: reused current Chem Compute `build_vasp_preview_materialized_input_bundle`, `evaluate_vasp_input_materialization_readiness`, `preview_vasp_input_materialization_authorization`, `VaspInputMaterializationReadiness`, `VaspInputMaterializationAuthorizationPreview`, `ComputeAuthorization`, `GateResult`, package export patterns, adsorption fixture, and the focused pytest runner; treated official VASP input docs plus pymatgen/ASE/custodian VASP input writers as references/future dependency candidates; rejected new dependencies, final VASP input generation, filesystem materialization, POTCAR rendering, and runner dispatch.
- Scope boundary: no real compute, remote command, filesystem input write, run-directory creation, final input approval, POTCAR selection/content rendering, runner admission/dispatch, artifact/provenance store write, evidence-ledger write from production code, accepted claim, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed as expected because `VaspFinalInputMaterializationPreflight` and `build_vasp_final_input_materialization_preflight` did not exist. GREEN focused preflight test passed with 1 test, VASP input-preview file passed with 16 tests, VASP package passed with 25 tests, affected campaign dry-run/CLI tests passed with 18 tests, and touched-file Ruff passed.
- Cleanup status: no deletion performed; no run directory created; no remote or cluster task submitted; existing `work\pytest-target` was reused for focused pytest only and no cleanup was required.
- Process delta: slow point: final-input-adjacent VASP slices still require manual ledger updates and repeated no-write boundary assertions; repeated work: preview -> bundle -> readiness -> authorization -> preflight setup now appears in VASP tests; reusable automation: a shared VASP preflight fixture helper may become worthwhile if the next final-input compiler slice repeats the same chain; proposed rule/script change: defer until that next slice; apply now: no.

## TASK-0092 VASP materialization authorization derivation in campaign dry-run

- Status: completed after final closeout validation recorded in `TEST-0492`
- Operator: assistant
- Readiness note: startup context at HEAD `f8db431` showed a clean repo, current design index, usable code graph with metadata lag but no indexed-file changes, fresh Serena cache, and `capability.campaign.dry_run_orchestration` one edge behind because callers still had to manually stitch VASP preview -> bundle -> readiness -> materialization authorization preview outside campaign dry-run.
- Summary: Added optional `vasp_materialization_authorization` input to campaign dry-run and CLI helper. When a VASP preview or readiness-gated preview is present, campaign now reuses the existing VASP no-write preview-bundle, materialization-readiness, and materialization-authorization helpers to derive the bounded authorization preview and expose it through receipt, evidence metadata, local evidence context, and CLI JSON.
- Selected reuse path: reused current Chem Compute `build_vasp_preview_materialized_input_bundle`, `evaluate_vasp_input_materialization_readiness`, `preview_vasp_input_materialization_authorization`, `ComputeAuthorization`, campaign dry-run evidence/local-evidence serializers, and focused pytest runner; treated official VASP input docs plus pymatgen/ASE/custodian as references/future dependency candidates; rejected new dependencies because this slice only composes existing no-write DTOs and does not generate, approve, or materialize final VASP inputs.
- Scope boundary: no real compute, remote command, filesystem input write, run-directory creation, final input approval, POTCAR selection/content rendering, runner admission/dispatch, artifact/provenance store write, evidence-ledger write from production code, accepted claim, scientific conclusion, final success, or capability promotion.
- Validation: RED failed as expected because `CampaignDryRunSpec` and `build_campaign_dry_run_cli_payload` did not accept `vasp_materialization_authorization`; the ambiguity and missing-preview RED tests also failed at the same missing production API. GREEN focused derivation tests passed with 2 tests, boundary tests passed with 2 tests, affected dry-run/CLI files passed with 18 tests, campaign package passed with 61 tests, VASP input-preview tests passed with 15 tests, and touched-file Ruff passed after import-order repair.
- Cleanup status: no deletion performed; no run directory created; no remote or cluster task submitted; existing `work\pytest-target` was reused for focused pytest only and no cleanup was required.
- Process delta: slow point: VASP materialization-adjacent slices still repeat fixture helper setup and manual ledger synchronization; repeated work: preview -> bundle -> readiness -> authorization now appears in VASP and campaign tests; reusable automation: a shared test helper may become worthwhile when the next final-input gate repeats it; proposed rule/script change: defer until the pattern repeats again outside this small slice; apply now: no.

## TASK-0091 VASP materialization authorization preview dry-run observability

- Status: completed after final closeout validation recorded in `TEST-0485`
- Operator: assistant
- Readiness note: startup context at HEAD `77aae00` showed the latest VASP materialization authorization preview existed in `chem_compute_vasp`, while `TASK_REGISTRY.md` and `CAPABILITY_REGISTRY.md` still left campaign dry-run/CLI observability one edge behind the current ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> MaterializedInputBundle preview -> materialization readiness -> authorization preview path.
- Summary: Added optional `vasp_materialization_authorization_preview` binding to campaign dry-run spec/receipt, evidence metadata, local evidence context refs/metadata, and CLI payloads. The binding carries an externally supplied VASP authorization preview into the observable dry-run path while keeping final-input and POTCAR gates blocked and preserving no-write/no-run-directory/no-dispatch boundaries.
- Selected reuse path: reused current Chem Compute `VaspInputMaterializationAuthorizationPreview`, `VaspInputMaterializationReadiness`, `MaterializedInputBundle`, `GateResult`, `EvidenceRecord.metadata`, `DryRunEvidencePacket.context_metadata`, campaign VASP preview/bundle serializer patterns, and the focused pytest runner; treated official VASP input docs plus pymatgen/ASE/custodian VASP input writers as references/future dependency candidates; rejected new dependencies, final VASP input generation, filesystem materialization, POTCAR rendering, and runner dispatch.
- Scope boundary: no real compute, remote command, filesystem input write, run-directory creation, final input approval, POTCAR selection/content rendering, runner admission/dispatch, artifact/provenance store write, evidence-ledger write from production code, accepted claim, scientific conclusion, final success, or capability promotion.
- Validation: startup context first failed under default `uv run` cache/temp routing with a Windows PE resource access-denied error while installing `coverage`, then passed after setting `UV_CACHE_DIR` and `TMP/TEMP` to the Codex work directory; RED first failed as expected because `CampaignDryRunSpec` and `build_campaign_dry_run_cli_payload` did not accept `vasp_materialization_authorization_preview`; GREEN focused tests passed with 2 tests; affected dry-run/CLI tests passed with 14 tests; campaign package passed with 57 tests; VASP input-preview tests passed with 15 tests; Ruff initially reported `B009` on a fallback gate serializer and passed after a small style repair; final closeout is recorded in `TEST-0485`, and startup environment recovery is recorded in `TEST-0486`.
- Cleanup status: no deletion performed; no run directory created; no remote or cluster task submitted; existing `work\pytest-target` was reused for focused pytest only and no cleanup was required.
- Process delta: slow point: final-input-adjacent observability slices repeat the same VASP preview -> bundle -> readiness -> authorization fixture setup in tests; repeated work: this pattern now appears in both VASP package and campaign observability tests; reusable automation: a shared fixture helper may be useful if the next slice repeats it again; proposed rule/script change: defer until another final-input gate repeats the pattern to avoid adding test abstraction too early; apply now: no.

## PROCESS-20260707-CLOSEOUT-TOOLS execution tooling hardening

- Status: completed as process-only workflow hardening
- Operator: assistant
- Readiness note: user requested four workflow optimizations after the focused pytest runner landed: ledger fragment generator, closeout aggregation, code graph metadata-lag noise reduction, and CRLF/LF warning noise reduction. This is process/tooling work only; it does not open a product capability task, change capability maturity, or alter scientific behavior.
- Summary: Replaced the placeholder ledger helper with a review-only fragment generator for `TASK_LOG`, `PR_LEDGER`, and `TEST_EVIDENCE`; added a read-only closeout aggregation command that runs git status, diff whitespace checks, repository contracts, and startup context; classified CRLF/LF line-ending warnings separately from real whitespace failures; and summarized the common code-graph metadata-lag case as non-blocking when incremental graph content checks found no indexed-file changes.
- Selected reuse path: extended existing `tools\update_execution_ledger.py`, reused `tools\start_task_context.py`, `tools\verify_repo_contracts.py`, the focused pytest runner, Python `argparse`/`subprocess` official behavior, and Git `diff --check` semantics; no new dependency, product runtime import, MCP wrapper change, remote command, or design document was added.
- Scope boundary: no product behavior, scientific default, public runtime contract, compute authorization, VASP final-input approval, filesystem materialization, run-directory creation, POTCAR rendering, runner dispatch, remote command, scheduler action, artifact/provenance/evidence store write, claim release, capability promotion, file deletion, or cleanup mutation.
- Validation: RED first failed because `build_ledger_fragments` and `tools\closeout_check.py` did not exist; focused execution-tooling tests then passed with 4 tests; affected core tooling tests passed with 28 tests through `tools\run_focused_tests.py`; the ledger generator smoke emitted draft snippets without editing files; closeout JSON smoke passed and produced a non-blocking code-graph metadata-lag summary; Ruff, repository contracts, and `git diff --check` passed. Details are recorded in `TEST-0481` through `TEST-0483`.
- Cleanup status: no deletion performed; no run directory created; no remote or cluster task submitted; existing `work\pytest-target` was reused for pytest only and no cleanup was required.
- Process delta: slow point: closeout still required manually stitching git status, diff warnings, repository contracts, startup context, code graph interpretation, and ledger rows; repeated work: ledger rows, code graph metadata lag, and CRLF/LF warnings were repeatedly re-explained by hand; reusable automation: `tools\update_execution_ledger.py` now emits reviewable fragments and `tools\closeout_check.py` summarizes closeout state; proposed rule/script change: use these tools for process closeout before manual ledger edits, while keeping human review responsible for claims; apply now: yes.

## PROCESS-20260707 focused pytest runner hardening

- Status: completed as process-only workflow hardening
- Operator: assistant
- Readiness note: startup context at HEAD `af1d5d2` showed a clean workspace, no active task row, current design/code indexes usable, and repeated validation history pointed to process hardening rather than a new product capability slice. This process-only change does not consume a new VASP capability task ID and does not change capability maturity.
- Summary: Added a repository-local focused pytest runner that defaults to the managed B-drive Python, reuses `work\pytest-target` as the local pytest fallback, prepends every package `src` directory to `PYTHONPATH`, prints the exact test plan before execution, supports dry-run inspection, and can install missing pytest into the fallback target when explicitly needed.
- Selected reuse path: reused current repository tooling layout, the managed B-drive Python convention, existing `work\pytest-target` fallback practice, existing package `src` layout, and official pytest/pip documentation for pytest invocation and `pip install --target`; no new dependency, workflow framework, product runtime import, or design document was added.
- Scope boundary: no product behavior, scientific default, public runtime contract, compute authorization, VASP final-input approval, filesystem materialization, run-directory creation, POTCAR rendering, runner dispatch, remote command, scheduler action, artifact/provenance/evidence store write, claim release, capability promotion, file deletion, or cleanup mutation.
- Validation: direct B-drive pytest reproduced `No module named pytest`; fallback RED failed as expected because `tools\run_focused_tests.py` did not exist; focused runner tests then passed with 4 tests; the new runner dry-run printed Python, fallback dependency target, selectors, command, and package source paths; the runner executed its own test file successfully; affected core tooling tests passed with 24 tests; Ruff import/style repair was applied and final Ruff plus repository contracts passed. Details are recorded in `TEST-0478` and `TEST-0479`.
- Cleanup status: no deletion performed; no run directory created; no remote or cluster task submitted; existing `work\pytest-target` was reused and no cleanup was required.
- Process delta: slow point: repeated validation was spending time on manual B-drive Python, local pytest target, and package `PYTHONPATH` construction; repeated work: this fallback appeared across multiple VASP/campaign/core closeouts; reusable automation: `tools\run_focused_tests.py` now makes that path a one-command, auditable flow; proposed rule/script change: use the focused runner for narrow local pytest validation before falling back to ad hoc PowerShell path construction; apply now: yes.

## TASK-0090 VASP input materialization authorization preview

- Status: completed after final closeout validation recorded in `TEST-0477`
- Operator: assistant
- Readiness note: startup context at HEAD `7d757b0` selected a mainline VASP capability slice because TASK-0089 exposed materialization blockers, but the next authorization boundary was not yet represented as a VASP-owned machine-readable preview.
- Summary: Added `VaspInputMaterializationAuthorizationPreview` and `preview_vasp_input_materialization_authorization`, exported them from `chem_compute_vasp`, and covered them with RED/GREEN tests proving existing readiness plus core `ComputeAuthorization` produces final-input, POTCAR-policy, and filesystem-authorization gates while keeping `materialization_permitted=false`.
- Selected reuse path: reused current Chem Compute `VaspInputMaterializationReadiness`, `MaterializedInputFile`, `ComputeAuthorization`, `GateResult`, `GateStatus`, `Severity`, no-op runner command-authorization semantics, package export patterns, and adsorption fixture; treated official VASP input/POTCAR docs plus pymatgen/ASE VASP input writers as references/future dependency candidates; rejected new dependencies, final VASP input generation, filesystem materialization, POTCAR rendering, and runner dispatch.
- Scope boundary: no real compute, remote command, filesystem input write, run-directory creation, final input approval, POTCAR selection/content rendering, runner admission/dispatch, artifact/provenance store write, evidence-ledger write, accepted claim, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed for missing `VaspInputMaterializationAuthorizationPreview`; focused input-preview tests passed with 15 tests, VASP package tests passed with 24 tests, affected campaign dry-run/CLI tests passed with 12 tests, touched-file Ruff passed via `uvx --from ruff`, and final closeout commands are recorded in `TEST-0477`.
- Process delta: slow point: VASP final-input-adjacent slices repeatedly need the same no-write/no-POTCAR/no-dispatch assertions; repeated work: constructing fixture preview bundle -> readiness chain in tests; reusable automation: a small test helper could reduce duplication if one more final-input gate repeats the pattern; proposed rule/script change: defer until the repetition crosses another task; apply now: no.

## TASK-0089 VASP input materialization readiness gate

- Status: completed after final closeout validation recorded in `TEST-0475`
- Operator: assistant
- Readiness note: startup context at HEAD `47e0ac7` selected a mainline VASP capability slice because preview bundles were inspectable, but the next final-input materialization blockers were not yet available as a VASP-owned machine-readable gate.
- Summary: Added `VaspInputMaterializationReadiness` and `evaluate_vasp_input_materialization_readiness`, exported them from `chem_compute_vasp`, and covered them with RED/GREEN tests proving an existing no-write `MaterializedInputBundle` preview reports `materialization_permitted=false`, preserves an uncreated workdir, lists final-approval/POTCAR/filesystem-authorization blockers, and rejects write-capable manifests.
- Selected reuse path: reused current Chem Compute `VaspInputPreviewReceipt`, `MaterializedInputFile`, `MaterializedInputBundle`, preview-bundle helper, package export patterns, and adsorption fixture; treated official VASP POTCAR/input-file docs plus pymatgen/ASE VASP input writers as references/future dependency candidates; rejected new dependencies, final VASP input generation, filesystem materialization, and POTCAR rendering for this no-write readiness slice.
- Scope boundary: no real compute, remote command, filesystem input write, run-directory creation, final input approval, POTCAR selection/content rendering, runner dispatch, artifact/provenance store write, evidence-ledger write, accepted claim, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed for missing `VaspInputMaterializationReadiness`; focused input-preview tests passed with 12 tests, VASP package tests passed with 21 tests, affected campaign dry-run/CLI tests passed with 12 tests, touched-file Ruff passed via `uvx --from ruff`, and final closeout commands are recorded in `TEST-0475`.
- Process delta: slow point: final-input-adjacent work requires very explicit "not materialized" assertions; repeated work: VASP preview slices now repeatedly assert no POTCAR content and no writes; reusable automation: existing fixture tests and fast-start OSS gate are still sufficient; proposed rule/script change: defer until another final-input gate repeats this pattern; apply now: no.

## TASK-0088 Campaign dry-run VASP preview bundle observability

- Status: completed after final closeout validation
- Operator: assistant
- Readiness note: startup context at HEAD `6fca130` selected a mainline capability slice because `TASK-0087` supplied a VASP-owned no-write `MaterializedInputBundle` preview helper but campaign dry-run receipts/evidence/CLI payloads still exposed only the upstream `vasp_input_preview` receipt.
- Summary: Added optional `CampaignDryRunReceipt.vasp_input_bundle_preview`, derived it from an existing or readiness-gated `VaspInputPreviewReceipt` through `build_vasp_preview_materialized_input_bundle`, and surfaced a bounded summary in evidence metadata, local evidence package context metadata, and CLI payloads while preserving the runner-owned `input_bundle`.
- Selected reuse path: reused existing campaign dry-run receipt/evidence/local-evidence/CLI serializers, core `MaterializedInputBundle`, VASP preview helper, no-op runner authorization path, and adsorption fixture; treated official VASP input-file docs plus pymatgen/ASE VASP I/O as references/future dependency candidates; rejected new dependencies, final input rendering, POTCAR rendering/selection, filesystem materialization, and runner authorization changes.
- Scope boundary: no real compute, remote command, filesystem input write, run-directory creation, final input approval, POTCAR selection/content rendering, runner dispatch, runner authorization widening, artifact/provenance store write, evidence-ledger write, accepted claim, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed for missing `CampaignDryRunReceipt.vasp_input_bundle_preview` and missing CLI `vasp_input_bundle_preview`; focused tests then passed, affected dry-run/CLI files passed with 12 tests after narrowing local evidence `context_metadata` exposure, campaign package tests passed with 55 tests, VASP package tests passed with 19 tests, touched-file Ruff passed via `uvx --from ruff`, repository contracts verified, `git diff --check` exited zero with line-ending normalization warnings only, and final fast-start closeout is recorded in `TEST_EVIDENCE.md`.
- Process delta: slow point: adding one observability field still touches multiple payload registries because preview/final-input ambiguity is high risk; repeated work: VASP preview slices need explicit assertions that runner input authority is unchanged; reusable automation: existing fast-start OSS gate and narrow pytest selectors were sufficient; proposed rule/script change: defer until another campaign/VASP preview bridge repeats this exact ledger burden; apply now: no.

## TASK-0087 VASP preview receipt to no-write materialized input bundle preview

- Status: completed after final closeout validation
- Operator: assistant
- Readiness note: startup context at HEAD `0721a24` selected a mainline VASP capability slice because `capability.vasp.input_preview_compile` had no-write receipt/text previews but no pure bridge back to the core `MaterializedInputBundle` preview contract.
- Summary: Added `build_vasp_preview_materialized_input_bundle`, exported it from `chem_compute_vasp`, and covered it with a RED/GREEN test proving an existing `VaspInputPreviewReceipt` can produce a no-write `MaterializedInputBundle` preview with mirrored INCAR/KPOINTS/POSCAR/POTCAR role manifest, receipt/ResearchDecisionPackage/TaskGraph/authorization command-preview refs, empty artifact refs, and no created preview workdir.
- Selected reuse path: reused current Chem Compute `MaterializedInputBundle`, `MaterializedInputFile`, VASP preview receipt DTOs, package export patterns, and adsorption fixture; treated official VASP input-file docs plus pymatgen/ASE as references/future dependency candidates; rejected new dependencies, final VASP input generation, filesystem materialization, and POTCAR rendering for this fixture-local slice.
- Scope boundary: no real compute, remote command, network call, filesystem input write, run-directory creation, final input approval, POTCAR selection/content rendering, runner dispatch, artifact/provenance store write, evidence-ledger write, accepted claim, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed for missing `build_vasp_preview_materialized_input_bundle`; focused helper test passed, VASP input-preview tests passed with 10 tests, VASP package tests passed with 19 tests, touched-file Ruff passed via `uvx --from ruff`, repository contracts verified, `git diff --check` exited zero with line-ending normalization warnings only, and final fast-start closeout is recorded in `TEST_EVIDENCE.md`.
- Process delta: slow point: every VASP preview boundary extension still needs careful wording to avoid final-input ambiguity; repeated work: helper slices need the same no-write/no-POTCAR/no-runner assertions; reusable automation: current fast-start OSS gate, focused tests, and repo verifier were sufficient; proposed rule/script change: defer until a second preview-bundle bridge repeats this exact pattern; apply now: no.

## TASK-0086 VASP input text compile preview

- Status: completed after final closeout validation
- Operator: assistant
- Readiness note: startup context at HEAD `6a649b3` selected a mainline VASP capability slice because `capability.vasp.input_preview_compile` still exposed only file-role metadata, leaving the current ResearchDecisionPackage -> TaskGraph -> VASP preview path without inspectable input text.
- Summary: Added `VaspInputTextPreview`, exported it from `chem_compute_vasp`, and extended `compile_vasp_input_preview` so receipts include deterministic no-write INCAR/KPOINTS/POSCAR text previews plus a POTCAR `selection_required` blocker with no rendered POTCAR content.
- Selected reuse path: reused current Chem Compute Pydantic DTO, `MaterializedInputFile`, task-family decision, and adsorption fixture patterns; treated official VASP input-file docs plus pymatgen/ASE as references/future dependency candidates; rejected new dependencies, final VASP input generation, filesystem materialization, and POTCAR rendering for this fixture-local slice.
- Scope boundary: no real compute, remote command, network call, filesystem input write, run-directory creation, final input approval, POTCAR selection/content rendering, runner dispatch, artifact/provenance store write, evidence-ledger write, accepted claim, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed for missing `compiled_input_previews`; focused input-preview tests passed with 9 tests, VASP package tests passed with 18 tests, affected campaign dry-run/CLI/bridge tests passed with 23 tests, campaign package tests passed with 55 tests, touched-file Ruff passed via `uvx --from ruff`, repository contracts verified, `git diff --check` exited zero with line-ending normalization warnings only, and final fast-start closeout is recorded in `TEST_EVIDENCE.md`.
- Process delta: slow point: a narrow VASP DTO field still requires several ledgers to prevent preview/final-input ambiguity; repeated work: VASP preview slices need explicit POTCAR non-rendering assertions; reusable automation: existing repo verifier and fast-start OSS gate are sufficient for now; proposed rule/script change: defer until another VASP preview text/rendering slice repeats this pattern; apply now: no.

## TASK-0079 VASP input preview compile receipt

- Status: completed after final closeout validation
- Operator: assistant
- Readiness note: startup context selected a mainline VASP capability slice because `TASK-0078` supplied the missing fixture-level task-family intake decision and the next shortest ResearchDecisionPackage -> TaskGraph -> VASP path gap was a package-owned input preview receipt.
- Summary: Added `chem_compute_vasp.input_compile` with `VaspInputPreviewRequest`, `VaspInputPreviewReceipt`, and `compile_vasp_input_preview`, exported the new API from `chem_compute_vasp`, and added an adsorption fixture plus RED/GREEN tests for planned INCAR/KPOINTS/POSCAR/POTCAR role previews, required ResearchDecisionPackage/TaskGraph/method/modeling/parameter/authorization refs, rejected remote execution, and forbidden-output boundaries.
- Selected reuse path: reused current Chem Compute Pydantic/package-export patterns, `MaterializedInputFile`, and `VaspTaskFamilyDecision`; treated official VASP input-file docs plus pymatgen/ASE/custodian as references/future dependency candidates; used the legacy pymatgen input-set bridge only as behavior-boundary reference; rejected new dependencies, legacy bridge imports, final VASP input rendering, and filesystem writes for this preview-only slice.
- Scope boundary: no real compute, remote command, network call, filesystem input write, run-directory creation, INCAR/KPOINTS/POSCAR/POTCAR text rendering, POTCAR selection, TaskGraph creation, runner dispatch, remote submit receipt, artifact/provenance store write, evidence-ledger write, accepted claim, scientific conclusion, final success, or capability promotion.
- Validation: focused input-preview tests passed with 8 tests, VASP package tests passed with 17 tests, touched-file Ruff passed via `uvx --from ruff`, repository contracts verified, `git diff --check` exited zero with line-ending normalization warnings only, and final fast-start closeout is recorded in `TEST_EVIDENCE.md`.
- Process delta: slow point: preview-only VASP work needs duplicated boundary wording across DTO validators, tests, OSS/legacy ledgers, capability/component/interface/risk rows, and the design implementation queue; repeated work: the fast-start OSS gate catches missing ledger rows only after a task ID is visible; reusable automation: current fast-start and repo-contract checks were sufficient; proposed rule/script change: no new script until another VASP preview/rendering slice repeats the same multi-ledger synchronization burden; apply now: no.

## TASK-0078 VASP task family intake decision slice

- Status: completed after final closeout validation
- Operator: assistant
- Readiness note: startup context initially pointed toward `capability.vasp.input_preview_compile`, but the VASP-002 slice and prompt required the missing upstream `capability.vasp.task_family_intake`; this task implemented that upstream decision slice first.
- Summary: Added `chem_compute_vasp.task_families` with `VaspTaskFamilyIntakeRequest`, `VaspTaskFamilyDecision`, `VaspTaskFamily`, `classify_vasp_task_family`, and boundary exceptions, plus a minimal adsorption fixture and RED/GREEN tests for supported, ambiguous, invalid enum, and empty-goal paths.
- Selected reuse path: reused current Chem Compute Pydantic/DTO/package-export patterns and existing VASP dry-run package boundaries; treated official VASP input-file pages and `pymatgen`/ASE/custodian/atomate2 as references/future candidates; rejected new dependencies and legacy template/runtime coupling for this pure intake classifier.
- Scope boundary: no VASP input compile, no POSCAR/INCAR/KPOINTS/POTCAR rendering, no POTCAR selection, no filesystem input write, no TaskGraph creation, no runner dispatch, no remote submit, no persistent store write, no claim release, no scientific conclusion, and no capability promotion.
- Validation: focused task-family tests passed with 4 tests, VASP package tests passed with 9 tests, touched-file Ruff passed via `uvx --from ruff`, repository contracts verified, and `git diff --check` exited zero with CRLF/LF normalization warnings only; final fast-start closeout is recorded in `TEST_EVIDENCE.md`.
- Process delta: slow point: VASP slice IDs in the queue can point downstream while their prompts reveal upstream gates; repeated work: VASP task selection must read both slice card and prompt before coding; reusable automation: existing fast-start OSS gate caught the missing ledger entry; proposed rule/script change: no new script until another slice-prompt dependency mismatch repeats; apply now: no.

## TASK-0051 VASP dry-run input renderer file manifest fixture

- Status: completed
- Operator: assistant
- Readiness note: dependency gate passed for a no-real-compute renderer slice because `TASK-0076` supplied a fixture-local ResearchDecisionPackage-gated readiness path and the work reused existing `MaterializedInputBundle`/`VaspEngine.render_inputs`; closure remains dry-run/fixture only with no final input approval or promotion.
- Summary: Added a core `MaterializedInputFile` contract and populated VASP dry-run bundles with a no-write manifest for `POSCAR`, `INCAR`, `KPOINTS`, and `POTCAR`; campaign CLI dry-run payloads now serialize the manifest for inspection.
- Selected reuse path: reused current Chem Compute core bundle and VASP renderer skeleton; treated official VASP input-file pages and `pymatgen`/ASE/atomate2/custodian/jobflow as references/future candidates; rejected legacy manifest/state-store architecture and new dependencies for this fixture-only manifest.
- Scope boundary: no real compute, no filesystem input writes, no POTCAR selection, no runner dispatch, no artifact/provenance store write, no evidence-ledger write, no final input approval, no claim release, and no capability promotion.
- Validation recorded so far: RED/GREEN VASP renderer test, RED/GREEN CLI payload test, VASP package tests, campaign orchestration test, and core contract/no-op runner tests passed; final closeout commands are recorded in `TEST_EVIDENCE.md`.
- Process delta: slow point: legacy manifest discovery can wander into old generated folders; repeated work: legacy comparisons need bounded path lists; reusable automation: a legacy search helper that excludes caches/out/node_modules would help; proposed rule/script change: defer until this repeats in another legacy-inspection task; apply now: no.

## TASK-0070 MLIP MCP runtime wrapper and public-weight routing

- Status: completed
- Operator: assistant
- Readiness note: dependency gate passed using the existing project MCP dispatcher/router, SSH profile, and explicit compute authorization for writes only under `/home/gengzi/yzw/mlip_runtime`; closure gate is developer-tool integration with authorized CPU smoke only; mock/dry-run debt remains because MLIP prescreen predictions are not product runner/artifact/evidence promotion and cannot replace ResearchDecisionPackage, DFT, or scientific acceptance; allowed action mode was integration_allowed for MCP plus authorized runtime script repair.
- Summary: Added `chem-mlip` MCP with CHGNet/SevenNet/MatterSim model-weight registry, explicit and automatic selection, remote score/short-relax, batch manifest/run/status/collect, and agreement comparison tools. Installed all 9 SevenNet public registry checkpoints under the yzw MLIP runtime, and updated runtime scripts so CHGNet `0.2.0`/`0.3.0`/`r2scan`, SevenNet public refs, and MatterSim `1M`/`5M` route to the correct CPU environments/checkpoints.
- Scope boundary: MCP tools execute bounded CPU MLIP prescreen work only; they do not submit Slurm jobs, train models, write outside `/home/gengzi/yzw/mlip_runtime`, create final engine inputs, promote artifacts, certify scientific success, or release claims.
- Validation: focused MLIP/router MCP tests passed; Ruff passed for touched MCP files; compileall passed for `tools/mcp`; repo contracts passed; authorized remote CHGNet r2scan and SevenNet `7net-0` H2 single-point smokes returned `yzw_mlip_score.v2`.
- Process delta: slow point: remote script overwrite verification was easy to miss when stdout showed a valid old schema; repeated work: every runtime script upload needs a post-copy grep/hash plus one behavior smoke; reusable automation: consider a small runtime sync verifier if MLIP remote scripts change again; proposed rule/script change: defer until a second runtime upload task repeats this; apply now: no.

## TASK-0000 Initialize Codex workspace skeleton

- Status: completed
- Operator: assistant
- Summary: Created greenfield monorepo architecture, Codex rules, ADRs, execution ledgers, schemas, minimal contracts, and validation tooling.
- Real compute: no
- Validation: `python tools/verify_repo_contracts.py`; `python -m compileall packages tools conftest.py`; `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q`
- Follow-up: Codex may begin implementation by reading `prompts/CODEX_START_HERE.md`.

## TASK-0002 Add search-first open-source reuse governance

- Status: completed
- Operator: assistant
- Summary: Added mandatory open-source reuse policy, OSS reuse ledger, reuse record template, ADR-0010, and Codex prompt. Updated AGENTS.md and execution protocol so Codex must search existing OSS implementations and check licenses before implementing non-trivial features.
- Real compute: no
- Validation: `python tools/verify_repo_contracts.py`; `python -m compileall packages tools conftest.py`; `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q`
- Follow-up: Future implementation tasks must update `docs/execution/OSS_REUSE_LEDGER.md` and dependency registry when applicable.

## TASK-0003 Bootstrap GitHub repository and development tooling

- Status: completed
- Operator: assistant
- Summary: Initialized Git, created the private GitHub remote, committed the initial skeleton as `INIT-0000`, generated `uv.lock`, synced the workspace, added local quality gates, security/contribution docs, GitHub dependency/security workflows, Serena project memories, code-review-graph indexing, and development bootstrap documentation.
- Real compute: no
- Validation: `uv lock --check`; `uv run pre-commit run --all-files`; `uv run python tools/verify_repo_contracts.py`; `uv run python -m compileall packages tools conftest.py`; `uv run pytest`; `uv run ruff check .`; `uv run mypy`; `docker compose config --quiet`
- Follow-up: Keep `uv.lock` current for dependency changes and use `uv run pre-commit run --all-files` before substantial PRs.

## TASK-0004 Register local legacy tool reference source

- Status: completed
- Operator: assistant
- Summary: Added the user-owned local legacy source `D:\SYSTEM\Desktop\codex-main\chemistry_programs` to the existing legacy reuse policy and ledger as a read-only reference source for future inventory and behavior extraction.
- Real compute: no
- Validation: `uv run python tools/verify_repo_contracts.py`; `uv run pre-commit run --all-files`
- Follow-up: Future tasks that inspect this source must classify inspected assets and update `LEGACY_REUSE_LEDGER.md`.

## TASK-0005 Add architecture foundation contracts and guardrails

- Status: completed
- Operator: assistant
- Summary: Added minimal core foundation contracts for method profiles, scientific systems, quantities, workflow graphs, provenance events, artifact roles, and run statuses. Strengthened repository verification so production imports, package dependencies, legacy/non-production imports, and public CLI scripts must follow the target architecture.
- Real compute: no
- Validation: `uv run pytest packages/chem_compute_core/tests/test_foundation_models.py -q`; `uv run pytest packages/chem_compute_core/tests/test_repo_contract_verifier.py -q`; `uv run pytest packages/chem_compute_core -q`; `uv run pytest`; `uv run python tools/verify_repo_contracts.py`; `uv run ruff check .`; `uv run mypy`; `uv lock --check`; `uv run pre-commit run --all-files`; `uv run python -m compileall packages tools conftest.py`
- Follow-up: The first production vertical slice should use these contracts directly instead of adding engine-local task, method, workflow, artifact, or provenance models.

## TASK-0006 Add scientific evidence and repair governance contracts

- Status: completed
- Operator: assistant
- Summary: Added first-class core contracts, schemas, ADR, registries, and verifier checks for evidence levels, evidence ledgers, claim eligibility, claim release policy/decisions, scientific rule kernels, reference states, repair attempts, rollback plans, validation levels, and capability promotion.
- Real compute: no
- Validation: `uv run pytest packages/chem_compute_core/tests/test_scientific_governance_models.py -q`; `uv run pytest packages/chem_compute_core/tests/test_repo_contract_verifier.py -q`; `uv run pytest packages/chem_compute_core -q`; `uv run pytest`; `uv run python tools/verify_repo_contracts.py`; `uv run ruff check .`; `uv run mypy`; `uv lock --check`; `uv run python -m compileall packages tools conftest.py`; `uv run pre-commit run --all-files`
- Follow-up: Future engine/literature/model implementations must classify evidence level and claim eligibility before any claim release or capability promotion.

## TASK-0007 Clarify best-option reuse policy for legacy and external sources

- Status: completed
- Operator: assistant
- Summary: Updated legacy reuse, open-source reuse, Codex execution, AGENTS, prompts, and legacy reuse templates so old project tools/configurations are compared as candidate sources rather than automatically preferred. Future tasks must choose the best production implementation path among current Chem Compute abstractions, official APIs/SDKs, maintained open-source projects, legacy code, and narrow new implementation.
- Real compute: no
- Validation: `uv run python tools/verify_repo_contracts.py`; `uv run pre-commit run --all-files`
- Follow-up: Future legacy inventory should record alternatives compared, selected option, and rejected alternatives before migration.

## TASK-0008 Add provider, secret, and source registry foundation

- Status: completed
- Operator: assistant
- Summary: Added core `SecretRef`, `ProviderCapability`, `SourceProvider`, and `SourceRegistry` contracts, schemas, source registry, provider env-var placeholders, ADR-0013, security/knowledge/source documentation, external dependency candidates, and verifier checks for provider registry registration.
- Real compute: no
- Validation: `uv run pytest packages/chem_compute_core/tests/test_provider_registry_models.py -q`; `uv run pytest packages/chem_compute_core/tests/test_repo_contract_verifier.py::test_provider_contract_registration_is_verified -q`; `uv run pytest packages/chem_compute_core -q`; `uv run pytest`; `uv run python tools/verify_repo_contracts.py`; `uv run ruff check .`; `uv run mypy`; `uv lock --check`; `uv run python -m compileall packages tools conftest.py`; `uv run pre-commit run --all-files`
- Follow-up: Inventory old project literature/structure/API provider configurations into `SOURCE_REGISTRY.md` as redacted candidates, then compare each against official APIs/SDKs and maintained OSS before adapter implementation.

## TASK-0009 Add execution routing and implementation task registry model

- Status: completed
- Operator: assistant
- Summary: Reworked documentation governance into a route-based execution system. `ARCHITECTURE_MAP.md` now acts as the navigation entry point, `TASK_REGISTRY.md` now owns phases, task status, required reading packs, acceptance criteria, verification, and risk gates, and the execution protocol, prompts, templates, README, ADR, decision log, risk register, and verifier enforce the model.
- Real compute: no
- Validation: `uv run python tools/verify_repo_contracts.py`; `uv run pytest packages/chem_compute_core/tests/test_repo_contract_verifier.py -q`
- Follow-up: Start TASK-0010 to inventory legacy provider/source configuration as redacted candidates before implementing provider adapters.

## TASK-0010 Inventory old project provider/source configuration as redacted candidates

- Status: completed
- Operator: assistant
- Summary: Inspected tracked legacy provider/source code and docs from `D:\SYSTEM\Desktop\codex-main\chemistry_programs` without copying secret values. Registered redacted candidates for literature metadata, OA metadata, structure databases, molecule databases, and identifier resolvers; rejected legacy workflow/infrastructure, browser/fulltext, runner, and LLM provider patterns for production reuse.
- Real compute: no
- Validation: `uv run python tools/verify_repo_contracts.py`; `uv run pre-commit run --all-files`
- Follow-up: Start TASK-0011 by implementing one dry-run source provider adapter against current Chem Compute source/secret contracts, with a per-provider API/terms check before any live network path.

## TASK-0011 Implement first source provider dry-run adapter

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_lit.CrossrefDryRunAdapter`, a dry-run-only Crossref works request preview that emits `SourceProvider` metadata, redacted request params, and `EvidenceRecord` dry-run evidence capped at engineering validation. No network calls or secret values are used.
- Real compute: no
- Validation: `uv run pytest packages/chem_compute_lit -q`; `uv run pytest`; `uv run python tools/verify_repo_contracts.py`; `uv run pre-commit run --all-files`
- Follow-up: Start TASK-0012 to connect dry-run artifacts, receipts, provenance events, and evidence records end to end.

## TASK-0012 Add artifact and provenance dry-run vertical slice

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_core.artifact_provenance.DryRunEvidencePacket` and `build_dry_run_evidence_packet`, a pure dry-run composition API that links existing `ArtifactReceipt`, `ArtifactBundle`, `ProvenanceEvent`, and `EvidenceRecord` contracts. The builder enforces provenance links for every receipt and emits dry-run evidence capped at engineering validation.
- Real compute: no
- Validation: `uv run pytest packages/chem_compute_core/tests/test_artifact_provenance_dry_run.py -q`; `uv run pytest packages/chem_compute_core -q`; `uv run pytest`; `uv run python tools/verify_repo_contracts.py`; `uv run mypy`; `uv run pre-commit run --all-files`
- Follow-up: Start TASK-0013 to add the first parser fixture replay contract, keeping fixture evidence below accepted scientific claim eligibility.

## TASK-0013 Add first parser fixture replay contract

- Status: completed
- Operator: assistant
- Summary: Added a fixture-only VASP OSZICAR replay parser in `chem_compute_vasp` that emits parsed result, parser-quality gate, provenance event, and parser-replay evidence from a small synthetic fixture. Reused core artifact, parsed result, gate, provenance, and evidence contracts; no real compute or parser infrastructure was added.
- Real compute: no
- Validation: `uv run pytest packages/chem_compute_vasp/tests/test_fixture_replay.py -q`; `uv run pytest packages/chem_compute_vasp -q`; `uv run pytest`; `uv run python tools/verify_repo_contracts.py`; `uv run mypy`; `uv run pre-commit run --all-files`
- Follow-up: Start TASK-0014 to turn the VASP stub into the first engine plugin skeleton without real compute.

## TASK-0014 Add first engine plugin skeleton without real compute

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_vasp.VaspEngine`, `create_vasp_engine`, and `VASP_DRY_RUN_METHOD_PROFILE` as the first no-real-compute engine plugin skeleton. The plugin registers through core `PluginRegistry`, advertises dry-run capabilities, validates VASP method profile compatibility through `GateResult`, renders a no-write `MaterializedInputBundle`, and delegates submission only through the core `Runner` port.
- Real compute: no
- Validation: `uv run pytest packages/chem_compute_vasp/tests/test_plugin_skeleton.py -q`; `uv run pytest packages/chem_compute_vasp -q`; `uv run python tools/verify_repo_contracts.py`; `uv run pytest`; `uv run mypy`; `uv run pre-commit run --all-files`
- Follow-up: Start TASK-0015 to add an authorized no-op runner and compute ledger flow without external infrastructure.

## TASK-0015 Add authorized no-op runner and compute ledger flow

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_core.noop_runner.NoOpRunner`, `execute_authorized_no_op_run`, `NoOpRunReceipt`, and `ComputeRunRegistryEntry`. The flow validates `ComputeAuthorization`, plugin ID, runner profile, command preview, and resource budget through `GateResult`, emits a no-op run handle, observations, log artifact receipt metadata, provenance events, and a compute-run registry row without external execution.
- Real compute: no external compute
- Validation: `uv run pytest packages/chem_compute_core/tests/test_noop_runner.py -q`; `uv run pytest packages/chem_compute_core -q`; `uv run mypy`; `uv run python tools/verify_repo_contracts.py`; `uv run pytest`; `uv run pre-commit run --all-files`
- Follow-up: Start the next P7 candidate by choosing a narrow real provider, engine, or campaign expansion task and adding its required reading pack before implementation.

## TASK-0016 Add campaign dry-run orchestration and draft claim evidence binding

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_campaign.CampaignDryRunSpec`, `CampaignDryRunReceipt`, and `orchestrate_campaign_dry_run`. The API builds an inspectable `WorkflowGraph`, resolves the engine through `PluginRegistry`, validates and renders through the engine contract, submits only through the core local no-op runner flow, and binds the resulting dry-run evidence to a draft `Claim`.
- Real compute: no external compute
- Validation: `uv run pytest packages/chem_compute_campaign/tests/test_dry_run_orchestration.py -q`; `uv run pytest packages/chem_compute_campaign -q`; `uv run mypy`; `uv run python tools/verify_repo_contracts.py`; `uv run pytest`; `uv run pre-commit run --all-files`
- Follow-up: Continue P7 with the next narrow provider, engine, or campaign expansion task; production campaign persistence, active learning, or real compute must be registered separately with reuse review and risk gates.

## TASK-0017 Add knowledge dry-run claim evidence projection

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_knowledge.KnowledgeProjectionNode`, `KnowledgeProjectionEdge`, `DryRunClaimEvidenceProjection`, and `build_dry_run_claim_evidence_projection`. The API projects a hypothesis, dry-run evidence record, draft claim, claim release policy, and claim-support gate into an inspectable in-memory graph without persistent knowledge storage or claim promotion.
- Real compute: no external compute
- Validation: `uv run pytest packages/chem_compute_knowledge/tests/test_claim_evidence_projection.py -q`; `uv run pytest packages/chem_compute_knowledge -q`; `uv run mypy`; `uv run python tools/verify_repo_contracts.py`; `uv run pytest`; `uv run pre-commit run --all-files`
- Follow-up: Continue P7 with a narrow runnable vertical slice such as CLI orchestration or a second provider/engine expansion; persistent knowledge stores, retrieval, graph DB adapters, and accepted claim release remain separate gated tasks.

## TASK-0018 Add CLI campaign dry-run vertical slice

- Status: completed
- Operator: assistant
- Summary: Added a user-runnable `chem-compute campaign dry-run` command and a campaign-owned payload builder. The slice composes the Crossref dry-run request preview, VASP dry-run plugin registration, core local no-op runner, campaign workflow/evidence/draft claim receipt, and knowledge in-memory claim projection into machine-readable JSON without CLI-owned scientific logic.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`; `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`; `uv run pytest packages\chem_compute_cli -q`; `uv run pytest packages\chem_compute_campaign -q`; `uv run python tools\verify_repo_contracts.py`; `uv run mypy`; `uv run pytest`; `uv run pre-commit run --all-files`
- Follow-up: Add the next P7 runnable slice by extending `chem-compute campaign plan` toward configurable specs or by adding a second provider/engine dry-run path, keeping live provider calls and real compute separately authorized.

## TASK-0019 Add CLI campaign plan JSON-spec dry-run

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_campaign.build_campaign_plan_cli_payload` and `chem-compute campaign plan --spec`, a plan-only JSON-spec surface that validates campaign ID, hypothesis, literature query metadata, engine ID/family/method profile, and task ID in the campaign package, then emits an inspectable core `WorkflowGraph` summary with explicit dry-run evidence and safety ceilings.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_campaign_plan.py -q`; `uv run pytest packages\chem_compute_cli\tests\test_campaign_plan_cli.py -q`; `uv run pytest packages\chem_compute_campaign -q`; `uv run pytest packages\chem_compute_cli -q`; `uv run mypy`; `uv run python tools\verify_repo_contracts.py`; `uv run pytest`; `uv run pre-commit run --all-files` failed then fixed by Ruff hooks; `uv run pytest packages\chem_compute_cli\tests\test_campaign_plan_cli.py packages\chem_compute_campaign\tests\test_cli_campaign_plan.py packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q`; `uv run mypy`; `uv run pre-commit run --all-files`
- Follow-up: Add a separate registered task before accepting file-based campaign specs, live provider planning, plugin capability probing, runner submission, persistent campaign state, or claim-review workflows.

## TASK-0020 Add CLI campaign plan spec-file dry-run

- Status: completed
- Operator: assistant
- Summary: Added `chem-compute campaign plan --spec-file` as a file-backed variant of the campaign plan dry-run command and added `examples/campaign_specs/dry_run_plan_alpha.json` as a repeatable, checked-in example spec. The CLI reads a local JSON object, delegates to `chem_compute_campaign.build_campaign_plan_cli_payload`, and emits the same machine-readable plan schema as `--spec`.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_cli\tests\test_campaign_plan_cli.py -q`; `uv run pytest packages\chem_compute_cli -q`; `uv run mypy`; `uv run python -m json.tool examples\campaign_specs\dry_run_plan_alpha.json`; `uv run python tools\verify_repo_contracts.py`; `uv run pytest`; `uv run pre-commit run --all-files`
- Follow-up: Add a separate registered task before adding JSON schema files, YAML support, persistent campaign state, plugin capability probing, live provider planning, runner submission, or real compute.

## TASK-0021 Add CLI campaign dry-run spec-file receipt

- Status: completed
- Operator: assistant
- Summary: Added a campaign-owned `build_campaign_dry_run_cli_payload_from_spec` helper and `chem-compute campaign dry-run --spec-file` path so the checked-in campaign spec can produce the existing end-to-end dry-run receipt. The CLI reads a local JSON object and delegates receipt construction to campaign; the receipt remains dry-run engineering evidence with local no-op runner output, draft claim, and in-memory knowledge projection only.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED for missing `build_campaign_dry_run_cli_payload_from_spec`, then passed after implementation; `uv run pytest packages\chem_compute_cli\tests\test_campaign_plan_cli.py packages\chem_compute_campaign\tests\test_cli_campaign_plan.py -q`; `uv run mypy`; `uv run python -m json.tool examples\campaign_specs\dry_run_plan_alpha.json`; `uv run python tools\verify_repo_contracts.py`; `uv run pytest`; `uv run pre-commit run --all-files` failed once due to Ruff format, then passed after formatting.
- Follow-up: Add separate registered tasks before JSON Schema/YAML support, live provider planning, plugin capability probing, persistent campaign state, durable workflow orchestration, runner submission, real compute, or claim-review workflows.

## TASK-0022 Add CLI campaign spec validation dry-run

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_campaign.build_campaign_spec_validation_cli_payload` and `chem-compute validate campaign-spec --spec-file`, a validation-only JSON surface for local campaign specs. The CLI reads a JSON object file and delegates to campaign-owned spec parsing; the payload reports validation status, campaign/hypothesis/provider/engine/task identifiers, dry-run evidence ceiling, and safety flags without provider calls, plugin renderers, runners, stores, or claim release.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_campaign_plan.py packages\chem_compute_cli\tests\test_campaign_plan_cli.py -q` failed during RED for missing `build_campaign_spec_validation_cli_payload`, then passed after implementation; `uv run pytest packages\chem_compute_campaign -q`; `uv run pytest packages\chem_compute_cli -q`; `uv run python -m json.tool examples\campaign_specs\dry_run_plan_alpha.json`; final verifier, full pytest, mypy, and pre-commit were run before commit.
- Follow-up: Add separate registered tasks before introducing JSON Schema files, YAML support, richer validation gates, persistent campaign state, live provider planning, plugin capability probing, runner submission, real compute, or claim-review workflows.

## TASK-0023 Add CLI campaign spec inline validation dry-run

- Status: completed
- Operator: assistant
- Summary: Added `--spec <json>` support to `chem-compute validate campaign-spec`, matching the existing inline/file spec pattern used by campaign planning. The CLI accepts exactly one of `--spec` or `--spec-file`, parses inline JSON objects as CLI parameter input, and delegates validation to `chem_compute_campaign.build_campaign_spec_validation_cli_payload`.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_cli\tests\test_campaign_plan_cli.py -q` failed during RED because `--spec` was not recognized, then passed after implementation; `uv run pytest packages\chem_compute_cli -q`; `uv run pytest packages\chem_compute_campaign -q`; final verifier, full pytest, mypy, and pre-commit were run before commit.
- Follow-up: Add separate registered tasks before JSON Schema/YAML support, richer validation gates, persistent campaign state, live provider planning, plugin capability probing, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0024 Add CLI campaign dry-run inline spec receipt

- Status: completed
- Operator: assistant
- Summary: Added `--spec <json>` support to `chem-compute campaign dry-run`, matching the existing file-backed dry-run receipt path. The CLI accepts exactly one of `--spec` or `--spec-file` when a spec source is supplied, parses inline JSON objects with the shared helper, and delegates receipt construction to `chem_compute_campaign.build_campaign_dry_run_cli_payload_from_spec` while preserving the existing argument-mode command path.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because `--spec` was not recognized, then passed after implementation; `uv run pytest packages\chem_compute_cli -q`; `uv run pytest packages\chem_compute_campaign -q`; final verifier, full pytest, mypy, and pre-commit were run before commit.
- Follow-up: Add separate registered tasks before JSON Schema/YAML support, richer validation gates, persistent campaign state, live provider planning, plugin capability probing, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0025 Align campaign spec engine ID with VASP plugin registration

- Status: completed
- Operator: assistant
- Summary: Aligned campaign plan and validation specs with the registered VASP dry-run plugin ID `vasp.default`. Campaign-owned spec parsing now rejects non-canonical VASP engine IDs, and campaign/CLI tests use the same engine ID accepted by dry-run receipt construction.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_campaign_plan.py -q` failed during RED because `chem_compute_vasp.dry_run` was still accepted, then passed after implementation; `uv run pytest packages\chem_compute_cli\tests\test_campaign_plan_cli.py packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`; final verifier, full pytest, mypy, and pre-commit were run before commit.
- Follow-up: Add separate registered tasks before JSON Schema/YAML support, engine alias migration bridges, richer validation gates, persistent campaign state, live provider planning, plugin capability probing, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0026 Align campaign spec method profile with VASP dry-run profile

- Status: completed
- Operator: assistant
- Summary: Aligned campaign plan and validation specs with the canonical VASP dry-run method profile ID `vasp.dry_run.skeleton.v1`. Campaign-owned spec parsing now rejects unsupported VASP method profile IDs, keeping plan, validation, and dry-run receipt paths on the same method-profile contract.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_campaign_plan.py -q` failed during RED because `vasp.relax.legacy.v1` was still accepted, then passed after implementation; `uv run pytest packages\chem_compute_cli\tests\test_campaign_plan_cli.py packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`; final verifier, full pytest, mypy, and pre-commit were run before commit.
- Follow-up: Add separate registered tasks before generalized plugin/method-profile discovery validation, JSON Schema/YAML support, migration aliases, richer validation gates, persistent campaign state, live provider planning, plugin capability probing, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0027 Align campaign spec literature provider with Crossref dry-run provider

- Status: completed
- Operator: assistant
- Summary: Aligned campaign plan and validation specs with the current Crossref dry-run provider ID `provider.crossref`. Campaign-owned spec parsing now rejects unsupported literature provider IDs, keeping plan, validation, and dry-run receipt paths on the same provider contract.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_campaign_plan.py -q` failed during RED because `provider.openalex` was still accepted, then passed after implementation; `uv run pytest packages\chem_compute_cli\tests\test_campaign_plan_cli.py packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q`; final verifier, full pytest, mypy, and pre-commit were run before commit.
- Follow-up: Add separate registered tasks before generalized provider discovery validation, JSON Schema/YAML support, provider aliases, richer source quality gates, persistent campaign state, live provider calls, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0028 Propagate campaign spec literature rows into dry-run receipt

- Status: completed
- Operator: assistant
- Summary: Dry-run receipt construction from campaign specs now forwards the validated `literature_query.rows` value into the Crossref request preview, while argument-mode `campaign dry-run` keeps the existing default row count of `5`.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` failed during RED because the receipt preview still emitted `rows=5`, then passed after implementation; `uv run pytest packages\chem_compute_campaign -q`; `uv run pytest packages\chem_compute_cli -q`; final verifier, full pytest, mypy, and pre-commit were run before commit.
- Follow-up: Add separate registered tasks before generalized schema validation, provider discovery, live provider calls, richer source quality gates, persistent campaign state, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0029 Require positive literature rows in campaign specs

- Status: completed
- Operator: assistant
- Summary: Tightened campaign-owned spec validation so `literature_query.rows` must be a positive integer before campaign plan, validation, or dry-run receipt construction. Valid positive rows still flow through the existing plan/validation/receipt paths, and argument-mode `campaign dry-run` keeps the existing default row count of `5`.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_campaign_plan.py -q` failed during RED because `rows=0` did not raise `ValueError`, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized schema validation, provider discovery, live provider calls, pagination/cursor semantics, richer source quality gates, persistent campaign state, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0030 Propagate campaign spec requested properties into dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Spec-derived campaign dry-run receipts now build the underlying `CalculationTask` with the validated `task.requested_properties` list and expose that same list in the receipt `task` payload. Argument-mode `campaign dry-run` keeps the explicit default requested property of `dry_run_input_wiring`.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` failed during RED because an explicit empty requested-property list was replaced by the argument-mode default, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized schema validation, richer requested-property semantics, live provider calls, persistent campaign state, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0031 Expose engine metadata in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include an `engine` payload with the registered VASP dry-run engine ID, engine family, and method profile ID used to construct the dry-run `CalculationTask`. This keeps plan, validation, and receipt payloads aligned on inspectable engine metadata.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` failed during RED because the receipt lacked an `engine` payload, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized schema validation, plugin discovery validation, live provider calls, persistent campaign state, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0032 Expose method profile in campaign dry-run task payloads

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include `task.method_profile_id` from the underlying dry-run `CalculationTask`. Argument-mode, inline-spec, and spec-file receipts expose the canonical VASP dry-run method profile in the task payload without adding schema engines, method-profile aliases, live provider calls, runner submission, persistent state, or claim release.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` failed during RED because the receipt task payload lacked `method_profile_id`, then passed after implementation; CLI dry-run tests passed with public-command assertions; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized schema validation, plugin/method-profile discovery validation, live provider calls, persistent campaign state, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0033 Expose workflow node details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include `workflow.nodes` entries with each node ID, core task reference ID/type, and dependency list from the existing `WorkflowGraph`. Argument-mode, inline-spec, and spec-file receipts preserve existing `workflow.node_ids` and `workflow.edges`, and the CLI remains a thin JSON serializer.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` failed during RED because the receipt workflow payload lacked `nodes`, then passed after implementation; CLI dry-run tests passed with public-command assertions; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized workflow/schema serialization, plugin discovery validation, live provider calls, persistent campaign state, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0034 Expose evidence traceability refs in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include evidence traceability fields from the existing `EvidenceRecord`: artifact refs, artifact roles, gate refs, gate statuses, and provenance event refs. Argument-mode, inline-spec, and spec-file receipts preserve the existing evidence ID, level, claim eligibility, and limitations.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because the receipt evidence payload lacked `artifact_refs`, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized evidence packet schemas, RO-Crate/PROV export, artifact/provenance stores, live provider calls, persistent campaign state, runner submission, real compute, durable orchestration, or claim-review workflows.

## TASK-0035 Expose input bundle preview in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include an `input_bundle` payload from the existing `MaterializedInputBundle`: task ID, workdir string, command preview list, and artifact ref count. Argument-mode, inline-spec, and spec-file receipts preserve existing task, run, workflow, and evidence payloads while keeping the CLI as a thin JSON serializer.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because the receipt lacked `input_bundle`, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized input-bundle schemas, artifact manifest export, artifact/provenance stores, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, durable orchestration, or claim-review workflows.

## TASK-0036 Expose validation gate details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include a `validation_gate` payload from the existing `GateResult`: gate ID, status, severity, message, evidence refs, blockers, and recommendations. Argument-mode, inline-spec, and spec-file receipts preserve existing task, run, workflow, evidence, and input bundle payloads while keeping the CLI as a thin JSON serializer.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because the receipt lacked `validation_gate`, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized validation-gate schemas, validator registries, richer gate metrics serialization, artifact/provenance stores, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, durable orchestration, or claim-review workflows.

## TASK-0037 Expose runner gate details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include a `runner_gates` payload from the existing no-op runner receipt: authorization gate and resource-budget gate details with gate ID, status, severity, message, evidence refs, blockers, and recommendations. Argument-mode, inline-spec, and spec-file receipts preserve existing task, run, workflow, evidence, input bundle, and validation gate payloads while keeping the CLI as a thin JSON serializer.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because the receipt lacked `runner_gates`, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized runner-gate schemas, authorization registries, runner profile administration, artifact/provenance stores, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, durable orchestration, or claim-review workflows.

## TASK-0038 Expose run observation details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include `run.observations.submitted` and `run.observations.completed` payloads from the existing no-op runner `RunObservation` values: run ID, status, observed-at timestamp, and message. Argument-mode, inline-spec, and spec-file receipts preserve existing task, run status, workflow, evidence, input bundle, validation gate, and runner gate payloads while keeping the CLI as a thin JSON serializer.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because the receipt lacked `run.observations`, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized run-observation schemas, observability backends, runner profile administration, artifact/provenance stores, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, durable orchestration, or claim-review workflows.

## TASK-0039 Expose run artifact receipt details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include `run.artifact_receipts` payloads from existing no-op runner `ArtifactReceipt` values: artifact ID, URI, SHA-256, byte size, media type, role, and producing run ID. Argument-mode, inline-spec, and spec-file receipts preserve existing task, run status, run observations, workflow, evidence, input bundle, validation gate, and runner gate payloads while keeping the CLI as a thin JSON serializer.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because the receipt lacked `run.artifact_receipts`, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized artifact receipt schemas, artifact/provenance stores, runner profile administration, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, durable orchestration, or claim-review workflows.

## TASK-0040 Expose run provenance event details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include `run.provenance_events` payloads from existing no-op runner `ProvenanceEvent` values: event ID, kind, occurred-at timestamp, task ref, run ref, authorization ref, artifact refs, gate refs, parent event refs, and metadata. Argument-mode, inline-spec, and spec-file receipts preserve existing task, run status, run observations, run artifact receipts, workflow, evidence, input bundle, validation gate, and runner gate payloads while keeping the CLI as a thin JSON serializer.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because the receipt lacked `run.provenance_events`, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized provenance event schemas, PROV/RO-Crate exporters, provenance stores, event buses, artifact stores, runner profile administration, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, durable orchestration, or claim-review workflows.

## TASK-0041 Expose compute run registry entry details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include a structured `run.registry_entry` payload from the existing no-op runner `ComputeRunRegistryEntry`: run ID, authorization ID, task ID, operator, runner profile, command job, started/finished timestamps, status, artifact IDs, notes, and the preserved markdown row. Argument-mode, inline-spec, and spec-file receipts preserve existing task, run status, run observations, run artifact receipts, run provenance events, workflow, evidence, input bundle, validation gate, and runner gate payloads while keeping the CLI as a thin JSON serializer.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because `run.registry_entry` was still a string, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized compute-run registry schemas, persistent compute-run registry stores, durable receipt exporters, runner profile administration, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, durable orchestration, or claim-review workflows.

## TASK-0042 Expose claim release policy details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include a structured `claim.release_policy` payload from the existing core `ClaimReleasePolicy`: policy ID, version, minimum eligibility by claim state, background-only evidence levels, and engineering-only evidence levels. Argument-mode, inline-spec, and spec-file receipts preserve existing task, run, workflow, evidence, input bundle, validation gate, runner gate, and draft claim payloads while keeping `safety.claim_release` at `draft_only`.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because the claim payload still exposed only `release_policy_id`, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized policy schemas, policy engines, claim-review workflows, durable evidence packets, accepted/external claim release, knowledge-store integration, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, or durable orchestration.

## TASK-0043 Expose draft claim evidence binding details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include existing `draft_claim` binding details in the `claim` payload: claim version, evidence refs, release policy ref, and limitations, while preserving claim ID, state, text, and the structured release policy details. Argument-mode, inline-spec, and spec-file receipts keep `safety.claim_release` at `draft_only` and keep evidence capped at engineering validation.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because the claim payload lacked `version`, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized claim schemas, claim stores, claim-review workflows, policy engines, durable evidence packets, accepted/external claim release, knowledge-store integration, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, or durable orchestration.

## TASK-0044 Expose knowledge projection graph details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include existing in-memory knowledge projection graph details under `knowledge_projection`: nodes with node ID, type, ref, and metadata, plus edges with source node ID, target node ID, type, optional evidence ref, and metadata. Argument-mode, inline-spec, and spec-file receipts preserve projection counts, claim-support gate details, limitations, draft-only claim release, and engineering-validation evidence ceilings.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because the knowledge projection payload lacked `nodes`, then passed after implementation; final verifier, full pytest, mypy, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized knowledge graph schemas, graph databases, vector stores, knowledge stores, claim stores, claim-review workflows, durable evidence packets, accepted/external claim release, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, or durable orchestration.

## TASK-0045 Expose evidence descriptive metadata in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include existing `EvidenceRecord` descriptive fields in the `evidence` payload: summary, extraction method, confidence, and metadata. Argument-mode, inline-spec, and spec-file receipts preserve evidence refs, limitations, dry-run evidence ceilings, draft-only claim release, and the existing campaign-owned receipt construction boundary.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because the evidence payload lacked `summary`, then passed after implementation; final verifier, full pytest, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized evidence schemas, PROV/RO-Crate export, evidence ledger stores, provenance stores, durable evidence packets, accepted/external claim release, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, or durable orchestration.

## TASK-0046 Expose gate metric details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now include explicit `metrics` maps on the top-level `validation_gate` and each `runner_gates` payload, serializing existing core `Quantity` fields as kind, value, unit, and uncertainty. Current VASP/no-op dry-run gates emit empty maps, and the serializer preserves non-empty metric quantities without changing gate status, evidence ceilings, runner behavior, or claim release.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because gate payloads lacked `metrics`, then passed after implementation; final verifier, full pytest, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized gate metric schemas, validator registries, validation engines, evidence ledger stores, provenance stores, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, durable orchestration, or accepted/external claim release.

## TASK-0047 Expose knowledge claim-support gate details in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now expose `knowledge_projection.claim_support_gate` through the shared `GateResult` serializer: gate ID, status, severity, message, evidence refs, blockers, recommendations, and metrics. Argument-mode, inline-spec, and spec-file receipts preserve projection IDs, counts, nodes, edges, limitations, dry-run evidence ceilings, and draft-only claim release.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because `claim_support_gate` exposed only gate ID, status, and blockers, then passed after implementation; final verifier, full pytest, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before generalized gate schemas, validator registries, validation engines, knowledge stores, graph databases, vector stores, claim stores, claim-review workflows, accepted/external claim release, live provider calls, persistent campaign state, runner submission beyond the local no-op path, real compute, or durable orchestration.

## TASK-0048 Expose literature provider metadata in campaign dry-run receipts

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run receipts now expose the existing Crossref dry-run `SourceProvider` under `literature.provider`: provider ID, name, kind, base URL, capabilities, auth scheme, redacted secret refs, license/rate notes, terms/docs URLs, selected option, selection reason, legacy/OSS refs, and metadata. Argument-mode, inline-spec, and spec-file receipts preserve `literature.provider_id`, request preview, evidence ID, record count, safety flags, dry-run evidence ceilings, and draft-only claim release.
- Real compute: no external compute
- Validation: `uv run pytest packages\chem_compute_campaign\tests\test_cli_dry_run_vertical_slice.py -q` and `uv run pytest packages\chem_compute_cli\tests\test_campaign_dry_run_cli.py -q` failed during RED because `literature.provider` was missing, then passed after implementation; the Crossref adapter test also passed. Final verifier, full pytest, and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Add separate registered tasks before live provider calls, source registry implementation, source stores, generalized provider JSON schemas, secret-manager adapters, knowledge-store ingestion, persistent campaign state, runner submission beyond the local no-op path, real compute, durable orchestration, accepted/external claim release, or claim-review workflows.

## TASK-0049 Shift task selection to capability-slice workflow

- Status: completed
- Operator: assistant
- Summary: Existing execution instructions now prioritize real capability slices over standalone receipt-field, metadata-only, ledger-only, rename-only, or process-doc tasks. The active queue now seeds parser, renderer, provider-normalization, and campaign-evidence capability candidates.
- Real compute: no external compute
- Validation: repository verifier and pre-commit are recorded in TEST_EVIDENCE.
- Follow-up: Next implementation round should choose `TASK-0050` or another capability candidate, not a standalone receipt-field task.

## TASK-0050 Extend VASP OSZICAR fixture replay with convergence summary

- Status: completed
- Operator: assistant
- Summary: The existing VASP fixture replay parser now captures completed ionic-step SCF iteration counts, latest solver metadata, and a fixture-only convergence summary under `parsed_result.data["convergence_summary"]`. The parser-quality gate now reports convergence-summary metrics, and parser-replay evidence metadata preserves the summary while keeping engineering-validation-only ceilings and explicitly non-converged ionic status for fixture replay.
- Real compute: no external compute
- Validation: `uv run pytest packages/chem_compute_vasp/tests/test_fixture_replay.py -q` failed during RED because the replay payload lacked SCF iteration history and convergence summary fields, then passed after implementation. `uv run pytest packages/chem_compute_vasp -q` and `uv run python tools/verify_repo_contracts.py` passed; final full pytest and pre-commit are recorded in TEST_EVIDENCE for this task.
- Follow-up: Next dependent slice should either bind parser replay evidence into campaign dry-run receipts (`TASK-0053`) or extend VASP dry-run rendering fixtures (`TASK-0051`) before attempting broader production-grade VASP parsing.

## TASK-0057 Adopt production-first execution defaults

- Status: completed
- Operator: assistant
- Summary: `AGENTS.md` now makes production libraries, official tools, current Chem Compute abstractions, official/OSS/primary-source research, and authorized real validation the default path instead of hand-written substitutes. The rule explicitly prevents dependency size, install work, API churn, or cluster validation needs from being used as excuses to stay on narrow fixtures when real behavior is needed; those concerns must be handled with version registration and contract tests.
- Real compute: no compute run in this process-only task; future isolated validation on authorized idle resources is allowed by default when commands, job IDs, artifacts, and outcomes are logged.
- Validation: repository contract verification and pre-commit are recorded in TEST_EVIDENCE.
- Research basis: VASP Wiki OSZICAR/output pages, pymatgen VASP I/O documentation, and ASE VASP calculator documentation confirm that scientific/program semantics should be grounded in official or maintained sources rather than guessed parser behavior.
- Follow-up: Apply this rule on the next real capability task by choosing a production library or official tool path first, then wrapping it in a package-owned Chem Compute adapter with contract tests and evidence logging.
- Process delta: slow point: conservative fixture-first reasoning delayed real capability work; repeated work: re-arguing dependency/cluster/API concerns instead of registering and testing them; reusable automation: future helper could check stale `in_progress` rows after completed PR ledgers; proposed rule/script change: production-first AGENTS rule added; apply now: yes.

## TASK-0052 Add fixture-backed Crossref record normalization summary

- Status: completed
- Operator: assistant
- Summary: The existing `chem_compute_lit.CrossrefDryRunAdapter` now emits fixture-backed normalized Crossref record summaries, record-count metadata, and quality notes while preserving the same request preview, provider metadata, `EvidenceLevel.DRY_RUN`, and `ClaimEligibility.ENGINEERING_VALIDATION`. Campaign dry-run payloads and the public CLI now expose these normalized records under `literature.records` plus `record_summary` and `quality_notes`, without adding live network calls, source-store writes, or claim-release changes.
- Real compute: no external compute
- Validation: `uv run pytest packages\\chem_compute_lit\\tests\\test_crossref_dry_run_adapter.py -q`, `uv run pytest packages\\chem_compute_campaign\\tests\\test_cli_dry_run_vertical_slice.py -q`, and `uv run pytest packages\\chem_compute_cli\\tests\\test_campaign_dry_run_cli.py -q` failed during RED because the dry-run adapter returned empty records and receipt payloads lacked normalized literature fields, then passed after implementation. Final verifier, full pytest, and pre-commit results are recorded in TEST_EVIDENCE.
- Follow-up: The next adjacent literature slice can either replace the built-in fixture with checked-in fixture files or add source-quality-gate previews for the normalized records, but live retrieval and persistence should stay separate.

## TASK-0053 Bind VASP parser replay evidence into campaign dry-run

- Status: completed
- Operator: assistant
- Summary: Campaign dry-run orchestration now consumes the existing VASP OSZICAR fixture replay path for the VASP dry-run skeleton and binds parser replay metadata, parser-quality gate refs/statuses, and parser provenance refs into the main dry-run evidence payload. The public campaign/CLI receipts expose this under `evidence.metadata.parser_replay` while preserving `EvidenceLevel.DRY_RUN`, `ClaimEligibility.ENGINEERING_VALIDATION`, draft-only claim release, and no-real-compute/no-network safety semantics.
- Real compute: no external compute
- Validation: `uv run pytest packages\\chem_compute_campaign\\tests\\test_dry_run_orchestration.py -q`, `uv run pytest packages\\chem_compute_campaign\\tests\\test_cli_dry_run_vertical_slice.py -q`, and `uv run pytest packages\\chem_compute_cli\\tests\\test_campaign_dry_run_cli.py -q` failed during RED because campaign dry-run receipts lacked parser replay metadata, parser-quality gate refs, and parser provenance refs; `uv run pytest packages\\chem_compute_vasp\\tests\\test_fixture_replay.py -q` stayed green. Final verifier, full pytest, and pre-commit results are recorded in TEST_EVIDENCE.
- Follow-up: The next VASP-adjacent slice should either replace the fixture-backed parser replay handoff with engine-owned collected artifacts or move on to `TASK-0051` for dry-run input manifest observability before any live parse/collect path is attempted.

## TASK-0054 Add dependency- and closure-gated Codex task admission

- Status: completed
- Operator: assistant
- Summary: Added a capability-gated task admission layer across `AGENTS.md`, the execution protocol, the task registry, a new capability registry, readiness and capability templates, verifier smoke checks, and governance ledgers. The repository now separates task completion from capability promotion, requires dependency and closure gates before non-trivial implementation, and classifies current dry-run/no-op/fixture capabilities conservatively instead of treating completed P7 rows as readiness proof.
- Real compute: no external compute
- Validation: Narrow verifier RED/GREEN loop added in `packages\chem_compute_core\tests\test_repo_contract_verifier.py`; the new verifier check failed first because `docs/execution/CAPABILITY_REGISTRY.md` and other admission artifacts were missing, then passed after the governance docs, registry, ADR, and templates were added. Baseline `python -m pytest -q` also showed pre-existing CLI Typer failures unrelated to this task, while `uv run pytest -q` passed in the current workspace.
- Follow-up: Run `TASK-0055` next to audit historical completed tasks against the new dependency, closure, and promotion model before advancing another downstream engine or receipt slice.
- Closeout: `B-001` confirmed `INIT-0060` evidence, ADR-0015, verifier coverage, capability registry entries, PR ledger, and test evidence are present; `TASK_REGISTRY.md` status was corrected from stale `in_progress` to `completed` without promoting any business capability.
- Process delta: slow point: stale task status required manual cross-check against PR/test/task ledgers; repeated work: comparing task rows with PR ledger evidence; reusable automation: a future stale-status checker could flag `in_progress` rows with completed PR/test evidence; proposed rule/script change: none in this ledger-only closeout; apply now: no.

## TASK-0058 Author end-state Research OS design documentation tree from current repo, legacy systems, and OSS references

- Status: in_progress
- Operator: assistant
- Summary: Expanded the desktop-hosted Chinese design mother-set at `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树` from 49 to 168 document/spec files (`.md` + `.yaml`), including 147 markdown documents. The tree now covers overview, source inventory, pitfalls, total tree map, mother-set self-audits, requirement-to-document coverage mapping, backend runtime model, target module/file skeletons for the current repo, owner package/service/worker mappings, core object field dictionaries plus legal-reference matrices, state machines, approval/authorization/side-effect fields, execution/evidence/report/handoff/review/negative-result package schemas, unified projection DTOs and authoritative-ref mappings, repair admission/reentry protocol, event/queue/replay rules, storage-layer placement rules, common subsystem full task chains and slice order, old-project-to-new-owner migration maps, OSS capability adoption matrices, old-implementation-to-new-design crosswalks, current-repo/legacy/OSS reading orders, per-package implementation order, gate-to-owner and test/fixture/evidence landing matrices, old-document chapter crosswalks, per-domain old-feature-to-new-module migration tables, scenario-grade end-to-end example packages, wording templates, and the full `08_实施规格/` layer with canonical enums, model manifest, initial capability registry, legacy anchor map, OSS manifest, acceptance matrix, implementation prompt template, and first-wave slice cards. Final structural audits in this turn report `doc_spec_file_count=168`, `required_files_missing=''`, and `docs_missing_required_headings=0`.
- Real compute: no external compute, no live provider call, no SSH/SLURM, no object-store write, no database migration, no queue consumer execution.
- Validation: repository contract verification plus desktop tree existence/coverage checks are recorded in `TEST_EVIDENCE.md`; the current desktop tree now contains 168 document/spec files, the required anchor docs are present, and the markdown heading audit reports zero files missing the required standard sections.
- Follow-up: If more depth is needed, the next pass should expand the shortest appendix files into larger example payload libraries and scenario-specific templates. If implementation starts instead, use the owner maps, state machines, package schemas, DTOs, target module/file skeletons, package-by-package implementation order, migration/crosswalk tables, and domain task chains as the direct source of truth for capability slicing.
- Process delta: slow point: the legacy mother docs are huge and mix target design, audits, and snapshots; repeated work: re-deriving owner placement and status semantics when tables are missing; reusable automation: future doc-scaffold tooling could generate appendix template stubs and automatically refresh the tree index/stats; proposed rule/script change: none in this task because the output remains an external design mother-set rather than a repo process patch; apply now: no.

## TASK-0059 Add local design KB vector indexer and slice retrieval gate

- Status: completed
- Operator: assistant
- Summary: Added `tools/design_kb.py` as a developer-only local knowledge-base indexer over `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树`. The tool can build a SQLite embedding index from `DOC_INDEX.yaml`, verify path and DB metadata consistency, query ranked design chunks, and generate a pre-development `slice-gate` report that separates slice, local-tooling, OSS, legacy, and qualification-boundary retrieval checks. Tests cover offline indexing/querying/gating, missing path failure, stale metadata failure, unknown-slice blocking before embedding calls, and SiliconFlow key enforcement.
- Reuse path: selected standard-library SQLite/urllib plus the already configured SiliconFlow embeddings endpoint for this developer-tooling gate; did not add Chroma/Qdrant/FAISS as repo dependencies because the task requires a rebuildable local index and slice admission guard, not a product vector platform.
- Real compute: no VASP/Gaussian/MD/ML execution, no SSH/SLURM, no queue consumer, no object-store/database migration. Live external side effect was embedding API calls to build/query the local design index using `SILICONFLOW_API_KEY` from the environment; the key is not stored.
- Validation: ruff, targeted tests, real desktop DB verification, real `SLICE-VASP-002` SiliconFlow slice gate, and repository contract verification are recorded in `TEST_EVIDENCE.md`.
- Follow-up: before each future slice implementation, run `tools/design_kb.py verify` and `tools/design_kb.py slice-gate <SLICE-ID>`; read the returned original files before editing. Rebuild the index after `DOC_INDEX.yaml` or high-priority design docs change.
- Process delta: slow point: manually locating design, local-tooling, OSS, and legacy context across the desktop tree wastes tokens; repeated work: every slice needs the same pre-development retrieval checks; reusable automation: `tools/design_kb.py verify` and `slice-gate`; proposed rule/script change: use the new slice gate before future implementation slices; apply now: yes.

## TASK-0060 Add project-owned MCP servers for design KB, legacy reuse, and local runtime

- Status: completed
- Operator: assistant
- Summary: Added `tools/mcp/chem_mcp_server.py`, three PowerShell wrapper entrypoints, and `tools/mcp/install_local_codex_mcp.ps1` so the project owns the MCP source while each Codex installation gets a complete local runtime copy. The three stdio MCP servers expose design KB verify/query/slice-gate/read tools, legacy search/read/anchor/root tools, and direct registered local tool/Python environment invocation.
- Reuse path: selected a narrow Python stdlib JSON-RPC MCP implementation using local MCP server-pattern guidance and Codex stdio smoke tests; no MCP SDK dependency, third-party code copy, or legacy code copy was introduced.
- Local install: copied the runtime to `C:\Users\yangz\.codex\mcp\chem-compute-project-mcp`, copied wrapper entrypoints to `C:\Users\yangz\.codex\mcp\`, and confirmed local Codex `config.toml` registrations for `chem-design-kb`, `chem-legacy-reuse`, and `chem-local-runtime`.
- Real compute: no VASP/Gaussian/MD/ML execution, no SSH/SLURM, no queue consumer, no object-store/database migration, and no scientific claim promotion. The local runtime MCP can run registered local commands, but its outputs are developer execution results only.
- Validation: MCP lint, targeted protocol tests, installed-wrapper stdio `tools/list` smoke tests for all three servers, local Codex config TOML parse, and repository contract verification are recorded in `TEST_EVIDENCE.md`.
- Follow-up: restart Codex so the newly registered MCP servers become available in the current GUI/tool list. Future remote/HPC MCPs should be separate servers with compute authorization and operation ledgers, not additions to `chem-local-runtime`.

## TASK-0061 Add project-owned MCP servers for WSL runtime, remote cluster, remote transfer, and VASPKIT/VTST

- Status: completed
- Operator: assistant
- Summary: Extended `tools/mcp/chem_mcp_server.py`, wrappers, installer, and tests to expose seven project-owned MCP servers. The second-wave servers add direct WSL command/shell/Python/wrapper calls, SSH/module/scheduler/log calls, scp/sftp/rsync/rclone/checksum/pack transfer calls, and VASPKIT/VTST WSL/remote/local-wrapper calls.
- Reuse path: adopted official Python `mcp>=1.28.0` for the MCP stdio protocol layer, replacing the hand-written JSON-RPC protocol code. Old project remote VASPKIT, VTST capability probe, Bader postprocess, and Slurm runner files were used as behavior references only; no legacy package import or old runner/state architecture was copied.
- Local install: refreshed `C:\Users\yangz\.codex\mcp\chem-compute-project-mcp`, copied all seven wrapper entrypoints to `C:\Users\yangz\.codex\mcp\`, and confirmed local Codex `config.toml` registrations for `chem-design-kb`, `chem-legacy-reuse`, `chem-local-runtime`, `chem-wsl-runtime`, `chem-remote-cluster`, `chem-remote-transfer`, and `chem-vaspkit-vtst`.
- Real compute: no real VASP/Gaussian/MD/ML run was submitted during validation, and no SSH/SLURM/transfer/VASPKIT command was executed in tests beyond profile/list/smoke boundaries. Installed MCP tools can perform side-effecting remote/transfer/tool actions when explicitly called, but those outputs are not product authorization, artifact promotion, VASP completion, NEB proof, or scientific success.
- Validation: official-SDK MCP lint/tests, installer run, installed-wrapper `initialize + tools/list` smoke for all seven servers, Codex config TOML parse, compileall, and repository contract verification are recorded in `TEST_EVIDENCE.md`.
- Follow-up: restart Codex so the GUI discovers the refreshed seven MCP registrations. Future product runner/artifact/evidence work must use Chem Compute authorization and provenance contracts rather than MCP output alone.
- Process delta: slow point: maintaining MCP protocol framing by hand creates unnecessary risk; repeated work: every new MCP would otherwise need custom JSON-RPC handling; reusable automation: official Python `mcp` SDK now owns stdio protocol; proposed rule/script change: use mature official SDKs/libraries by default when they reduce self-maintained infrastructure; apply now: yes.

## TASK-0059 Refresh design KB automatically after document-tree changes

- Status: completed
- Operator: assistant
- Summary: Extended the existing design KB developer tool so `refresh-doc-index` regenerates `DOC_INDEX.yaml` from the real desktop document tree while preserving existing metadata, and `refresh` regenerates `DOC_INDEX.yaml` before rebuilding the SQLite vector index. `verify` and `index` now fail when the desktop tree contains unindexed Markdown/YAML/JSON/TXT files, preventing stale design documents from being silently omitted from retrieval.
- Reuse path: reused the existing PyYAML dev dependency, standard-library path scanning/hash IDs, existing SQLite indexer, and existing SiliconFlow embedding adapter; no new dependency or vector-store platform was added.
- Real compute: no scientific compute, SSH, scheduler, object-store, database migration, or queue action. Live external side effect was a SiliconFlow embedding API call to rebuild the local desktop design KB; the API key remains environment-only.
- Validation: targeted design KB tests, real desktop `refresh`, `verify`, and query checks, and repository contract verification are recorded in TEST_EVIDENCE.
- Follow-up: after any future edit under `D:\SYSTEM\Desktop\ChemCompute_终态设计文档树`, run `uv run python tools\design_kb.py refresh --docs-root "D:\SYSTEM\Desktop\ChemCompute_终态设计文档树" --db "D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\.kb\design_kb.sqlite" --provider siliconflow --model "Qwen/Qwen3-VL-Embedding-8B"`, then verify and query the changed concept.
- Process delta: slow point: document-tree edits required remembering separate DOC_INDEX and SQLite rebuild steps; repeated work: checking whether new docs were indexed; reusable automation: `design_kb.py refresh` plus stale-path detection in `verify`/`index`; proposed rule/script change: document-tree maintenance rules now require refresh + verify + query before declaring design updates complete; apply now: yes.

## TASK-0059 / TASK-0061 / TASK-C2 Fast-start cleanup

- Status: completed
- Operator: assistant
- Summary: Repaired the `chem-design-kb` MCP query path so default MCP retrieval uses local lexical ranking instead of blocking on online embeddings, kept explicit semantic mode available, added regression coverage, and refreshed the installed Codex MCP runtime copy. Tightened execution guidance for fast development by adding `L0`/`L1`/`L2`/`L3` protocol levels, making design-KB retrieval the context-budget control for capability slices, making MCP expansion slice-driven instead of a standalone perfection goal, and registering the C2 research-decision chain as the next mainline implementation queue.
- Real compute: no scientific compute, SSH, SLURM, queue, database, or object-store action. External side effect was SiliconFlow embedding API usage to incrementally refresh the desktop developer KB after editing `ChemCompute_全程序落地超级执行清单.md`.
- Validation: focused design KB tests, MCP query regression test, ruff, repository contract verification, real installed-wrapper `chem-design-kb` JSON-RPC smoke, real desktop KB refresh/verify/query, and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: start product implementation with `TASK-C2-001` unless a higher-priority `L1_repair` is required. For future work, auto-commit verified changes to keep the worktree clean; push when the user asks for clean sync or when the task closeout requires remote synchronization.

## TASK-C2-001 Implement ResearchQuestion intake gate

- Status: completed
- Operator: assistant
- Summary: Added campaign-owned `ResearchQuestionModel` and `build_research_question_from_mission` as the first C2 gate between mission text and downstream planning. The builder normalizes local mission fixtures for adsorption, diffusion, thermochemistry, defect stability, and ML screening, while ambiguous goals emit clarification flags and `blocks_taskgraph_compilation=true`.
- Reuse path: selected existing Pydantic v2 runtime models plus narrow campaign-owned classification logic; no workflow engine, external decision framework, provider call, legacy import, or new third-party package was added.
- Real compute: no external compute, no SSH/SLURM, no provider/network call, no runner handle, no final VASP/Gaussian/MD/ML input, and no claim release.
- Validation: focused research-decision RED/GREEN test failed first because `chem_compute_campaign.research_decision` did not exist, then passed after implementation. Campaign package tests, touched-file ruff, and repository contract verification passed; full pytest and pre-commit results are recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement `TASK-C2-002` so `ResearchContextPackage` separates source/tool/method/parameter evidence before candidate routes or parameter decisions.
- Process delta: slow point: C2 task rows exist in both repo and design-tree queues, and the design-tree slice gate does not know `TASK-C2-001`; repeated work: manual retrieval of the C2 field spec and acceptance matrix; reusable automation: add C2 slice IDs to the design KB slice registry when the design tree is next refreshed; proposed rule/script change: none during this product slice; apply now: no.

## TASK-LIT-001 Add fixture-level source route and quality gate

- Status: completed
- Operator: assistant
- Summary: Added `SourceRouteRequest`, `SourceRoutePackage`, `SourceQualityGateRequest`, `SourceQualityGate`, `build_source_route_package`, and `evaluate_source_quality_gate` to `chem_compute_lit`. The gate accepts local primary/method/documentation records, records background-only context, rejects editorial/review/background-only sources when offered as method or parameter evidence, and reports parameter-evidence gaps without live provider calls or claim release.
- Reuse path: selected narrow Pydantic runtime models and local source-type policy under current Chem Compute boundaries; legacy anchors were used as behavior/semantic references only and no old code was copied.
- Real compute: no external compute, no live provider/network call, no SSH/SLURM, no file write, no runner, no claim release.
- Validation: focused source-route RED/GREEN tests failed first because `chem_compute_lit.source_quality` and request models did not exist; an over-blocking regression test also failed before narrowing background-only rejection to method/parameter roles. Lit package tests, touched-file ruff, and repository contract verification passed.
- Follow-up: resume `TASK-C2-002` and use the new source-route/quality gate as an explicit fixture upstream for `ResearchContextPackage`.
- Process delta: slow point: C2 dependency gate exposed an unregistered repo task for `SLICE-LIT-001`; repeated work: mapping design-queue slice IDs into repo task rows; reusable automation: future design-KB refresh should register first-wave slice IDs directly in repo task candidates; proposed rule/script change: none during this product slice; apply now: no.

## TASK-C2-002 Implement ResearchContextPackage source/tool evidence gate

- Status: completed
- Operator: assistant
- Summary: Added `SourceNeedSet`, `ResearchContextPackageModel`, `infer_source_needs_for_research_question`, and `build_research_context_package` to `chem_compute_campaign`. The context gate consumes fixture-level `SourceQualityGate` results, separates background/method/parameter evidence, records tool refs as availability-only, and blocks candidate workflow generation when method or parameter evidence gaps exist.
- Reuse path: selected existing Pydantic v2 models plus current `chem_compute_lit` source-quality contracts; official literature providers remain future live-adapter candidates, and no legacy code was copied.
- Real compute: no external compute, no live provider/network call, no MCP/tool execution, no SSH/SLURM, no persistent store write, no runner, no TaskGraph/final input, and no claim release.
- Validation: focused research-decision RED test failed first because `ResearchContextPackageModel` did not exist, then passed after implementation. Campaign package tests, touched-file ruff, and repository contract verification passed.
- Follow-up: implement `TASK-C2-003` so `CandidateWorkflowSet` consumes `ResearchContextPackageModel` without treating source metadata or tool availability as route/parameter authority.
- Process delta: slow point: repo-specific C2 rows are not represented as design-tree slice cards; repeated work: manually bridging design KB hits from field dictionary and implementation queue into repo task rows; reusable automation: add repo C2 task IDs to design KB slice/query metadata during a future design-tree refresh; proposed rule/script change: none during this product slice; apply now: no.

## TASK-C2-003 Implement CandidateWorkflowSet generation

- Status: completed
- Operator: assistant
- Summary: Added `CandidateWorkflowModel`, `CandidateWorkflowSetModel`, and `generate_candidate_workflows` to `chem_compute_campaign`. The generator consumes `ResearchQuestionModel` plus `ResearchContextPackageModel`, emits at least three fixture-level route candidates for adsorption, diffusion, and thermochemistry, blocks context evidence gaps, and rejects single-route automatic output unless `manual_reproduction_mode=true`.
- Reuse path: selected existing Pydantic v2 models plus narrow campaign-owned route specs; jobflow, atomate2, FireWorks, and AiiDA remain future executable workflow/DAG references and were not added as dependencies for pre-execution candidate planning.
- Real compute: no external compute, live provider call, MCP/tool execution, SSH/SLURM, persistent store write, runner handle, TaskGraph/final input, route selection, authorization approval, claim release, or scientific conclusion.
- Validation: focused research-decision RED test failed first because `CandidateWorkflowModel` did not exist, then passed after implementation. Campaign package tests, touched-file ruff, and repository contract verification passed; full all-package pytest and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement `TASK-C2-004` so `WorkflowScoreMatrix` scores candidate routes without treating scores as scientific conclusions or execution approval.
- Process delta: slow point: design-KB slice gate still does not recognize repo C2 task IDs and semantic query timed out; repeated work: bounded manual reads of task-named design docs; reusable automation: register repo C2 task IDs in the design-KB slice metadata when the desktop design tree is next refreshed; proposed rule/script change: none during this product slice; apply now: no.

## TASK-C2-004 Implement WorkflowScoreMatrix and selected/rejected route rationale

- Status: completed
- Operator: assistant
- Summary: Added `WorkflowScoreRecordModel`, `WorkflowScoreMatrixModel`, `RejectedWorkflowRecordModel`, `SelectedWorkflowDecisionModel`, `score_candidate_workflows`, and `select_candidate_workflow` to `chem_compute_campaign`. The scorer covers all required dimensions and marks high-cost or scientific-scope-conflicting routes for human review without approving execution.
- Reuse path: selected existing Pydantic v2 models plus narrow transparent scoring policy; pyDecision and pymcdm were considered as MCDA references but not added because this slice needs explicit fixture policy records, not an opaque general-purpose ranking dependency.
- Real compute: no external compute, live provider call, MCP/tool execution, SSH/SLURM, persistent store write, runner handle, TaskGraph/final input, compute authorization, claim release, or scientific conclusion.
- Validation: focused research-decision RED test failed first because `WorkflowScoreMatrixModel` did not exist, then passed after implementation. Campaign package tests, touched-file ruff, and repository contract verification passed; full all-package pytest and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement `TASK-C2-005` so method/modeling/parameter decisions consume scored route refs and require source refs for execution-relevant parameters.
- Process delta: slow point: design-KB MCP transport remained closed, forcing direct original-doc reads; repeated work: documenting the same C2 fixture-only evidence boundary in each readiness report; reusable automation: future C2 task template could prefill the common no-execution/no-claim boundary; proposed rule/script change: none during this product slice; apply now: no.

## TASK-C2-005 Implement MethodDecision ModelingDecision ParameterDecisionSet

- Status: completed
- Operator: assistant
- Summary: Added `MethodDecisionModel`, `ModelingDecisionModel`, `ParameterDecisionSetModel`, `MethodModelingParameterDecisionModel`, and `select_method_and_parameters` to `chem_compute_campaign`. The selector consumes a selected workflow, emits fixture-level method/modeling/parameter decisions, blocks real execution/final input compilation when parameter provenance is missing, and keeps ML screening as proposal-only downstream validation routing.
- Reuse path: selected existing Pydantic v2 models plus narrow Chem Compute decision contracts; pymatgen/materialsproject, cclib, MDAnalysis/MDTraj/OpenMM-class tools, scikit-learn, MLflow, and Optuna remain adapter-planned for later commodity input, parsing, MD, and ML semantics.
- Real compute: no external compute, live provider call, MCP/tool execution, SSH/SLURM, persistent store write, runner handle, TaskGraph/final input, compute authorization, claim release, or scientific conclusion.
- Validation: focused research-decision RED test failed first because `MethodDecisionModel` did not exist, then passed after implementation. Campaign package tests passed; broader verifier, all-package pytest, and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement `TASK-C2-006` so `ResearchDecisionPackage` compilation is required before CampaignSpec/TaskGraph paths and can carry method/modeling/parameter refs without approving execution.
- Process delta: slow point: design-KB MCP transport remained closed and required CLI fallback again; repeated work: C2 readiness reports repeat the same fixture-only/no-execution boundary; reusable automation: a small readiness template could prefill common C2 gates once this chain stabilizes; proposed rule/script change: none during this capability slice; apply now: no.

## TASK-C2-006 Compile ResearchDecisionPackage to CampaignSpec and TaskGraph

- Status: completed
- Operator: assistant
- Summary: Added `ResearchDecisionPackageModel`, `CampaignSpecModel`, `compile_research_decision_package`, `compile_campaign_spec_from_research_decision`, and `compile_task_graph_from_research_decision` to `chem_compute_campaign`. The compiler requires a ResearchDecisionPackage before CampaignSpec/core WorkflowGraph planning and attaches research/method/modeling/parameter refs, approval/preflight refs, artifact/evidence expectations, and qualification boundaries to domain nodes.
- Reuse path: selected existing core `WorkflowGraph` contracts plus narrow campaign-owned compiler models; jobflow, atomate2, FireWorks, AiiDA, and durable orchestration systems remain future adapter/ADR candidates.
- Real compute: no external compute, live provider call, MCP/tool execution, SSH/SLURM, persistent store write, final input rendering, compute authorization, runner handle, artifact write, claim release, or scientific conclusion.
- Validation: focused research-decision RED test failed first because `CampaignSpecModel` did not exist, then passed after implementation. Campaign package tests passed; broader verifier, all-package pytest, and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement the next state-center/TaskCenter or authorization-gate slice so compiled planning nodes cannot be treated as executable without approval, resource, artifact, and provenance gates.
- Process delta: slow point: broad workflow-engine searches were noisy until narrowed to official domains; repeated work: task readiness reports manually list common C2 dependency gates; reusable automation: future C2 template could include a reusable upstream-capability checklist; proposed rule/script change: none during this capability slice; apply now: no.

## TASK-CORE-001 Implement authoritative state model seeds

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_core.models_state` with `MissionModel`, `CampaignModel`, `TaskGraphModel`, `TaskNodeModel`, state enums, request models, and pure builder functions. The fixture constructs all four local state seeds and tests reject unknown states, negative replan counts, bad edge refs, and forbidden output fields.
- Reuse path: selected existing Pydantic v2 plus a narrow core-owned implementation; AiiDA provenance/process concepts and legacy state-transition anchors were semantic references only, with no dependency, code copy, or legacy import.
- Real compute: no external compute, network call, SSH/SLURM, persistent store write, TaskCenter service, authorization ticket, runner handle, final input rendering, artifact/provenance store, claim release, scientific conclusion, or capability promotion.
- Validation: focused authoritative-state RED test failed first because `chem_compute_core.models_state` did not exist, then passed after implementation. Core package tests, touched-file ruff, and repository contract verification passed; full all-package pytest and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement the next TaskCenter/authorization-gate slice so these local state seeds can be admitted into a controlled state transition path without becoming executable by themselves.
- Process delta: slow point: design-KB MCP verify transport closed, requiring CLI fallback and later semantic slice gate wait; repeated work: manually copying slice-card acceptance metadata into task/readiness/ledger rows; reusable automation: a helper could generate a repo task/readiness skeleton from a slice-card ID; proposed rule/script change: none during this product slice; apply now: no.

## TASK-CORE-002 Implement authorization ticket model seeds

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_core.authorization` with `ApprovalRequestModel`, `ApprovalDecisionModel`, `AuthorizationTicketModel`, create/request models, side-effect and approval enums, and pure builder functions. The fixture constructs a request -> decision -> ticket chain and tests reject unknown enums, unbounded `granted_scope=all`, P4+ tickets without commands, missing ticket expiration, and forbidden output fields.
- Reuse path: selected existing Pydantic v2 plus a narrow core-owned implementation; legacy execution-authorization and side-effect-policy anchors were semantic references only, with no dependency, code copy, or legacy import.
- Real compute: no external compute, network call, SSH/SLURM, persistent authorization store, TaskCenter service, runner handle, remote submit receipt, artifact/provenance store, claim release, scientific conclusion, or capability promotion.
- Validation: focused authorization-ticket RED test failed first because `chem_compute_core.authorization` did not exist, then passed after implementation. Core package tests, touched-file ruff, repository contract verification, and full all-package pytest passed; final pre-commit is recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement the next TaskCenter/admission slice so state seeds and authorization tickets can be checked together before any runner or artifact/provenance path is reachable.
- Process delta: slow point: slice acceptance fields for authorization required manual transfer into task/readiness/registry rows; repeated work: core seed slices repeat the same fixture-only/no-runner/no-claim boundary; reusable automation: a future helper could generate task/readiness/ledger skeletons from slice-card IDs; proposed rule/script change: none during this product slice; apply now: no.

## TASK-CORE-003 Implement artifact provenance receipt model seeds

- Status: completed
- Operator: assistant
- Summary: Added fixture-level `ArtifactReceiptModel`, `ProvenanceEventModel`, create models, and pure builders. The fixture constructs receipt/event objects with URI, SHA-256 integrity metadata, artifact role, producer refs, subject/input/output refs, actor, timestamp, state transition fields, and dry-run evidence ceilings.
- Reuse path: selected existing Pydantic v2 plus existing core artifact/provenance contracts; AiiDA and W3C PROV were semantic references only, and legacy remote-action/task-runtime anchors were used as behavior-boundary references with no dependency, code copy, or legacy import.
- Real compute: no external compute, network call, SSH/SLURM, artifact-store write, provenance-store write, event bus, persistent store, TaskCenter service, runner handle, remote submit receipt, claim release, scientific conclusion, or capability promotion.
- Validation: focused artifact-provenance RED test failed first because `ArtifactReceiptCreate` did not exist, then passed after implementation. Core package tests and touched-file ruff passed; broader verifier, all-package pytest, and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement the next knowledge evidence/claim basics or TaskCenter/admission slice so artifact/provenance refs can bind to evidence without becoming accepted scientific claims.
- Process delta: slow point: field-spec search for model-specific sections is noisy because `ArtifactReceiptModel` appears as refs in many downstream models; repeated work: manually extracting slice row, acceptance row, and legacy/OSS refs into readiness/ledger rows; reusable automation: a slice-card-to-task skeleton helper would reduce this repeated work; proposed rule/script change: none during this product slice; apply now: no.

## TASK-KNOW-001 Implement evidence and claim basics model seeds

- Status: completed
- Operator: assistant
- Summary: Added fixture-level `EvidenceRecordModel`, `ClaimModel`, create/request models, and pure builders. The fixture constructs evidence and draft claim objects with evidence level, source ref, content summary, artifact/provenance refs, quality flags, claim eligibility, evidence refs, qualification ceiling, and no release state.
- Reuse path: selected existing Pydantic v2 through the current core dependency plus existing core evidence/claim eligibility enums and ceilings; `SLICE-KNOW-001` declares no OSS dependency, and the legacy evidence-path anchor was used only as behavior-boundary reference with no code copy or import.
- Real compute: no external compute, network call, SSH/SLURM, knowledge-store write, evidence-ledger write, claim-store write, review workflow, claim release, accepted claim, scientific conclusion, or capability promotion.
- Validation: focused evidence/claim RED test failed first because `chem_compute_knowledge.claim_service` did not exist, then passed after implementation. Knowledge package tests and touched-file ruff passed; broader verifier, all-package pytest, and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement claim review/release gate scaffolding or evidence package binding so evidence/claim seeds can enter the qualification chain without becoming accepted scientific claims.
- Process delta: slow point: design KB semantic slice gate timed out and required local fallback to original design files; repeated work: task/readiness/ledger scaffolding is now repeated across core/knowledge seed slices; reusable automation: a slice-card-to-task skeleton helper remains useful; proposed rule/script change: none during this product slice; apply now: no.

## TASK-OPS-001 Implement repair admission and reentry model seeds

- Status: completed
- Operator: assistant
- Summary: Added fixture-level `RepairAdmissionRecordModel`, `RepairAttemptModel`, `ReentryDecisionModel`, request models, `RepairState`, and pure builders in core plus ops wrapper functions. The fixture constructs admitted repair, validation attempt, approved reentry, and rejected reentry records with bounded scopes, sandbox refs, authorization/patch refs, validation command preview, limitations, target refs, and monitoring refs.
- Reuse path: selected existing Pydantic v2 plus narrow Chem Compute repair-boundary models; `custodian` was kept as semantic reference for error recovery/job-management concepts, and legacy repo-patch/sandbox anchors were used only as behavior-boundary references with no dependency, code copy, or legacy import.
- Real compute: no external compute, network call, SSH/SLURM, sandbox runtime, file patching, subprocess execution, persistent state store, repair ledger, artifact/provenance store write, runner handle, remote submit receipt, claim release, scientific conclusion, or capability promotion.
- Validation: focused repair-admission tests passed. Ops package tests, core package tests, touched-file ruff, and repository contract verification passed; full all-package pytest and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement TaskCenter or repair runtime admission only after persistent state, authorization enforcement, artifact/provenance storage, and repair validation evidence boundaries are ready.
- Process delta: slow point: repair slice ledger/readiness scaffolding repeats the same fixture-only/no-side-effect boundary as recent core/knowledge seed slices; repeated work: manually transferring design-tree field specs into task/readiness/registry rows; reusable automation: a slice-card-to-task skeleton helper remains useful; proposed rule/script change: none during this capability slice; apply now: no.

## TASK-OPS-002 Implement TaskCenter admission DTO gate

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_ops.task_center` with `TaskCenterAdmissionRequest`, `TaskCenterAdmissionRecordModel`, `TaskCenterAdmissionState`, and `admit_task_graph_to_task_center`. The gate consumes ResearchDecisionPackage-gated TaskGraph refs plus authorization/artifact/provenance/evidence expectation refs, records admitted/blocked readiness and next actions, and rejects execution-ready or final-input-ready payloads without creating persistent TaskCenter state, queue entries, runner handles, or claim release.
- Reuse path: compared existing Chem Compute core state/authorization/artifact contracts and mature workflow/orchestration references (jobflow, FireWorks, AiiDA, Temporal); kept the implementation as a narrow local DTO gate with no new dependency and no legacy import.
- Real compute: no external compute, no TaskCenter service, no queue/event stream, no runner submission, no final input, no artifact/provenance store write, no claim release, and no capability promotion.
- Validation: `uv run pytest packages/chem_compute_ops/tests/test_task_center_admission.py -q`; `uv run pytest packages/chem_compute_ops -q`; `uv run pytest packages/chem_compute_core -q`; `uv run ruff check packages/chem_compute_ops/src/chem_compute_ops/task_center.py packages/chem_compute_ops/src/chem_compute_ops/__init__.py packages/chem_compute_ops/tests/test_task_center_admission.py packages/chem_compute_ops/tests/test_repair_admission.py`; `uv run python tools/verify_repo_contracts.py`; `uv run pytest -q`; `uv run pre-commit run --all-files`
- Follow-up: the next gate is persistent TaskCenter state plus authorization/runner admission integration, then repair reentry and API/Web state explanation slices.
- Process delta: slow point: repeated manual ledger and readiness edits across capability slices; repeated work: appending task/PR/test evidence rows by hand; reusable automation: a small helper for ledger row scaffolding would reduce copy/paste; proposed rule/script change: none this turn; apply now: no.

## TASK-CORE-004 Implement local state transition and explanation seeds

- Status: completed
- Operator: assistant
- Summary: Added `chem_compute_core.state_center` with `StateTransitionRequest`, `StateTransitionRecordModel`, `StateExplanationModel`, `ParticipantStatus`, `StateTransitionState`, and pure builders. The fixture constructs a local ResearchDecisionPackage-gated TaskGraph state transition and user-facing explanation with authoritative refs, previous/current state, blockers, warnings, next actions, evidence refs, qualification ceiling, and participant status.
- Reuse path: selected existing Pydantic v2 plus narrow core-owned DTOs; AiiDA and Temporal were semantic references for provenance/history concepts, and the legacy VASP task-runtime transition anchor was used only as a behavior-boundary reference with no dependency, code copy, or legacy import.
- Real compute: no external compute, network call, SSH/SLURM, persistent state store, projection service, event bus, queue consumer, TaskCenter service, runner handle, remote submit receipt, final input, artifact/provenance store write, claim release, scientific conclusion, final success, or capability promotion.
- Validation: focused state-center RED test failed first because `chem_compute_core.state_center` did not exist, then passed after implementation. Core package tests and touched-file ruff passed; broader verifier, all-package pytest, and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement persistent StateCenter write path or TaskCenter state integration only after authorization enforcement, artifact/provenance/evidence binding, and projection refresh boundaries are explicit.
- Process delta: slow point: repeated readiness and ledger scaffolding across consecutive seed slices; repeated work: copying validation rows and no-side-effect boundary text manually; reusable automation: a small ledger/readiness row helper would now remove repeated copy/paste; proposed rule/script change: defer until after this capability slice to avoid broad process work in a product commit; apply now: no.

## TASK-OPS-003 Bridge TaskCenter admission to state explanation

- Status: completed
- Operator: assistant
- Summary: Added `explain_task_center_admission_state` in `chem_compute_ops.task_center`. The helper converts fixture-level TaskCenter admission records into core `StateExplanationModel` DTOs through the core state-center builders, mapping admitted records to `validated -> ready_to_dispatch` and blocked records to `validated -> blocked`.
- Reuse path: reused existing Chem Compute TaskCenter admission and core state-center DTOs plus Pydantic v2; jobflow, FireWorks, AiiDA, and Temporal remain semantic references for workflow/history/provenance behavior only, with no dependency, code copy, persistent service, or legacy import.
- Real compute: no external compute, network call, SSH/SLURM, persistent state store, projection service, event bus, queue consumer, TaskCenter service, runner handle, remote submit receipt, command execution, final input, artifact/provenance store write, claim release, scientific conclusion, final success, or capability promotion.
- Validation: focused TaskCenter admission test failed first because `explain_task_center_admission_state` did not exist, then passed after implementation. Ops/core package tests, touched-file ruff, repository contract verification, all-package pytest, and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: implement persistent TaskCenter/StateCenter write path only after authorization enforcement, event/projection boundaries, artifact/provenance/evidence binding, and runner admission are explicit.
- Process delta: slow point: repeated readiness and ledger scaffolding still dominates small bridge slices; repeated work: task/readiness/test/pr/reuse rows are manually copied across seed/bridge tasks; reusable automation: a small existing-ledger helper remains useful but should be separate from product slices; proposed rule/script change: none in this task; apply now: no.

## TASK-0062 Add VASP MCP task-readiness audit checklist

- Status: completed
- Operator: assistant
- Summary: Added `chem-vasp` developer-tooling support for the pasted 26-section VASP checklist through `vasp_rule_catalog` and `vasp_task_readiness_audit`. The audit performs lightweight task-directory parsing, emits structured PASS/WARN/REVIEW/BLOCK/FAIL/RUNNING/PENDING findings, includes `recommended_followup_tools` for specialized MCP owners, and is consumed by `vasp_acceptance_by_family` as a blocker source.
- Reuse path: selected official VASP documentation as behavior reference plus existing specialized MCP capabilities. No new dependency was added; ASE/pymatgen-backed structure work remains in `chem-structure`, VASPKIT/VTST work remains in `chem-vaspkit-vtst`, and electronic/defect/postprocess work remains in their MCPs.
- Real compute: no external compute, SSH/SLURM, VASP run, file transfer, artifact promotion, product StateCenter write, accepted claim, or capability promotion.
- Validation: focused readiness-audit tests, touched-file Ruff, full project MCP tests, compileall, repo contracts, installed Codex MCP smoke, and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: convert high-value audit sections into product-owned VASP/structure validators once the execution path has ResearchDecisionPackage, authorization, artifact/provenance, and StateCenter integration.
- Process delta: slow point: repeated MCP ledger/README updates; repeated work: copying developer-tooling boundaries across docs; reusable automation: a future MCP task ledger helper could append task/test/pr/interface rows from tool metadata; proposed rule/script change: none during this task; apply now: no.

## TASK-0063 Add VASP MCP compute-task audit aggregator

- Status: completed
- Operator: assistant
- Summary: Added four `chem-vasp` developer-tooling tools: `vasp_compute_task_audit`, `vasp_task_dependency_dag_check`, `vasp_cost_queue_strategy`, and `vasp_canonical_directory_check`. The aggregate report merges existing readiness/family/postprocess outputs with dependency lineage, cost/queue, canonical-directory, and provenance summaries in standard JSON.
- Reuse path: reused existing `chem-vasp` audit parsers and task-family matrix; jobflow/atomate2/custodian-style workflow and recovery semantics were treated as behavior references only. No new dependency, copied code, remote command, or legacy import was added.
- Real compute: no external compute, SSH/SLURM command, VASP run, file transfer, directory mutation, product StateCenter write, artifact promotion, accepted claim, or capability promotion.
- Validation: RED tests failed first for missing tools, then focused compute-audit tests passed. Full project MCP tests, Ruff, compileall, repo contracts, installed Codex MCP smoke, and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: move any audit rule that becomes product-critical into package-owned validators once ResearchDecisionPackage, authorization, artifact/provenance, and StateCenter integration are active.
- Process delta: slow point: MCP tool additions still require repetitive registry/README/test evidence edits; repeated work: interface and risk rows repeat the developer-tooling boundary; reusable automation: a small MCP tool metadata-to-ledger helper would now save time; proposed rule/script change: none in this task; apply now: no.

## TASK-0061/TASK-0063 Repair remote MCP queries and VASP remote audit snapshot

- Status: completed
- Operator: assistant
- Summary: Repaired installed MCP behavior exposed by real calls. The MCP dispatcher now accepts direct tool names plus Codex client-prefixed and concatenated names for `remote_cluster_profile`. `chem-remote-cluster` now exposes stable parsed helper tools for Slurm queue, node status, job detail, bounded project-tree listing, and VASP progress snapshots. `vasp_compute_task_audit` now supports `backend=remote` by reading a bounded white-list snapshot from a remote workdir and declared parent/dependency dirs before reusing the local audit chain.
- Reuse path: reused the existing official Python MCP SDK layer, existing SSH/Slurm CLI surfaces, existing VASP audit parser chain, and project MCP installer. No new dependency, legacy import, runner framework, state store, queue system, or artifact/provenance path was added.
- Real compute: performed only authorized short read-only remote probes on `yzw-cluster` through installed MCP wrappers: `squeue`, `sinfo`, bounded `find`, bounded VASP progress tails, and base64 reads of VASP audit white-list files. No job was submitted, cancelled, deleted, or modified; no remote file was mutated; no product artifact promotion, product StateCenter write, accepted claim, scientific conclusion, or capability promotion was made.
- Validation: focused RED/GREEN tests covered client-prefixed tool-name normalization, stable remote helper fixture parsing, remote audit snapshot fixture mode, destination directory creation, and large remote snapshot stdout preservation. Full project MCP tests, Ruff, compileall, repo contracts, installer rerun, and installed-wrapper remote smoke are recorded in `TEST_EVIDENCE.md`.
- Follow-up: product-level VASP acceptance should move high-value audit rules into package-owned validators after ResearchDecisionPackage, authorization, artifact/provenance, StateCenter, and evidence gates are active.
- Process delta: slow point: installed MCP behavior can diverge from project source if the installer is not rerun after fixes; repeated work: ad-hoc JSON-RPC smoke snippets are needed for wrapper-level validation; reusable automation: a future focused `tools/mcp/smoke_installed.py` helper could standardize installed-wrapper smoke without changing product code; proposed rule/script change: none in this repair commit; apply now: no.

## TASK-0061/TASK-0063 Harden remote-path VASP/structure MCP audit semantics

- Status: completed
- Operator: assistant
- Summary: Hardened MCP remote-path semantics so VASP DAG/canonical/cost/audit tools distinguish `backend=remote|ssh` from local Windows paths, default remote target discovery maps `default` to `yzw-cluster`, Slurm multi-job detail calls split into valid per-job `scontrol show job <id> -o` probes, and `chem-structure` exposes `structure_remote_adsorption_batch_preflight` for read-only remote structure snapshots and adsorbate/slab inference. `vasp_compute_task_audit` now accepts naming policy, explicit parent acceptance, method profile, parent/dependency snapshots from arguments, and optional structure-preflight merge.
- Reuse path: reused the existing official Python MCP SDK layer, existing Windows OpenSSH/Slurm/POSIX command surfaces, existing VASP audit parser chain, existing structure preflight functions, and the project MCP installer. No new dependency, legacy import, workflow engine, queue adapter, artifact store, or product state path was added.
- Real compute: no job submission, cancellation, shared-data mutation, long task, or scientific compute. Validation used local fixtures and installed-wrapper protocol smoke only.
- Validation: RED tests first failed for remote path misinterpretation, snake-case canonical policy, uncertain cost queue status, parent snapshot omission, missing structure remote batch tool, and multi-job Slurm syntax. Focused tests then passed with 9 tests; full project MCP tests passed with 59 tests; Ruff, compileall, repo contracts, local Codex MCP installer, and installed-wrapper smoke for `chem-remote-cluster`, `chem-vasp`, and `chem-structure` passed.
- Follow-up: product-level VASP/scientific acceptance should be implemented in package-owned validators with StateCenter, authorization, artifact/provenance, and evidence gates, not by promoting MCP audit reports.
- Process delta: slow point: installed-wrapper smoke still requires an ad-hoc JSON-RPC script; repeated work: the same initialize/tools-list/tools-call checks recur after every MCP change; reusable automation: add a focused installed-wrapper smoke helper when MCP changes recur again; proposed rule/script change: none in this task to avoid broad tooling churn; apply now: no.

## TASK-0061/TASK-0063 Finish VASP remote audit repair and generic campaign ops MCP tools

- Status: completed
- Operator: assistant
- Summary: Repaired the remaining `vasp_compute_task_audit` installed-call issues: `backend=ssh` now uses the remote snapshot path, `target=default` normalizes to `yzw-cluster`, snapshot directory names preserve snake_case task basenames, `group_lightweight_final_standard` maps to `group_lightweight_final`, and explicit accepted dependencies no longer receive a ghost `parent` record. Added generic `chem-vasp` tools for `classify_vasp_campaign`, `prepare_vasp_restart`, and `generate_potcar_default`.
- Reuse path: reused existing VASP MCP parser/readiness helpers, POSCAR/POTCAR order validation, standard-library file handling, and the existing project MCP installer. No new dependency, legacy import, product runner, queue adapter, artifact store, or state path was added.
- Real compute: no job submission, cancellation, remote mutation, long task, or scientific compute. Validation used local fixtures plus installed-wrapper JSON-RPC smoke only.
- Validation: RED tests first failed for `backend=ssh` falling through to local audit, missing runbook profile alias, ghost parent dependency injection, `remote_run_shell target=default`, and the three missing generic VASP campaign tools. Focused tests, full project MCP tests, Ruff, compileall, repo contracts, local Codex MCP installer, and installed-wrapper smoke passed after repair.
- Follow-up: promote high-value VASP acceptance/restart/POTCAR behavior into product validators only after ResearchDecisionPackage, authorization, artifact/provenance, StateCenter, and evidence gates are active.
- Process delta: slow point: installed-wrapper smoke scripts are still hand-written; repeated work: every MCP change repeats source tests plus installed-copy smoke; reusable automation: a focused installed-wrapper smoke helper is now worth adding in a separate tooling task; proposed rule/script change: none during this repair; apply now: no.

## TASK-0061/TASK-0063 Complete backend-aware VASP campaign/restart MCP repair

- Status: completed
- Operator: assistant
- Summary: Removed the local-first behavior from the newly added VASP campaign/restart tools. `classify_vasp_campaign`, `prepare_vasp_restart`, and `vasp_compute_task_audit` now resolve backend semantics first: local paths use local reads, while `backend=remote|ssh` or remote-style `/home/...` paths use bounded remote snapshots before parsing. Remote campaign classification supports JSON, TSV/CSV, line-list manifests, and project-root discovery. Remote restart planning supports dry-run snapshots and explicit bounded `write=true` operations for `CONTCAR -> POSCAR`, failed-start cleanup, and declared INCAR overrides.
- Reuse path: reused existing VASP parser/readiness helpers, shared MCP SSH snapshot code, and the project MCP installer. No new dependency, legacy import, product runner, queue adapter, artifact store, or state path was added.
- Real compute: no VASP calculation, job submission, cancellation, shared-data mutation, or long remote task. Installed-wrapper validation used local snapshot fixture mode plus MCP protocol smoke only.
- Validation: RED tests first failed for remote campaign schema rejection, remote restart schema rejection, oversized POTCAR misreported as missing, and generic `*.vasp` submit-script discovery. Focused tests, VASP MCP tests, full project MCP tests, Ruff, compileall, repo contracts, installed local Codex MCP sync, and installed-wrapper smoke passed after repair.
- Follow-up: Codex client tool-discovery exposure should be retested in a fresh session after this installed-copy sync; direct installed wrappers expose `chem-remote-cluster`, `chem-vasp`, and `chem-structure` correctly.
- Process delta: slow point: current Codex sessions may not refresh MCP exposure even after config changes; repeated work: installed-wrapper smoke is still custom script text; reusable automation: add a project-owned installed-wrapper smoke helper if another MCP exposure issue appears; proposed rule/script change: none in this repair; apply now: no.

## TASK-0061/TASK-0063 Repair running VASP audit empty-CONTCAR semantics

- Status: completed
- Operator: assistant
- Summary: Repaired `vasp_compute_task_audit` for running VASP tasks where `CONTCAR` exists but is still empty or too short. Running-stage audits now treat that `CONTCAR` state as `PENDING`, fall structure preflight back to parseable `POSCAR`, and avoid using completion acceptance gates as the VASP section for running tasks.
- Reuse path: reused existing VASP readiness, diagnosis, and structure preflight code; no new dependency, legacy import, product runner, state path, or artifact system was added.
- Real compute: no VASP job, SSH command, scheduler action, transfer, or remote mutation. Validation used local fixtures and installed-wrapper smoke only.
- Validation: RED test first reproduced the `POSCAR/CONTCAR has fewer than 8 lines` failure; focused tests, full project MCP tests, Ruff, compileall, repo contracts, pre-commit, local Codex MCP sync, and installed-wrapper smoke passed after repair.
- Process delta: slow point: running-stage audit semantics were mixed with acceptance-stage gates; repeated work: stage-specific VASP audit edge cases keep surfacing through real calls; reusable automation: future VASP audit fixtures should include running, pending, failed-start, and acceptance examples; proposed rule/script change: none in this repair; apply now: no.

## TASK-0064 Expand Gaussian/QC MCP expert tooling and workflow helpers

- Status: completed
- Operator: assistant
- Summary: Expanded `chem-gaussian` into a shared-engine Gaussian expert MCP with 80 rendering, audit, cclib-backed parsing, scientific gate, recovery, checkpoint/fchk, and cube tools. Extended `chem-remote-cluster` and `chem-remote-transfer` with Gaussian staging/status/submit/collect/hash/scratch utilities, extended `chem-structure` with RDKit-backed Gaussian structure helpers, added `chem-qc-workflow`, `chem-reaction-profile`, `chem-spectroscopy`, and `chem-method-advisor`, and updated the local Codex MCP installer to register 28 servers.
- Reuse path: reused the official Python MCP SDK, existing project MCP dispatcher, audited main-Python chemistry libraries such as `cclib`, RDKit/OpenBabel-class structure tooling, the dedicated optking/QCEngine environment where appropriate, and remote `Gaussian/16.A03` command tools. No legacy architecture, product runner, artifact store, StateCenter, or duplicate parser framework was introduced.
- Real compute: no Gaussian production calculation, job cancellation, shared scratch cleanup, product artifact promotion, StateCenter write, claim release, or capability promotion was performed. Remote submit/cancel/cleanup tools require an authorization ticket before real side effects; without a ticket they return `BLOCK`.
- Validation: project MCP tests passed with 87 tests, touched MCP/Gaussian Ruff passed, MCP and Gaussian sources compiled, repository contracts passed, the local Codex MCP installer reported 28 server registrations, and installed-wrapper smoke verified `chem-gaussian`, `chem-remote-cluster`, `chem-remote-transfer`, `chem-structure`, and the four new QC helper MCPs.
- Follow-up: promote any workflow-facing Gaussian/QC behavior into product packages only after TaskCenter/StateCenter, authorization ticket persistence, artifact/provenance binding, and scientific evidence gates are active.
- Process delta: slow point: MCP expert-tool expansion still requires repeated source/installed-wrapper validation; repeated work: the same boundary fields must be asserted across many tools; reusable automation: generated MCP boundary-field contract tests would reduce repetition; proposed rule/script change: none in this commit; apply now: no.

## TASK-0064 Harden Gaussian canonical MCP submit resource contract

- Status: completed
- Operator: assistant
- Summary: Hardened `remote_submit_canonical_gaussian_task` so Gaussian safe-submit consumes or rejects every scheduler resource field, validates Gaussian Link0 `%nprocshared/%mem` against the requested Slurm allocation, blocks active WorkDir conflicts, writes full Slurm resource directives and command options, and verifies submitted jobs with `scontrol show job <id> -o` before returning clean `submitted` status.
- Reuse path: reused the existing project MCP server, remote-cluster Slurm parsers, OpenSSH/Slurm command surfaces, and official Gaussian/Slurm resource semantics. No new runner framework, queue system, product StateCenter, artifact/provenance store, or legacy architecture was introduced.
- Real compute: one authorized short yzw-cluster Gaussian smoke submit was performed through MCP only. Job `40749` used `cn7/52cores2`, `--cpus-per-task=52`, `--mem=120GB`, and `--exclusive`; post-submit verification passed for `WorkDir`, `Command`, `NumCPUs=52`, `NumTasks=1`, `NumNodes=1`, `NodeList=cn7`, `Partition=52cores2`, and `OverSubscribe=NO`; the job was cancelled after verification.
- Validation: focused canonical-submit tests passed with 9 tests; full project MCP tests passed with 121 tests; Ruff, compileall, repo contracts, diff check, and pre-commit are recorded in `TEST_EVIDENCE.md`.
- Follow-up: product-level Gaussian submission should later move from MCP developer tooling into package-owned runner/admission contracts after persistent authorization, TaskCenter/StateCenter, artifact/provenance, and evidence gates are active.
- Process delta: slow point: real MCP smoke setup still requires ad-hoc JSON-RPC helper code; repeated work: source tests, installed-wrapper sync, and wrapper smoke recur after every MCP change; reusable automation: a dedicated installed-wrapper/live-smoke helper would reduce future validation friction; proposed rule/script change: not in this commit to avoid broadening scope; apply now: no.

## TASK-0061/TASK-0063 Repair VASP MCP remote audit and task-family resource semantics

- Status: completed
- Operator: assistant
- Summary: Repaired VASP/structure MCP developer-tool behavior exposed by real monitoring: `vasp_task_readiness_audit` now supports remote snapshots without Windows-localizing `/home/...` paths; oversized remote `OUTCAR` evidence is accepted through metadata/tail files instead of being treated as missing; running relax audits return monitor semantics instead of acceptance-blocker failure; campaign DAG/monitor defaults no longer inflate missing derived stages unless stage rules are requested; top-level static-like tasks keep stage-aware family semantics; `structure_remote_adsorption_batch_preflight` skips adsorption vacuum rules for parent/interface/bulk models; VASP submit preflight node selection is driven by generic task-family `resource_policy`, so economical families choose the smallest sufficient idle node and high-CPU families prefer larger nodes.
- Reuse path: reused existing MCP VASP audit, remote snapshot, Slurm fixture parsing, structure parsing, and campaign classification helpers. No new dependency, product runner, queue authority, artifact/provenance store, StateCenter path, or legacy architecture was introduced.
- Real compute: no VASP job submission, cancellation, remote mutation, shared directory write, artifact promotion, or scientific acceptance. Validation used local fixtures and installed-wrapper protocol smoke only.
- Validation: RED/GREEN focused tests covered remote readiness path preservation, oversized remote output evidence, running relax monitor state, manifest-only DAG defaults, task-family resource-policy node scoring across 12 VASP families, structure parent-model adsorption rule skipping, and remote static child preflight evidence. Full project MCP tests, Ruff, compileall, repo contracts, pre-commit, installer sync, and installed-wrapper smoke are recorded in `TEST_EVIDENCE.md`.
- Follow-up: fresh Codex dynamic tool recall still needs user-session verification after MCP process restart because the client indexes tools outside this source test loop.
- Process delta: slow point: MCP installed-wrapper smoke remains ad hoc per repair; repeated work: VASP remote audit edge cases keep requiring source plus installed-copy validation; reusable automation: a shared JSON-RPC wrapper smoke helper would reduce repeated scripting if another MCP exposure issue appears; proposed rule/script change: none in this repair; apply now: no.

## TASK-0064 Gaussian canonical safe-submit and proxy-chain repair

- Status: completed
- Operator: assistant
- Summary: Repaired the canonical Gaussian safe-submit path so `remote_submit_canonical_gaussian_task` now blocks invalid modules before `sbatch`, expands the default scratch root safely, treats pending jobs as requested-node verification instead of immediate node mismatch, and maps scheduler `resources` fields into Slurm directives. Also exposed the VASP safety-chain proxy tools from `chem-remote-cluster` so the remote cluster surface can discover the same VASP orchestration tools as `chem-vasp`.
- Reuse path: reused the existing project MCP server, remote-cluster and Gaussian helper code, and official Slurm/Gaussian semantics. No new runner framework, queue system, product StateCenter, artifact/provenance store, or legacy architecture was introduced.
- Real compute: no production Gaussian calculation was performed in this repair. Validation used local tests and installed-wrapper smoke only.
- Validation: focused canonical-submit and proxy-chain tests passed with 4 tests, `uv run python -m compileall tools/mcp` passed, and the surrounding project MCP suite was already green from the prior repair set.
- Follow-up: dynamic Codex tool recall still needs a fresh session after MCP install sync if the client cache is stale; source and installed-wrapper surfaces now expose the repaired chain.
- Process delta: slow point: installed MCP exposure can lag source changes until the runtime copy is resynced; repeated work: Gaussian safe-submit and VASP MCP repairs both need source plus installed-wrapper validation; reusable automation: a single installed-wrapper smoke helper would reduce repeated JSON-RPC scaffolding; proposed rule/script change: none in this repair; apply now: no.

## TASK-0061/TASK-0063 Repair VASP classifier/preflight consistency for scheduler/static/continuation

- Status: completed
- Operator: assistant
- Summary: Repaired VASP campaign/preflight consistency so explicit scheduler overlay can add scheduler-only running/pending child tasks without merging them into parent relax tasks, `static/` derived directories are accepted as canonical static layouts, and `task_family=continuation` normalizes to restart preflight with same-workdir restart evidence instead of requiring an external accepted parent.
- Reuse path: reused existing VASP classifier, dependency DAG, canonical naming, family-check, and Slurm fixture helpers. No new MCP server, product runner, queue system, artifact/provenance store, or legacy bridge was added.
- Real compute: no VASP submission, cancellation, SSH mutation, shared directory write, artifact promotion, or scientific acceptance. Validation used local fixtures and installed-wrapper protocol smoke only.
- Validation: focused consistency regressions passed, combined VASP/structure/Gaussian MCP regressions passed, full project MCP tests passed with 137 tests, diff check/compileall/repo contracts passed, local Codex MCP install sync reported 28 configured servers, and installed `chem-vasp` smoke confirmed static-subdir and continuation preflight behavior.
- Follow-up: live Codex dynamic tool recall still depends on a fresh client/runtime session; installed wrappers are synced and smoke-tested.
- Process delta: slow point: installed-wrapper smoke still requires ad-hoc JSON-RPC scripts; repeated work: each MCP repair repeats source tests plus installed-copy smoke; reusable automation: a shared wrapper smoke helper would now remove repeated scripting; proposed rule/script change: defer to avoid broadening this repair; apply now: no.

## TASK-0064 Repair Gaussian remote ops collection, scheduler detail fallback, and semantic diagnostics

- Status: completed
- Operator: assistant
- Summary: Repaired remaining Gaussian/remote MCP gaps so `remote_slurm_queue` can filter Gaussian campaign jobs by engine/job-name/workdir, `remote_node_status` can dedupe physical nodes and group full-node candidates, `remote_job_detail` can fall back from `scontrol` to `sacct` with partial success, `remote_transfer_get` can create local parent directories, Gaussian collect/stage tools can recurse nested attempt/prepared-input layouts with role/relative-source/sha256 manifests, `gaussian_audit_modredundant` catches the reproduced l101 ModRedundant scan parse pattern, `gaussian_parse_log_summary` reports stage-aware input parsing and spin diagnostics, `gaussian_gate_scan` blocks parse-stage scan failures, and `gaussian_check_chk` reports optional fchk/log consistency and final geometry counts.
- Reuse path: reused existing project MCP surfaces, current remote-cluster Slurm parsers, local/remote transfer helpers, and `chem_compute_gaussian.toolkit`; official Slurm and Gaussian semantics were used as behavior references. No new dependency, product runner, queue system, artifact store, StateCenter, or legacy architecture was introduced.
- Real compute: no Gaussian or VASP job submission, cancellation, SSH mutation, shared scratch mutation, remote file write, artifact promotion, or scientific acceptance was performed in this repair. Validation used local fixtures/source MCP subprocesses only.
- Validation: focused RED/GREEN tests passed with 6 tests; VASP/structure/Gaussian regression slice passed with 8 tests; full project MCP tests passed with 143 tests; `uv run python -m compileall tools\mcp packages\chem_compute_gaussian`, `uv run python tools\verify_repo_contracts.py`, `git diff --check`, pre-commit, installer sync, and installed-wrapper smoke passed.
- Follow-up: installed wrappers are synced and smoke-tested; a fresh Codex session may still be needed for the client-side dynamic tool index to refresh.
- Process delta: slow point: installed-wrapper smoke remains manually scripted per MCP server; repeated work: source MCP tests plus installed runtime sync recur for every MCP repair; reusable automation: a common JSON-RPC smoke helper should be added if another MCP exposure repair follows; proposed rule/script change: defer to avoid expanding this repair; apply now: no.

## TASK-0064 Repair Gaussian residual MCP gaps and VASP remote submit alias

- Status: completed
- Operator: assistant
- Summary: Added `remote_submit_canonical_vasp_task` as a compatibility alias for `submit_canonical_vasp_task` in both `chem-vasp` and `chem-remote-cluster`, repaired `remote_job_detail(include_sacct=true)` to use portable sacct fields without `SubmitLine`, made `gaussian_audit_modredundant` block the reproduced `B 1 2 S 30 -0.100000` l101 scan pattern, routed `gaussian_parse_log_summary(log_text=...)` through the text parser, and added `dry_run/render_only` to raw `remote_submit_gaussian_slurm` so agents can inspect final Slurm scripts/resource contracts without submitting.
- Reuse path: reused existing MCP tool specs, VASP submit handler, Gaussian toolkit, Slurm resource renderer, and scheduler parsers. No new dependency, product runner, state path, artifact store, queue authority, or legacy bridge was added.
- Real compute: no Gaussian/VASP job submission, cancellation, SSH mutation, shared scratch mutation, remote file write, artifact promotion, or scientific acceptance was performed in this repair.
- Validation: RED tests first reproduced missing VASP remote-submit alias, ModRedundant false negative, raw submit schema rejection for render-only, and invalid sacct `SubmitLine` request. Focused tools-list/proxy tests passed with 7 tests; Gaussian/remote focused tests passed with 3 tests; the broader Gaussian/remote MCP slice passed with 18 tests; compileall, repo contracts, diff check, installer sync, and installed-wrapper smoke passed.
- Follow-up: installed wrappers are synced and smoke-tested; dynamic `tool_search` in already-running sessions can still reflect stale client-side indexing until the client/runtime refreshes.
- Process delta: slow point: source tests still do not prove installed-wrapper freshness; repeated work: each MCP repair needs source plus installed-copy smoke; reusable automation: a shared installed-wrapper JSON-RPC smoke helper is now justified; proposed rule/script change: add in a separate tooling task, not inside this repair; apply now: no.

## TASK-0065 Reconcile VASP/remote shared MCP contracts for scheduler, restart, and diagnostics

- Status: completed
- Operator: assistant
- Summary: Repaired the shared MCP contract gaps behind repeated VASP/remote/Gaussian regressions: remote relative VASP task dirs now resolve against `project_root`, monitor/classifier overlays do not contradict Slurm RUNNING state, VASP restart planning accepts remote/local-snapshot inputs without Windows-localizing `/home/...`, diagnose tools flag energy/force numeric divergence, parent/interface structure preflight downgrades missing adsorption context from BLOCK to REVIEW, `remote_node_status` handles compressed node lists and `0/N/0/N` full-idle eligibility, Gaussian stability/checkpoint-only/ModRedundant semantics are structured, Gaussian manifest/authorization/workfile high-level tools are exposed, and pending Slurm `NumNodes=1-1` is normalized in post-submit verification.
- Reuse path: reused current MCP router/domain modules, existing Slurm parsers, VASP remote snapshot helpers, Gaussian toolkit/parser/audit code, and local Codex MCP installer. No new dependency, product runner, queue authority, artifact store, StateCenter path, or legacy bridge was added.
- Real compute: no VASP/Gaussian submission, cancellation, SSH mutation, remote write, artifact promotion, product state write, or scientific acceptance was performed. Validation used local fixtures, source subprocesses, and installed cold-start router smoke only.
- Validation: focused RED/GREEN regression matrix passed with 13 tests; compileall passed for touched MCP/Gaussian files; local Codex MCP installer reported 28 router servers; installed cold-start smoke verified `chem_compute_list_servers`, router calls for `remote_slurm_queue`, `remote_node_status`, `vasp_validate_input_set`, `gaussian_parse_log_summary`, Gaussian high-level tools, `gaussian_submit_ready_task` dry-run planning, and `NumNodes=1-1` post-submit PASS.
- Follow-up: the currently open Codex thread's live `mcp__chem_compute` transport remains closed after stale-process cleanup; a fresh MCP session/restart is required for in-thread tool calls, but the installed runtime that a restart will load is verified.
- Process delta: slow point: current-session MCP transport cannot be reopened from source tests; repeated work: every MCP repair now needs source tests plus installed cold-start router smoke; reusable automation: a reusable router-smoke script would remove repeated here-string code; proposed rule/script change: create a focused smoke helper in a separate tooling task; apply now: no.

## TASK-0066 Repair MCP safe-submit, Gaussian resource rewrite, progress, and audit gaps

- Status: completed
- Operator: assistant
- Summary: Closed the follow-up MCP gaps reported by the VASP and Gaussian agents: `preflight_vasp_submission_strategy` blocks active same-workdir jobs, VASP numeric anomaly warnings are stable and named, canonical Gaussian submit supports authorized pending queue semantics with split Slurm allocation/Gaussian `%nprocshared` resources and recovery lineage, `gaussian_rewrite_link0_resources` rewrites all Link1 Link0 sections with validation, `remote_gaussian_progress` aggregates scheduler/log/stderr progress, `remote_run_shell` escalates scheduler-write side effects, and `remote_tail_file` now returns a structured error when callers pass `paths` instead of `path`.
- Reuse path: reused existing MCP router/domain servers, Slurm parser helpers, VASP preflight/diagnostic code, Gaussian toolkit parser/audit functions, and the local MCP installer. No new dependency, product runner, queue authority, artifact store, StateCenter path, or legacy bridge was added.
- Real compute: no VASP/Gaussian submission, cancellation, SSH mutation, remote write, artifact promotion, product state write, or scientific acceptance was performed. Validation used fixtures, source MCP subprocesses, local temporary files, and dynamic router smoke.
- Validation: focused RED/GREEN regression matrix passed with 7 tests; full project MCP tests passed with 163 tests; Ruff/compileall/repo contracts/diff check passed; installer reported 28 router servers; dynamic `tool_search` and router smoke verified list/call exposure for remote queue, VASP validate/preflight, Gaussian log parse, Link0 rewrite, and remote Gaussian progress.
- Follow-up: real pending-queue submission and remote Link0 rewrite remain authorization-gated; this task only proves the MCP contract and fixture/router behavior.
- Process delta: slow point: router smoke is still manually composed per tool; repeated work: exact tool discovery plus source/full tests recur for every MCP repair; reusable automation: a reusable router-smoke helper is now repeatedly justified; proposed rule/script change: add a focused helper in a separate tooling task, not inside this repair; apply now: no.

## TASK-0067 Repair residual Gaussian remote MCP regressions with real validation

- Status: completed
- Operator: assistant
- Summary: Closed the live Gaussian/remote MCP regressions reported by the Gaussian agent: `remote_collect_gaussian_outputs` now expands default remote globs instead of treating `*.log`/`*.chk` as literals; `remote_validate_compute_authorization` accepts `allowed_actions` and high-level `submit_gaussian`; Gaussian log parsing no longer marks normal-termination logs as `error_termination=true` due nonterminal Link9999 text; `gaussian_route_check` accepts `Guess=Read` with `Geom=AllCheck`; equivalent `mem`/`memory` aliases normalize instead of blocking; module preflight suggests `Gaussian/16.A03`; `remote_node_status` exposes `node_class` and `eligible_partitions`; and canonical Gaussian submit defaults to compact payloads.
- Reuse path: reused existing project MCP router/domain servers, current Slurm/OpenSSH/Gaussian command surfaces, and `chem_compute_gaussian.toolkit` parser/audit helpers. No new dependency, product runner, queue authority, artifact store, StateCenter path, or legacy bridge was added.
- Real compute: authorized yzw-cluster validation used `examples/compute_authorizations/mcp_gaussian_repair_validation_20260702.yaml`. MCP submitted short Gaussian job `40936` on `cn2/52cores2`; Slurm completed with `ExitCode=0:0`; repaired collect pulled `.log/.chk/.out/.err`; parse summary returned `normal_termination=true`, `error_termination=false`, `failure_class=none`. This remains MCP integration evidence only, not scientific-result acceptance or artifact promotion.
- Validation: focused regression tests passed with 8 tests; full project MCP suite passed with 170 tests; real authorization, route, parser, node-status, module, artifact collect, and canonical submit checks are recorded in the authorization execution jsonl and `TEST_EVIDENCE.md`.
- Follow-up: the validation job `40935` failed before `40936` because its intentionally minimal H2 input used integer Cartesian coordinates, causing Gaussian l101 input parsing failure; this was diagnosed as validation-input error, not MCP submit failure. The later float-coordinate job `40936` is the real success evidence.
- Process delta: slow point: real MCP validation still requires ad-hoc staging/submission scripts; repeated work: source tests, installed sync, live submit, collect, and parse evidence recur for every Gaussian MCP repair; reusable automation: a dedicated authorized MCP live-validation helper would reduce future repetition; proposed rule/script change: defer to a separate tooling task to avoid broadening this repair; apply now: no.

## TASK-0065/TASK-0066 VASP running audit follow-up repair

- Status: completed
- Operator: assistant
- Summary: Repaired the residual VASP MCP audit/diagnose regressions for running relax tasks: OUTCAR max-force parsing now reads only `TOTAL-FORCE` force columns while preserving `FORCES max atom` summaries, running relax readiness no longer reports acceptance PASS, remote snapshots include `sub.vasp`, diagnose accepts running-state hints, ordinary `NELM = ...` and MPI environment text no longer trigger restart/failure advice, and incomplete running jobs without fatal/numeric anomalies return `RUNNING/monitor_running_job`.
- Reuse path: reused existing VASP MCP router/domain modules, readiness audit sections, remote snapshot helper, and current parser helpers. No new dependency, product runner, queue authority, artifact store, StateCenter path, or legacy bridge was added.
- Real compute: read-only yzw-cluster validation used `examples/compute_authorizations/mcp_vasp_audit_validation_20260702.yaml`; no VASP submission, cancellation, remote mutation, artifact promotion, product state write, or scientific acceptance was performed.
- Validation: RED/GREEN focused tests passed with 7 tests; broader VASP regression selector passed with 13 tests; Ruff, compileall, repo contracts, diff check, and local MCP installer sync passed; source-router read-only validation on `parent_dual_relax` and `co111_large_benzaldehyde_cc_relax` returned `sub.vasp` present, `relax_acceptance=RUNNING`, force-column max forces near `0.75/0.77 eV/A`, and diagnose `RUNNING/monitor_running_job` with no numeric anomaly.
- Follow-up: current already-running MCP processes may still hold stale Python code; the installed wrapper is synced for fresh starts, but live in-thread MCP clients should be restarted if they keep returning old results.
- Process delta: slow point: repeated source-router validation requires bespoke JSON extraction; repeated work: VASP MCP repairs keep needing parser, audit, remote snapshot, and live read-only checks together; reusable automation: add a focused VASP audit live-validation helper in a separate tooling task; proposed rule/script change: defer to avoid broadening this repair; apply now: no.

## TASK-0067 Gaussian/remote router resumability follow-up

- Status: completed
- Operator: assistant
- Summary: Reproduced and repaired the remaining Gaussian/remote MCP source defects reported from the monitoring thread: Gaussian authorization now normalizes target alias `default -> yzw-cluster`, raw Slurm submit consumes `resources.nodelist`, node status overlays real Slurm partition topology instead of 52-core guessing, remote Gaussian progress discovers logs from scheduler workdirs, workfile indexing merges active scheduler jobs by remote workdir, and remote-cluster exposes a safe dry-run `remote_rehome_own_pending_gaussian_job` planner.
- Router finding: installed/cold-start Chem Compute router lists and calls correctly, but current live Codex `tool_search` still returns no Chem Compute tools in this thread. That symptom is a stale/unloaded Codex session tool registry, not absence of router tools in the installed runtime; fresh Codex sessions or MCP reload are required for `mcp__chem_compute__chem_compute_call_tool` to reappear.
- Validation: focused regression selector passed with 13 tests; compileall passed for touched MCP modules; installer synced 29 wrappers; installed-runtime JSON-RPC smoke exposed router tools and 40 remote-cluster tools. No real Slurm submit/cancel/rehome action was performed.
- Process delta: slow point: live tool discovery failures are hard to distinguish from source router failures; repeated work: installed runtime smoke is now needed after MCP repairs; reusable automation: add a dedicated router reload/health-check helper if the issue repeats; proposed rule/script change: defer because Codex live tool registry is outside repo control; apply now: no.

## TASK-0067 generic campaign P0 foundation

- Status: completed
- Operator: assistant
- Summary: Added generic Chem Compute campaign foundation APIs to the compute router: stable `remote` server aliasing to `remote-cluster`, engine-neutral campaign ledger validation, resource policy evaluation with explicit node rejection reasons, and idempotency checks that return existing active jobs instead of allowing duplicate submit. Strengthened `remote_job_detail` partial semantics with `found_job_ids`, `missing_job_ids`, `failed_by_job`, and non-contradictory `execution.status=partial_ok`.
- Scope boundary: this is generic MCP infrastructure only; no Ni/Zn, A/B/C, or project-specific rule was hardcoded. P1/P2 DAG, follow-up generation, and evidence-matrix automation remain larger follow-up capability slices.
- Validation: P0 focused selector passed with 7 tests; adjacent regression selector passed with 32 tests; compileall passed; router installer synced config; installed-runtime smoke exposed the new campaign tools and resolved `server="remote"` to `remote-cluster`.
- Process delta: slow point: broad campaign requests mix P0 safety contracts with larger DAG/recovery/evidence orchestration; repeated work: each MCP foundation repair needs router cold-start smoke; reusable automation: keep expanding focused router smoke only when new router APIs are added; proposed rule/script change: no separate process change required; apply now: no.

## TASK-0067 generic campaign P1/P2 orchestration helpers

- Status: completed
- Operator: assistant
- Summary: Added generic router-level helpers for artifact discovery, task-family-aware follow-up planning, recovery lineage records, DAG ready/blocked classification, conditional trigger evaluation, evidence matrix construction, write-free SHA-256 hash manifests, and shared side-effect policy. These are engine-neutral and operate on ledger/task/evidence structures rather than project names.
- Scope boundary: tools provide deterministic planning/normalization primitives for agents and campaign code; they do not submit jobs, mutate remote files, or implement project-specific scientific decisions.
- Validation: new P1/P2 selector passed with 3 tests; adjacent router/campaign regression selector passed with 34 tests; compileall passed; router installer synced runtime/config; installed-runtime smoke confirmed new tools are visible.
- Process delta: slow point: full campaign orchestration spans multiple future capability slices; repeated work: router smoke continues to be the lowest-cost proof for MCP discoverability; reusable automation: no new process automation needed beyond focused tests; proposed rule/script change: none; apply now: no.

## TASK-0067 campaign candidate manifest and text-input hygiene

- Status: completed
- Operator: assistant
- Summary: Added the generic `chem_compute_campaign_plan_candidate_structures` router tool for engine-neutral candidate manifests and added a core-owned `chem_compute_core.text_hygiene` layer for computational text input scanning/normalization. The hygiene layer covers known current-workdir text inputs and scheduler scripts, detects CRLF/UTF-8 BOM/UTF-8 decode issues, skips known binary/result files, treats POTCAR as text only when explicitly safe, and records per-file provenance for normalize actions.
- Scope boundary: no project path, Ni/Zn rule, or single-engine special case was hardcoded. The MCP hygiene tool is local/current-workdir scoped; it does not scan other user directories and does not submit, cancel, or mutate remote jobs.
- Validation: core text hygiene tests passed with 4 tests; focused MCP/router and submit-script tests passed with 6 tests; broader adjacent selector passed with 19 tests; campaign/router selector passed with 16 tests; full project MCP suite passed with 187 tests; Ruff, compileall, repo contracts, diff check, router cold-start test, final pre-commit, and local MCP installer sync passed.
- Process delta: slow point: repeated CRLF/BOM fixes previously lived in submit-script-specific code; repeated work: VASP/Gaussian/MCP generated scripts and manifests all need the same LF guarantee; reusable automation: `write_text_lf` and `chem_compute_text_input_hygiene` now centralize this; proposed rule/script change: use core text hygiene for new computational text input writers; apply now: yes.

## TASK-0067 text-input hygiene role and remote-scope hardening

- Status: completed
- Operator: assistant
- Summary: Closed residual text hygiene gaps by adding xTB/CREST no-suffix `control`/`input` roles, LAMMPS `.data` role handling, submit-mode BLOCK/WARN preservation for unrepairable UTF-8 decode errors, and `backend=remote` support for `chem_compute_text_input_hygiene`. Remote mode is current-workdir and one-directory-level scoped, supports `dry_run`, and uses existing target alias/SSH execution paths with `P3_remote_read` for preflight and `P4_remote_file_write` for submit normalize.
- Scope boundary: no real remote normalize was executed in this task; remote submit-mode hygiene is a callable capability for authorized workflows and only touches the exact requested workdir's recognized text inputs.
- Validation: core text hygiene tests passed with 6 tests; focused MCP hygiene tests passed with 3 tests; full project MCP suite passed with 189 tests; Ruff, compileall, pre-commit, diff check, repo contracts, and local MCP installer sync passed.
- Process delta: slow point: text role coverage was easier to miss when only VASP/Gaussian fixtures existed; repeated work: current-workdir-only scoping must be asserted for any remote write helper; reusable automation: remote hygiene dry-run test now guards against recursive `os.walk` behavior; proposed rule/script change: include suffixless engine text inputs in future hygiene fixtures; apply now: yes.

## TASK-0067 VASP smoke residual MCP exposure and remote acceptance repair

- Status: completed
- Operator: assistant
- Summary: Exposed `remote_collect_vasp_artifacts` through the `remote-cluster` router compatibility surface, added remote snapshot support to `vasp_acceptance_check`, and normalized `adsorption_relax`/adsorbate relax aliases to the adsorption family instead of throwing unsupported-family errors.
- Scope boundary: no real remote artifact collection, SSH mutation, Slurm submit/cancel, or artifact promotion was performed. Validation used local fixtures and router visibility checks only.
- Validation: focused three-test RED/GREEN matrix passed; adjacent MCP selector passed with 12 tests; Ruff and compileall passed.
- Process delta: slow point: smoke-only tool discovery found router exposure gaps that unit lists did not previously assert; repeated work: VASP remote compatibility entries should be tested in both domain and remote-cluster surfaces; reusable automation: second-wave expected tool test now includes the VASP collector under remote-cluster; proposed rule/script change: add compatibility aliases to router visibility tests whenever a tool is intended for agent safety-chain use; apply now: yes.

## TASK-0067 VASP remote acceptance auto-detect and artifact cleanup hardening

- Status: completed
- Operator: assistant
- Summary: Hardened the residual VASP remote path and artifact collection gaps by making `vasp_acceptance_check` reuse shared backend resolution, so POSIX `/home/...` workdirs auto-enter the remote snapshot path even when `backend` is omitted, and by changing `remote_collect_vasp_artifacts` to create a remote `mktemp` archive outside the calculation workdir and clean it after transfer.
- Scope boundary: no real remote artifact collection, SSH mutation, scheduler submit/cancel, artifact promotion, StateCenter write, or scientific acceptance was performed. Validation used local MCP fixtures, dry-run command construction, and router process tests.
- Validation: focused auto-remote acceptance and VASP collect dry-run tests passed with 2 tests; adjacent VASP/router selector passed with 13 tests; Ruff, compileall, and diff whitespace check passed.
- Process delta: slow point: prior smoke tested explicit `backend=remote` but not POSIX-path inference; repeated work: remote artifact helpers need dry-run assertions for where temporary files are written; reusable automation: VASP collector dry-run now asserts no fixed `chem_compute_artifacts.tgz` path under workdir; proposed rule/script change: every remote collector that archives files should expose a dry-run archive-location contract; apply now: yes.

## TASK-0068 research-backed VASP settings recommendation MCP

- Status: completed
- Operator: assistant
- Readiness note: dependency gate passed using existing VASP MCP POSCAR parser, task-family matrix, backend resolver, and router loader; closure gate is developer-tool recommendation only; mock/dry-run debt is explicit because local fixture tests validate schema and deterministic recommendation behavior but do not promote scientific defaults or final input generation; allowed action mode was implementation_allowed for a read-only MCP capability.
- Summary: Added `vasp_recommend_task_settings`, a read-only VASP MCP tool that combines structure parsing, task family, system type, method-profile defaults, and official-documentation evidence refs into review-required Selective Dynamics, INCAR, and KPOINTS recommendations. The first slice covers slab/adsorbate relax recommendations and preserves remote-read support through the existing snapshot path.
- Scope boundary: the tool performs no file writes, POSCAR rewriting, input bundle materialization, job submission, remote mutation, product StateCenter write, C2 MethodDecision bypass, final-input approval, scientific acceptance, or claim release. All automatic structure-derived settings return `requires_user_review=true` and `can_apply_automatically=false`.
- Validation: focused RED/GREEN MCP tests passed with 2 tests; adjacent VASP/router selector passed with 9 tests; Ruff and compileall passed.
- Process delta: slow point: setting recommendation touches method semantics, so evidence/source boundaries must be explicit even for MCP tooling; repeated work: Selective Dynamics generation must distinguish recommendation from application; reusable automation: router and direct-server tests now assert the tool is discoverable and returns evidence refs/review boundaries; proposed rule/script change: future recommendation tools must include `evidence_refs`, `application_plan`, and `can_apply_automatically=false` until an apply tool has separate approval/provenance tests; apply now: yes.

## TASK-0069 unified research-backed engine recommendation router

- Status: completed
- Operator: assistant
- Readiness note: dependency gate passed using the existing compute MCP router, VASP recommendation tool, ARS source-access policy, and `chem_compute_lit` source route/quality gate; closure gate remains developer-tool recommendation only; mock/dry-run debt is explicit because tests validate local MCP contracts and caller-supplied evidence gating, not live literature retrieval, final MethodDecision, or input generation; allowed action mode was implementation_allowed for a read-only MCP router capability.
- Summary: Added `chem_compute_recommend_engine_settings`, a unified read-only router tool that emits provider-specific search plans for Codex web search, Firecrawl extraction, Crossref, OpenAlex, Semantic Scholar, official documentation, and OA routing; accepts `external_evidence_results`; gates those sources through existing literature source-quality logic; delegates VASP recommendations to `vasp_recommend_task_settings`; and blocks unsupported engines with a clear blocker instead of fabricating settings.
- Scope boundary: the tool does not invoke host web search from the MCP process, fetch live literature, write input files, submit jobs, mutate remote resources, create ResearchDecisionPackage/MethodDecision/ParameterDecisionSet, compile final engine inputs, promote artifacts, certify scientific acceptance, or release claims. Non-VASP engines currently receive search plans and evidence gates only until their owner tools implement recommendations.
- Validation: focused RED/GREEN router tests passed with 3 tests; adjacent router/VASP selector passed with 3 tests; Ruff and compileall passed.
- Process delta: slow point: MCP cannot directly call Codex-host search/tools, so the right contract must model search as an external evidence loop; repeated work: recommendation tools need source-quality gates and forbidden-output boundaries; reusable automation: router tests now assert search-plan providers, external evidence rejection, VASP delegation, and unsupported-engine blocking; proposed rule/script change: future engine recommenders should plug into the router by owning engine-specific delegate tools while preserving `external_evidence_results` and `can_apply_automatically=false`; apply now: yes.

## TASK-0071 Chem Compute MCP B-drive protocol Python wrapper hygiene

- Status: completed
- Operator: assistant
- Readiness note: dependency gate passed using the existing project MCP installer and Codex config surface; closure gate is local developer-tooling hygiene only; mock/dry-run debt is not capability promotion because validation covers local installer output and installed router cold-start, not scientific handler behavior.
- Summary: Updated the local Chem Compute MCP installer so generated `chem-*.ps1` wrappers prefer `CHEM_COMPUTE_PROTOCOL_PYTHON`, then the installed `-ProtocolPython` value, then the project `.venv` fallback. Reinstalled the local Codex router with `B:\Chem_Compute\.venv-main\Scripts\python.exe`, added a pre-commit uv wrapper that routes local hooks to the managed B-drive environment, and moved the stale project `.venv` out to `D:\SYSTEM\Desktop\tmp\chem_compute_workspace_cleanup_20260705\.venv_stale_pycharmpython_20260705`.
- Scope boundary: no `.codex\mcp` relocation, project MCP source relocation, real compute, SSH, Slurm, remote mutation, scientific handler change, product state write, artifact promotion, or scientific acceptance was performed.
- Validation: focused installer wrapper test passed with 1 test; installer selector passed with 4 tests; PowerShell parser/wrapper smoke passed; local installer sync reported 29 domain servers and 30 wrappers; installed router cold-start smoke listed 29 domain servers including `mlip`; wrapper-backed pre-commit passed.
- Process delta: slow point: direct wrappers, uv project environment discovery, and pre-commit hooks can drift independently when language environments move; repeated work: installer tests had hard-coded server counts after MLIP was added; reusable automation: wrapper tests now assert embedded protocol Python and environment override behavior, and local hooks use `tools/precommit_uv.ps1` to avoid stale project `.venv` discovery; proposed rule/script change: future MCP server additions should update installer count assertions or replace them with manifest-derived expectations; apply now: yes.

## TASK-0072 fast-start context and B-drive runtime routing

- Status: completed
- Operator: assistant
- Readiness note: dependency gate passed as developer-tooling/process work using the existing design KB, code-review-graph database, Serena workflow, and MCP installer; closure gate is faster task startup and environment routing only, with no product capability promotion.
- Summary: Added `tools/start_task_context.py`, updated execution docs to use design-tree vector retrieval plus code-review-graph and Serena before broad reading, moved active MCP/tooling Python defaults to `B:\Chem_Compute`, and changed design-tree maintenance guidance to tiered synchronization so ordinary slices do not refresh broad docs and indexes.
- Scope boundary: no product runtime dependency on the design tree or code graph, no scientific default change, no real compute, no remote mutation, no artifact promotion, and no claim eligibility change.
- Validation: B-drive fast-start script returned design index, queue, code graph, targets, and focused tests; design KB refresh/verify/query passed; installer selector passed with 4 tests; touched-file Ruff, compileall, diff check, and repository contract verification passed.
- Process delta: slow point: task startup previously mixed design lookup, project source discovery, and environment checks by hand; repeated work: D-drive Python defaults and broad design-tree refresh rules caused avoidable startup and maintenance overhead; reusable automation: `tools/start_task_context.py` gives one compact start gate; proposed rule/script change: use B-drive language environments and tiered design-tree synchronization by default; apply now: yes.

## TASK-0073 fast-start code navigation index auto-refresh

- Status: completed
- Operator: assistant
- Readiness note: dependency gate passed as developer-tooling work using existing `code-review-graph`, Serena CLI/cache, and the fast-start script; closure gate improves task startup freshness only and does not change product capability maturity.
- Summary: Updated `tools/start_task_context.py` so task startup runs code-review-graph incremental update by default, treats zero-indexed-file updates as a non-full-rebuild path, exposes optional watcher startup, and refreshes Serena target-file indexes for the current design task while keeping full Serena project indexing explicit.
- Scope boundary: no product runtime dependency, no scientific default change, no real compute, no remote mutation, no artifact promotion, and no pre-commit full-index hook was added.
- Validation: focused fast-start tests passed with 7 tests; Ruff passed for the touched script/test; compileall passed; real fast-start smoke returned `code_graph_update=updated_no_indexed_changes` and `serena=fresh`.

## TASK-0074 OSS reuse gate hardening

- Status: completed
- Operator: assistant
- Readiness note: dependency gate passed using the existing open-source reuse policy, PR template, OSS reuse ledger, fast-start script, and repository contract verifier; closure gate is process hardening only and does not change product capability maturity.
- Summary: Added an `oss_reuse_gate` to `tools/start_task_context.py` so non-trivial implementation context reports required official/OSS/current-library research scope, ledger path, existing task ledger status, and closeout blockers. Extended `tools/verify_repo_contracts.py` so policy, PR template, OSS ledger shape, fast-start gate markers, and Chinese-first user-facing reporting rules are enforced.
- Scope boundary: no product runtime dependency, no new external dependency, no web client inside product code, no scientific default change, no real compute, and no artifact promotion.
- Validation: focused fast-start tests passed with 11 tests; Ruff passed for touched script/verifier/test; compileall passed; repository contracts verified; diff check passed with line-ending normalization warnings only.

## TASK-0075 fast-start freshness and audit-task routing hardening

- Status: completed
- Operator: assistant
- Readiness note: dependency gate passed as developer-tooling/process work using the existing fast-start script, code-review-graph CLI, Serena cache checks, task registry, and OSS reuse gate; closure gate improves task startup interpretation and audit sequencing only.
- Summary: Updated `tools/start_task_context.py` so code graph metadata head matching is reported separately from graph-content freshness, zero-change incremental checks no longer imply a default full rebuild, and no-product-code audit tasks such as TASK-0055 are treated as process-only by the OSS reuse gate. Clarified TASK-0055 before TASK-0056 sequencing in `TASK_REGISTRY.md`.
- Scope boundary: no product runtime dependency, no scientific default change, no real compute, no remote mutation, no artifact promotion, no new external dependency, and no capability promotion.
- Validation: focused fast-start tests passed with 12 tests; real TASK-0055 fast-start smoke showed `content=checked_no_indexed_file_changes`, `full_rebuild_required=False`, and `closeout_blocker=False`; Ruff, compileall, repository contracts, and diff check passed.

## TASK-0055 dependency, closure, and promotion readiness audit

- Status: completed
- Operator: assistant
- Readiness note: process-only audit selected because `TASK_REGISTRY.md` made it the only ready blocker before `TASK-0056` queue resequencing and before downstream VASP preview work. Dependency gate passed for governance resequencing only; it does not make unit, fixture, dry-run, MCP, or developer-tool capabilities usable as promoted product dependencies.
- Summary: Marked `TASK-0055` completed, made `TASK-0056` ready, added a concise capability audit snapshot, and updated the task-admission dependency/closure gate records from `draft` to `experimental` / `candidate` planning upstreams. The audit preserves evidence ceilings: C2/core/knowledge/ops seeds remain unit/fixture-level candidates, older dry-run integrations cannot bypass the ResearchDecisionPackage gate, and MCP/recommendation/remote tools are developer-tool evidence only.
- Scope boundary: no product code, no new documentation file, no new dependency, no scientific default change, no real compute, no remote mutation, no artifact/provenance promotion, no StateCenter/TaskCenter persistence, no accepted claim, and no capability promotion.
- Validation: design-KB query returned relevant implementation-queue and closed-loop-distance guidance; real `TASK-0055` and `TASK-0056` fast-start smokes passed with `oss_reuse_gate.required=false`, `closeout_blocker=false`, code-graph content freshness checked, and Serena fresh; repository contracts passed; `git diff --check` passed with CRLF normalization warnings only for touched ledger files.
- Process delta: slow point: process-only task rows can lose OSS-gate routing if completion notes omit explicit `process-only` / no-product-code wording; repeated work: fast-start smokes are the quickest guard for task-row semantics after registry edits; reusable automation: existing fast-start gate already catches the drift; proposed rule/script change: keep process-only wording in completed audit/resequencing rows; apply now: yes.

## TASK-0056 closed-loop-distance queue resequencing

- Status: completed
- Operator: assistant
- Readiness note: process-only resequencing selected because current `TASK_REGISTRY.md` made `TASK-0056` the ready blocker before `TASK-0051`, and the `TASK-0055` capability snapshot shows C2/core/ops/knowledge/lit capabilities are still candidate fixture/unit upstreams.
- Summary: Marked `TASK-0056` completed, made `TASK-0076` the next ready mainline slice, and kept `TASK-0051` candidate behind the immediate ResearchDecisionPackage-gated TaskGraph to TaskCenter/StateCenter readiness gap. `TASK-0076` now states closure before/after, dominant risk, observable fixture acceptance path, and narrow validation commands.
- Scope boundary: no product code, no new documentation file, no dependency change, no scientific default change, no real compute, no remote command, no artifact/provenance promotion, no persistent StateCenter/TaskCenter service, no final input rendering, no claim release, and no capability promotion.
- Validation: `TEST-0446` records the initial `uv run` startup failure caused by a locked B-drive `rpds` binary, the `uv run --no-sync` / B-drive Python fallback, design-KB lexical query, final `TASK-0056` fast-start smoke, repository contract verification, and `git diff --check` with CRLF normalization warnings only.
- Process delta: slow point: queue resequencing still requires manually threading closure-level language through the task row, capability snapshot, and risk row; repeated work: every process-only queue update needs the same fast-start and repo-contract closeout; reusable automation: existing fast-start already verifies process-only OSS gate routing and current row visibility; proposed rule/script change: no new script until this repeats beyond the current audit/resequence pair; apply now: no.

## TASK-0076 ResearchDecisionPackage-gated local execution readiness package

- Status: completed
- Operator: assistant
- Readiness note: startup context selected the mainline capability slice because `TASK-0076` was the ready row and the closure gap was ResearchDecisionPackage/TaskGraph to TaskCenter/StateExplanation readiness, not audit, resequencing, or process hardening.
- Summary: Added `LocalExecutionReadinessPackageModel` and `build_local_execution_readiness_package` in `chem_compute_ops.task_center`, exported them from `chem_compute_ops`, and added RED/GREEN tests for admitted and blocked fixture paths plus forbidden-output absence. The builder aggregates ResearchDecisionPackage, CampaignSpec, WorkflowGraph, TaskCenter admission, StateExplanation, authorization, artifact/provenance expectation, evidence expectation, blocker, next-action, node-readiness, and qualification-ceiling refs into one inspectable L3 fixture-local readiness object.
- Scope boundary: no real compute, network provider call, SSH/SLURM mutation, persistent TaskCenter/StateCenter service, queue consumer, runner handle, remote submit receipt, final domain input, artifact/provenance store write, evidence-ledger write, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed on missing `build_local_execution_readiness_package`; focused ops GREEN passed with 8 tests. Required ops/campaign slice, repository contracts, and diff check are recorded in `TEST_EVIDENCE`.
- Process delta: slow point: the B-drive Python environment lacked `pytest`, so validation used `uv run --no-sync --with pytest` to avoid project sync and the prior locked `rpds` cleanup path; repeated work: readiness boundaries must be asserted in both DTO forbidden fields and registry text; reusable automation: existing fast-start OSS gate caught the missing `TASK-0076` OSS ledger row; proposed rule/script change: no new script unless pytest availability in the managed B-drive runtime repeatedly blocks task validation; apply now: no.

## TASK-0077 TaskCenter readiness dry-run binding

- Status: completed after final closeout validation
- Operator: assistant
- Readiness note: startup context selected a mainline campaign/ops slice because `TASK-0076` produced the fixture-local readiness package and `TASK-0051` made the dry-run receipt path visible, leaving the readiness package outside campaign evidence/CLI observability.
- Summary: Added optional `task_center_readiness` carrying to `CampaignDryRunSpec` and `CampaignDryRunReceipt`, mirrored a whitelisted readiness metadata subset into `EvidenceRecord.metadata["task_center_readiness"]`, and serialized the supplied readiness object in `build_campaign_dry_run_cli_payload`. Campaign consumes externally supplied readiness objects only; it does not duplicate TaskCenter admission logic or add an ops runtime dependency to production code.
- Scope boundary: no real compute, remote command, persistent TaskCenter/StateCenter service, queue consumer, runner dispatch, final input rendering, filesystem input write, artifact/provenance store write, evidence-ledger write, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED/GREEN orchestration and CLI payload tests were recorded; affected campaign tests passed with 10 tests and touched-file Ruff passed before final closeout. Final campaign package, ops TaskCenter admission, repository contracts, diff check, and fast-start closeout are recorded in `TEST_EVIDENCE`.
- Process delta: slow point: bridging ops readiness into campaign without creating a package dependency required an external-object/whitelist contract; repeated work: readiness evidence boundaries must be synchronized across capability, component, interface, risk, OSS, and legacy ledgers; reusable automation: fast-start OSS reuse gate caught the missing `TASK-0077` ledger row; proposed rule/script change: no new script until another readiness-to-receipt bridge repeats this pattern; apply now: no.

## TASK-0080 VASP input preview dry-run observability binding

- Status: completed after fixture validation
- Operator: assistant
- Readiness note: startup context found no newer ready row after `TASK-0079`; the highest-value mainline slice was to connect the existing `VaspInputPreviewReceipt` to campaign dry-run observability without starting final input rendering, POTCAR selection, runner dispatch, or real compute.
- Summary: Added optional `vasp_input_preview` carrying to `CampaignDryRunSpec` and `CampaignDryRunReceipt`, mirrored a whitelisted preview metadata subset into `EvidenceRecord.metadata["vasp_input_preview"]`, and serialized the supplied preview receipt in `build_campaign_dry_run_cli_payload`. Campaign consumes externally supplied preview receipts only; it does not compile VASP inputs or import VASP rendering logic into orchestration.
- Scope boundary: no real compute, remote command, campaign-side VASP input compilation, filesystem input write, run-directory creation, POTCAR selection, runner dispatch, final input approval, artifact/provenance store write, evidence-ledger write, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED/GREEN orchestration and CLI payload tests were recorded; affected campaign dry-run tests passed with 12 tests, campaign package tests passed with 44 tests, VASP input-preview tests passed with 8 tests, and touched-file Ruff passed before ledger closeout.
- Process delta: slow point: receipt observability bridges must keep two payload shapes synchronized, top-level full receipt serialization and evidence metadata whitelist; repeated work: every new externally supplied receipt needs registry/risk wording to prevent capability promotion by implication; reusable automation: existing fast-start closeout should catch missing OSS ledger entries for new task IDs; proposed rule/script change: no new script until a third receipt-to-campaign bridge repeats this pattern; apply now: no.

## TASK-0081 ResearchDecisionPackage VASP preview bridge

- Status: completed after fixture validation
- Operator: assistant
- Readiness note: startup context found no newer task row after `TASK-0080`; the highest-value mainline slice was to reduce the manual/string-ref gap between the C2 ResearchDecisionPackage/TaskGraph object chain and the existing VASP input-preview compiler, without advancing final rendering or runner dispatch.
- Summary: Added `chem_compute_campaign.vasp_preview_bridge` with `VaspPreviewBridgeRequest` and `compile_vasp_preview_from_research_decision`, exported the API from `chem_compute_campaign`, and added RED/GREEN tests for successful object-bound VASP preview compilation plus task-graph, approval, and method-ref mismatch blockers.
- Scope boundary: no real compute, remote command, final INCAR/KPOINTS/POSCAR/POTCAR rendering, filesystem input write, run-directory creation, POTCAR selection, persistent StateCenter/TaskCenter truth, dispatch approval, runner submission, artifact/provenance store write, evidence-ledger write, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed on missing `chem_compute_campaign.vasp_preview_bridge`; focused bridge tests passed with 4 tests, campaign package tests passed with 48 tests, VASP preview/task-family tests passed with 12 tests, touched-file Ruff passed, repository contracts verified, diff check passed with a line-ending warning only, and fast-start closeout reported `oss_reuse_gate.ledger_entry_exists=true` / `closeout_blocker=false`.
- Process delta: slow point: `uv run --with pytest` hung during Windows trampoline execution after dependency resolution, so validation fell back to `work/pytest-target` plus `PYTHONPATH`; repeated work: this is the second VASP preview bridge task needing the same no-promotion registry/risk wording; reusable automation: a repo-local narrow test runner wrapper could standardize the B-drive Python + target pytest fallback if this repeats again; proposed rule/script change: no new script yet because the fallback is recorded and the prior successful `uvx` lint path still works; apply now: no.

## TASK-0082 TaskCenter-readiness-gated VASP preview bridge

- Status: completed after fixture validation
- Operator: assistant
- Readiness note: startup context found no newer task row after `TASK-0081`; the highest-value mainline slice was to connect the object-bound VASP preview bridge to the existing local TaskCenter readiness package, without starting persistent state, dispatch, final input rendering, POTCAR selection, or real compute.
- Summary: Added `VaspPreviewReadinessGateRequest` and `compile_vasp_preview_from_task_center_readiness`, exported the API from `chem_compute_campaign`, and added RED/GREEN tests for admitted readiness-gated preview compilation plus blocked-readiness and authorization-ref mismatch rejection.
- Scope boundary: no real compute, remote command, ops production import, duplicated TaskCenter admission logic, final INCAR/KPOINTS/POSCAR/POTCAR rendering, filesystem input write, run-directory creation, POTCAR selection, persistent StateCenter/TaskCenter truth, dispatch approval, runner submission, artifact/provenance store write, evidence-ledger write, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed on missing `VaspPreviewReadinessGateRequest`; focused bridge tests passed with 7 tests, campaign package tests passed with 51 tests, ops/VASP related tests passed with 20 tests, touched-file Ruff passed after a small style/import repair, repository contracts verified, diff check passed with line-ending warnings only, and fast-start closeout reported `oss_reuse_gate.ledger_entry_exists=true` / `closeout_blocker=false`.
- Process delta: slow point: readiness-gating bridge tasks now repeat the same B-drive Python plus local `work/pytest-target` `PYTHONPATH` validation setup; repeated work: VASP preview tasks repeatedly need no-dispatch/no-final-input/no-promotion ledger wording; reusable automation: a tiny existing-script extension could print the tested `PYTHONPATH` for selected packages if this repeats again; proposed rule/script change: defer until one more package-slice needs the same fallback command construction; apply now: no.

## TASK-0083 readiness-gated VASP preview dry-run binding

- Status: completed after fixture validation
- Operator: assistant
- Readiness note: startup context found no newer row after `TASK-0082`; the selected mainline slice was to remove the manual precompile step between the readiness-gated VASP preview bridge and campaign dry-run evidence/CLI observability, without creating TaskCenter admissions or advancing final input rendering.
- Summary: Added optional `vasp_preview_readiness_gate` support to `CampaignDryRunSpec` and `build_campaign_dry_run_cli_payload`. Campaign now resolves an externally supplied `VaspPreviewReadinessGateRequest` through the existing bridge, carries the matching readiness object, exposes the compiled VASP preview receipt in evidence metadata and CLI payloads, and rejects campaign mismatch or ambiguous precompiled preview inputs.
- Scope boundary: no real compute, remote command, ops production import, duplicated TaskCenter admission logic, TaskCenter admission creation, final INCAR/KPOINTS/POSCAR/POTCAR rendering, filesystem input write, run-directory creation, POTCAR selection, persistent StateCenter/TaskCenter truth, dispatch approval, runner submission, artifact/provenance store write, evidence-ledger write from production code, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed on missing `vasp_preview_readiness_gate` support, second RED failed on missing mismatch/ambiguity rejection, focused bridge/dry-run tests passed with 11 tests, affected dry-run/CLI tests passed with 12 tests, campaign package tests passed with 55 tests, ops/VASP related tests passed with 20 tests, touched-file Ruff passed after import sorting, repository contracts verified, diff check passed with a line-ending warning only, and fast-start closeout reported `oss_reuse_gate.ledger_entry_exists=true` / `closeout_blocker=false`.
- Process delta: slow point: adding a combined bridge-to-receipt path required synchronizing capability, component, interface, risk, OSS, task, PR, and test ledgers; repeated work: this is the third VASP preview observability slice needing the same no-final-input/no-dispatch/no-promotion wording; reusable automation: a future small ledger-update checklist could be useful if another preview-to-campaign bridge repeats this pattern; proposed rule/script change: no script now because the current registry updates were still task-specific; apply now: no.

## TASK-0084 no-op runner admission preview receipt

- Status: completed after fixture validation
- Operator: assistant
- Readiness note: startup context after `TASK-0083` found no newer ready mainline row; design KB and capability registry pointed to runner admission, authorization enforcement, and artifact/evidence persistence as the next closure gaps. The selected slice was a local no-submit runner admission preview because it reuses existing no-op gates and creates an explicit boundary before any real dispatch work.
- Summary: Added `NoOpRunnerAdmissionPreview` and `preview_no_op_runner_admission` to core, included the preview on `NoOpRunReceipt`, made `execute_authorized_no_op_run` stop before handle creation when admission blockers exist, and exposed the preview as `runner_admission` in campaign/CLI dry-run payloads while keeping existing `runner_gates`.
- Scope boundary: no real compute, remote command, SSH/SLURM, real runner adapter, dispatch approval, persistent authorization/TaskCenter/StateCenter write, artifact/provenance store write, evidence-ledger write from production code, final input rendering, filesystem input write, run-directory creation, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed on missing `preview_no_op_runner_admission`; focused RED/GREEN tests passed with 5 tests, affected core/campaign/CLI tests passed with 16 tests, campaign package tests passed with 55 tests, focused core contract/no-op tests passed with 6 tests, non-MCP core tests passed with 75 tests, touched-file Ruff passed after import sorting, repository contracts verified, diff check passed with line-ending warnings only, and fast-start closeout reported `oss_reuse_gate.ledger_entry_exists=true` / `closeout_blocker=false`. Full core tests were attempted and failed because direct B-drive Python could not import the MCP SDK (`ModuleNotFoundError: No module named 'mcp'`) for `test_project_mcp_servers.py`; this was recorded as an extended environment failure, not a runner-flow failure. Code graph explicit changed-file analysis marked the runner flow high impact and identified `execute_authorized_no_op_run` as affected.
- Process delta: slow point: code graph auto-diff still misses changed files because graph metadata lags HEAD, so explicit `changed_files` was required; repeated work: B-drive Python plus local `work/pytest-target` `PYTHONPATH` remains the reliable pytest route; reusable automation: a helper that emits the standard PYTHONPATH for touched packages would reduce command noise; proposed rule/script change: defer until another cross-package test run repeats this pattern; apply now: no.

## TASK-0085 local execution evidence package preview

- Status: completed after fixture validation
- Operator: assistant
- Readiness note: startup context after `TASK-0084` found no newer ready row and reported the OSS reuse gate as required until `OSS_REUSE_LEDGER.md` was updated. The selected mainline slice was a no-write local evidence package preview because it shortens the ResearchDecisionPackage -> TaskGraph -> TaskCenter readiness -> VASP preview -> runner admission -> evidence package observable chain without starting artifact/provenance/evidence persistence.
- Summary: Extended `DryRunEvidencePacket` and `build_dry_run_evidence_packet` with local context refs/metadata, exported the builder from core, built `CampaignDryRunReceipt.local_evidence_package` from existing no-op run artifact/provenance refs plus runner admission/parser replay/readiness/VASP preview context, and serialized `local_evidence_package` in the campaign CLI payload with packet/evidence/artifact/provenance/context refs, boundary flags, and limitations.
- Scope boundary: no real compute, remote command, SSH/SLURM, real runner adapter, persistent TaskCenter/StateCenter truth, artifact/provenance store write, evidence-ledger write from production code, final input rendering, filesystem input write, run-directory creation, dispatch approval, claim release, scientific conclusion, final success, or capability promotion.
- Validation: direct B-drive pytest initially failed because `B:\Chem_Compute\.venv-main\Scripts\python.exe` lacked pytest; validation used local `work\pytest-target` with package `src` paths on `PYTHONPATH`. RED first failed on missing `context_refs` support and missing `local_evidence_package` payload. Fresh focused tests passed with 4 tests, affected core/campaign tests passed with 16 tests, campaign package tests passed with 55 tests, touched-file Ruff passed after sorting core `__all__`, repository contracts verified, diff check exited 0 with line-ending warnings only, and fast-start closeout reported `oss_reuse_gate.ledger_entry_exists=true` / `closeout_blocker=false`.
- Process delta: slow point: the same B-drive Python plus local `work\pytest-target` setup is now repeated across cross-package slices; repeated work: evidence-package observability needs synchronized task/capability/component/interface/risk/OSS/test/PR wording to prevent accidental promotion; reusable automation: a small existing-script helper that prints the package `PYTHONPATH` for a task would reduce command noise; proposed rule/script change: defer until one more cross-package validation slice repeats this exact fallback; apply now: no.

## TASK-0095 VASP preflight runner-admission consistency gate

- Status: completed after focused validation
- Operator: assistant
- Readiness note: startup context reported a clean HEAD, healthy design index, code graph content checked with metadata lag, and Serena fresh. The selected mainline slice was to connect the already visible VASP final-input/materialization preflight and local no-op runner admission paths with an evidence-visible consistency gate, rather than starting real execution, broad audit, or queue resequencing.
- Summary: Campaign dry-run now builds a `GateResult`-shaped preflight-to-runner admission gate whenever a VASP final-input/materialization preflight is present, records it in evidence metadata and local evidence context, and serializes it in the CLI payload. Mismatched preflight and runner-admission task refs are explicitly blocked with no-dispatch and no-materialization flags.
- Scope boundary: no real compute, remote command, filesystem input write, run-directory creation, POTCAR selection/content rendering, final input approval, runner dispatch, persistent TaskCenter/StateCenter truth, artifact/provenance store write, evidence-ledger write from production code, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed on missing evidence metadata for the gate and on missing CLI top-level gate payload. The focused campaign mismatch test, focused CLI payload test, and affected campaign dry-run/CLI test files passed with 21 tests. Additional closeout checks are recorded in `TEST_EVIDENCE`.
- Process delta: slow point: synchronizing capability/component/interface/risk/OSS/task/test ledgers remains more time-consuming than the code change; repeated work: VASP preview-to-campaign slices repeatedly need the same no-final-input/no-dispatch/no-promotion language; reusable automation: existing ledger/closeout helpers help, but the content remains task-specific; proposed rule/script change: no new script this round; apply now: no.

## TASK-0096 readiness-gated VASP preview task-ref alignment

- Status: completed after focused validation
- Operator: assistant
- Readiness note: fast-start context reported a clean HEAD, healthy design index, and no active half-finished work. The selected mainline slice was to align readiness-gated VASP preview task refs with the validated domain TaskGraph node before the downstream VASP preflight/runner-admission consistency gate.
- Summary: `compile_vasp_preview_from_task_center_readiness` now copies the existing bridge request with `request_id` set to the validated domain TaskGraph node ID before delegating to the existing VASP preview compiler. Campaign dry-run coverage proves the resulting VASP preflight and local runner admission can pass the consistency gate when the campaign task uses that domain node ID.
- Scope boundary: no real compute, remote command, filesystem input write, run-directory creation, POTCAR selection/content rendering, final input approval, runner dispatch, persistent TaskCenter/StateCenter truth, artifact/provenance store write, evidence-ledger write from production code, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed because readiness-gated preview receipts kept `vasp-input-preview.adsorption.bridge` instead of `domain_task_plan` as `request_id`. The focused bridge test then passed, the campaign dry-run aligned preflight/runner gate test passed, the affected campaign bridge/dry-run files passed with 22 tests, and touched-file Ruff passed.
- Process delta: slow point: the focused bridge test selector had long startup/flush latency on this Windows run; repeated work: VASP mainline slices repeatedly synchronize TaskGraph/readiness/preflight/runner boundary language; reusable automation: current focused test wrapper is sufficient; proposed rule/script change: no; apply now: no.

## TASK-0097 authorization ticket to ComputeAuthorization bridge

- Status: completed after focused validation
- Operator: assistant
- Readiness note: fast-start context reported a clean HEAD and no active half-finished work. The selected mainline slice was to close the local DTO gap between issued authorization tickets and the `ComputeAuthorization` object consumed by no-op runner and VASP materialization preflight paths.
- Summary: Core authorization now exposes `build_compute_authorization_from_ticket`, a pure helper that maps an issued authorization ticket into `ComputeAuthorization` while preserving ticket ID, command scope, runner profiles, bounded resource limits, expiry, and stop conditions.
- Scope boundary: no real compute, remote command, authorization-store write, TaskCenter mutation, runner handle, remote submit receipt, filesystem input write, run-directory creation, final input approval, artifact/provenance store write, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed on missing `build_compute_authorization_from_ticket` import. The focused bridge test passed, affected core authorization/no-op runner tests passed with 10 tests, and touched-file Ruff passed.
- Process delta: slow point: focused core test selectors had long startup/flush latency; repeated work: authorization boundary wording repeats across runner/preflight slices; reusable automation: current focused test wrapper is sufficient; proposed rule/script change: no; apply now: no.

## TASK-0099 authorization ticket backed no-op runner admission

- Status: completed after focused validation
- Operator: assistant
- Readiness note: startup context reported a dirty tree from a parallel MCP structure task; those files were left unowned. The selected mainline slice was to remove the remaining caller-side conversion step between issued authorization tickets and local no-op runner admission.
- Summary: Core no-op runner now exposes ticket-backed admission preview and no-op execution helpers. They reuse `build_compute_authorization_from_ticket` and then delegate to the existing no-op runner admission and execution gates, with package-level exports added for the helper surface.
- Scope boundary: no real compute, remote command, authorization-store write, TaskCenter mutation, remote submit receipt, filesystem input write, run-directory creation, final input approval, artifact/provenance store write, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed on missing ticket-backed no-op runner helper imports; RED export test then failed on missing package-level exports. The focused ticket-backed runner test passed, the package export test passed, affected core authorization/no-op runner tests passed with 12 tests, and touched-file Ruff passed.
- Process delta: slow point: focused test wrapper startup/flush latency remained high on Windows; repeated work: parallel task ledger edits require careful selective staging; reusable automation: current focused test wrapper is sufficient, but patch-staging discipline matters when shared ledgers are dirty; proposed rule/script change: no; apply now: no.

## TASK-0100 campaign dry-run authorization ticket admission

- Status: completed after focused validation
- Operator: assistant
- Readiness note: startup context found an unrelated completed-but-uncommitted MCP structure provider slice in the worktree; those files were left unowned. The selected mainline slice was to remove the remaining caller-side `ComputeAuthorization` construction step from campaign dry-run admission.
- Summary: `CampaignDryRunSpec` now accepts a runner authorization ticket plus explicit operator and purpose. `orchestrate_campaign_dry_run` accepts either the existing `ComputeAuthorization` argument or the spec ticket, rejects both/neither, and delegates ticket-backed admission to the core no-op runner helper.
- Scope boundary: no real compute, remote command, authorization-store write, TaskCenter mutation, remote submit receipt, filesystem input write, run-directory creation, final input approval, artifact/provenance store write, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed because `CampaignDryRunSpec` did not accept `runner_authorization_ticket`. The focused ticket-backed campaign dry-run test passed, the affected campaign dry-run test file passed with 11 tests, and touched-file Ruff passed.
- Process delta: slow point: focused test wrapper startup/flush latency remained high on Windows; repeated work: shared ledgers still require selective staging around the parallel MCP slice; reusable automation: no new automation this round; proposed rule/script change: no; apply now: no.

## TASK-0098 structure source provider catalog MCP dry-run

- Status: completed after local MCP and fixture validation
- Operator: assistant
- Readiness note: startup context found unrelated authorization/no-op runner edits by other agents, so this slice avoided those files and scoped edits to `chem-structure` MCP, MCP tests, README, and execution ledgers. The selected L2 slice was the structure source front door because it reduces the path where source-free structures could be treated as engine-ready.
- Summary: `chem-structure` now exposes a governed provider catalog and source-record dry-run/fixture replay for Materials Project, OPTIMADE index, COD, OQMD, JARVIS, NOMAD, AFLOW, C2DB, PubChem, and RCSB PDB. The tools return source metadata, license/auth notes, secret environment-variable names/existence only, missing-required-secret blockers, fixture `sha256:` hashes, source-quality ceilings, and conversion-readiness blockers.
- Selected reuse path: official provider/API documentation and existing `SOURCE_REGISTRY.md` rows supply provider identity; legacy OPTIMADE-first fetchers were inspected as behavior reference only; no legacy imports, live provider calls, or new dependencies were added.
- Scope boundary: no live provider retrieval, no source artifact persistence, no canonical structure creation, no conversion receipt persistence, no lineage gate, no engine preflight pass, no final input approval, no real compute, no remote mutation, no secret value exposure, no claim release, and no capability promotion.
- Validation: RED first failed because `structure_provider_catalog` and `structure_resolve_source_record` did not exist. Direct behavior smoke passed for catalog coverage, missing Materials Project API-key blocking, COD fixture replay hash, and optional JARVIS contact-email redaction. A lightweight `chem-structure` MCP `tools/list` smoke found both new tools. Ruff, `compileall tools\mcp`, and repo contracts passed after implementation.
- Process delta: slow point: the large MCP pytest file and fourth-wave selector can hang when multiple MCP/pytest subprocesses run concurrently on Windows; repeated work: source/front-door slices need the same source-ceiling and secret-redaction language; reusable automation: a small structure-only MCP smoke helper would avoid broad fourth-wave startup during focused MCP work; proposed rule/script change: defer until this repeats in another MCP slice; apply now: no.

## TASK-0102 CLI campaign dry-run authorization ticket admission

- Status: completed after focused validation
- Operator: assistant
- Readiness note: startup context found unrelated MCP/live-provider and split-test work in the worktree, including `TASK-0101`; those files and ledger rows were left unowned. The selected mainline slice was to remove the remaining caller-side `ComputeAuthorization` construction step from CLI dry-run payload construction.
- Summary: `build_campaign_dry_run_cli_payload` now accepts a runner authorization ticket plus explicit operator and purpose, passes those values into `CampaignDryRunSpec`, and omits the default local `ComputeAuthorization` when a ticket is supplied so the existing campaign/core ticket-backed no-op path is used.
- Selected reuse path: reused the existing campaign dry-run ticket path and core ticket-backed no-op runner helper. Mature authorization policy frameworks were checked but not adopted because this slice only wires an already-issued internal ticket into existing local dry-run gates.
- Scope boundary: no real compute, remote command, authorization-store write, TaskCenter mutation, remote submit receipt, filesystem input write, run-directory creation, final input approval, artifact/provenance store write, claim release, scientific conclusion, final success, or capability promotion.
- Validation: RED first failed because `build_campaign_dry_run_cli_payload` did not accept `runner_authorization_ticket`; a second focused run exposed that the run authorization already lives under `run.registry_entry.authorization_id`. The focused ticket-backed CLI dry-run test passed, the affected CLI dry-run vertical slice test file passed with 12 tests, and touched-file Ruff passed.
- Process delta: slow point: shared ledgers now had a parallel `TASK-0101`, so task-number and selective-staging checks took extra time; repeated work: ticket-backed admission slices need the same no-store/no-dispatch/no-promotion boundary language; reusable automation: no new automation this round; proposed rule/script change: no; apply now: no.

## TASK-0101 structure source provider live metadata adapters

- Status: completed after live provider and MCP validation
- Operator: assistant
- Readiness note: the user clarified that final success requires live providers, not COD-only or dry-run success. The split MCP tests were already landed, so this slice promoted the `chem-structure` source-record path from fixture/dry-run metadata to bounded live provider metadata while keeping source artifact, canonicalization, conversion receipt, engine handoff, and claim boundaries blocked.
- Summary: `structure_resolve_source_record` now supports `mode=live` for Materials Project, OPTIMADE index, COD, OQMD, JARVIS, NOMAD, AFLOW, C2DB, PubChem, and RCSB PDB. Live adapters use the managed Materials Project `mp-api` client when available, standard-library HTTPS with `certifi` fallback for public endpoints, optional NOMAD bearer authorization from environment variables, bounded response hashing, and a redacted `live_request` block.
- Selected reuse path: official provider APIs/protocols were selected over legacy fetcher architecture. The old OPTIMADE-first fetchers remain behavior-boundary references only; no legacy import or copied implementation was added. No new dependency was added because `mp-api` and `certifi` are already available in the managed runtime and public providers can be reached with the standard library.
- Scope boundary: live provider metadata and bounded hashes only; no raw provider payload preview, no source artifact persistence, no canonical structure creation, no conversion receipt persistence, no lineage gate, no engine preflight pass, no final input approval, no remote mutation, no real compute, no secret value exposure, no claim release, and no capability promotion.
- Validation: focused split structure provider tests passed with 5 tests. A direct live-provider script loaded only presence-checked Materials Project and NOMAD secrets from environment variables, called all ten providers, and all returned `live_retrieved` with response status 200, raw hashes present, and no serialized secret leakage. Structure-only MCP JSON-RPC smoke initialized `--server structure`, listed 32 tools, called `structure_provider_catalog`, and called COD live source resolution through `tools/call` with `live_retrieved`. Ruff on `tools\mcp\servers\structure.py` and `compileall tools\mcp` passed. A broader MP live MCP smoke timed out at the stdio driver layer, but the direct live function call already validated MP via `materials_project_mp_api`.
- Process delta: slow point: ad hoc live-provider smoke scripts are verbose and easy to repeat; repeated work: MCP source-provider slices now need the same secret-redaction and source-ceiling assertions; reusable automation: a small checked-in MCP/live-provider smoke helper would reduce future manual scripting; proposed rule/script change: defer until another live-provider slice repeats this; apply now: no.

## TASK-0103 MCP structure package handoff gate for VASP safe-submit

- Status: completed after focused MCP validation and installed-wrapper smoke
- Operator: assistant
- Readiness note: the user objective required moving MCP toward a real structure-to-submit closure rather than dry-run-only tooling. The selected slice closed one bypass path: source/provider metadata can now be packaged into bounded structure handoff refs, slab generation fails closed instead of writing a fake slab, and VASP safe-submit blocks structure-sensitive submissions without those refs.
- Summary: `chem-structure` now exposes `structure_prepare_canonical_package`, producing source artifact, canonical object, conversion receipt, lineage, and task-family structure gate refs from a POSCAR plus source record. `structure_build_slab` no longer writes fallback slab candidates after ASE failure. `submit_canonical_vasp_task` now accepts structure handoff refs and blocks adsorption/slab/surface/interface/defect/NEB/AIMD submissions when refs or a passing structure gate are missing.
- Selected reuse path: reused the existing MCP framework, current POSCAR parser, source-record outputs, task-family preflight dispatcher, and VASP submit preflight. Official pymatgen/ASE slab/canonicalization references remain the preferred future production path; no dependency or legacy import was added in this bounded MCP gate slice.
- Scope boundary: no product source artifact store, authoritative canonical structure persistence, conversion receipt persistence, final VASP input approval, POTCAR content handling, SSH/SLURM or real compute, remote mutation, accepted claim, scientific conclusion, or capability promotion.
- Validation: RED first failed because `structure_prepare_canonical_package` did not exist, slab failure returned `planned`, and VASP submit lacked an explicit structure package blocker. GREEN focused tests passed for structure package output, fail-closed slab behavior, missing structure package blocking, fixture submit with refs, and MCP catalog listing. Ruff, `compileall tools\mcp`, repo contracts, local MCP installer sync, and installed `chem-structure-mcp` cold-start `tools/list` plus target tool call passed.
- Process delta: slow point: Windows MCP subprocess tests take several minutes and wrapper smoke scripting is still manual; repeated work: MCP source/runtime slices need installed-wrapper smoke after `tools/mcp` edits; reusable automation: a checked-in installed-wrapper smoke helper for one server/tool would reduce manual scripting; proposed rule/script change: defer until another MCP runtime slice repeats this exact smoke pattern; apply now: no.

## TASK-0104 VASP safe-submit C2/manual decision-source gate

- Status: completed after focused submit validation and installed-wrapper smoke
- Operator: assistant
- Readiness note: the objective calls out that MCP safe-submit must not bypass the research decision chain. The selected slice closed the next direct bypass after structure package gating: final-ish VASP submission now requires complete C2 decision refs or an explicit manual reproduction contract before scheduler submission can proceed.
- Summary: `submit_canonical_vasp_task` and its remote alias now accept ResearchDecisionPackage, MethodDecision, ModelingDecision, and ParameterDecisionSet refs plus manual reproduction contract fields. Submit preflight emits a `decision_source` gate, blocks missing/invalid decision sources with `decision_source_missing`, allows complete C2 refs, allows explicit manual reproduction only with user/source parameter refs, qualification ceiling, and forbidden auto-upgrade, and writes the selected decision source into submit provenance.
- Selected reuse path: reused existing MCP schema/preflight/authorization/provenance patterns and current C2 ref names; no new dependency, framework, or legacy import was added.
- Scope boundary: no C2 object construction, persistent ref resolution, final VASP input approval, POTCAR content handling, SSH/SLURM or real compute, remote mutation, accepted claim, scientific conclusion, or capability promotion.
- Validation: RED first showed missing decision-source submissions still reached fixture submission. GREEN submit focused tests passed for missing decision-source blocking, complete C2 refs, manual reproduction contract, authorization blocking, structure package blocking, provenance writing, failed input preflight, family preflight failure, and resource policy. Ruff, `compileall tools\mcp`, repo contracts, local MCP installer sync, and installed `chem-vasp-mcp` cold-start schema/tool call smoke passed.
- Process delta: slow point: ad hoc MCP wrapper smoke scripts are verbose and easy to get wrong on Windows JSON-RPC; repeated work: multiple MCP slices now need the same installed-wrapper smoke shape; reusable automation: a checked-in generic MCP JSON-RPC smoke helper would remove repeated quoting and response-ID handling; proposed rule/script change: add only after one more MCP runtime slice repeats this need; apply now: no.

## TASK-0105 VASP safe-submit input-bundle/materialization-preflight gate

- Status: completed after focused submit validation
- Operator: assistant
- Readiness note: the objective requires the MCP submit path to move closer to the real structure/input/authorization chain. The selected slice closed the next direct bypass after structure and C2/manual gates: a submit request can no longer proceed with only directory files plus earlier refs when it lacks bounded input bundle/materialization preflight refs.
- Summary: `submit_canonical_vasp_task` and its remote alias now accept input bundle, manifest, input-bundle gate, final-input materialization preflight, and materialization authorization preview refs. Submit preflight emits an `input_bundle` gate, blocks missing/non-passing input bundle handoffs with `input_bundle_gate_missing`, and records the gate in submit provenance.
- Selected reuse path: reused existing MCP schema/preflight/provenance patterns and current no-write VASP input-bundle/materialization-preflight contract names. Official VASP, pymatgen, ASE, custodian, and AiiDA-style workflow/provenance references remain behavior context only; no new dependency, final input compiler, workflow engine, or legacy import was added.
- Scope boundary: no persistent ref resolution, final VASP input approval, POTCAR selection/content rendering, filesystem materialization, SSH/SLURM or real compute, remote mutation, accepted claim, scientific conclusion, or capability promotion.
- Validation: RED first showed a complete fixture submit with C2 refs and structure refs still returned `submitted` when input bundle/materialization preflight refs were absent. GREEN focused tests passed for missing input-bundle blocking, complete C2 refs, manual reproduction contract, authorization blocking, structure package blocking, decision-source blocking, provenance writing, failed input preflight, family preflight failure, and resource policy. Ruff, `compileall tools\mcp`, repo contracts, local MCP installer sync, task-context closeout, and installed `chem-vasp-mcp` cold-start schema/tool call smoke passed.
- Process delta: slow point: MCP submit regression selectors are slow because each case starts JSON-RPC subprocesses; repeated work: installed-wrapper smoke still requires manual JSON-RPC scripting; reusable automation: the generic MCP wrapper smoke helper is now clearly repeated across structure/VASP slices; proposed rule/script change: add a small helper in a future process slice after this capability commit; apply now: no.

## TASK-0106 MCP forced-closure checkpoint batch for VASP/Gaussian/MD/structure boundaries

- Status: completed after focused MCP boundary validation
- Operator: assistant
- Readiness note: the user explicitly asked to stop field-level small slices and move MCP toward a real-compute-ready forced closure. Startup context ran the incremental code-review-graph update; it reported `updated_no_indexed_changes` with metadata still behind HEAD but no indexed-file changes requiring a full rebuild. The selected batch closed four direct bypass classes without adding dependencies or real compute.
- Summary: VASP family acceptance now blocks parser/postprocess success unless result-qualification refs bind the output to structure package, input bundle, method profile, reference state, convergence gate, and evidence packet refs with a passing convergence gate. Gaussian submit-ready paths now require canonical molecule and charge/spin readiness refs. MD analysis tools now require topology, force-field, method-profile, and sampling refs, while MD engine/probe payloads expose non-promotable evidence ceilings. Structure adsorption/interface/defect builders now emit builder receipts, lineage, fingerprints, selection policies, and no-promotion boundaries for generated candidates.
- Selected reuse path: reused existing MCP server patterns, VASP/Gaussian/MD boundary helpers, POSCAR fixture parsing, and current structure handoff contracts. ASE/pymatgen/MDAnalysis/MDTraj/cclib remain preferred production adapter candidates where deeper semantics are needed, but this batch only adds forced gates and receipts around existing behavior. `D:\SYSTEM\Desktop\VASPilot-main` was treated as user-authorized behavior reference only; no legacy code or legacy imports were copied.
- Scope boundary: no VASP/Gaussian/MD real run, SSH, SLURM, remote mutation, final input approval, POTCAR content handling, persistent source/canonical/ref/evidence stores, reference-state computation, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- Validation: RED first failed because structure builders lacked `selection_policy` and candidate receipt/lineage fields. The structure RED/GREEN test passed with 1 test, structure boundary tests passed with 2 tests, VASP acceptance focused tests passed with 2 tests, Gaussian submit-ready focused test passed with 1 test, and MD focused tests passed with 3 tests. A broad combined focused selector was stopped after excessive runtime and is not used as pass/fail evidence.
- Process delta: slow point: Windows MCP/pytest subprocess startup can take five minutes per domain and broad mixed selectors can stall without early output; repeated work: MCP server edits repeatedly need installed-wrapper smoke and boundary-ledger wording; reusable automation: a small checked-in MCP smoke helper and domain-split focused-test recipe would speed future batches; proposed rule/script change: defer until closeout after installer smoke; apply now: no.

## TASK-0107 MCP source-artifact and submit-gate verification checkpoint

- Status: completed after focused structure/VASP MCP validation
- Operator: assistant
- Readiness note: the previous MCP forced-closure batch closed several boundary bypasses but did not make the MCP terminal objective complete. This batch targets the next source-to-submit gap: source records can now produce a bounded local source artifact snapshot for handoff, and VASP submit no longer trusts bare structure-package ref strings.
- Summary: `chem-structure` can explicitly write a local source artifact snapshot from fixture/live source content and return snapshot path/hash/ref metadata. `structure_prepare_canonical_package` can consume that source artifact snapshot without a separate loose `structure_path`, and the package now includes a compact handoff manifest. `submit_canonical_vasp_task` verifies supplied structure refs against a structure package summary and blocks unverified refs before scheduler submission.
- Selected reuse path: reused existing MCP source-record, POSCAR parsing, structure package, and VASP submit preflight helpers. Official pymatgen/ASE APIs remain future production adapter candidates for richer CIF/POSCAR canonicalization; no dependency or legacy import was added.
- Scope boundary: no product artifact store, persistent canonical structure store, persistent ref resolver, final input approval, POTCAR content handling, SSH/SLURM or real compute, remote mutation, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- Validation: RED first showed source records lacked `source_artifact` snapshot output and bare structure refs still reached VASP fixture submission. GREEN focused selector passed 7 tests covering source snapshot -> canonical package, existing structure package output, bare-ref blocking, decision-source blocking, C2/manual fixture submit paths, and provenance writing. Ruff, `compileall tools\mcp`, repo contracts, diff check, local MCP installer sync, installed runtime marker check, and task-context closeout passed. Router JSON-RPC smoke was attempted but failed at wrapper stdout JSON parsing, so it is not counted as pass evidence.
- Process delta: slow point: VASP MCP subprocess tests still take 1-8 minutes for small selectors; repeated work: installed wrapper smoke remains fragile with ad hoc stdio drivers; reusable automation: the repeated wrapper-smoke pain now justifies a checked-in JSON-RPC smoke helper; proposed rule/script change: add a small helper in the next process-enabler slice before more MCP runtime batches; apply now: no.

## TASK-0108 MCP VASP input-bundle/POTCAR submit-handoff checkpoint

- Status: completed after focused VASP MCP validation
- Operator: assistant
- Readiness note: TASK-0107 closed the structure-package bare-ref bypass, but the submit path still trusted input-bundle/materialization refs without checking the actual input file summary or POTCAR safety boundary. This batch replaces that weak edge with a local machine-checkable handoff while explicitly avoiding final input approval or real compute.
- Summary: `vasp_input_bundle_compile` now emits a `submit_handoff` with input-bundle refs, file hashes/sizes, materialization preflight refs, and a redacted POTCAR order/hash/size summary. `submit_canonical_vasp_task` verifies that summary against the current local workdir and blocks bare input-bundle refs, file hash/size mismatches, POTCAR order mismatches, POTCAR content previews, non-redacted POTCAR summaries, and false final-input/materialization permission claims.
- Selected reuse path: reused existing VASP MCP input validation, POSCAR/POTCAR order parser, submit preflight, and provenance patterns. Official VASP Wiki input/POTCAR behavior and pymatgen VASP I/O remain production adapter references; no dependency, external code, or legacy import was added.
- Scope boundary: no final VASP input approval, no POTCAR content output, no licensed potential copying beyond existing local fixture files, no persistent input bundle/ref store, no SSH/SLURM or real compute, no remote mutation, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED first showed `vasp_input_bundle_compile` lacked `submit_handoff`, submit accepted bare input-bundle refs, and submit did not block a POTCAR content preview in the summary. GREEN selectors passed the compile handoff test, compile handoff -> submit test, missing-summary blocker, POTCAR-content blocker, complete C2 submit, manual reproduction submit, and provenance-writing submit paths. Closeout Ruff/compileall/repo-contracts/installer evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: MCP submit tests still spend most time in subprocess startup and multi-tool call JSON-RPC; repeated work: every VASP MCP batch now needs source marker checks after install; reusable automation: a checked-in installed-wrapper JSON-RPC smoke helper remains the highest leverage follow-up; proposed rule/script change: add that helper before another MCP runtime-heavy batch; apply now: no.

## TASK-0109 MCP CIF source artifact to canonical/domain-readiness checkpoint

- Status: completed after focused structure MCP validation
- Operator: assistant
- Readiness note: TASK-0107 could move POSCAR snapshots into a bounded structure package, but COD-style CIF source snapshots still failed by being parsed as POSCAR. This checkpoint replaces that broken edge with real CIF-to-POSCAR canonicalization through the managed scientific Python runtime while keeping the result a local MCP handoff only.
- Summary: `structure_prepare_canonical_package` now detects source snapshot format, converts CIF source artifacts into canonical POSCAR handoffs with `pymatgen`, records the conversion backend/rule/hash, and emits a domain-readiness aggregate that binds source snapshot quality, canonicalization, conversion receipt, lineage, and task-family structure gate status. Missing source snapshot paths now block the package even when a loose structure path is supplied.
- Selected reuse path: selected maintained `pymatgen` CIF/VASP I/O from the existing managed runtime for real structure conversion. Reused existing MCP source-record snapshots, POSCAR parser, task-family preflight, and handoff package contracts. No external code was copied, no new dependency was added, and `D:\SYSTEM\Desktop\VASPilot-main` was not inspected for this checkpoint.
- Scope boundary: no product source artifact store, no long-term official file registry, no authoritative canonical structure persistence, no conversion receipt persistence, no final VASP input approval, no POTCAR content handling, no SSH/SLURM or real compute, no remote mutation, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED first showed a CIF source artifact was parsed as POSCAR and failed before canonical packaging. GREEN checks passed the new CIF canonicalization/domain-readiness test, the adjacent POSCAR snapshot canonicalization test, direct CIF and POSCAR function-level smokes, the missing-source-snapshot blocker smoke, Ruff on touched files, `py_compile` for the structure MCP server, `compileall tools\mcp\servers`, and repository contracts. Installer and installed-runtime checks are recorded in TEST_EVIDENCE.
- Process delta: slow point: structure pytest with `pymatgen` imports took 3-4 minutes for two small tests; repeated work: MCP runtime batches still need installed-copy marker checks and boundary wording; reusable automation: a generic installed MCP smoke helper remains the repeated bottleneck; proposed rule/script change: add helper in a dedicated process-enabler task before another MCP runtime-heavy batch; apply now: no.

## TASK-0110 MCP multi-engine submit/readiness bypass hardening batch

- Status: completed after focused MD/Gaussian MCP validation and installed-router smoke
- Operator: assistant
- Readiness note: the user asked to stop one-format-at-a-time progress and close direct compute-entry bypasses in batches. This batch targets one risk class across two engines: MD execution-style use without a defined system, and Gaussian submit readiness without a molecule source.
- Summary: `md_system_preflight` now blocks MD execution-style use unless system asset, topology, coordinates, force-field, simulation box, and backend-profile refs are present; even after those refs pass, trajectory readiness remains blocked until a trajectory ref exists. Gaussian submit readiness now accepts either a canonical molecule ref or a complete manual molecule source contract, always requires charge/spin readiness, propagates missing molecule-source blockers to submit-ready output, and keeps manual-source evidence non-promotable.
- Selected reuse path: reused existing MCP server/tool patterns, boundary payloads, Gaussian authorization and submit-ready helpers, MD boundary payload helpers, and existing charge/spin readiness concepts. OpenMM, GROMACS, MDAnalysis, MDTraj, and cclib remain production adapter/parser/analysis candidates, but this batch did not add dependencies because it only hardens pre-submit ref gates and no scientific engine behavior was implemented.
- Scope boundary: no long-term product artifact store, no authoritative MD system store, no canonical molecule store, no final input approval, no SSH/SLURM or real compute, no remote mutation, no trajectory generation, no force-field science validation, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED first showed `md_system_preflight` was missing and Gaussian missing-source readiness returned only the older generic blocker. GREEN focused tests passed for MD missing/full-ref system readiness, MD existing boundary regressions, Gaussian missing manual source blocking, complete manual molecule source contract, canonical molecule precedence over invalid manual contract, and the existing missing canonical/charge-spin blocker. Ruff, `py_compile`, `compileall tools\mcp\servers`, repository contracts, diff check, local MCP installer sync, and installed router calls for MD and Gaussian passed. The installed Gaussian router smoke used `dry_run=true`; it planned no scheduler submission and preserved `can_promote_to_claim_evidence=false`.
- Process delta: slow point: MD/Gaussian MCP subprocess tests still take minutes even for small selectors; repeated work: installed router smoke now succeeds reliably through the `chem_compute_call_tool` MCP router and should replace ad hoc JSON-RPC scripts where possible; reusable automation: a checked-in smoke helper can still reduce fixture setup, but the router already removed the worst wrapper parsing failure; proposed rule/script change: defer until another MCP runtime batch repeats the same temporary fixture setup; apply now: no.

## TASK-0111 MCP VASP audit forced structure-preflight batch

- Status: completed after focused VASP MCP validation and installed-router smoke
- Operator: assistant
- Readiness note: the user rejected one-format-at-a-time progress and asked to close real submit bypasses faster. This batch targets a direct VASP bypass: structure-sensitive tasks could avoid the deeper structure screen by omitting the audit flag, and submit preflight did not consume that task-family structure screen as a hard blocker.
- Summary: `vasp_compute_task_audit` now automatically runs structure preflight for structure-sensitive families. `submit_canonical_vasp_task` now runs the same task-family structure preflight before scheduler submission and blocks if it fails. Adsorption fixtures missing adsorbate indices now block at both audit and submit entry points; non-adsorption structure-sensitive tasks route through the task-family structure screen without being incorrectly forced to provide adsorption indices.
- Selected reuse path: reused the existing VASP MCP audit/submit preflight patterns and the existing structure task-family preflight helper. No new dependency, legacy import, persistent store, final input approval, or scheduler behavior was added.
- Scope boundary: no persistent ref resolution, no long-term product artifact store, no final VASP input approval, no POTCAR content handling, no SSH/SLURM or real compute, no remote mutation, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: focused tests passed for forced audit preflight, function-level submit preflight, MCP submit preflight, parent/interface non-adsorption review behavior, missing structure package blocking, and manual reproduction regression coverage. `py_compile`, repository contracts, diff check, local MCP installer sync, and installed router calls for VASP audit and submit passed. Installed audit and submit both blocked an adsorption fixture missing adsorbate indices before any scheduler job ID was produced.
- Process delta: slow point: VASP MCP subprocess tests still take minutes even for a small gate change; repeated work: every MCP server edit now needs installed router discovery plus target tool calls; reusable automation: a tiny checked-in helper around `chem_compute_call_tool` could reduce fixture setup and repeated PowerShell quoting; proposed rule/script change: defer because this batch is already ready to close and the router path is usable; apply now: no.

## TASK-0112 MCP VASP result/provenance chain consistency gate

- Status: completed after focused VASP MCP validation and installed-router smoke
- Operator: assistant
- Readiness note: after the VASP submit path gained structure/input/decision gates, a remaining direct risk was that result qualification or submit provenance could still combine mismatched structure, input, and method refs. This batch closes that mismatch path without adding stores or final input approval.
- Summary: VASP result qualification now checks that result refs match the supplied structure package and input bundle summaries. VASP safe-submit now blocks mismatched structure/input/decision chains before scheduler fixture submission. Submit provenance now records structure preflight, structure package, input bundle, decision source, and the chain-consistency gate so a submitted fixture has a machine-readable chain boundary.
- Selected reuse path: reused existing VASP MCP structure package, input bundle, decision-source, result-qualification, and provenance helpers. AiiDA/custodian/jobflow-style provenance concepts remain future references for persistent object resolution, but no dependency, legacy import, persistent store, final input approval, or scheduler behavior was added.
- Scope boundary: no persistent ref resolution, no long-term product artifact store, no final VASP input approval, no POTCAR content handling, no SSH/SLURM or real compute, no remote mutation, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED first showed mismatched submit refs still returned `submitted`. GREEN focused tests passed for mismatched result-chain rejection, mismatched submit-chain blocking, positive submit provenance chain recording, complete result acceptance, missing result refs, and manual reproduction regression. Ruff, `py_compile`, local MCP installer sync, and installed router chain-mismatch smoke passed; final repo contract and diff checks are recorded in TEST_EVIDENCE.
- Process delta: slow point: installed router smoke still needs temporary Python scripts for complex fixtures; repeated work: VASP MCP batches repeatedly build fixture directories and call `chem_compute_call_tool`; reusable automation: a small checked-in helper could reduce future smoke scripts; proposed rule/script change: defer until one more runtime-heavy MCP batch so the helper shape is stable; apply now: no.

## TASK-0114 MCP real-run planning and parameter-reason gates

- Status: completed after focused MCP validation and installed-router smoke
- Operator: assistant
- Readiness note: the user supplied `ChemCompute_MCP_Optimization_Analysis.md` and asked for faster real-compute-facing MCP progress without persistent artifact stores or final input approval. This batch takes the highest-value no-write slice from that analysis: an operator-facing real-run sequence plus parameter-reason and NEB endpoint gates before submit-style use.
- Summary: the router now returns an ordered VASP/Gaussian real-run checklist that links decision/source/input/parameter/authorization/submit/status/collect/parse/qualification/record steps while explicitly saying it executes no side effects and does not certify science. VASP now checks that critical INCAR and NEB-related parameters have decision-backed or manual-reproduction reasons. Gaussian now checks method, basis, task type, charge, multiplicity, and resource reasons. VASP NEB now blocks inconsistent endpoints before submit-style use.
- Selected reuse path: reused the existing MCP router, VASP/Gaussian MCP tool patterns, local POSCAR parsing, decision-source/manual-reproduction contracts, and installed-router smoke path. `dft-autopilot-mcp` was used as a behavior reference for lifecycle and parameter-reason checks; `HPC-Skills` and `AtomisticSkill` were kept as runbook/multi-environment references. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, source/canonical/ref resolver, final input approval, POTCAR content handling, SSH/SLURM submit, VASP/Gaussian execution, remote mutation, evidence packet construction, claim release, scientific acceptance, or capability promotion.
- Validation: focused router/VASP/Gaussian/NEB tests passed, touched-file Ruff passed, `compileall tools\mcp` passed, repository contracts passed, `git diff --check` exited zero with only line-ending warnings, local MCP installer sync passed, and installed-router calls proved the new real-run plan and parameter-reason blockers are available in the installed runtime.
- Process delta: slow point: installed-router validation still requires temporary direct-import smoke scripts and repeated PowerShell quoting; repeated work: this pattern has now repeated across many MCP batches; reusable automation: a checked-in router smoke helper remains the right next process improvement; proposed rule/script change: add the helper in a dedicated process-enabler task because this registered task's file scope is limited to MCP tools/tests/ledgers; apply now: no.

## TASK-0115 MCP real-run lifecycle facade batch

- Status: completed after focused router validation, installer sync, installed direct-call smoke, and installed MCP protocol smoke
- Operator: assistant
- Readiness note: the user supplied `ChemCompute_MCP_Optimization_Analysis.md`, asked to speed up MCP progress toward real compute use, and explicitly excluded persistent artifact stores and final input approval. This batch takes the next high-value no-real-run slice: one operator-facing lifecycle facade for status, preview, collect, parse, and qualify routing.
- Summary: the `chem-compute` router now has unified VASP/Gaussian lifecycle entrypoints for checking status, previewing remote log/output content in a bounded way, collecting artifacts where a registered collector exists, parsing outputs, and routing final result qualification. These entrypoints delegate to existing domain MCP tools instead of creating a second runner, preserve each target tool's authorization behavior, and return clear blockers for unsupported paths such as Gaussian collect when no collector is registered.
- Selected reuse path: reused the existing Chem Compute MCP router, remote-cluster, remote-transfer, VASP, and Gaussian tool contracts. `dft-autopilot-mcp` lifecycle sequencing, `HPC-Skills` runbook style, and `AtomisticSkill` multi-runtime separation were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian real execution, no remote mutation in tests, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: focused lifecycle facade tests passed 2 tests in 108.33s; repository contracts were verified; local MCP installer sync passed; installed direct-call smoke showed Gaussian status/preview return planned routes, VASP collect dry-run returns ok, and Gaussian collect blocks with no registered collector; installed MCP protocol smoke listed the new lifecycle tools and called Gaussian status with `execute=false`, returning `planned`, `side_effects_executed=false`, `can_promote_to_success=false`, and no mutating side effects. Final Ruff, compileall, repo-contract, diff, and task-context closeout evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: even two router-focused tests can spend over a minute in MCP imports, and ad hoc installed smoke scripts still require PowerShell quoting; repeated work: every MCP batch now needs installer sync plus installed tool discovery and target calls; reusable automation: a checked-in installed MCP smoke helper is now clearly justified; proposed rule/script change: add that helper in a separate process-enabler task because this task's file scope is limited to router/test/ledger files; apply now: no.

## TASK-0116 MCP real-run record/cancel facade batch

- Status: completed after focused router validation, installer sync, and installed MCP protocol smoke
- Operator: assistant
- Readiness note: `ChemCompute_MCP_Optimization_Analysis.md` identifies record and cancel as the remaining unified lifecycle steps after status, preview, collect, parse, and qualify. This batch adds those two operator-facing entrypoints without creating a new runner or executing real remote cancellation in tests.
- Summary: the `chem-compute` router now exposes execution-record and cancel facades. The record facade plans by default and writes an execution record only with `execute=true`. The cancel facade plans by default, routes Gaussian cancellation to the existing authorization-gated remote cancel tool only with `execute=true`, and blocks VASP cancellation because no registered VASP cancel helper exists in the current routed surface.
- Selected reuse path: reused existing Chem Compute authorization execution-record helper and Gaussian remote cancel helper. `dft-autopilot-mcp` lifecycle/cancel shape and `HPC-Skills` runbook stop/recovery flow were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no new runner/provider abstraction, no persistent artifact store, no final input approval, no unauthorized SSH/SLURM cancellation, no real remote cancellation in tests, no engine run, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: focused record/cancel test passed; adjacent lifecycle router tests passed 3 tests in 81.44s; Ruff and MCP compileall passed; installed router smoke listed the new record/cancel tools and proved both default to planned mode with `side_effects_executed=false`. Final repo-contract, diff, task-context, and installed closeout evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: router tests still pay a high import cost; repeated work: installed MCP smoke is now required for each MCP source edit; reusable automation: a checked-in smoke helper remains useful but outside this task's allowed file scope; proposed rule/script change: keep as follow-up process-enabler; apply now: no.

## TASK-0117 MCP real-run preflight/submit facade batch

- Status: completed after focused router validation, installer sync, and installed MCP protocol smoke
- Operator: assistant
- Readiness note: the updated goal names `chem_compute_real_run_preflight` and `chem_compute_real_run_submit` as priority lifecycle entries and requires the real-compute runbook skills to block gaps rather than bypass MCP. This batch closes the submit-facing router gap while preserving authorization and no-promotion boundaries.
- Summary: the `chem-compute` router now exposes preflight and submit facades for VASP and Gaussian. Both tools plan by default. With `execute=true`, preflight delegates VASP to the existing read-only submit preflight and Gaussian to the existing submit-ready dry-run path; submit delegates to the existing VASP safe-submit or Gaussian canonical remote submit tools. Missing authorization remains a hard blocker. Unsupported lifecycle paths now return standard MCP acceptance gaps for Gaussian collect and VASP cancel.
- Selected reuse path: reused existing Chem Compute VASP safe-submit/preflight, Gaussian submit-ready/canonical submit, authorization, and router contracts. `ChemCompute_MCP_Optimization_Analysis.md`, `dft-autopilot-mcp` lifecycle behavior, and the three real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no new runner/provider abstraction, no persistent artifact store, no final input approval, no unauthorized SSH/SLURM submit, no real engine run in tests, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: focused preflight/submit test passed; adjacent lifecycle/gap/record-cancel selector passed 3 tests in 93.66s; Ruff, MCP compileall, repository contracts, diff check, installer sync, and installed MCP protocol smoke passed. Installed smoke listed the new preflight/submit tools, returned planned preflight/submit with `side_effects_executed=false`, and returned a standard `mcp_acceptance_gap` for Gaussian collect.
- Process delta: slow point: router-focused tests still spend most time in MCP imports; repeated work: installed MCP protocol smoke is now required on every router change; reusable automation: a checked-in installed smoke helper would remove repeated inline JSON-RPC scripts; proposed rule/script change: add helper in a later process-enabler task once this lifecycle batch closes; apply now: no.

## TASK-0118 MCP real-run Gaussian collect and transfer authorization hardening

- Status: completed after focused router validation, closeout checks, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after the real-run router exposed the collect lifecycle step, the router still treated Gaussian collect as missing even though the remote-transfer collector existed. This batch connects that existing collector and blocks explicit remote artifact transfer without authorization.
- Summary: the `chem-compute` router now routes Gaussian collect to the existing Gaussian output collector. Local Gaussian collection can copy bounded output fixtures and write a manifest with hashes. VASP and Gaussian remote artifact transfer through the real-run collect facade now returns `BLOCK` before transfer when `execute=true` is requested without an authorization ticket.
- Selected reuse path: reused existing Chem Compute router, remote-transfer VASP collector, remote-transfer Gaussian collector, and authorization ticket helpers. `ChemCompute_MCP_Optimization_Analysis.md`, `dft-autopilot-mcp` lifecycle behavior, and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no new runner/provider abstraction, no persistent artifact store, no final input approval, no unauthorized remote transfer, no SSH/SLURM/VASP/Gaussian execution in tests, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: focused lifecycle router test passed after adding Gaussian local collect and VASP/Gaussian remote no-authorization blockers. Final Ruff, MCP compileall, repository contracts, diff check, installer sync, and installed router smoke are recorded in TEST_EVIDENCE.
- Process delta: slow point: router validation still pays MCP import cost and installed smoke requires a small script; repeated work: the same installed-router collect smoke pattern is now repeated across lifecycle batches; reusable automation: the checked-in installed MCP smoke helper is still the right future process task; proposed rule/script change: defer until after this capability batch is committed; apply now: no.

## TASK-0119 MCP real-run parser backend receipt hardening

- Status: completed after focused router validation, closeout checks, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after collect routing was repaired, the next real-run gap was parse traceability. The unified parse facade could call parsers, but it did not say which parsing backend was used and Gaussian parsing was fixed to the text summary path.
- Summary: the `chem-compute` router now returns a parser-backend receipt for real-run parse calls. Gaussian parse can explicitly use the existing text-summary parser or the existing cclib-backed fchk parser path. Unknown Gaussian parser requests now return `BLOCK` with a standard MCP acceptance gap instead of silently defaulting to a parser.
- Selected reuse path: reused existing Chem Compute router and existing Gaussian domain parser tools, including `gaussian_parse_log_summary` and `gaussian_parse_fchk_with_cclib`. cclib remains an existing optional parser path behind the Gaussian MCP tool; no new dependency was added, no external code was copied, and no legacy package was imported.
- Scope boundary: no new runner/provider abstraction, no persistent artifact store, no final input approval, no unauthorized remote read/write, no SSH/SLURM/VASP/Gaussian execution in tests, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: focused parser/lifecycle router test passed after a RED failure confirmed the missing parser receipt. Final Ruff, MCP compileall, repository contracts, diff check, installer sync, and installed router smoke are recorded in TEST_EVIDENCE.
- Process delta: slow point: installed router smoke still needs inline Python for multi-call checks; repeated work: parser/collect lifecycle batches now repeat the same installed-runtime validation shape; reusable automation: a small checked-in installed MCP smoke helper would reduce quoting and repeated scripts; proposed rule/script change: keep as the next process-enabler rather than expanding this parser batch; apply now: no.

## TASK-0120 MCP real-run status evidence completeness hardening

- Status: completed after focused router validation, closeout checks, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: the real-compute runbooks require status checks to pair scheduler state with engine progress or bounded log/file evidence. The router could previously return outer `ok` even when progress evidence was skipped.
- Summary: the `chem-compute` router now reports whether status evidence is complete. VASP/Gaussian status remains `ok` only when scheduler evidence and engine progress evidence are both observed. Scheduler-only status returns `REVIEW` with a clear missing-progress blocker, and no-evidence status returns `BLOCK`.
- Selected reuse path: reused existing router delegation and existing scheduler/progress MCP tools. No external scheduler framework, runner, parser, dependency, or legacy code was added.
- Scope boundary: no new runner/provider abstraction, no persistent artifact store, no final input approval, no unauthorized remote read/write, no SSH/SLURM/VASP/Gaussian execution in tests, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: focused status test passed after a RED failure confirmed missing completeness fields and a second failure exposed Gaussian progress routing based on stale outer job IDs. Final Ruff, MCP compileall, repository contracts, diff check, installer sync, and installed router smoke are recorded in TEST_EVIDENCE.
- Process delta: slow point: installed router smoke still uses inline Python for multi-call validation; repeated work: the same installed-runtime smoke shape has repeated across lifecycle batches; reusable automation: a checked-in installed MCP smoke helper is now clearly useful; proposed rule/script change: do it as a separate process-enabler after the current real-run status batch; apply now: no.

## TASK-0121 MCP real-run qualification blocker propagation

- Status: completed after RED/fix validation, focused lifecycle validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after status and parse hardening, the remaining real-run lifecycle risk was qualification wrapping: the router could return outer `ok` when the delegated VASP qualification tool returned `rejected`.
- Summary: the `chem-compute` router now treats rejected, blocked, failed, or unknown qualification results as non-passing at the outer lifecycle entrypoint. A successful tool call can no longer hide a failed result gate. The response keeps the target call status, target result status, qualification status, blockers, and non-promotion flags visible.
- Selected reuse path: reused the existing Chem Compute router and VASP result qualification tool. No new dependency, external code copy, legacy import, runner, artifact store, or approval system was added.
- Scope boundary: no persistent artifact store, no final input approval, no unauthorized remote read/write, no SSH/SLURM/VASP/Gaussian execution in tests, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved the router returned outer `ok` for a rejected VASP qualification result; the repaired direct smoke and installed-runtime smoke returned `BLOCK` with propagated qualification blockers. Ruff, MCP compileall, installer sync, repository contracts, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: the full lifecycle pytest selector intermittently hung after the focused RED run, requiring targeted process cleanup; repeated work: installed-router smoke still uses inline Python; reusable automation: add a checked-in installed MCP smoke helper for real-run lifecycle calls; proposed rule/script change: keep as the next separate process-enabler so this repair stays limited; apply now: no.

## TASK-0122 MCP real-run parse input and exception blockers

- Status: completed after RED/fix validation, focused lifecycle validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after qualification propagation, the next lifecycle risk was parse robustness: missing parser inputs could raise handler exceptions, and target parser exceptions were not converted into structured lifecycle blockers.
- Summary: the `chem-compute` router now blocks Gaussian parse requests that lack both a path and inline log text, blocks VASP parse requests that lack a path, and converts delegated parser exceptions into structured `BLOCK` responses with non-promotion fields intact.
- Selected reuse path: reused the existing Chem Compute router and parser tools. No new parser dependency, external code copy, legacy import, runner, artifact store, or approval system was added.
- Scope boundary: no persistent artifact store, no final input approval, no unauthorized remote read/write, no SSH/SLURM/VASP/Gaussian execution in tests, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved Gaussian parse without input raised `KeyError`; after implementation, focused lifecycle pytest passed and direct/installed smokes returned `BLOCK` for Gaussian missing input, VASP missing input, and VASP missing-file parser exception. Ruff, MCP compileall, installer sync, repository contracts, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: direct installed-runtime smokes still require inline Python; repeated work: real-run lifecycle batches repeatedly need the same direct-import smoke harness; reusable automation: create a small installed-MCP smoke helper after the current repair series; proposed rule/script change: defer to a dedicated process-enabler so this patch remains lifecycle-focused; apply now: no.

## TASK-0123 MCP real-run collect missing-output blockers

- Status: completed after RED/fix validation, focused remote/router validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after parse blockers were hardened, the next collect-stage risk was local Gaussian collection returning success even when the source directory did not exist and no outputs were collected. This batch repairs that false-success path without adding stores or approval systems.
- Summary: Gaussian local output collection now blocks missing source directories and zero-collected-output cases. The real-run collect facade propagates that collect blocker as an outer `BLOCK`, while successful local fixture collection still writes a manifest and remains non-promotable.
- Selected reuse path: reused the existing Chem Compute Gaussian collector, router lifecycle response propagation, and no-promotion boundary payloads. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no unauthorized remote transfer, no SSH/SLURM/VASP/Gaussian execution in tests, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused tests proved both the direct collector and router facade returned `ok` for a missing local source; after implementation they returned `BLOCK` with missing-source/missing-output blockers. Ruff, MCP compileall, repository contracts, installer sync, installed runtime smoke, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: installed smoke still needs inline Python and PowerShell quoting can fail on older cmdlet parameter support; repeated work: each MCP repair repeats direct installed-runtime success/blocker probes; reusable automation: a checked-in installed MCP smoke helper remains the right process task; proposed rule/script change: defer helper creation so this repair stays focused; apply now: no.

## TASK-0124 MCP real-run record authorization path blocker

- Status: completed after RED/fix validation, adjacent lifecycle validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after collect blockers were hardened, the next record-stage risk was an explicit execution record write relying on a missing authorization ticket path and surfacing only a generic target-tool exception. This batch adds a clear pre-write blocker.
- Summary: the real-run record facade now checks the authorization ticket path before writing an execution record. Missing ticket paths return `BLOCK` with a clear blocker, no record side effect, no remote/scheduler side effect, and no promotion or claim evidence.
- Selected reuse path: reused the existing Chem Compute authorization record tool and router lifecycle boundary payloads. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved missing ticket paths were not exposed as a clear record blocker; after implementation the record/cancel focused test and adjacent lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: focused router tests still spend most time importing MCP surfaces; repeated work: installed runtime smoke continues to require inline scripts; reusable automation: a checked-in installed MCP smoke helper would remove repeated quoting overhead; proposed rule/script change: defer helper creation until the current lifecycle hardening streak pauses; apply now: no.

## TASK-0125 MCP real-run cancel authorization path blocker

- Status: completed after RED/fix validation, adjacent lifecycle validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after record blockers were hardened, the next scheduler-side-effect risk was Gaussian cancellation with an explicit but missing authorization ticket path. This batch blocks that request before the remote cancel tool can be reached.
- Summary: the real-run cancel facade now checks an explicit authorization ticket path before delegating Gaussian cancellation. Missing paths return `BLOCK`, report the missing ticket path blocker, and keep remote scheduler mutation false. VASP cancellation remains a standard missing-MCP-tool gap.
- Selected reuse path: reused the existing Chem Compute Gaussian cancel tool and router lifecycle boundary payloads. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real scheduler cancellation, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved missing cancel ticket paths were not exposed as a clear outer blocker; after implementation the record/cancel focused test and adjacent lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: focused router tests still pay high MCP import cost; repeated work: installed runtime smoke uses similar inline scripts for each lifecycle blocker; reusable automation: a small checked-in lifecycle smoke helper is now strongly justified; proposed rule/script change: defer until the current repair series pauses; apply now: no.

## TASK-0126 MCP real-run submit authorization path blocker

- Status: completed after RED/fix validation, adjacent lifecycle validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after cancel blockers were hardened, the next scheduler-side-effect risk was VASP/Gaussian submission with an explicit but missing authorization ticket path. This batch blocks that request before the submit tools can reach scheduler submission paths.
- Summary: the real-run submit facade now checks explicit authorization ticket paths before delegating VASP or Gaussian submission. Missing paths return `BLOCK`, report the missing ticket path blocker, and keep scheduler submit and mutation flags false.
- Selected reuse path: reused the existing Chem Compute VASP/Gaussian submit tools and router lifecycle boundary payloads. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real scheduler submission, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved missing submit ticket paths were not exposed as a clear outer blocker; after implementation the preflight/submit focused test and adjacent lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: focused router tests still pay high MCP import cost; repeated work: installed runtime smoke uses similar inline scripts for each lifecycle blocker; reusable automation: a small checked-in lifecycle smoke helper is now strongly justified; proposed rule/script change: defer until the current repair streak pauses; apply now: no.

## TASK-0127 MCP real-run collect authorization path blocker

- Status: completed after RED/fix validation, adjacent lifecycle validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after submit blockers were hardened, the next remote-transfer risk was VASP/Gaussian collection with an explicit but missing authorization ticket path. This batch blocks that request before remote artifact transfer tools can run.
- Summary: the real-run collect facade now checks explicit authorization ticket paths before delegating remote VASP or Gaussian collection. Missing paths return `BLOCK`, report the missing ticket path blocker, and keep remote artifact transfer plus artifact promotion false.
- Selected reuse path: reused the existing Chem Compute VASP/Gaussian remote collection tools and router lifecycle boundary payloads. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real remote transfer, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved missing collect ticket paths were collapsed into a generic authorization blocker; after implementation the lifecycle collect focused test and adjacent lifecycle/collect selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: focused router lifecycle tests still pay high MCP import cost; repeated work: installed runtime smoke uses similar direct-import scripts for each lifecycle blocker; reusable automation: a checked-in lifecycle smoke helper is now justified after submit and collect blocker repairs; proposed rule/script change: defer until the current repair streak pauses; apply now: no.

## TASK-0128 MCP real-run status target-tool exception blocker

- Status: completed after RED/fix validation, adjacent status/lifecycle validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after collect blockers were hardened, the next monitoring risk was scheduler/progress target-tool failure being downgraded to ordinary missing evidence. This batch blocks that case so a failed progress probe cannot be hidden behind partial scheduler evidence.
- Summary: the real-run status facade now treats delegated scheduler or engine-progress tool errors as outer `BLOCK` monitoring evidence. A VASP progress-probe exception now returns clear target-tool failure blockers and keeps scientific-success/promotion flags false.
- Selected reuse path: reused the existing Chem Compute router, scheduler/progress tool delegation, and lifecycle boundary payloads. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real remote monitoring, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved a progress-probe exception returned `REVIEW`; after implementation the focused exception test and adjacent real-run status/lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: installed runtime smokes still use repeated inline Python harnesses; repeated work: submit, collect, and status blocker repairs now share the same direct-import smoke pattern; reusable automation: a checked-in lifecycle smoke helper is now clearly warranted; proposed rule/script change: defer helper creation until the current MCP hardening streak pauses; apply now: no.

## TASK-0129 MCP real-run preflight and submit failed-result blockers

- Status: completed after RED/fix validation, adjacent lifecycle validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after status target-tool exceptions were hardened, the next submit-path risk was a delegated preflight or submit tool returning a failed target result while the outer tool call itself returned normally. This batch blocks those failed target results before they can look like usable preflight or submit evidence.
- Summary: the real-run preflight and submit facades now treat delegated `ERROR`, `FAILED`, or `REJECTED` target statuses as outer `BLOCK` results. Submit side-effect flags stay false unless the delegated submit result is actually submitted.
- Selected reuse path: reused the existing Chem Compute router, VASP/Gaussian preflight/submit tools, and lifecycle boundary payloads. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real scheduler submission, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved a delegated preflight `ERROR` returned outer `ok`; after implementation the focused failed-result test and adjacent preflight/submit/status/lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: installed runtime smokes still repeat inline import and monkeypatch setup; repeated work: failed target-result probes now mirror the prior status exception smoke; reusable automation: a checked-in lifecycle smoke helper remains justified; proposed rule/script change: defer helper creation until the current MCP hardening streak pauses; apply now: no.

## TASK-0130 MCP real-run collect failed-result side-effect boundary

- Status: completed after RED/fix validation, adjacent collect/lifecycle validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after preflight/submit failed-result blockers were hardened, the next collect-stage risk was a delegated remote collect failure still being reported with remote-transfer side-effect flags set from the request shape. This batch makes the side-effect flags depend on the target collect result.
- Summary: the real-run collect facade now reports failed delegated collect results as `BLOCK` while keeping remote artifact transfer, generic side effects, and artifact promotion false. The shared lifecycle response also consistently exposes `side_effects_executed=false` unless a caller explicitly overrides it.
- Selected reuse path: reused the existing Chem Compute router, VASP/Gaussian collect tools, and lifecycle boundary payloads. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real remote transfer, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved a failed delegated VASP collect result still returned `remote_artifact_transfer_executed=true`; after implementation the focused failed-collect test and adjacent collect/lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: installed runtime smokes still repeat inline import and monkeypatch setup; repeated work: lifecycle result flag assertions recur across submit, status, and collect blockers; reusable automation: a checked-in lifecycle smoke helper remains justified; proposed rule/script change: defer helper creation until the current MCP hardening streak pauses; apply now: no.

## TASK-0131 MCP real-run preview failed-result boundary

- Status: completed after RED/fix validation, adjacent preview/collect/lifecycle validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after collect side-effect flags were hardened, the next preview-stage risk was a delegated remote log preview failure still being reported as a completed read-only preview. This batch makes the preview-completed flag depend on the delegated preview result.
- Summary: the real-run preview facade now reports failed delegated preview results as `BLOCK` while keeping read-only preview execution false. Parser, qualification, claim evidence, and publication readiness remain separate and non-promoted.
- Selected reuse path: reused the existing Chem Compute router, VASP/Gaussian tail-log preview tools, and lifecycle boundary payloads. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real remote read, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved a failed delegated Gaussian preview result still returned `read_only_preview_executed=true`; after implementation the focused failed-preview test and adjacent preview/collect/lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: installed runtime smokes still repeat inline import and monkeypatch setup; repeated work: failed target-result boundary tests now recur across submit, collect, and preview; reusable automation: a checked-in lifecycle smoke helper remains justified; proposed rule/script change: defer helper creation until the current MCP hardening streak pauses; apply now: no.

## TASK-0132 MCP real-run cancel no-ticket pre-delegation blocker

- Status: completed after RED/fix validation, adjacent record/cancel validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after preview failed-result boundaries were hardened, the next cancel-stage risk was a Gaussian cancel request without any authorization ticket still reaching the remote cancel helper and relying on the delegated tool to block it. This batch moves the no-ticket blocker to the outer lifecycle facade.
- Summary: the real-run cancel facade now blocks `execute=true` Gaussian cancel requests with no inline ticket and no ticket path before delegating to the remote scheduler cancel tool. Side-effect and scheduler-mutation flags stay false.
- Selected reuse path: reused the existing Chem Compute router, Gaussian remote cancel helper contract, and lifecycle boundary payloads. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real scheduler cancellation, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved a no-ticket Gaussian cancel request still delegated to the target cancel tool and lacked an outer blocker; after implementation the focused no-delegation test and adjacent record/cancel selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: repeated installed runtime smokes still use inline Python snippets; repeated work: authorization pre-delegation checks recur across submit, collect, record, and cancel; reusable automation: a small lifecycle smoke helper remains justified; proposed rule/script change: defer helper creation until the current MCP hardening streak pauses; apply now: no.

## TASK-0133 MCP real-run preview remote-read authorization blocker

- Status: completed after RED/fix validation, adjacent preview/lifecycle validation, installer sync, and installed router smoke
- Operator: assistant
- Readiness note: after cancel no-ticket pre-delegation was hardened, the next remote-read risk was `execute=true` preview calling remote log/file tail tools without an authorization ticket. This batch moves the authorization blocker into the preview facade before remote read delegation.
- Summary: the real-run preview facade now blocks non-local preview execution without an inline ticket or existing ticket path, and blocks missing ticket paths before remote read tools are called. Successful target-tool calls still remain preview evidence only, not scientific success.
- Selected reuse path: reused the existing Chem Compute router, VASP/Gaussian remote preview tools, authorization-ticket shape, and lifecycle boundary payloads. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real remote read, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved a no-ticket Gaussian preview request lacked an outer authorization blocker; after implementation the focused no-delegation test and adjacent preview/lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: remote-read and mutation authorization checks are still implemented per facade; repeated work: preview, collect, submit, and cancel now share a similar pre-delegation authorization pattern; reusable automation: a small lifecycle authorization helper is warranted after the current hardening streak; proposed rule/script change: defer helper creation until status remote-read authorization is handled; apply now: no.

## TASK-0134 MCP real-run status remote-read authorization blocker

- Status: completed after RED/fix validation, adjacent status/lifecycle validation, installer sync, installed router smoke, and closeout checks
- Operator: assistant
- Readiness note: after preview remote-read authorization was hardened, the remaining monitoring risk was `execute=true` status checks calling remote scheduler/progress tools without an authorization ticket. This batch moves that blocker into the status facade before remote status delegation.
- Summary: the real-run status facade now blocks non-fixture remote VASP/Gaussian scheduler/progress reads without an inline ticket or existing ticket path, and blocks missing ticket paths before remote status tools are called. Fixture-backed status tests still exercise parsing without touching a cluster.
- Selected reuse path: reused the existing Chem Compute router, VASP/Gaussian scheduler/progress tools, authorization-ticket shape, and lifecycle boundary payloads. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real remote read, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved a no-ticket VASP status request returned `ok` and could delegate to remote status tools; after implementation the focused no-delegation test and adjacent status/lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: repeated lifecycle authorization repairs still duplicate small blocker response shapes; repeated work: preview and status now share remote-read pre-delegation authorization logic; reusable automation: a shared lifecycle authorization helper is justified when the current repair streak pauses; proposed rule/script change: defer a broader helper refactor to avoid mixing behavior changes into this boundary fix; apply now: no.

## TASK-0135 MCP real-run submit no-ticket pre-delegation blocker

- Status: completed after RED/fix validation, adjacent preflight/submit/lifecycle validation, installer sync, installed router smoke, and closeout checks
- Operator: assistant
- Readiness note: after status remote-read authorization was hardened, the next submit-stage risk was `execute=true` VASP/Gaussian submit calls reaching target submit tools without an authorization ticket and relying on those tools to block. This batch moves the no-ticket blocker into the submit facade before submit delegation.
- Summary: the real-run submit facade now blocks VASP/Gaussian submit execution without an inline ticket or existing ticket path, and still blocks missing ticket paths before submit tools are called. Tests that intentionally exercise target submit failures now supply a test authorization ticket.
- Selected reuse path: reused the existing Chem Compute router, VASP/Gaussian submit tools, authorization-ticket shape, and lifecycle boundary payloads. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real scheduler submission, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved no-ticket submit lacked an outer authorization blocker and could delegate; after implementation the focused no-delegation test and adjacent preflight/submit/lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: lifecycle authorization blocker responses are now repeated across submit, status, preview, cancel, and collect; repeated work: no-ticket pre-delegation tests share the same monkeypatch pattern; reusable automation: a shared helper/test harness is justified but should be separated from this behavior fix; proposed rule/script change: defer helper refactor to a later low-risk cleanup; apply now: no.

## TASK-0136 MCP real-run VASP preflight remote-read authorization blocker

- Status: completed after RED/fix validation, adjacent preflight/submit/lifecycle validation, installer sync, installed router smoke, and closeout checks
- Operator: assistant
- Readiness note: after submit no-ticket delegation was hardened, the remaining pre-submit risk was `execute=true` VASP preflight without fixture evidence returning usable preflight status before an authorization ticket was present. This batch moves the remote-read blocker into the preflight facade before VASP preflight delegation.
- Summary: the real-run VASP preflight facade now blocks non-fixture remote preflight reads without an inline ticket or existing ticket path, and still allows fixture-backed local validation. Preflight remains only an engineering readiness check, not submit authorization, final input approval, or scientific success.
- Selected reuse path: reused the existing Chem Compute router, VASP preflight tool, authorization-ticket shape, and lifecycle boundary payloads. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real remote read, no real scheduler submission, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved no-ticket non-fixture VASP preflight returned `ok` and could delegate; after implementation the focused no-delegation test and adjacent preflight/submit/lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: lifecycle authorization blockers are still repeated across preflight, submit, status, preview, cancel, and collect; repeated work: each facade now has a similar no-ticket no-delegation test; reusable automation: a shared pre-delegation authorization helper/test harness is justified after this streak; proposed rule/script change: defer helper refactor to a separate cleanup so behavior fixes stay isolated; apply now: no.

## TASK-0137 MCP real-run Gaussian preflight remote-environment gate

- Status: completed after RED/fix validation, adjacent preflight/submit/lifecycle validation, installer sync, installed router smoke, and closeout checks
- Operator: assistant
- Readiness note: after VASP preflight remote-read authorization was hardened, the remaining Gaussian preflight gap was that real-run preflight stopped at submit-readiness and did not require remote module/scratch environment checks from the Gaussian runbook. This batch connects those existing remote checks through the preflight facade and keeps them authorization-gated.
- Summary: the real-run Gaussian preflight facade now blocks remote environment checks without an authorization ticket, and authorized remote preflight combines submit-readiness, module probe, and scratch check results before returning preflight `ok`. Preflight remains only an engineering readiness check, not submit authorization, final input approval, or scientific success.
- Selected reuse path: reused the existing Chem Compute router, Gaussian submit-readiness tool, remote Gaussian module/scratch probes, authorization-ticket shape, and lifecycle boundary payloads. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real remote read, no real scheduler submission, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved no-ticket remote Gaussian preflight returned `ok` after only submit-readiness delegation; after implementation the focused remote-environment test and adjacent preflight/submit/lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: Gaussian real-run preflight now performs multiple delegated checks, but lifecycle tests still use per-test monkeypatch setup; repeated work: preflight remote-read blockers now exist for both VASP and Gaussian; reusable automation: a small lifecycle delegation test helper remains justified after this hardening streak; proposed rule/script change: defer helper extraction to avoid mixing refactor with behavior changes; apply now: no.

## TASK-0138 MCP real-run qualification input-evidence gate

- Status: completed after RED/fix validation, adjacent qualification/lifecycle validation, installer sync, installed router smoke, and closeout checks
- Operator: assistant
- Readiness note: after Gaussian preflight environment checks were connected, the next lifecycle gap was that result qualification could be requested without any collected output evidence, parsed result reference, bounded log/path input, or explicit gate input. This batch blocks that empty qualification request before engine gate delegation.
- Summary: the real-run qualification facade now requires result evidence before execute-mode VASP/Gaussian qualification. Empty Gaussian qualification returns a structured `BLOCK` and does not call downstream gates; existing VASP workdir-based qualification still works.
- Selected reuse path: reused the existing Chem Compute router, VASP/Gaussian qualification gates, parse/collect boundary payloads, and lifecycle no-promotion fields. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real remote read, no real scheduler submission, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved empty Gaussian qualification reached the downstream gate path instead of returning a missing-evidence blocker; after implementation the focused no-delegation test and adjacent qualification/lifecycle selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: result lifecycle guards are now repeated across parse, qualify, collect, status, preview, submit, and cancel; repeated work: no-delegation tests still duplicate monkeypatch setup; reusable automation: a shared lifecycle no-delegation helper is justified, but not worth mixing into this behavior change; proposed rule/script change: defer helper extraction to a separate cleanup; apply now: no.

## TASK-0139 MCP real-run execution-record evidence gate

- Status: completed after RED/fix validation, adjacent record/cancel validation, installer sync, installed router smoke, and closeout checks
- Operator: assistant
- Readiness note: after result qualification was guarded against empty evidence, the remaining record-stage gap was that execution recording could write a record with only ticket, run id, command, and status, without scheduler job id, artifact ids, or outcome/return-code evidence. This batch blocks that empty record before writing.
- Summary: the real-run record facade now requires scheduler job id, artifact ids, and outcome/return-code evidence before execute-mode recording. The authorization record tool now preserves job id, job ids, outcome summary, resource usage summary, and qualification status in the written execution record.
- Selected reuse path: reused the existing Chem Compute router, authorization execution-record tool, and lifecycle no-promotion fields. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no real remote read, no real scheduler submission, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved an incomplete execution record was written as `ok`; after implementation the focused no-write test and adjacent record/cancel selector passed. Ruff, MCP compileall, installer sync, installed runtime smoke, repository contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: lifecycle record, qualify, and side-effect blockers still duplicate small evidence-check helpers; repeated work: missing-evidence tests now exist for qualification and record; reusable automation: a small shared lifecycle evidence helper is justified, but not mixed into this behavior fix; proposed rule/script change: defer helper extraction to a separate cleanup; apply now: no.

## TASK-0140 MCP real-run Gaussian plan qualification step

- Status: completed after RED/fix validation and adjacent real-run plan validation
- Operator: assistant
- Readiness note: after execution-record evidence was hardened, the remaining plan-stage gap was that the Gaussian real-run operator plan went from parsing directly to execution recording. That could make Gaussian normal termination or parser success look like the lifecycle endpoint unless the plan explicitly listed result qualification.
- Summary: the Gaussian real-run plan now includes a result-qualification step after parsing and before execution recording. The step points to the existing Gaussian gate surface and states that normal termination/parser success are separate from scientific gate status.
- Selected reuse path: reused the existing Chem Compute router plan, Gaussian gate surface, and lifecycle no-promotion boundary fields. `ChemCompute_MCP_Optimization_Analysis.md` and the real-compute runbook skills were used as behavior references only. No external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no authorization-store replacement, no SSH/SLURM/VASP/Gaussian execution in tests, no remote read, no scheduler submission, no artifact transfer, no evidence packet construction, no claim release, no scientific acceptance, and no capability promotion.
- Validation: RED focused test proved the Gaussian plan lacked `result_qualification`; after implementation the focused Gaussian plan test and adjacent real-run plan selector passed. Closeout checks are recorded in TEST_EVIDENCE.
- Process delta: slow point: plan tests still start MCP subprocesses and take tens of seconds; repeated work: plan assertions for VASP and Gaussian now share lifecycle-order checks; reusable automation: not enough duplication to justify a helper now; proposed rule/script change: none; apply now: no.

## TASK-0141 MCP Gaussian real remote smoke closure batch

- Status: completed after authorized MCP Gaussian smoke, retry repair, collect/parse/qualify/record evidence, focused validation, installer sync, installed runtime smoke, and closeout checks.
- Operator: assistant.
- Readiness note: this was an `L3_real_compute_or_infra` milestone batch. The dependency gate passed for using existing MCP router/domain tools, authorization tickets, Gaussian renderer/parser/gate, and remote transfer/cluster surfaces. The task remained manual reproduction/operator smoke only and did not depend on product artifact stores, final input approval, claim release, or capability promotion.
- Summary: the batch closed a minimal Gaussian MCP real remote lifecycle. The first authorized job `41241` failed with Gaussian `End of file in ZSymb`, exposing that rendered Gaussian inputs ended with only one newline after the geometry section. The renderer now terminates inputs with a blank line, and retry job `41242` reached scheduler completion, bounded log preview, artifact collection, text-summary parsing, single-point qualification, authorization execution recording, and compute-run registry recording through MCP tools.
- Real compute evidence: authorization ticket `examples/compute_authorizations/auth.mcp-gaussian-h2-sp-20260709.yaml`; failed job `41241` collected under `runs/TASK-0141/mcp_gaussian_h2_sp_20260709/collected_41241`; retry job `41242` `sacct` reported `COMPLETED ExitCode=0:0 Elapsed=00:00:06 NodeList=cn2`; collected manifest `runs/TASK-0141/mcp_gaussian_h2_sp_20260709/collected_41242/gaussian_collect_manifest.json`; parser returned `normal_termination=true` and `last_scf_energy_hartree=-1.11675930751`; qualification returned `PASS` with `publication_ready=false` and `can_promote_to_success=false`; execution record was written to `examples/compute_authorizations/auth.mcp-gaussian-h2-sp-20260709.execution.jsonl` and `docs/execution/COMPUTE_RUN_REGISTRY.md`.
- MCP acceptance gaps:
  - `{"engine":"gaussian","stage":"preflight","missing_tool_or_gate":"gaussian_submit_ready_task/chem_compute_real_run_preflight work_root readiness","required_behavior":"Support MCP-generated staged Gaussian bundle readiness from work_root or staged bundle manifest instead of requiring only the legacy manifest path flow.","candidate_test":"test_gaussian_real_run_preflight_accepts_staged_bundle_work_root","blocked_reason":"Current run used direct gate chain and recorded the gap rather than changing preflight semantics mid-smoke."}`
  - `{"engine":"gaussian","stage":"preview","missing_tool_or_gate":"chem_compute_real_run_preview execute schema authorization_ticket_path","required_behavior":"Expose authorization_ticket_path/authorization_ticket in the live tool schema and propagate it to bounded remote log preview.","candidate_test":"test_gaussian_real_run_preview_execute_accepts_authorization_ticket_path","blocked_reason":"Current thread schema rejected authorization_ticket_path even though source supports it; domain MCP tail tool was used for MCP-only evidence."}`
  - `{"engine":"gaussian","stage":"qualify","missing_tool_or_gate":"chem_compute_real_run_qualify evidence-ref schema","required_behavior":"Expose collected_manifest_ref and parsed_result_ref as accepted execute-mode qualification evidence fields in the live tool schema.","candidate_test":"test_gaussian_real_run_qualify_accepts_collected_and_parsed_refs","blocked_reason":"Current thread schema rejected top-level evidence refs; gate_arguments.path was used against the collected log."}`
- Selected reuse path: reused existing Chem Compute MCP router/domain tools, Gaussian renderer/parser/gates, authorization tickets, remote-cluster/remote-transfer tools, and authorization execution-record writer. HPC-Skills, AtomisticSkill, and dft-autopilot-mcp were treated as behavior/workflow references only; no external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no VASP closure, no persistent artifact store, no final input approval, no product evidence packet, no StateCenter/TaskCenter write, no cleanup/delete/cancel, no claim release, no scientific acceptance, no publication readiness, and no capability promotion.
- Validation: focused stage authorization and renderer tests, adjacent remote stage/collect tests, real MCP Gaussian job/status/tail/collect/parse/qualify/record evidence, Ruff, compileall, installer sync, installed runtime smoke, repo contracts, task context, and diff check are recorded in TEST_EVIDENCE.
- Process delta: slow point: live thread schemas can lag source/installed runtime, which forced domain-tool fallback for preview and schema-narrow qualification; repeated work: installed runtime smoke is valuable but should stay batched at closeout; reusable automation: a small schema-drift smoke that compares installed source schemas against currently exposed tool schemas would catch this faster; proposed rule/script change: keep the user's rule to batch installer sync and add schema-drift smoke in a future MCP tooling task; apply now: no.

## TASK-0142 MCP VASP real remote smoke closure batch

- Status: completed after authorized MCP VASP smoke, stage/submit/status/collect/parse/basic-qualification/record evidence, focused gate validation, installer sync, and installed runtime preflight smoke.
- Operator: assistant.
- Readiness note: this was an `L3_real_compute_or_infra` milestone batch. The dependency gate passed for existing MCP structure/VASP input gates, WSL registered `vaspkit` for POTCAR generation, authorization tickets, remote-transfer/remote-cluster tools, and VASP parser/acceptance checks. The run remained manual reproduction/operator smoke only and did not depend on product artifact stores, final input approval, claim release, or capability promotion.
- Summary: the batch closed a minimal VASP MCP real remote lifecycle using a two-atom Si `relax` smoke instead of a standalone `static` to avoid fabricating a static parent. Source-generated `POSCAR` and WSL `vaspkit`-generated `POTCAR` were reused; MCP rebuilt the relax input bundle, checked parameter reasons, staged the bundle, submitted job `41249`, monitored scheduler and VASP progress, collected outputs to B-drive work storage, parsed outputs, ran basic VASP acceptance, and wrote an authorization execution record plus compute-run registry row.
- Real compute evidence: authorization ticket `examples/compute_authorizations/auth.mcp-vasp-si-relax-smoke-20260709.yaml`; job `41249` `sacct` reported `COMPLETED ExitCode=0:0 NodeList=cn5`; remote progress saw `OUTCAR`, `OSZICAR`, `CONTCAR`, and `vasprun.xml`; collected artifacts are under `B:\Chem_Compute\work\TASK-0142\mcp_vasp_si_relax_20260709\collected_41249`; `OSZICAR` parsed one ionic step with final free energy `6.1646055`; `OUTCAR` parsed as completed with required accuracy reached; `vasp_acceptance_check` returned `accepted` and `converged`; execution record was written to `examples/compute_authorizations/auth.mcp-vasp-si-relax-smoke-20260709.execution.jsonl` and `docs/execution/COMPUTE_RUN_REGISTRY.md`.
- MCP acceptance gaps:
  - `{"engine":"vasp","stage":"authorization","missing_tool_or_gate":"validate_remote_authorization/validate_vasp_submit_authorization semantic ticket scope","required_behavior":"Check target, allowed command templates, path scope, resource budget, walltime, and artifact scope instead of only ticket presence/expiry before remote writes and scheduler submission.","candidate_test":"test_vasp_remote_side_effect_authorization_checks_ticket_scope","blocked_reason":"Current smoke stayed within the written ticket but the validator still needs semantic hardening."}`
  - `{"engine":"vasp","stage":"qualify","missing_tool_or_gate":"operator-smoke result qualification refs bridge","required_behavior":"Turn parser/basic acceptance evidence into explicit non-promotable convergence/result refs for manual reproduction smoke, or expose a documented operator-smoke family qualification path without requiring product evidence-packet refs.","candidate_test":"test_vasp_acceptance_by_family_accepts_operator_smoke_refs_without_promotion","blocked_reason":"Current `vasp_acceptance_by_family` correctly rejected missing product-level refs; `vasp_acceptance_check` provided operator smoke qualification evidence only."}`
  - `{"engine":"vasp","stage":"runtime","missing_tool_or_gate":"live Codex MCP schema freshness check","required_behavior":"Detect when the live thread schema is stale relative to installed runtime before any remote side effect and force installed wrapper authority.","candidate_test":"test_installed_runtime_schema_newer_than_live_thread_blocks_live_side_effects","blocked_reason":"A stale live MCP process earlier wrote a no-ticket probe path; installed cold-start wrapper was used for all subsequent remote side effects."}`
- Selected reuse path: reused existing Chem Compute MCP router/domain tools, structure package handoffs, VASP input-bundle/parameter-reason/safe-submit gates, WSL registered `vaspkit`, authorization tickets, remote-cluster/remote-transfer tools, and authorization execution-record writer. HPC-Skills, AtomisticSkill, and dft-autopilot-mcp were treated as behavior/workflow references only; no external code was copied, no dependency was added, and no legacy package was imported.
- Scope boundary: no persistent artifact store, no final input approval, no product evidence packet, no StateCenter/TaskCenter write, no cleanup/delete/cancel, no claim release, no scientific acceptance, no publication readiness, and no capability promotion.
- Validation: focused remote stage/collect authorization and VASP input/submit gate tests, installed runtime no-ticket preflight smoke, real MCP VASP job/status/collect/parse/basic-qualification/record evidence, installer sync, and closeout checks are recorded in TEST_EVIDENCE.
- Process delta: slow point: ad hoc JSON-RPC wrapper scripts are verbose and easy to make field-extraction mistakes; repeated work: installed cold-start wrapper calls are now the reliable path for real remote side effects when live schemas may lag; reusable automation: a small checked-in MCP stdio helper could reduce quoting and monitoring mistakes; proposed rule/script change: defer helper creation to a future MCP tooling task to avoid adding framework scope during real-smoke closeout; apply now: no.

## TASK-0143 MCP remote authorization semantic ticket scope hardening

- Status: completed after RED/GREEN semantic authorization tests, adjacent remote/VASP focused validation, Ruff, and MCP compileall.
- Operator: assistant.
- Readiness note: this was a local fixture/MCP hardening slice, not a real-compute batch. The dependency gate passed for existing Chem Compute MCP router/domain tools, file-backed authorization ticket YAML, existing PyYAML parsing, and current VASP remote stage/collect/submit authorization hooks. The task did not depend on product authorization stores, OPA/Casbin/Cedar, artifact stores, real SSH/SLURM, final input approval, claim release, or capability promotion.
- Summary: the slice replaced file-presence-only ticket acceptance in selected remote/VASP paths with shared semantic file-ticket validation. File-backed tickets are now checked for expiry, target match, command/action match, requested path scope, resource and walltime limits, expected artifact scope, and stop condition before VASP remote stage, VASP artifact collect, or VASP submit paths proceed. Inline authorization token compatibility remains unchanged and is not treated as product authorization proof.
- Implementation detail: `validate_authorization_ticket_scope` now lives in `tools/mcp/servers/authorization.py`; `chem_mcp_server.validate_remote_authorization` calls it for remote stage/collect file tickets; `tools/mcp/servers/vasp.py::validate_vasp_submit_authorization` calls it for submit file tickets and passes requested resources and expected core VASP artifacts.
- Scope boundary: no real compute, no SSH/SCP/SBATCH, no remote mutation in tests, no scheduler job, no cleanup/delete/cancel, no final input approval, no artifact promotion, no evidence packet construction, no scientific acceptance, no publication readiness, and no capability promotion.
- Selected reuse path: reused existing Chem Compute MCP authorization/ticket contracts and existing PyYAML dependency; OPA, Casbin, and Cedar were reviewed as mature policy engines but not adopted because this slice needed narrow local ticket-scope matching rather than a new policy runtime.
- Validation: RED/GREEN tests covered target mismatch, command mismatch, resource/walltime excess, and a positive Windows path-with-spaces ticket scope. Adjacent remote stage/collect and VASP submit selectors passed, and Ruff plus `compileall tools\mcp` passed. Installed runtime was intentionally not resynced after the final path-scope repair per operator preference; future installed-runtime proof should be batched at closeout or before real side effects.
- Process delta: slow point: repeated installed-runtime sync during an active source-edit loop added noise without changing the current running Codex session; repeated work: authorization hardening can consume the mainline if not explicitly bounded; reusable automation: none applied in this slice; proposed rule/script change: batch installed-runtime sync/smoke only at task closeout or before real side effects unless the operator asks for immediate installed proof; apply now: no.

## TASK-0144 MCP Slurm sbatch workdir wrapper repair

- Status: completed after RED/GREEN wrapper tests, focused static checks, and authorized real yzw-cluster wrapper smoke for Gaussian and MD/GROMACS probe scripts.
- Operator: assistant.
- Readiness note: this was an `L1_repair` for a concrete MCP scheduler wrapper bug, not a scientific input change. The dependency gate passed for reusing the existing Chem Compute MCP remote scheduler, remote shell, authorization tickets, and Slurm job-detail parsing. The task did not add a scheduler framework, alter VASP/Gaussian/MD scientific defaults, write product artifacts, release claims, or promote capability maturity.
- Summary: generic `remote_scheduler` now forces `sbatch` to run with a target workdir by preserving existing `--chdir`/`-D` or injecting `--chdir=<workdir>` inferred from `workdir` or the absolute submit script path. It records `job_id`, `workdir`, the submission wrapper strategy, and post-submit `scontrol show job -o` verification for `WorkDir`, `Command`, `StdOut`, and `StdErr`. Generic `remote_run_shell` now blocks bare `sbatch /path/to/submit.sh` and unsafe `cd workdir; sbatch`; only explicit `--chdir`/`-D` or `cd workdir && sbatch` is accepted.
- Failure classification: `remote_job_detail` now marks Slurm jobs whose `Command` points to a submit script under a task directory while `WorkDir` or stdio point elsewhere as `submission_wrapper_failure`. Historical A4 C-Br coarse NEB jobs `41243`, `41244`, and `41245` therefore belong to the submission-wrapper failure category, not VASP/science failure.
- Real node evidence: authorization ticket `examples/compute_authorizations/auth.mcp-scheduler-workdir-wrapper-smoke-20260709.yaml`; Gaussian wrapper probe job `41255` and MD/GROMACS wrapper probe job `41256` were submitted through MCP `remote_scheduler`, and both returned post-submit `scontrol` verification `PASS` with `WorkDir`, `Command`, `StdOut`, and `StdErr` under the intended workdir. Cancellation ticket `examples/compute_authorizations/auth.mcp-scheduler-workdir-wrapper-smoke-cancel-20260709.yaml` then cancelled both probe jobs through MCP `remote_scheduler scancel`; `sacct` reported `CANCELLED by 1000`.
- Scope boundary: the real smoke submitted tiny wrapper/module-probe jobs only. It does not claim Gaussian or MD scientific lifecycle closure, parser success, qualification success, publication readiness, artifact promotion, product evidence packet construction, or scientific acceptance.
- Selected reuse path: reused current Chem Compute MCP authorization, remote scheduler, remote shell, and Slurm parser abstractions. VASP dedicated canonical submit behavior already used `--chdir`; the fix targets the generic scheduler/shell path that other agents used. No external code was copied and no dependency was added.
- Validation: focused wrapper tests covered bare sbatch blocking, unsafe semicolon `cd` blocking, workdir inference and `--chdir` injection, relative submit script verification, and `remote_job_detail` mismatch classification. The dedicated VASP `--chdir` submit-script regression, Ruff, py_compile, real Gaussian/MD wrapper smoke, authorized cancellation, and diff check are recorded in TEST_EVIDENCE. A slower Gaussian adjacent selector was stopped and is not used as evidence because this repair did not change the dedicated Gaussian submit wrapper.
- Process delta: slow point: generic scheduler helpers were easy to use as a low-level escape hatch around engine-specific submit wrappers; repeated work: real-run tasks repeatedly need to prove Slurm `WorkDir` after submission; reusable automation: the post-submit `scontrol` verification is now built into `remote_scheduler` instead of being a manual follow-up; proposed rule/script change: keep future real submit tools on `remote_scheduler` or engine-specific wrappers that expose `workdir`; apply now: yes.

## PLAN-B001 Core state models and authorization foundation

- Status: completed after RED/GREEN missing-slice tests, batch validation, touched Ruff, repository contract verification, and queue completion.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for existing core authoritative state and authorization models, existing lit/ops/knowledge/VASP local slices, and fixture-only downstream preview boundaries. The batch did not perform real compute, remote mutation, dependency adoption, scientific-default changes, claim release, or capability promotion.
- Summary: the batch filled the planned local-only gaps for campaign mission seeding, ML dataset snapshot freezing, Gaussian route preview, and MD backend preview. Campaign reuses core authoritative state models through thin package-owned exports rather than duplicating a state center. ML/Gaussian/MD emit P0 fixture-local metadata objects with explicit no-remote/no-claim/no-final-success boundaries.
- Selected reuse path: reused existing Chem Compute Pydantic/DTO patterns, core state builders, package export conventions, and VASP preview boundary patterns. jobflow, MLflow, DVC, ASE, cclib, atomate2, custodian, MDAnalysis, and OpenMM were considered as OSS references or future adapter candidates only; no external code was copied and no dependency was added.
- Scope boundary: no RunHandle, remote submit receipt, filesystem materialization, network call, scheduler action, durable artifact/evidence store write from production code, Research OS capability promotion, accepted claim, scientific conclusion, publication readiness, or final success was added.
- Validation: RED batch baseline failed on missing `test_mission_service.py`; RED new-slice selector failed on missing package exports for campaign, ML, Gaussian, and MD. GREEN validation passed 12 new-slice tests and then the full PLAN-B001 focused selector passed 62 tests. Touched-file Ruff and repository contracts passed; code-review-graph reported low impact radius. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: PLAN-B001 grouped several missing local-only slices, so initial validation stopped at the first missing file; repeated work: future generated plans may need a preflight missing-file matrix before the first pytest run; reusable automation: `agent_task_queue.py claim` already exposes target/test paths and can be extended later to emit a missing-file checklist; proposed rule/script change: defer queue-check enhancement until repeated in another batch; apply now: no.

## PLAN-B002 Artifact provenance, mission service, source quality, and repair admission

- Status: completed after batch validation, touched Ruff, repository contract verification, queue completion, and final diff check.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B001 state/authorization DTOs and the already implemented local campaign, artifact/provenance, lit source-route, and repair-admission model surfaces. `start_task_context.py` does not resolve batch IDs as task rows, so the batch source of truth remained `AGENT_EXECUTION_PLAN.md/json` and `AGENT_CLAIMED_BATCH.md/json`. The batch did not perform real compute, remote mutation, dependency adoption, scientific-default changes, durable store writes, claim release, or capability promotion.
- Summary: the batch closed the first cross-package local evidence path after the state/authorization foundation. Artifact receipts and provenance events enforce local evidence ceilings; campaign mission seed receipts keep P0 local seed boundaries; source route and quality gate packages reject background-only sources for method/parameter evidence while preserving no-claim boundaries; repair admission, attempt, and reentry records stay fixture-local and reject final or accepted qualification states.
- Selected reuse path: reused existing Chem Compute Pydantic DTO/builders, package exports, source-route quality rules, repair contract boundaries, and core artifact/evidence contract references. jobflow, W3C PROV, DataCite, Crossref/OpenAlex, Open Policy Agent, Casbin, Cedar, custodian, and FireWorks were considered as behavior references or future adapter candidates only; no external code was copied and no dependency was added.
- Scope boundary: no RunHandle, remote submit receipt, network call, scheduler action, object-store/database write, durable artifact store, accepted claim, scientific conclusion, final success, publication readiness, repair mainline merge, or capability promotion was added.
- Validation: the full PLAN-B002 focused selector passed 28 tests. Touched-file Ruff and repository contracts passed. code-review-graph impact radius reported medium risk with 7 local model/service files affecting 4 additional files, mainly core exports/contracts. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: batch IDs are not accepted by `start_task_context.py`, so closeout context has to be interpreted from `AGENT_EXECUTION_PLAN` instead of the task-row gate output; repeated work: future batched execution will keep hitting this mismatch; reusable automation: extend `start_task_context.py` later to accept `PLAN-B###` and summarize claimed batch gates; proposed rule/script change: defer until the mismatch repeats in another batch to avoid expanding this closeout; apply now: no.

## PLAN-B003 Knowledge evidence and claim basics

- Status: completed after batch validation, source-anchor checks, touched Ruff, repository contract verification, queue completion, and final diff check.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B002 artifact/provenance receipt evidence and the existing knowledge evidence/claim DTO surface. `start_task_context.py` again does not resolve batch IDs as task rows, so the batch source of truth remained `AGENT_EXECUTION_PLAN.md/json` and `AGENT_CLAIMED_BATCH.md/json`. The batch did not perform real compute, remote mutation, network calls, dependency adoption, scientific-default changes, durable store writes, external release, claim release, or capability promotion.
- Summary: the batch verified the first knowledge-layer local evidence and draft-claim path. `EvidenceRecordModel` binds fixture/local evidence to artifact and provenance refs with claim eligibility ceilings; `ClaimModel` stays in draft state with a qualification ceiling no higher than internal review support. Forbidden output fields and forbidden imports were checked absent from the target implementation.
- Selected reuse path: reused existing Chem Compute core evidence-level and claim-eligibility enums, Pydantic DTO builders, package exports, and the PLAN-B002 artifact/provenance boundary. The legacy anchor `legacy.ml.knowledge.evidence_paths` was checked as a behavior-reference mapping only; no legacy code was read or copied. No OSS dependency was required or added.
- Scope boundary: no RunHandle, remote submit receipt, accepted claim, scientific conclusion, external release, network call, scheduler action, durable evidence store, source-provider query, final success, publication readiness, or capability promotion was added.
- Validation: the full PLAN-B003 focused selector passed 10 tests. Touched-file Ruff and repository contracts passed. code-review-graph impact radius reported low risk with 2 local knowledge files affecting only the package export file. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: batch closeout repeatedly needs to restate that validated pre-existing code still counts only after queue completion and ledger evidence; repeated work: PLAN-B002 and PLAN-B003 both needed the same batch-ID limitation note for `start_task_context.py`; reusable automation: now the mismatch has repeated, the next process slice can extend `start_task_context.py` to accept `PLAN-B###` after a non-doc capability boundary is closed; proposed rule/script change: defer until the next batch because changing task tooling mid-closeout would touch shared process code; apply now: no.

## PLAN-B004 Research decision chain and taskgraph gate

- Status: completed after batch validation, source-anchor checks, generated queue rebuild, touched Ruff, repository contract verification, queue completion, and final diff check.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B002 local evidence path and PLAN-B003 knowledge draft-claim path. The batch validates an already implemented research-decision chain; `start_task_context.py` still does not resolve batch IDs as task rows, so the batch source of truth remained `AGENT_EXECUTION_PLAN.md/json` and `AGENT_CLAIMED_BATCH.md/json`. The batch did not perform real compute, remote mutation, dependency adoption, scientific-default changes, final input compilation approval, task execution approval, claim release, or capability promotion.
- Summary: the batch verified the required path from mission-derived `ResearchQuestion` through source needs, context package, candidate workflow generation, scoring, selected workflow, method/modeling/parameter decisions, `ResearchDecisionPackage`, campaign spec, and decision-bound workflow graph. The package can approve compilation into a decision-bound graph, but it keeps `execution_approved` and `final_input_compilation_approved` false and forbids direct final domain input or scientific conclusion outputs.
- Selected reuse path: reused existing Chem Compute campaign DTO/builders, lit source-quality gates, core workflow graph contracts, and local Pydantic patterns. Crossref/OpenAlex, pymatgen, ASE, atomate2/jobflow, custodian, OpenMM/GROMACS/LAMMPS, DVC, and MLflow remain behavior or future-adapter references only; no external code was copied and no dependency was added.
- Scope boundary: no final domain input, RunHandle, remote submit receipt, scheduler action, object-store/database write, real compute authorization, accepted claim, scientific conclusion, external release, publication readiness, or capability promotion was added.
- Validation: the full PLAN-B004 focused selector passed 24 tests. `agent_task_queue.py build --write`, touched-file Ruff, repository contracts, and code-review-graph impact radius all passed; code-review-graph reported low risk with campaign exports and VASP preview bridge as affected files. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: validated pre-existing batch code still requires manual source-anchor and ledger closeout work; repeated work: batch-ID context limitation has now appeared in three consecutive batch closeouts; reusable automation: extending `start_task_context.py` for `PLAN-B###` is justified, but PLAN-B005 already targets execution contracts and shared process surfaces; proposed rule/script change: fold batch-aware context support into the next suitable process/tooling boundary instead of this B004 commit; apply now: no.

## PLAN-B005 Execution, gates, state machine, and package contracts

- Status: completed after adding missing core package contracts, focused B005 validation, queue rebuild, touched Ruff, repository contract verification, and queue completion.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B001 state/authorization DTOs, PLAN-B002 local artifact/provenance evidence, PLAN-B003 knowledge evidence ceilings, PLAN-B004 research-decision-to-TaskGraph path, existing StateCenter/TaskCenter/no-op runner gates, and existing CLI dry-run receipts. `start_task_context.py` still does not resolve batch IDs as task rows, so the batch source of truth remained `AGENT_EXECUTION_PLAN.md/json` and `AGENT_CLAIMED_BATCH.md/json`. The batch did not perform real compute, remote mutation, dependency adoption, scientific-default changes, durable store writes, claim release, or capability promotion.
- Summary: the batch filled the missing core execution data package contract surface. `chem_compute_core.contracts` now exposes `ExecutionPackage`, `CollectionPackage`, `EvidencePackage`, `ReportPackage`, `HandoffPackage`, `ReviewPackage`, and `NegativeResultPackage` plus their bounded enum families. The models preserve the design minimum fields for authorization ticket refs, materialized inputs, collection plans, evidence levels, claim ceilings, report qualification, handoff/review decisions, and explicit negative-result claim prohibitions.
- Selected reuse path: reused existing Chem Compute Pydantic DTO patterns, `DomainRef`, artifact roles, evidence levels, claim eligibility ceilings, package export conventions, StateCenter/TaskCenter forbidden-output boundaries, and no-op runner admission tests. Pydantic and JSON Schema concepts were treated as existing dependency/standard schema references only; no external code was copied, no dependency was added, no network provider was called, and no legacy package was imported.
- Scope boundary: no persistent StateCenter/TaskCenter service, queue consumer, runner dispatch, remote submit receipt, run handle issuance, artifact/provenance store write, evidence-ledger write, database/object-store write, final input approval, accepted claim, scientific conclusion, final success, publication readiness, or capability promotion was added.
- Validation: the package-contract focused test passed 6 tests. The full B005 focused selector passed 40 tests. Touched-file Ruff passed. `python tools/agent_task_queue.py build --write` completed, repository contracts verified, `start_task_context.py --task-id PLAN-B005` reported the known batch-ID limitation while confirming design index/code graph/Serena availability, and code-review-graph reported a medium impact radius across core exports/contracts and nearby artifact/model helpers. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: generated batches can point to design fields that exist only in plan anchors, so fixed-text absence scans remain important before closing a batch as "already implemented"; repeated work: batch-ID context limitation has appeared across B002-B005; reusable automation: `start_task_context.py` should accept `PLAN-B###` and summarize claimed batch gates; proposed rule/script change: defer to a dedicated process/tooling batch or an explicit queue item because B005 target files do not include `tools/` and changing shared startup tooling here would mix implementation risks; apply now: no.

## PLAN-B006 Common literature, structure, conversion, and reference-state capabilities

- Status: completed after RED/GREEN common-contract tests, adjacent governance/knowledge regression tests, touched Ruff, queue rebuild, repository contract verification, and queue completion.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B004 research-decision packages, PLAN-B005 execution data package contracts, existing lit source-route/source-quality rules, existing knowledge evidence ceilings, and existing core `DomainRef`/evidence/claim-boundary models. The batch source design files are represented by generated plan anchors rather than materialized design-doc files in this working tree. The batch did not perform real compute, remote mutation, dependency adoption, scientific-default changes, durable store writes, claim release, or capability promotion.
- Summary: the batch filled the common cross-engine contract layer needed before domain preview work. `chem_compute_core.contracts` now exposes `KnowledgeBindingPackage`, `CanonicalStructure`, `CanonicalMolecule`, `ConversionReceipt`, `TopologyReviewPacket`, and `ConsistencyCheck`; `ReferenceState` now carries optional source object, reference value, unit system, condition, and consistency-policy refs. `chem_compute_lit.SourceRoutePackage` keeps its existing fields while also exposing the design fields for route package ID, query context, selected provider, entitlement requirement, quality policy, and output kind.
- Selected reuse path: reused existing Chem Compute Pydantic DTO patterns, `DomainRef`, `GateStatus`, `EvidenceLevel`, `ClaimEligibility`, package export conventions, lit source-route builders, and knowledge evidence ceiling rules. Pydantic remains the existing schema dependency. No external code was copied, no dependency was added, no network provider was called, and no legacy package was imported.
- Scope boundary: no source-provider query, document download, knowledge-index writeback, structure-provider call, coordinate conversion engine, topology inference engine, unit conversion runtime, persistent reference-state store, artifact/evidence store write, final domain input approval, accepted claim, scientific conclusion, final success, publication readiness, or capability promotion was added.
- Validation: the initial RED selector failed during collection on missing `CanonicalMolecule`. The GREEN core/lit focused selector passed 15 tests. Adjacent scientific-governance and knowledge evidence tests passed 10 tests. Touched-file Ruff passed. `python tools/agent_task_queue.py build --write` completed, repository contracts verified, and code-review-graph reported high impact for shared core contract files. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: PLAN-B006 source design bodies were not materialized as files in the repository, so implementation had to rely on generated plan anchors plus already gathered field summaries; repeated work: batch-ID context limitations and generated-anchor-only docs now affect multiple batches; reusable automation: a future queue/context tool should surface design section excerpts or report absent source files before editing; proposed rule/script change: defer to a process/tooling batch because this code batch targets shared contracts, not task tooling; apply now: no.

## PLAN-B007 Domain preview intake for VASP, Gaussian, MD, and ML

- Status: completed after validating the planned local preview/intake selectors, queue rebuild, repository contract verification, and queue completion.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B004 research-decision packages, PLAN-B005 execution contracts, and PLAN-B006 common source/structure/consistency contracts. The batch validated existing domain-local preview surfaces rather than adding new code. It did not perform real compute, remote mutation, dependency adoption, scientific-default changes, final input approval, durable store writes, claim release, or capability promotion.
- Summary: the batch verified fixture-local domain preview/intake behavior across ML dataset freeze, VASP task-family intake, VASP input preview/materialization readiness, Gaussian route preview, and MD backend preview. These surfaces preserve P0/dry-run boundaries, avoid run handles or remote submit receipts, reject ambiguous or incomplete requests, and keep VASP final input materialization blocked pending explicit approval and authorization.
- Selected reuse path: reused existing Chem Compute package-owned preview DTOs/builders, core authorization and materialized-input contracts, and fixture-based tests. No OSS dependency was adopted, no external provider/runtime was invoked, and no legacy package was imported.
- Scope boundary: no final VASP/Gaussian/MD/ML execution path, no filesystem input materialization, no run directory creation, no scheduler submission, no trajectory/result artifact creation, no source-provider call, no production dataset registry write, no artifact/evidence store write, no accepted claim, no scientific conclusion, no final success, publication readiness, or capability promotion was added.
- Validation: the full PLAN-B007 focused selector passed 43 tests. `python tools/agent_task_queue.py build --write` completed and repository contracts verified. `start_task_context.py --task-id PLAN-B007` reported the known batch-ID limitation while confirming design index and graph availability. code-review-graph reported high impact for the domain preview target files, matching the shared downstream surface. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: several planned local preview slices were already implemented by earlier batches, so B007 closeout was mainly evidence consolidation and queue completion; repeated work: generated execution batches can require closing already-green code surfaces; reusable automation: a queue closeout helper could detect all-green validation and draft a concise evidence checklist; proposed rule/script change: defer to a tooling/process batch to avoid mixing it with domain preview closeout; apply now: no.

## PLAN-B014 Legacy and OSS decision map before deep domain extraction

- Status: completed after locking cross-domain source, OSS, and legacy reuse decisions, rebuilding the queue, verifying repository contracts, and completing the batch.
- Operator: assistant.
- Readiness note: this was a governance `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B002 local evidence/source-quality foundations and existing source/OSS/legacy registries. No new legacy source files were inspected, no external provider was called, no dependency was adopted, and no production code was changed.
- Summary: the batch added a Source Registry gate for domain extraction, an OSS decision-map row, and a legacy reuse decision-map row. The decision locks future VASP/Gaussian/MD/ML work to current Chem Compute contracts and registered provider IDs by default, while treating mature OSS packages and user-owned legacy tools as future adapter/behavior-reference candidates that still require package-specific gates before adoption.
- Selected reuse path: reuse current Chem Compute core/package contracts, registered provider metadata, and existing legacy inventory decisions. Future domain tasks may adopt mature scientific libraries only through owner-package adapters after license, maintenance, dependency, test, and boundary checks. Legacy tools may contribute parser/input/recovery/fixture behavior only after classification; old architectures remain rejected.
- Scope boundary: no code implementation, no live provider query, no source download, no dependency installation, no legacy code copy/import, no runner/scheduler/store adoption, no scientific default change, no claim release, no final success, and no capability promotion occurred.
- Validation: `python tools/agent_task_queue.py build --write` completed, repository contracts verified, `git diff --check` passed with line-ending warnings only, and `start_task_context.py --task-id PLAN-B014` reported the known batch-ID limitation while confirming design index and graph availability. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: governance batches rely on generated design anchors whose source bodies are not materialized in this repo; repeated work: the same provider/OSS/legacy boundary language is now repeated across closeouts; reusable automation: a future ledger helper could generate a domain-decision map from SOURCE_REGISTRY and existing reuse ledgers; proposed rule/script change: defer to a tooling/process batch because this closeout intentionally changes only governance registries; apply now: no.

## PLAN-B008 VASP full domain implementation sequence

- Status: completed after adding a fixture-local VASP domain-chain preview, validating the package, rebuilding the queue, verifying repository contracts, and completing the batch.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B004 research-decision refs, PLAN-B005 execution/materialized-input contracts, PLAN-B006 common structure contracts, PLAN-B007 VASP task-family/input-preview/parser surfaces, and PLAN-B014 reuse governance. The allowed action mode was `implementation_allowed` for local no-write VASP package APIs only. No final input, real compute, remote mutation, dependency adoption, scientific-default change, durable store write, claim release, or capability promotion was allowed.
- Summary: `chem_compute_vasp` now exposes a local domain-chain preview across `structure_ops`, `preflight`, `execution_preview`, `parse`, `analyze`, and `recovery`. The chain carries a canonical periodic structure through structure-role preview, blocked local preflight, blocked execution descriptor preview, OSZICAR parser-replay packaging, engineering-only analysis gating, and recovery-review proposals while keeping all side effects disabled.
- Selected reuse path: reused current Chem Compute VASP task-family/input-preview/materialization preflight/parser replay contracts and core `GateResult`, `ParsedResult`, `AnalysisResult`, `RecoveryPlan`, `CanonicalStructure`, and authorization/materialized-input DTOs. `pymatgen`, `ASE`, and `custodian` remain future adapter/dependency candidates for real structure transforms, VASP I/O, and recovery handlers; no dependency was adopted. Existing legacy VASP rows were used as behavior/reference and rejection evidence only; no legacy code was copied or imported.
- Scope boundary: no POSCAR/INCAR/KPOINTS/POTCAR final rendering, no POTCAR selection/content rendering, no filesystem materialization, no run directory creation, no scheduler submission, no runner dispatch, no remote read/write, no artifact/evidence store write, no accepted claim, no scientific conclusion, no final success, publication readiness, or capability promotion was added.
- Validation: the new domain-chain selector first failed on missing APIs, then passed 4 tests. The full VASP package selector passed 29 tests. Touched Ruff passed. `python tools/agent_task_queue.py build --write` completed, repository contracts verified, and code-review-graph reported low impact limited to VASP package surfaces. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: PLAN-B008 is broad enough to tempt final-input or real-compute shortcuts, so the safe implementation window had to be explicitly narrowed to local no-write APIs; repeated work: VASP boundary strings are repeated across modules; reusable automation: a future VASP boundary constants helper could consolidate forbidden outputs and side effects after adjacent domain batches settle; proposed rule/script change: defer because extracting shared constants now would touch existing stable modules unnecessarily; apply now: no.

## PLAN-B009 Gaussian full domain implementation sequence

- Status: completed after adding a fixture-local Gaussian domain-chain preview, validating the package, rebuilding the queue, verifying repository contracts, and completing the batch.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B004 research-decision refs, PLAN-B006 canonical molecule/common contracts, PLAN-B007 Gaussian route-preview surface, existing Gaussian toolkit parser/recovery behavior, and PLAN-B014 reuse governance. The allowed action mode was `implementation_allowed` for local no-write Gaussian package APIs only. No final input materialization, real compute, remote mutation, dependency adoption, scientific-default change, durable store write, claim release, or capability promotion was allowed.
- Summary: `chem_compute_gaussian` now exposes a local domain-chain preview across `molecule_ops`, `input_preview`, `preflight`, `execution_preview`, `parse`, `thermochemistry`, and `recovery`. The chain carries a canonical molecule through charge/spin preview, no-write GJF/input preview, blocked local preflight, blocked execution descriptor preview, Gaussian log parser-replay packaging, engineering-only thermochemistry gating, TS/IRC route keyword preview, and recovery-review proposals while keeping all side effects disabled.
- Selected reuse path: reused current Chem Compute Gaussian route-preview contracts, core `CanonicalMolecule`, `GateResult`, `ParsedResult`, `AnalysisResult`, `RecoveryPlan`, `ArtifactReceipt`, `EvidenceRecord`, and existing Gaussian toolkit parser/recovery behavior. `cclib`, RDKit, and ASE remain future adapter/dependency candidates for real parsing, molecule handling, and input tooling; no dependency was adopted. Existing legacy Gaussian rows were used as behavior/reference and rejection evidence only; no legacy code was copied or imported.
- Scope boundary: no final GJF/com materialization, no geometry write, no filesystem materialization, no run directory creation, no scheduler submission, no runner dispatch, no remote read/write, no artifact/evidence store write, no accepted claim, no thermochemistry or reaction-profile conclusion, no final success, publication readiness, or capability promotion was added.
- Validation: the new domain-chain selector first failed on missing APIs, then passed 3 tests. The route-preview selector first failed on missing `irc` support, then passed 5 tests after adding TS/IRC route keywords. The full Gaussian package selector passed 10 tests. Touched Ruff passed. Queue build completed, repository contracts verified, and code-review-graph reported low impact limited to Gaussian package surfaces. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: PLAN-B009 had to preserve useful existing `toolkit.py` behavior without making that large dictionary API the new primary product surface; repeated work: VASP and Gaussian local-domain chains share similar boundary enforcement language; reusable automation: after MD/ML domain batches settle, a shared internal test helper for no-write/no-submit/no-claim assertions could reduce repeated test code; proposed rule/script change: defer until at least one more domain batch proves the pattern; apply now: no.

## PLAN-B010 MD full domain implementation sequence

- Status: completed after adding a fixture-local MD domain-chain preview, validating the package, rebuilding the queue, verifying repository contracts, and completing the batch.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B004 research-decision refs, PLAN-B006 scientific-system/topology/evidence/common contracts, PLAN-B007 MD backend preview surface, and PLAN-B014 reuse governance. The allowed action mode was `implementation_allowed` for local no-write MD package APIs only. No final protocol approval, real compute, remote mutation, dependency adoption, scientific-default change, durable store write, claim release, or capability promotion was allowed.
- Summary: `chem_compute_md` now exposes a local domain-chain preview across `system_prepare`, `protocol_compile`, `preflight`, `execution_preview`, `trajectory_index`, `analyze`, and `recovery`. The chain carries a `ScientificSystem`, topology review, backend preview, and protocol parameters through system preparation preview, blocked materialization/execution preflight, blocked execution descriptor preview, trajectory metrics parser-replay packaging, engineering-only diffusion analysis gating, and recovery-review proposals while keeping all side effects disabled.
- Selected reuse path: reused current Chem Compute MD backend preview contracts, core `ScientificSystem`, `TopologyReviewPacket`, `GateResult`, `ParsedResult`, `AnalysisResult`, `RecoveryPlan`, `ArtifactReceipt`, `EvidenceRecord`, and package-owned Pydantic DTO patterns. OpenMM, MDAnalysis, MDTraj, GROMACS, and LAMMPS remain future adapter/dependency candidates for real protocol materialization, execution, and trajectory analysis; no dependency was adopted. Existing legacy MD rows were used as behavior/reference and rejection evidence only; no legacy code was copied or imported.
- Scope boundary: no final MD protocol approval, no topology or trajectory materialization, no filesystem write, no run directory creation, no scheduler submission, no runner dispatch, no remote read/write, no artifact/evidence store write, no accepted diffusion or transport-property claim, no scientific conclusion, no final success, publication readiness, dependency adoption, or capability promotion was added.
- Validation: the new domain-chain selector first failed on missing APIs, then passed 3 tests. The full MD package selector passed 7 tests. Touched Ruff passed. Queue build completed, repository contracts verified before and after queue completion, and code-review-graph reported low impact limited to MD package surfaces. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: MD result language can easily overstate short trajectory fixture metrics as diffusion evidence, so tests and DTOs had to keep parser replay separate from statistical readiness; repeated work: VASP, Gaussian, and MD local-domain chains now share no-write/no-submit/no-claim boundary patterns; reusable automation: a small shared assertion helper could reduce repeated forbidden-output checks after the remaining domain batches settle; proposed rule/script change: defer until the next domain batch confirms the common pattern without forcing cross-package refactors; apply now: no.

## PLAN-B011 ML full domain implementation sequence

- Status: completed after adding a fixture-local ML domain-chain preview, validating the package, rebuilding the queue, verifying repository contracts, and completing the batch.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B004 research-decision refs, PLAN-B007 dataset freeze surface, PLAN-B014 reuse governance, and existing Chem Compute core evidence/gate contracts. The allowed action mode was `implementation_allowed` for local no-run ML package APIs only. No training, benchmark execution, external evaluation request, model registry write, dependency adoption, scientific-default change, durable store write, claim release, or capability promotion was allowed.
- Summary: `chem_compute_ml` now exposes a local domain-chain preview across `input_objects`, `training_preview`, `active_learning`, `analyze`, and `recovery`. The chain carries a frozen dataset snapshot, research question, target/feature/split specs, training profile, benchmark fixture, and candidate pool through input-object preview, feature/training/evaluation preview, active-learning ranking bridge, model-prediction evidence record, proposal-only analysis gate, and recovery-review proposals while keeping all training, registry, and external-evaluation side effects disabled.
- Selected reuse path: reused current Chem Compute dataset freeze behavior, core `GateResult`, `EvidenceRecord`, `AnalysisResult`, `RecoveryPlan`, and package-owned Pydantic DTO patterns. scikit-learn, Optuna, Chemprop, DeepChem, MLflow, and DVC remain future adapter/dependency candidates for real training, tuning, registry, and data-versioning tasks; no dependency was adopted. Existing legacy ML rows were used as behavior/reference and rejection evidence only; no legacy code was copied or imported.
- Scope boundary: no real training, benchmark execution, external evaluation request or collection, model registry write, production model registration, network call, scheduler submission, runner dispatch, artifact/evidence store write, accepted model or scientific claim, final success, publication readiness, dependency adoption, or capability promotion was added.
- Validation: the new domain-chain selector first failed on missing APIs, then passed 3 tests. The full ML package selector passed 7 tests. Touched Ruff passed. Queue build completed, repository contracts verified before and after queue completion, and code-review-graph reported low impact limited to ML package surfaces. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: ML fixture rankings are easy to overstate as benchmark success or model readiness, so the implementation had to distinguish input/training previews, model-prediction evidence, and accepted claims; repeated work: VASP, Gaussian, MD, and ML domain chains now share no-side-effect boundary patterns; reusable automation: shared test helpers for forbidden outputs and qualification ceilings would reduce repeated test setup after the remaining batches settle; proposed rule/script change: defer to avoid cross-package refactors inside the ML batch; apply now: no.

## PLAN-B012 interfaces, projection, and report wording surface

- Status: completed after adding a local read-only projection/report surface, validating CLI and ops packages, rebuilding the queue, verifying repository contracts, and completing the batch.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B005 execution/report/negative-result contracts, PLAN-B007 domain-preview evidence, PLAN-B014 reuse governance, existing campaign dry-run receipt payloads, and current CLI/ops package boundaries. The allowed action mode was `implementation_allowed` for local read-only projection/report JSON only. No Web/API server runtime, authoritative state write, event queue, runner dispatch, scheduler submission, durable store write, dependency adoption, scientific-default change, claim release, external report publication, or capability promotion was allowed.
- Summary: `chem_compute_ops` now builds an ops-owned projection surface from an existing campaign dry-run receipt, and `chem-compute ops projection` prints that surface as JSON. The payload contains MissionProjection, NodeProjection, ReportProjection, API endpoint-shape, result-wording guardrails, negative-result wording template, authoritative refs, optional module statuses, and qualification ceilings.
- Selected reuse path: reused current Chem Compute dry-run receipt payloads, knowledge projection refs, Typer CLI style, and local dict/Pydantic DTO serialization conventions. Typer, Pydantic, and FastAPI/OpenAPI were checked as OSS/reference options; no new dependency, API server, or third-party runtime object was adopted. Existing legacy dashboard/report rows and design anchors were used as behavior/reference and rejection evidence only; no legacy code was copied or imported.
- Scope boundary: no persistent projection service, no Web/API endpoint implementation, no UI state machine, no authoritative state mutation, no runner or scheduler side effect, no artifact/evidence persistence, no accepted claim, no external release packet, no scientific conclusion, no dependency adoption, and no capability promotion was added.
- Validation: the new CLI projection test first failed on missing `ops` command, then passed. The full CLI package selector passed 13 tests, the full ops package selector passed 14 tests, and touched Ruff passed. Queue build completed, repository contracts verified before and after queue completion, and diff check completed with only known line-ending warnings in execution ledgers. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: this slice needed several ledger updates because projection/report output changes user-facing contract language; repeated work: dry-run receipt surfaces repeatedly need forbidden-wording and no-side-effect assertions; reusable automation: a shared projection/wording assertion helper could reduce future Web/API tests once PLAN-B015 fixture packs exist; proposed rule/script change: defer until the fixture-example batch proves the helper shape; apply now: no.

## PLAN-B013 storage, event replay, lifecycle, and long-running operations

- Status: completed after adding local lifecycle event and replay planning contracts, validating the affected package surfaces, rebuilding the queue, verifying repository contracts, and completing the batch.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B005 execution package contracts, PLAN-B012 projection/report boundaries, existing core authorization side-effect levels, current Chem Compute Pydantic/export patterns, and PLAN-B014 reuse governance. The allowed action mode was `implementation_allowed` for P0 local contract builders only. No metadata database, object store, vector index, event bus, queue consumer, runner dispatch, remote mutation, dependency adoption, scientific-default change, claim release, final success, or capability promotion was allowed.
- Summary: `chem_compute_core` now exposes lifecycle event and storage placement builders that preserve authoritative refs, artifact receipt refs, idempotency keys, future storage planes, and no-write boundaries. `chem_compute_ops` now exposes a projection-rebuild-only event replay planner that deduplicates events by idempotency key, blocks unrequested topics, carries authoritative/artifact refs, and emits only a future projection-consumer action without replaying side effects.
- Selected reuse path: reused current Chem Compute core/ops DTO patterns, side-effect levels, and projection boundaries. Temporal, AiiDA, NATS JetStream, PostgreSQL, MinIO/S3, and Qdrant were checked as official/OSS behavior references and future adapter candidates; no dependency or infrastructure service was adopted. Existing legacy state/replay/storage/dashboard rows and design anchors were used as behavior/reference and rejection evidence only; no legacy code was copied or imported.
- Scope boundary: no persistent StateCenter/TaskCenter service, no PostgreSQL/object-store/vector-store/cache/UI write, no event-bus publish, no queue consumer, no projection truth update, no runner or scheduler side effect, no remote read/write, no artifact/evidence persistence, no accepted claim, no scientific conclusion, no final success, dependency adoption, or capability promotion was added.
- Validation: the new lifecycle and replay tests first failed because the lifecycle event module was missing, then passed with 3 core tests and 2 ops tests. The full ops package selector passed 16 tests, and touched Ruff passed after mechanical import/`__all__` sorting. An optional full core package selector was stopped after slow progress and is not counted as pass evidence. Queue build completed, repository contracts verified before and after queue completion, and code-review-graph reported high impact because package exports changed. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: broad core package tests are still too slow for this batch style and can outlive useful feedback, while targeted selectors and repository contracts gave the needed evidence; repeated work: lifecycle/replay/storage boundary language now appears across ledgers and tests; reusable automation: a future focused selector manifest for each `PLAN-B###` batch could avoid accidentally starting oversized package tests; proposed rule/script change: defer to a queue/tooling batch so this capability slice stays limited to lifecycle/replay contracts; apply now: no.

## PLAN-B015 fixtures, examples, payload libraries, and acceptance packs

- Status: completed after adding a cross-package fixture payload index, validating payload coverage and owner contract selectors, rebuilding the queue, verifying repository contracts, and completing the batch.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B008 through PLAN-B012 owner contracts, existing root fixtures, and PLAN-B014 reuse governance. The allowed action mode was `implementation_allowed` for fixture/index metadata and tests only. No production code change, provider call, external dataset download, durable store write, dependency adoption, scientific-default change, claim release, final success, or capability promotion was allowed.
- Summary: `fixtures/payload_library_index.json` now indexes every root fixture payload with owner package, payload kind, contract refs, validation command, authoritative refs, side-effect level, and qualification ceiling. `packages/chem_compute_core/tests/test_payload_library_index.py` verifies the index covers all root fixtures, parses JSON/CSV payloads, keeps P0/no-success/no-claim boundaries, and ties indexed entries to the acceptance-pack validation commands.
- Selected reuse path: reused existing repo fixtures and owner contract tests. No external fixture framework, schema registry, DVC/data-versioning dependency, provider client, or legacy manifest architecture was adopted. Existing legacy/example decisions were used as behavior/reference and rejection evidence only; no legacy code was copied or imported.
- Scope boundary: no production model ownership, no schema registry, no fixture generation engine, no provider download, no artifact/evidence store write, no event bus, no runner dispatch, no final input approval, no accepted claim, no scientific conclusion, no final success, dependency adoption, or capability promotion was added.
- Validation: the payload-library index test passed 3 tests. The combined owner contract selector passed 78 tests. Touched Ruff passed after a mechanical import ordering fix. Queue build completed, repository contracts verified before and after queue completion, and code-review-graph reported low impact with no production nodes affected. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: B015's source design files are generated/indexed but not physically present in this checkout, so fixture scope had to be inferred from execution-plan anchors and existing owner tests; repeated work: owner validation command lists are duplicated between the plan and the fixture index; reusable automation: future queue tooling could emit a machine-readable validation-command pack for each batch; proposed rule/script change: defer to a queue/tooling batch, because adding generator logic during a fixture metadata slice would broaden scope; apply now: no.

## PLAN-B016 audit reconciliation and maintenance

- Status: completed after adding a tested audit reconciliation record, validating coverage against `AGENT_EXECUTION_PLAN.json`, rebuilding the queue, verifying repository contracts, and completing the batch.
- Operator: assistant.
- Readiness note: this was an `L2_capability_slice` maintenance batch from `docs/execution/AGENT_EXECUTION_PLAN.md/json`. The dependency gate passed for PLAN-B001 state/authorization seeds, PLAN-B014 reuse governance, completed PLAN-B008 through PLAN-B015 owner evidence, and generated PLAN-B016 raw-audit source anchors. The allowed action mode was `maintenance_reconciliation_allowed` for documentation/test metadata only. No production code change, live environment refresh, provider call, dependency adoption, legacy source inspection, real compute, public contract change, scientific-default change, claim release, final success, or capability promotion was allowed.
- Summary: `docs/execution/AUDIT_RECONCILIATION.md` now records every PLAN-B016 raw audit source anchor, including all `indexed_missing` JSON/TXT inventory entries, as historical audit input and implementation-context evidence rather than current runtime truth. `packages/chem_compute_core/tests/test_audit_reconciliation.py` mechanically checks that all missing-index anchors from the execution plan are covered and that no-refresh/no-run/no-promotion boundaries remain explicit.
- Selected reuse path: reused generated execution-plan anchors, completed batch evidence, and current Chem Compute owner contract tests. No external audit framework, dependency scanner, provider client, live inventory runner, or legacy inventory architecture was adopted. Existing legacy/reuse rows were used as behavior/reference and rejection evidence only; no legacy source file was inspected or copied.
- Scope boundary: no production code change, no dependency installation, no provider call, no live source download, no current environment proof, no SSH/SLURM, no remote mutation, no database/object-store write, no public contract change, no scientific default change, no accepted claim, no final success, and no capability promotion was added.
- Validation: the new audit reconciliation selector passed 2 tests. The combined PLAN-B016 owner contract selector passed 66 tests. Touched Ruff passed after a mechanical import ordering fix. Queue build completed, repository contracts verified before and after queue completion, and code-review-graph reported low impact with no production nodes affected. Evidence is recorded in TEST_EVIDENCE.
- Process delta: slow point: B016 had many raw audit anchors where generated plan coverage is available but most JSON/TXT source bodies are intentionally stale snapshots; repeated work: maintenance batches repeatedly need wording that separates historical audit input from runtime proof; reusable automation: future queue tooling could emit an indexed-missing reconciliation table from the execution plan; proposed rule/script change: defer because this batch is the final planned maintenance closeout and generator work would be broader than the reconciliation objective; apply now: no.

## SYS-P001 reality audit and production gap ledger

- Status: completed after classifying every completed `PLAN-B001` through `PLAN-B016` ledger row by evidence maturity, creating the production gap ledger, adding a false-completion guard, validating repository contracts, and releasing the first production implementation windows.
- Operator: codex.
- Readiness note: this was a system-completion governance package from `docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.md/json`. The package had no hard gate, performed no real compute, changed no scientific defaults, adopted no dependency, and promoted no capability. It intentionally treats `AGENT_EXECUTION_PLAN` as a design coverage index, not as production completion evidence.
- Summary: the audit shows that historical `PLAN-B###` work provides local contracts, previews, fixture evidence, and selected no-side-effect local implementations. None of those rows proves production runner execution, durable stores, real queue/remote operation, claim release, or capability promotion. The resulting gap ledger maps those missing production behaviors to the next `SYS-P###` / `SYS-T####` work.
- Source anchors: `01_总系统/01_总系统主骨架.md:15`; `08_实施规格/07_ACCEPTANCE_TEST_MATRIX.yaml`; `07_附录/18_典型端到端场景详链.md:5`.

### PLAN-B evidence maturity inventory

| PLAN batch | Maturity classification | Evidence link | Classification basis | Production completion boundary |
|---|---|---|---|---|
| PLAN-B001 | local implementation | `TEST-0589`; `INIT-0189` | Local core/campaign/ML/Gaussian/MD model and preview slices passed focused tests. | No durable store, real compute, claim release, final success, or capability promotion. |
| PLAN-B002 | local implementation | `TEST-0590`; `INIT-0190` | Local artifact/provenance, source-quality, mission seed, and repair admission path passed focused tests. | No durable artifact store, object/database write, repair mainline merge, final success, or promotion. |
| PLAN-B003 | local implementation | `TEST-0591`; `INIT-0191` | Knowledge evidence and draft-claim DTO path passed local evidence tests. | Draft-only claims; no durable evidence store, source-provider query, accepted claim, release, or promotion. |
| PLAN-B004 | local implementation | `TEST-0592`; `INIT-0192` | Research decision package and decision-bound graph path passed campaign tests. | Execution approval and final input approval remain false; no real execution, claim release, or promotion. |
| PLAN-B005 | contract | `TEST-0593`; `INIT-0193` | Core execution, collection, evidence, report, handoff, review, and negative-result DTO contracts passed contract tests. | No persistent state service, runner dispatch, store write, final input approval, accepted claim, or promotion. |
| PLAN-B006 | contract | `TEST-0594`; `INIT-0194` | Common knowledge binding, canonical object, conversion, topology, consistency, and source-route contracts passed focused tests. | No real provider query, conversion engine, persistent reference-state store, final domain input approval, or promotion. |
| PLAN-B007 | preview | `TEST-0597`; `INIT-0195` | Existing VASP/Gaussian/MD/ML local preview and intake surfaces passed planned selectors. | No final input materialization, run directory, scheduler submission, artifact store write, final success, or promotion. |
| PLAN-B008 | preview | `TEST-0599`; `INIT-0197` | VASP fixture-local domain-chain preview passed package tests. | No final VASP input, POTCAR selection/content, filesystem materialization, scheduler submit, claim release, or promotion. |
| PLAN-B009 | preview | `TEST-0600`; `INIT-0198` | Gaussian fixture-local domain-chain preview passed package and route tests. | No final Gaussian input materialization, scheduler submit, thermochemistry claim release, final success, or promotion. |
| PLAN-B010 | preview | `TEST-0601`; `INIT-0199` | MD fixture-local domain-chain preview passed package tests. | No final MD protocol approval, topology or trajectory materialization, runner dispatch, accepted diffusion claim, or promotion. |
| PLAN-B011 | preview | `TEST-0602`; `INIT-0200` | ML fixture-local domain-chain preview passed package tests. | No training run, benchmark execution, external evaluation, model registry write, accepted claim, or promotion. |
| PLAN-B012 | preview | `TEST-0603`; `INIT-0201` | Read-only ops projection and CLI report wording surface passed CLI/ops tests. | No Web/API runtime, authoritative state mutation, durable store write, external release, final success, or promotion. |
| PLAN-B013 | contract | `TEST-0604`; `INIT-0202` | Local lifecycle event, storage placement, and replay planning contracts passed focused tests. | No database/object/vector/message-bus write, queue publish, runner dispatch, durable store write, or promotion. |
| PLAN-B014 | contract | `TEST-0598`; `INIT-0196` | Source, OSS, and legacy reuse governance decisions passed repository contract checks. | No provider call, dependency adoption, legacy import/copy, runner/store adoption, real compute, or promotion. |
| PLAN-B015 | fixture | `TEST-0605`; `INIT-0203` | Fixture payload library index and owner contract selectors passed. | Fixture metadata only; no production code, provider call, durable store write, final success, or promotion. |
| PLAN-B016 | fixture | `TEST-0606`; `INIT-0204` | Historical audit reconciliation record and owner contract selector passed. | Maintenance-only reconciliation; no current environment proof, public contract change, final success, or promotion. |

## SYS-T0005 current model coverage audit

- Status: completed after adding a private, non-exported core model coverage audit and a focused contract test that fixes the current implemented, partial, and missing model-field inventory.
- Operator: codex.
- Readiness note: this is the first `SYS-P002` system-completion task from `docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.md/json`. The task has no hard gate and is limited to auditing current model coverage. It intentionally does not implement `SYS-T0006` schema version registry work because that next task crosses a public-contract hard gate.
- Summary: `chem_compute_core._model_coverage_audit` maps Mission, Campaign, TaskGraph, TaskNode, ExecutionAttempt, Artifact, EvidencePackage, and ResultPackage against the field dictionary, legal reference matrix, and minimum template anchors. Mission, Campaign, TaskGraph, and EvidencePackage are recorded as implemented; TaskNode, ExecutionAttempt, and Artifact are partial; ResultPackage remains missing as an authoritative model. The audit is not exported from `chem_compute_core.__all__`.
- Source anchors: `01_总系统/04_核心对象字段字典.md:14`; `01_总系统/06_核心对象合法引用关系矩阵.md:13`; `07_附录/16_核心对象最小字段模板.md:3`.
- Scope boundary: no existing DTO fields changed, no package public export changed, no schema version registry, no reference validator, no serialization contract, no real compute, no remote mutation, no dependency adoption, no scientific-default change, no durable store write, no claim release, no final success, and no capability promotion.
- Validation: `TEST-0608` records the RED missing-audit-module failure, the GREEN 11-test core contract selector, touched Ruff, private module py_compile, structured queue checks, text checks, repository contracts, and diff check.

## SYS-T0006 shared DTO schema version registry

- Status: completed after adding a public core contract registry for shared DTO schema versions and focused tests for current-version acceptance plus unknown-schema/version rejection.
- Operator: codex.
- Readiness note: this was split from `SYS-T0005` because it crosses the `public_contract_change` hard gate. The task changes `chem_compute_core.contracts` only, uses existing Pydantic contract patterns, adopts no dependency, and performs no real side effects.
- Summary: `contracts.py` now exposes `SchemaCompatibility`, `SchemaVersionRegistration`, `registered_schema_versions`, and `validate_registered_schema_version`. Execution, collection, evidence, report, handoff, review, and negative-result package schemas are registered at current version `v1`; `v0` migration placeholders are recorded as non-executing metadata; unknown schema IDs and unsupported versions raise `ValueError`.
- Source anchors: `01_总系统/04_核心对象字段字典.md:14`; `01_总系统/06_核心对象合法引用关系矩阵.md:13`; `07_附录/16_核心对象最小字段模板.md:3`.
- Reuse decision: reused current Chem Compute/Pydantic DTO patterns. JSON Schema remains a future export/reference candidate, but this task adds no schema engine, no dependency, and no generated schema files.
- Scope boundary: no package root export change, no automatic migration execution, no projection-safe serialization contract, no reference graph validator, no real compute, no remote mutation, no durable registry/store write, no claim release, no final success, and no capability promotion.
- Validation: `TEST-0609` records the RED missing-registry failure, the GREEN 12-test core contract selector, touched Ruff, contracts py_compile, structured queue checks, text checks, repository contracts, and diff check.

## SYS-T0007 authoritative reference graph validator

- Status: completed after adding an in-memory core contract validator for legal authoritative references, declared object refs, orphan refs, and directed cycles.
- Operator: codex.
- Readiness note: this is the third `SYS-P002` task and has no hard gate. It depends only on `SYS-T0006`, keeps the implementation inside `chem_compute_core.contracts`, and adds no dependency or persistent state behavior.
- Summary: `contracts.py` now exposes `AuthoritativeReference` and `AuthoritativeReferenceGraph`. The graph validator enforces the core object legal-reference matrix for Mission, Campaign, TaskGraph, Node/TaskNode, ExecutionAttempt, Artifact, EvidenceRecord/EvidencePackage, Claim, and RepairAttempt families; invalid object type pairs, orphan sources/targets, duplicate object refs, and directed cycles fail with actionable messages. Valid graphs round-trip through Pydantic validation.
- Source anchors: `01_总系统/04_核心对象字段字典.md:14`; `01_总系统/06_核心对象合法引用关系矩阵.md:13`; `07_附录/16_核心对象最小字段模板.md:3`.
- Reuse decision: reused existing `DomainRef` and Pydantic model validators. NetworkX or graph databases remain future candidates for graph analytics or persistence, but are not adopted for this deterministic contract check.
- Scope boundary: no persistent graph store, no authoritative state write, no automatic ref inference, no projection-safe serialization contract, no real compute, no remote mutation, no dependency adoption, no claim release, no final success, and no capability promotion.
- Validation: `TEST-0610` records the RED missing-reference-graph failure, the GREEN 13-test core contract selector, touched Ruff, contracts py_compile, structured queue checks, text checks, repository contracts, and diff check.

## SYS-T0008 projection-safe serialization and SYS-P002 closeout

- Status: completed after adding projection-safe serialization for registered shared DTOs and closing the `SYS-P002` authoritative model/schema package.
- Operator: codex.
- Readiness note: this task crossed the `public_contract_change` hard gate and was handled as its own scoped commit. It depends only on `SYS-T0007`, keeps the implementation in `chem_compute_core.contracts`, and adopts no serializer dependency.
- Summary: `contracts.py` now exposes `PROJECTION_SAFE_PAYLOAD_SCHEMA_VERSION` and `projection_safe_dump`. The helper validates schema ID/version through the core schema registry, emits a stable JSON-safe envelope, defaults to contract schema version `v1`, and lets callers explicitly hide fields not meant for CLI/API/report projection. Completing this task closes `SYS-T0005` through `SYS-T0008`; `GAP-001` is closed by `INIT-0209`.
- Source anchors: `01_总系统/04_核心对象字段字典.md:14`; `01_总系统/06_核心对象合法引用关系矩阵.md:13`; `07_附录/16_核心对象最小字段模板.md:3`.
- Reuse decision: reused existing Pydantic `model_dump(mode="json")` behavior and the new core schema registry. No marshmallow/dataclasses-json/JSON Schema engine or projection store was adopted.
- Scope boundary: no package root export change, no schema migration execution, no persistent projection store, no report semantics approval, no real compute, no remote mutation, no dependency adoption, no claim release, no final success, and no capability promotion.
- Validation: `TEST-0611` records the RED missing-projection API failure, the GREEN 14-test core contract selector, touched Ruff, contracts py_compile, structured queue/plan checks, text checks, repository contracts, and diff check.
- Process delta: slow point: repeated manual queue/ledger edits remain the main risk; repeated work: each `SYS-P002` task required similar status, evidence, interface, component, and OSS rows; reusable automation: a future queue-completion helper could update task/package status and scaffold evidence rows together; proposed rule/script change: defer because the next package has a different authorization-side-effect risk profile and a generic writer would need careful schema checks; apply now: no.

## SYS-T0009 side-effect entrypoint audit

- Status: completed after adding a private side-effect entrypoint audit for current `packages/` and `tools/` paths.
- Operator: codex.
- Readiness note: this task has no hard gate and is audit-only. It intentionally does not implement `SYS-T0010` authorization ticket behavior because that next task crosses the `authorization_behavior` hard gate.
- Summary: `_side_effect_entrypoint_audit.py` records the current CLI, runner, queue, storage, compute, remote, authorization, and developer-tooling entrypoint families. Each record includes source refs, side-effect level, mutation/resource flags, whether authorization is required, current gate status, and the follow-up task responsible for enforcement.
- Source anchors: `03_执行与数据/03_审批_门禁_权限_人工接管.md:14`; `07_附录/08_授权与副作用票据模板.md:3`; `03_执行与数据/06_授权票据_审批记录_副作用字段规范.md:3`.
- Scope boundary: no authorization behavior change, no remote command execution, no real compute, no storage/queue implementation, no dependency adoption, no claim release, no final success, and no capability promotion.
- Validation: `TEST-0612` records the RED missing-audit-module failure, GREEN focused audit tests, touched Ruff, audit module py_compile, structured queue/plan checks, text checks, repository contracts, and diff check.
- Process delta: slow point: broad fixed-text searches across MCP tools are noisy; repeated work: side-effect audits need the same categories and gate vocabulary; reusable automation: a future static scanner could prefill candidate `subprocess`, `write_text`, scheduler, and remote command hits for human classification; proposed rule/script change: defer until after `SYS-T0010`/`SYS-T0011` define the enforcement vocabulary; apply now: no.

## SYS-T0010 authorization ticket validator

- Status: completed after adding a pure authorization-ticket side-effect validation gate.
- Operator: codex.
- Readiness note: this task crosses the `authorization_behavior` hard gate and is handled as its own scoped change. It depends only on `SYS-T0009`, keeps enforcement inside `chem_compute_core.authorization`, and intentionally does not wire runner or storage ports because that is `SYS-T0011`.
- Summary: `authorization.py` now exposes `validate_authorization_ticket_for_side_effect`, returning a shared `GateResult` for a ticket plus the requested side-effect context. It blocks missing tickets, expired tickets, action/target environment/runner profile/command mismatches, requested resources above ticket limits, missing resource limits, and missing operator, purpose, action, target environment, command, or stop conditions where applicable.
- Source anchors: `03_执行与数据/03_审批_门禁_权限_人工接管.md:14`; `07_附录/08_授权与副作用票据模板.md:3`; `03_执行与数据/06_授权票据_审批记录_副作用字段规范.md:3`.
- Reuse decision: reused current Chem Compute `AuthorizationTicketModel` and `GateResult` contracts. OPA, Cedar, Casbin, and Oso were checked as broader authorization/policy alternatives and were not adopted because this slice needs deterministic ticket-field comparison, not a new policy engine, authorization service, or dependency.
- Scope boundary: no runner/storage port wiring, no persistent authorization store, no approval workflow service, no remote command execution, no real compute, no database/object-store/vector-store write, no dependency adoption, no claim release, no final success, and no capability promotion.
- Validation: `TEST-0613` records the clean RED missing-validator failure, the GREEN 12-test authorization selector, touched Ruff, authorization/test py_compile, structured queue/plan checks, text checks, repository contracts, and diff check.
- Process delta: slow point: queue status and claim fields can drift during manual handoff; repeated work: `SYS-T0008` through `SYS-T0010` all required similar queue, evidence, interface, component, and OSS edits; reusable automation: a future system-queue completion helper should atomically set task status, claim completion, available/blocked lists, and scaffold ledger rows; proposed rule/script change: defer because this commit must stay scoped to the authorization-behavior hard gate and `SYS-T0011` will further define gate wiring semantics; apply now: no.

## SYS-T0011 runner and storage gate wiring

- Status: completed after wiring the core authorization ticket validator into ticket-backed no-op runner admission and execution helpers.
- Operator: codex.
- Readiness note: this task crosses the `authorization_behavior` hard gate and is handled as its own scoped change. It depends only on `SYS-T0010`; the implemented slice keeps behavior inside `chem_compute_core.noop_runner` and verifies existing `chem_compute_ops` P0-only queue/storage gates without adding new durable stores or remote runners.
- Summary: `preview_no_op_runner_admission_from_ticket` and `execute_authorized_no_op_run_from_ticket` now validate the issued ticket against the requested no-op runner context before converting to `ComputeAuthorization` or creating a run handle. Missing tickets, wrong target environment, wrong runner profile, command mismatch, expired tickets, missing stop conditions, or over-budget resource requests block with the shared authorization-ticket blockers. Ops event replay and TaskCenter admission continue to reject non-P0 side-effect replay/admission or missing authorization refs.
- Source anchors: `03_执行与数据/03_审批_门禁_权限_人工接管.md:14`; `07_附录/08_授权与副作用票据模板.md:3`; `03_执行与数据/06_授权票据_审批记录_副作用字段规范.md:3`.
- Reuse decision: reused the current Chem Compute `validate_authorization_ticket_for_side_effect`, ticket-backed no-op runner helpers, and existing ops P0 gates. OPA, Cedar, Casbin, and Oso remain broader policy-engine options and were not adopted because this task needs deterministic wiring of the internal ticket validator into existing ports, not a new policy service or dependency.
- Scope boundary: no real runner implementation, no remote command execution, no queue consumer, no database/object-store/vector-store write, no persistent authorization store, no approval workflow service, no claim release, no final success, and no capability promotion.
- Validation: `TEST-0614` records the RED missing/wrong-target ticket failures, GREEN no-op runner selector, related 30-test core/ops gate selector, touched Ruff, py_compile, structured queue checks, text checks, repository contracts, and diff check. The required broad core+ops selector was run and recorded 413 passed / 12 failed from unrelated existing MCP fixture/environment failures plus the temporary claimed-queue contract state before release.
- Process delta: slow point: the queue-required broad core+ops selector includes long-running MCP fixture tests outside the task surface; repeated work: authorization hard-gate slices need both narrow behavior selectors and a broad selector attempt; reusable automation: a future closeout helper could run queue-required commands after temporarily simulating post-completion availability to avoid the claimed-state verifier failure; proposed rule/script change: defer until `SYS-T0012` closes the package and evidence semantics are settled; apply now: no.

## SYS-T0012 authorization evidence receipts / SYS-P003 closeout

- Status: completed after adding pure approval/refusal authorization evidence receipts and closing the authorization side-effect gate package.
- Operator: codex.
- Readiness note: this task has no hard gate and depends only on `SYS-T0011`. It stays inside `chem_compute_core.authorization`, records citeable authorization evidence as an in-memory DTO, and does not write `COMPUTE_RUN_REGISTRY.md` because no real compute, remote command, or resource-consuming run occurred.
- Summary: `AuthorizationEvidenceReceiptModel` and `build_authorization_evidence_receipt` now wrap the shared ticket side-effect validator so approved tickets emit ticket id, approval decision ref, authorization status, gate id/status, authoritative refs, and evidence refs, while refused tickets emit the same citeable context plus denied reason and blockers. The receipt explicitly does not include a `remote_submit_receipt`.
- Source anchors: `03_执行与数据/03_审批_门禁_权限_人工接管.md:14`; `07_附录/08_授权与副作用票据模板.md:3`; `03_执行与数据/06_授权票据_审批记录_副作用字段规范.md:3`.
- Reuse decision: reused the current Chem Compute `AuthorizationTicketModel`, `GateResult`, and `validate_authorization_ticket_for_side_effect` contracts. OPA, Cedar, Casbin, and Oso remain broader policy-engine options and were not adopted because this task needs citeable local evidence receipts, not a new policy service, authorization store, or dependency.
- Scope boundary: no real compute, no SSH/SLURM execution, no remote mutation, no queue consumer, no database/object-store/vector-store write, no persistent authorization store, no durable evidence store, no compute-run registry write, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0012` is completed, `SYS-P003` is completed, and the next available tasks are `SYS-T0013` and `SYS-T0017` in parallel packages `SYS-P004` and `SYS-P005`.
- Validation: `TEST-0615` records the RED missing-receipt API failure, GREEN 14-test authorization selector, touched Ruff, py_compile, structured queue checks, text checks, repository contracts, and diff check.
- Process delta: slow point: manual queue/list/status synchronization still risks JSON/Markdown drift; repeated work: `SYS-T0010` through `SYS-T0012` all required nearly identical queue, evidence, interface, component, and OSS rows; reusable automation: a focused system-completion closeout helper should atomically complete one task, release newly unblocked tasks/packages, and scaffold ledger rows from current validation evidence; proposed rule/script change: defer because the next step is choosing between two newly available packages and this commit must remain scoped to `SYS-P003` closeout; apply now: no.

## SYS-T0013 artifact/provenance contract audit

- Status: completed after adding a pure artifact/provenance/evidence contract coverage audit.
- Operator: codex.
- Readiness note: this task has no hard gate and depends on `SYS-T0008` plus `SYS-T0012`. It audits current contracts only; `SYS-T0014` owns the public-contract change for content-addressed artifact references and must remain separately gated.
- Summary: `audit_artifact_provenance_contracts` now reports implemented artifact identity, SHA-256 content hash, lineage-link, and evidence-level coverage, plus current missing refs for producing-node lineage and EvidencePackage parsed result, analysis result, reference state, and source quality fields. The audit is static metadata and does not mutate stores or create artifact references.
- Source anchors: `03_执行与数据/02_结果_证据_历史层.md:14`; `03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md:3`; `07_附录/09_执行包_回执包_证据包_报告包最小字段表.md:3`.
- Reuse decision: reused current Chem Compute `ArtifactReceipt`, `ProvenanceEvent`, `EvidenceRecord`, and dry-run packet contracts. W3C PROV, BagIt, RO-Crate, and AiiDA remain broader provenance/package references and were not adopted because this task only needs an internal coverage audit.
- Scope boundary: no content-addressed artifact reference implementation, no artifact store, no provenance store, no evidence store, no event bus, no real compute, no remote mutation, no dependency adoption, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0013` is completed, `SYS-T0014` is released as a public-contract hard-gate task, and parallel `SYS-T0017` remains available.
- Validation: `TEST-0616` records the RED missing-audit API failure, GREEN 6-test artifact provenance selector, touched Ruff, py_compile, structured queue checks, text checks, repository contracts, and diff check.
- Process delta: slow point: each audit task currently repeats a hand-written dataclass/status pattern; repeated work: `SYS-T0005`, `SYS-T0009`, and `SYS-T0013` all added static coverage/audit records; reusable automation: a future tiny helper could standardize audit finding serialization if another two audit tasks repeat this shape; proposed rule/script change: defer because `SYS-T0014` changes public contracts and should not inherit an audit abstraction decision; apply now: no.

## SYS-T0014 content-addressed artifact references

- Status: completed after adding a public content-addressed artifact reference DTO and pure builder.
- Operator: codex.
- Readiness note: this task crosses the `public_contract_change` hard gate and is handled as its own scoped change. It depends only on `SYS-T0013`; it does not implement the evidence package assembler because that is `SYS-T0015`.
- Summary: `ContentAddressedArtifactReferenceCreate`, `ContentAddressedArtifactReferenceModel`, and `build_content_addressed_artifact_reference` now compute stable SHA-256 artifact refs from bytes, record byte size, media type, logical role, storage location, producing node ref, optional producing run ref, and local qualification ceiling, and reject expected-hash mismatches or missing producer links. The artifact/provenance contract audit now marks the producing-node lineage link implemented while EvidencePackage parsed/analysis/reference/source refs remain `SYS-T0015` scope.
- Source anchors: `03_执行与数据/02_结果_证据_历史层.md:14`; `03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md:3`; `07_附录/09_执行包_回执包_证据包_报告包最小字段表.md:3`.
- Reuse decision: reused current Chem Compute DTO patterns plus Python standard-library `hashlib.sha256`. IPFS CID, SWHID, OCI digest libraries, BagIt, CAS stores, and object-store dependencies were not adopted because this task only needs a local reference contract.
- Scope boundary: no artifact store, no provenance store, no evidence store, no filesystem/object-store write, no evidence package assembler, no event bus, no real compute, no remote mutation, no dependency adoption, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0014` is completed, `SYS-T0015` is released, and parallel `SYS-T0017` remains available.
- Validation: `TEST-0617` records the RED missing-artifact-reference API failure, GREEN 8-test artifact provenance selector, touched Ruff, py_compile, structured queue checks, text checks, repository contracts, and diff check.
- Process delta: slow point: public-contract hard-gate tasks need root export, interface/component registry, OSS row, and queue release edits together; repeated work: this repeats the same closeout shape as `SYS-T0010` and `SYS-T0014`; reusable automation: a closeout checklist generator could reduce omission risk; proposed rule/script change: defer until after `SYS-T0015` because evidence package assembly may change the same registry row; apply now: no.

## SYS-T0015 evidence package assembler

- Status: completed after adding a pure EvidencePackage assembler over existing core DTOs.
- Operator: codex.
- Readiness note: this task has no hard gate and depends only on `SYS-T0014`. It reuses the existing `EvidencePackage` DTO and does not add stores, event buses, query APIs, or claim release behavior.
- Summary: `EvidencePackageAssemblyRequest`, `EvidencePackageAssemblyModel`, and `assemble_evidence_package` now assemble result artifact refs, parsed result refs, analysis result refs, input refs, gate refs, gate statuses, authorization receipt refs, optional source-quality/reference-state refs, evidence level, claim eligibility ceiling, and limitations into a traceable evidence package. The assembler rejects missing input refs and mismatched gate-status coverage.
- Source anchors: `03_执行与数据/02_结果_证据_历史层.md:14`; `03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md:3`; `07_附录/09_执行包_回执包_证据包_报告包最小字段表.md:3`.
- Reuse decision: reused current Chem Compute `EvidencePackage`, `DomainRef`, `GateStatus`, artifact/provenance DTOs, and Pydantic validation. W3C PROV, RO-Crate, BagIt, AiiDA, graph stores, event buses, and evidence-ledger dependencies were not adopted because this task only assembles local DTOs.
- Scope boundary: no artifact store, no provenance store, no evidence store, no event bus, no query API, no persistent write, no real compute, no remote mutation, no dependency adoption, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0015` is completed, `SYS-T0016` is released, and parallel `SYS-T0017` remains available.
- Validation: `TEST-0618` records the RED missing-assembler API failure, an audit-sync RED for stale partial coverage, GREEN 10-test artifact provenance selector, touched Ruff, py_compile, structured queue checks, text checks, repository contracts, and diff check.
- Process delta: slow point: package-field audit and implementation can drift when closed in adjacent tasks; repeated work: `SYS-T0013` through `SYS-T0015` required updating the same audit/interface/component rows; reusable automation: a small helper could compare audit missing refs against implemented assembler request fields; proposed rule/script change: defer until `SYS-T0016` query helpers show whether the audit data needs machine-readable querying; apply now: no.

## SYS-T0016 provenance query helpers / SYS-P004 closeout

- Status: completed after adding a pure read-only lineage query helper and closing the artifact/provenance/evidence spine package.
- Operator: codex.
- Readiness note: this task has no hard gate and depends only on `SYS-T0015`. It stays inside `chem_compute_core.artifact_provenance`, reuses the assembled evidence package DTO, and intentionally does not add provenance stores, evidence stores, event buses, CLI commands, API services, or report-release behavior.
- Summary: `EvidenceLineageQueryResult` and `query_evidence_lineage` now let downstream CLI/API/report layers inspect an assembled evidence package as local nodes, lineage edges, validation-status edges, missing-evidence warnings, and explicit read-only/no-side-effect metadata. The helper preserves the input model and flags missing authorization receipt refs, reference-state refs, source-quality refs, and non-pass validation statuses.
- Source anchors: `03_执行与数据/02_结果_证据_历史层.md:14`; `03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md:3`; `07_附录/09_执行包_回执包_证据包_报告包最小字段表.md:3`.
- Reuse decision: reused current Chem Compute `EvidencePackageAssemblyModel`, `EvidencePackage`, `DomainRef`, and `GateStatus` contracts. W3C PROV, NetworkX, AiiDA, graph databases, event buses, and stores were not adopted because this slice needs deterministic local read-only lineage inspection only.
- Scope boundary: no artifact store, no provenance store, no evidence store, no durable lineage graph, no event bus, no CLI/API/report surface, no persistent write, no real compute, no remote mutation, no dependency adoption, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0016` is completed, `SYS-P004` is completed, parallel `SYS-T0017` remains available, and `SYS-T0025` plus `SYS-T0029` are released because their only package dependency was `SYS-P004`.
- Validation: `TEST-0619` records the RED missing-query-helper API failure, GREEN 11-test artifact provenance selector, touched Ruff, py_compile, structured queue checks, text checks, repository contracts, and diff check. The queue-required broad core+ops selector was also run and ended at 422 passed / 11 failed from existing MCP Gaussian/Structure/VASP fixture, tool, and preflight expectation failures outside this helper surface.
- Process delta: slow point: manual queue release now has to reason over package-level and task-level dependencies at the same time; repeated work: `SYS-T0013` through `SYS-T0016` all edited the same queue, evidence, interface, component, and OSS rows; reusable automation: a small closeout helper could compute newly available tasks from completed dependencies and update Markdown/JSON consistently; proposed rule/script change: defer because introducing or changing tooling would exceed this pure helper closeout and the next available work spans multiple packages; apply now: no.

## SYS-T0017 lifecycle state/event audit

- Status: completed after adding a pure lifecycle state/event contract audit.
- Operator: codex.
- Readiness note: this task has no hard gate and depends on `SYS-T0008` plus `SYS-T0012`. It stays inside `chem_compute_core.lifecycle_events`, records design-vs-current gaps only, and leaves the public event envelope/topic policy implementation to `SYS-T0018`, which is a separate public-contract hard gate.
- Summary: `LifecycleStateEventAuditFinding`, `LifecycleStateEventAuditStatus`, and `audit_lifecycle_state_event_contracts` now report current lifecycle topic metadata, missing official topic/consumer registries, replay-authority boundaries, and forbidden state jumps including `node_execution:submitted->completed`, `task_graph:validated->closed`, and claim/repair/capability promotion skips.
- Source anchors: `03_执行与数据/10_事件总线_队列主题_重放策略.md:14`; `02_控制与编排/07_正式状态机与状态转移规则.md:3`; `07_附录/06_状态转移矩阵.md:3`.
- Reuse decision: reused current Chem Compute lifecycle event, state transition, and event replay DTO patterns. Temporal, NATS JetStream, and AiiDA remain behavior references and were not adopted because this slice is a static audit, not an event bus, workflow engine, or state store.
- Scope boundary: no event envelope implementation, no topic registry implementation, no event bus, no queue publish, no queue consumer, no state authority service, no persistent store write, no runner dispatch, no real compute, no remote mutation, no dependency adoption, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0017` is completed, `SYS-T0018` is released as a public-contract hard-gate task, and parallel `SYS-T0025` plus `SYS-T0029` remain available.
- Validation: `TEST-0620` records the RED missing-audit API failure, GREEN 4-test lifecycle selector, touched Ruff, py_compile, structured queue checks, text checks, repository contracts, and diff check.
- Process delta: slow point: static audit tasks repeat the same enum/dataclass/ledger pattern across capability clusters; repeated work: `SYS-T0013` and `SYS-T0017` both added pure coverage audits; reusable automation: defer a generic audit helper until another audit repeats exactly this shape because current areas still need package-specific fields; proposed rule/script change: none now; apply now: no.

## SYS-T0018 lifecycle event envelopes and topic policy

- Status: completed after adding the public lifecycle event envelope and topic policy contract.
- Operator: codex.
- Readiness note: this task crosses the `public_contract_change` hard gate and is handled as its own scoped commit. It depends only on `SYS-T0017`, stays inside `chem_compute_core.lifecycle_events`, and intentionally does not implement the replay reducer owned by `SYS-T0019`.
- Summary: `LifecycleEventEnvelopeCreate`, `LifecycleEventEnvelopeModel`, `LifecycleEventStream`, `LifecycleEventTopic`, and `build_lifecycle_event_envelope` now expose P0-only typed event envelopes with topic-to-stream policy, ordering keys, idempotency keys, authoritative refs, artifact receipt refs, payload summaries, and projection-rebuild-only replay metadata. The builder rejects non-P0 side effects, wrong topic/stream pairings, duplicate idempotency keys, and non-increasing sequence numbers for the same ordering key.
- Source anchors: `03_执行与数据/10_事件总线_队列主题_重放策略.md:14`; `02_控制与编排/07_正式状态机与状态转移规则.md:3`; `07_附录/06_状态转移矩阵.md:3`.
- Reuse decision: reused current Chem Compute lifecycle event and replay DTO patterns. Temporal, NATS JetStream, and AiiDA remain behavior references and were not adopted because this slice needs local public DTOs and validation policy, not a workflow engine, message bus, state store, or dependency.
- Scope boundary: no event bus, no queue publish, no queue consumer, no consumer mapping registry, no state authority service, no replay reducer, no durable store write, no runner dispatch, no real compute, no remote mutation, no dependency adoption, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0018` is completed, `SYS-P005` remains claimed for its unfinished tasks, and `SYS-T0019` is released as the next same-package task. Parallel `SYS-T0025` and `SYS-T0029` remain available.
- Validation: `TEST-0621` records the RED missing-envelope API failure, GREEN 5-test lifecycle selector, touched Ruff, py_compile, structured queue checks, text checks, repository contracts, and diff check.
- Process delta: slow point: public-contract hard-gate slices require queue, interface, component, OSS, PR, test, and task-log edits even when code is narrow; repeated work: `SYS-T0014` and `SYS-T0018` both followed the same public-contract closeout pattern; reusable automation: the future closeout helper proposed after `SYS-T0016` should scaffold the common ledger rows and dependency release update; proposed rule/script change: defer because adding closeout automation would exceed this public-contract slice and `SYS-T0019` needs code attention next; apply now: no.

## SYS-T0019 lifecycle replay reducer

- Status: completed after adding a pure lifecycle replay reducer over typed event envelopes.
- Operator: codex.
- Readiness note: this task has no hard gate and depends only on `SYS-T0018`. It stays inside `chem_compute_ops.event_replay`, reuses the new core envelope contracts, and does not implement recovery admission events owned by `SYS-T0020`.
- Summary: `LifecycleReplayReductionRequest`, `LifecycleReplayReductionModel`, and `reduce_lifecycle_event_stream` now rebuild mission/task/attempt state projections from typed envelopes. The reducer orders events by ordering key and sequence, deduplicates by idempotency key, records event timelines, marks successful, failed, retried, cancelled, and reentered lifecycles, and reports expected-state divergence warnings without mutating authoritative state.
- Source anchors: `03_执行与数据/10_事件总线_队列主题_重放策略.md:14`; `02_控制与编排/07_正式状态机与状态转移规则.md:3`; `07_附录/06_状态转移矩阵.md:3`.
- Reuse decision: reused current Chem Compute lifecycle envelope and replay DTO patterns. Temporal, NATS JetStream, AiiDA, and generic state-machine libraries remain behavior references and were not adopted because this slice needs deterministic local projection rebuilding, not a workflow engine, message bus, graph store, or state authority.
- Scope boundary: no authoritative state replay, no event bus, no queue publish, no queue consumer, no recovery admission wiring, no durable store write, no runner dispatch, no real compute, no remote mutation, no dependency adoption, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0019` is completed, `SYS-P005` remains claimed for `SYS-T0020`, and `SYS-T0020` is released as the next same-package task. Parallel `SYS-T0025` and `SYS-T0029` remain available.
- Validation: `TEST-0622` records the RED missing-reducer API failure, GREEN 3-test event replay selector, touched Ruff, py_compile, structured queue checks, text checks, repository contracts, and diff check.
- Process delta: slow point: reducer tests need enough synthetic event history to cover multiple lifecycle classes without becoming fixture-heavy; repeated work: `SYS-T0018` and `SYS-T0019` both convert design topic/state rules into small pure DTO helpers; reusable automation: a future event-history fixture builder could reduce boilerplate if `SYS-T0020` repeats the same envelope construction; proposed rule/script change: defer until recovery admission tests show the repeated shape; apply now: no.

## SYS-T0020 recovery admission events / SYS-P005 closeout

- Status: completed after adding a pure recovery admission event plan and closing the lifecycle event bus, replay, and recovery state-machine package.
- Operator: codex.
- Readiness note: this task has no hard gate and depends only on `SYS-T0019`. It stays inside `chem_compute_core.repair_contracts` and the existing `chem_compute_ops.repair_ops` facade, reuses the repair admission/reentry DTOs, and does not add sandbox execution, event-bus publishing, validation command execution, state authority, durable repair ledgers, or runner dispatch.
- Summary: `RecoveryAdmissionEventRequest`, `RecoveryAdmissionEventPlan`, `build_recovery_admission_event_plan`, and `plan_recovery_admission_events` now connect failure classification to repair admission, repair-attempt validation evidence, and reentry decision records. Failed validation produces `REJECTED`, clears requested reentry targets, and sets `mainline_reentry_allowed=false`; passed validation is required before approved reentry targets can be emitted.
- Source anchors: `03_执行与数据/10_事件总线_队列主题_重放策略.md:14`; `02_控制与编排/07_正式状态机与状态转移规则.md:3`; `07_附录/06_状态转移矩阵.md:3`.
- Reuse decision: reused current Chem Compute repair admission, repair-attempt, reentry, and lifecycle boundary DTO patterns. Temporal, NATS JetStream, AiiDA, generic workflow engines, state stores, message buses, and state-machine libraries remain behavior references and were not adopted because this slice needs deterministic local validation-gated reentry planning only.
- Scope boundary: no sandbox runtime, no direct file patching, no validation subprocess execution, no event-bus publish, no queue consumer, no persistent state center, no repair ledger write, no runner handle, no remote submit receipt, no real compute, no remote mutation, no dependency adoption, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0020` is completed, `SYS-P005` is completed, `SYS-T0021` is released by `SYS-P005`, and cross-package dependents `SYS-T0033` plus `SYS-T0062` are released. Parallel `SYS-T0025` and `SYS-T0029` remain available.
- Validation: `TEST-0623` records the RED missing recovery-admission API failure, GREEN 6-test repair admission selector, touched Ruff, py_compile, structured queue/plan check, text checks, repository contracts, and diff check. The queue-required broad core+ops selector was also run and ended at 425 passed / 12 failed from existing MCP Gaussian/Structure/VASP fixture and environment expectation failures outside this repair-admission surface.
- Process delta: slow point: closing a package requires queue dependency release updates across package rows and task rows; repeated work: `SYS-T0018` through `SYS-T0020` repeatedly touched the same queue, test evidence, PR, OSS, interface, and component ledgers; reusable automation: a closeout helper that computes newly available tasks from completed dependencies would reduce drift; proposed rule/script change: defer until the next package closeout repeats this exact shape because current hand updates passed structured checks; apply now: no.

## SYS-T0021 research decision object audit

- Status: completed after adding a pure read-only audit over current research decision objects.
- Operator: codex.
- Readiness note: this task has no hard gate and depends on completed `SYS-T0016` plus `SYS-T0020`. It stays inside `chem_compute_campaign.research_decision`, reuses current campaign DTOs and Pydantic model metadata, and does not change candidate scoring, route selection, ResearchDecisionPackage compilation, TaskGraph compiler behavior, final input approval, execution approval, or scientific defaults.
- Summary: `ResearchDecisionContractAuditFinding`, `ResearchDecisionContractAuditStatus`, and `audit_research_decision_contracts` now report implemented design fields, semantic field bridges, missing decision fields by object, provenance link gaps, downstream TaskGraph input gaps, source anchors, `audit_only` qualification, and forbidden outputs. The audit explicitly lists gaps such as ParameterDecisionSet `domain/confidence/requires_preflight/requires_approval/forbidden_auto_upgrade`, missing selected-route rationale refs, missing evidence package refs, and downstream TaskGraph method/modeling/parameter input gaps.
- Source anchors: `02_控制与编排/10_科研调研_方案生成_方法参数决策层.md:22`; `02_控制与编排/11_候选科研路线生成_评分_选择规则.md:13`; `01_总系统/07_科研决策核心对象字段字典.md:3`.
- Reuse decision: reused current Chem Compute research decision DTOs and existing Pydantic field metadata. Generic schema-diff/audit libraries, workflow engines, scoring libraries, provider integrations, and dependency adoption were not used because this slice only reports local design-vs-implementation coverage.
- Scope boundary: no candidate generation behavior change, no workflow scoring behavior change, no route selection, no ResearchDecisionPackage mutation, no TaskGraph behavior change, no final input approval, no execution approval, no provider call, no persistent write, no real compute, no remote mutation, no dependency adoption, no scientific default change, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0021` is completed, `SYS-P006` remains claimed for downstream same-package work, and `SYS-T0022` is released. Parallel `SYS-T0025`, `SYS-T0029`, `SYS-T0033`, and `SYS-T0062` remain available.
- Validation: `TEST-0624` records the RED missing audit API failure, GREEN audit selector, required research-decision selector with 25 passed, Ruff fix then pass, py_compile, structured queue/plan check, text checks, repository contracts, and diff check.
- Process delta: slow point: audit tasks need design-field mapping plus registry rows even when they do not change behavior; repeated work: this follows the same audit closeout pattern as `SYS-T0013` and `SYS-T0017`; reusable automation: a small helper could generate audit field coverage from design tables, but current field names require manual semantic bridge judgment; proposed rule/script change: defer until another research-decision audit repeats this mapping; apply now: no.

## SYS-T0022 candidate workflow scoring

- Status: completed after adding deterministic ranking and evidence refs to candidate workflow scoring.
- Operator: codex.
- Readiness note: this task has no hard gate and depends only on `SYS-T0021`. It stays inside `chem_compute_campaign.research_decision`, reuses the existing candidate workflow and score DTOs, and does not change candidate generation, method/modeling/parameter decision emission, ResearchDecisionPackage compilation, TaskGraph compilation, final input approval, execution approval, or scientific defaults.
- Summary: `WorkflowScoreRecordModel` now requires `evidence_refs`; `WorkflowScoreMatrixModel` now requires deterministic `ranking`; `SelectedWorkflowDecisionModel` and `RejectedWorkflowRecordModel` now carry evidence refs into selected and rejected route rationale. Ranking is sorted by total score descending, human-review burden, and workflow ref, and evidence refs are derived from the candidate method profile, parameter decision, capability, and tool refs.
- Source anchors: `02_控制与编排/10_科研调研_方案生成_方法参数决策层.md:22`; `02_控制与编排/11_候选科研路线生成_评分_选择规则.md:13`; `01_总系统/07_科研决策核心对象字段字典.md:3`.
- Reuse decision: reused current Chem Compute C2 scoring DTOs and Python deterministic sorting. Generic ranking/scoring libraries were not adopted because this slice only orders fixture-local candidates and carries existing refs.
- Scope boundary: no candidate generation behavior change, no MethodDecision/ModelingDecision/ParameterDecisionSet emission, no ResearchDecisionPackage mutation, no TaskGraph compilation, no final input approval, no execution approval, no compute authorization, no provider call, no persistent write, no real compute, no remote mutation, no dependency adoption, no scientific default change, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0022` is completed, `SYS-P006` remains claimed for downstream same-package work, and `SYS-T0023` is released as a `public_contract_change` hard-gate task. Parallel `SYS-T0025`, `SYS-T0029`, `SYS-T0033`, and `SYS-T0062` remain available.
- Validation: `TEST-0625` records the RED missing ranking/evidence-ref fields, GREEN scoring/selection selector, required research-decision selector with 25 passed, touched Ruff, py_compile, structured queue/plan check, text checks, repository contracts, and diff check.
- Process delta: slow point: every C2 model-field slice needs tests, interface/component registry, and queue release edits; repeated work: `SYS-T0021` and `SYS-T0022` both updated the same research decision tests and ledgers; reusable automation: no new helper yet because `SYS-T0023` is a public-contract hard boundary and may change the compiler shape; proposed rule/script change: defer; apply now: no.

## SYS-T0023 ResearchDecisionPackage typed TaskGraph compiler

- Status: completed after adding the public typed TaskGraph compiler contract.
- Operator: codex.
- Readiness note: this task crosses the `public_contract_change` hard gate and was handled as a standalone scoped commit instead of batching into `SYS-T0024`. It depends only on `SYS-T0022`, stays inside `chem_compute_campaign.task_graph` plus the existing `research_decision` wrapper, and preserves the old core `WorkflowGraph` return path for downstream callers.
- Summary: `ResearchDecisionTaskGraphModel`, `ResearchDecisionTaskNodeModel`, and `compile_research_decision_task_graph` now validate a `ResearchDecisionPackageModel` before graph planning, reject missing method/modeling/parameter decision refs, emit a typed engine/domain task-plan node with workflow-derived engine family and owner package, and convert back to the existing core `WorkflowGraph` for compatibility.
- Source anchors: `02_控制与编排/10_科研调研_方案生成_方法参数决策层.md:22`; `02_控制与编排/11_候选科研路线生成_评分_选择规则.md:13`; `01_总系统/07_科研决策核心对象字段字典.md:3`.
- Reuse decision: reused current Chem Compute core `WorkflowGraph` contracts and campaign decision DTOs. jobflow and NetworkX official docs were checked as workflow/DAG references and were not adopted because this slice needs a Chem Compute-specific decision-bound compiler, not a runtime workflow engine or general graph algorithm dependency.
- Scope boundary: no final domain input generation, no final input approval, no execution approval, no compute authorization, no TaskCenter mutation, no runner submission, no persistent store write, no real compute, no remote mutation, no dependency adoption, no scientific default change, no accepted claim, no final success, no claim release, and no capability promotion.
- Queue outcome: `SYS-T0023` is completed, `SYS-P006` remains claimed for `SYS-T0024`, and `SYS-T0024` is released as the next same-package task. Parallel `SYS-T0025`, `SYS-T0029`, `SYS-T0033`, and `SYS-T0062` remain available.
- Validation: `TEST-0626` records the RED missing typed compiler API, GREEN typed compiler selector, required research-decision selector with 28 passed, VASP preview bridge compatibility selector with 12 passed, package selector attempt ending at 72 passed / 2 unrelated ticket-backed no-op runner failures, touched Ruff, py_compile, structured queue/plan check, text checks, repository contracts, and diff check.
- Process delta: slow point: public compiler slices still require synchronized queue, interface, component, OSS, PR, test, and task-log rows; repeated work: `SYS-T0021` through `SYS-T0023` repeatedly edit the same research-decision tests and closeout ledgers; reusable automation: a future closeout helper could scaffold common ledger rows and queue release updates, but adding tooling now would exceed this public-contract slice; proposed rule/script change: defer; apply now: no.

## SYS-T0024 ResearchDecisionPackage evidence binding

- Status: completed after adding source/evidence/claim binding for research decisions and closing `SYS-P006`.
- Operator: codex.
- Readiness note: this task has no hard gate and safely followed `SYS-T0023` in the same package. It stays inside pure campaign/knowledge DTO validation, uses existing `SourceRoutePackage`, evidence/claim ceiling contracts, and `ResearchDecisionPackageModel`, and does not adopt a new provenance or research-object dependency.
- Summary: `ResearchDecisionEvidenceBindingCreate`, `ResearchDecisionEvidenceBindingModel`, and `build_research_decision_evidence_binding` validate source route refs, captured source refs, decision source refs, evidence package refs, evidence record refs, draft claim qualification refs, and no-claim-release boundaries. `bind_research_decision_evidence` writes those refs back to `ResearchDecisionPackageModel` and rejects uncaptured decision source refs before TaskGraph/evidence handoff.
- Source anchors: `02_控制与编排/10_科研调研_方案生成_方法参数决策层.md:22`; `02_控制与编排/11_候选科研路线生成_评分_选择规则.md:13`; `01_总系统/07_科研决策核心对象字段字典.md:3`.
- Reuse decision: reused current Chem Compute `SourceRoutePackage`, evidence/claim DTOs, and research-decision DTOs. W3C PROV official docs were checked as provenance semantics reference; no PROV/RDF, RO-Crate, graph, or packaging dependency was adopted.
- Scope boundary: no provider call, no knowledge-store write, no evidence-ledger persistence, no final input approval, no execution approval, no compute authorization, no TaskCenter mutation, no runner submission, no real compute, no remote mutation, no dependency adoption, no scientific default change, no accepted claim, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0024` is completed and `SYS-P006` is completed. `SYS-T0053` and `SYS-T0058` remain blocked because they still depend on other packages/tasks beyond `SYS-P006`; parallel `SYS-T0025`, `SYS-T0029`, `SYS-T0033`, and `SYS-T0062` remain available.
- Validation: `TEST-0627` records RED missing evidence-binding module/API, GREEN knowledge/campaign binding selectors, affected research-decision selector with 30 passed, affected knowledge evidence/claim selector with 7 passed, required campaign+knowledge selector ending at 84 passed / 2 unrelated ticket-backed no-op runner failures, touched Ruff, py_compile, structured queue/plan check, text checks, repository contracts, and diff check.
- Process delta: slow point: queue closeout requires repeated synchronized edits across package/task queue, interface/component/OSS/PR/test/task ledgers; repeated work: `SYS-T0021` through `SYS-T0024` all used the same C2 closeout shape; reusable automation: a closeout row scaffold would now save repeated manual edits, but adding it during a product slice would broaden this commit; proposed rule/script change: defer to a process-only follow-up; apply now: no.

## SYS-T0025 literature provider and source policy audit

- Status: completed after recording the current literature/source policy split in `SOURCE_REGISTRY`.
- Operator: codex.
- Readiness note: this task has no hard gate and depends only on `SYS-T0016`. It is an audit/register slice inside `chem_compute_lit` and `chem_compute_knowledge` boundaries; it does not change provider behavior, source-quality logic, claim binding, authorization, or public package exports.
- Summary: `SOURCE_REGISTRY` now maps the current Crossref dry-run adapter, source route package, source quality gate, source class rejection policy, provider/auth gaps, and downstream claim-binding gaps. The audit explicitly separates live provider adoption, registry-backed provider validation, entitlement/access checks, response artifacts, and provider smoke coverage from `KnowledgeBindingPackage`, durable evidence binding, claim-release, and negative-evidence work.
- Source anchors: `04_共性子程序/01_文献_外部源_知识子程序.md:14`; `04_共性子程序/08_文献_外部源_知识完整任务链.md:3`; `07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md:3`.
- Reuse decision: reused current Chem Compute `CrossrefDryRunAdapter`, `SourceRoutePackage`, and `SourceQualityGate` behavior plus registered official provider metadata. No live provider call, new dependency, external code copy, or legacy import was used.
- Scope boundary: no provider call, no protected fulltext access, no secret value exposure, no live ingestion, no source artifact persistence, no knowledge-store write, no evidence-ledger persistence, no accepted claim, no claim release, no real compute, no remote mutation, no dependency adoption, no scientific default change, no final success, and no capability promotion.
- Queue outcome: `SYS-T0025` is completed and `SYS-T0026` is released as the next same-package task. `SYS-P007` remains available for continuation, while `SYS-T0027` remains blocked by the `dependency_or_provider_adoption` hard gate behind `SYS-T0026`.
- Validation: `TEST-0628` records the required `chem_compute_lit` source-route selector with 5 passed, structured queue/plan checks, text checks for touched ledgers/registry, repository contracts, and diff check.
- Process delta: slow point: source-audit slices require manual mapping between design source classes, registry rows, and current DTO behavior; repeated work: this follows prior audit closeout patterns but is the first SYS-P007 source-policy audit; reusable automation: no safe helper yet because `SYS-T0026` may change source-route fields directly; proposed rule/script change: defer; apply now: no.

## SYS-T0026 source route package policy fields

- Status: completed after adding source policy metadata to source route packages.
- Operator: codex.
- Readiness note: this task has no hard gate and depends only on `SYS-T0025`. It stays inside `chem_compute_lit` source-route and source-quality behavior, preserves no-live-provider/no-claim boundaries, and does not adopt a provider dependency.
- Summary: `build_source_route_package` now annotates each source candidate with `source_class`, `access_limit`, `evidence_level`, and `rejection_reason`. Background-only source classes such as `editorial`, `comment`, `news`, `news-item`, `news & views`, `review`, and `magazine` produce `background_only` evidence and a rejection reason when offered as claim/method/parameter evidence. Source-route and source-quality code share the same source-type constants so route metadata and gate behavior stay aligned.
- Source anchors: `04_共性子程序/01_文献_外部源_知识子程序.md:14`; `04_共性子程序/08_文献_外部源_知识完整任务链.md:3`; `07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md:3`.
- Reuse decision: reused current Chem Compute source-route DTOs and source-quality gate logic. No live provider client, citation-processing dependency, source registry implementation, or legacy source workflow was adopted.
- Scope boundary: no provider call, no protected fulltext access, no secret value exposure, no live ingestion, no persistent source store, no knowledge-store write, no evidence-ledger persistence, no accepted claim, no claim release, no real compute, no remote mutation, no dependency adoption, no scientific default change, no final success, and no capability promotion.
- Queue outcome: `SYS-T0026` is completed and `SYS-T0027` is released as the next same-package task with its `dependency_or_provider_adoption` hard gate preserved.
- Validation: `TEST-0629` records the RED missing source policy fields, GREEN focused selector, required source-route selector with 6 passed, touched Ruff, py_compile, structured queue/plan check, text checks, repository contracts, and diff check.
- Process delta: slow point: source route and source quality were carrying duplicate source-type policy sets; repeated work: this is the first time `SYS-P007` had to keep route metadata and gate behavior aligned; reusable automation: none needed now because a shared constant set solved the immediate drift; proposed rule/script change: no; apply now: no.

## SYS-T0027 Crossref recorded-fixture replay adapter

- Status: completed after adding a provider-backed recorded-fixture replay path for Crossref metadata.
- Operator: codex.
- Readiness note: this task crosses the `dependency_or_provider_adoption` hard gate and was handled as a standalone scoped task. The selected path is recorded-fixture replay against the already registered official Crossref REST API provider, not live network ingestion or a new dependency.
- Summary: `CrossrefRecordedFixtureAdapter` replays `fixtures/lit/crossref_works_recorded.json`, validates the provider ID, computes a SHA-256 fixture hash, returns redacted Crossref request metadata, normalized source records, record summaries, quality notes, no-network/no-secret flags, and `EvidenceLevel.FIXTURE` engineering-validation evidence. The public package export now includes `CrossrefRecordedFixtureAdapter` and `CrossrefRecordedFixtureReplayResult`.
- Source anchors: `04_共性子程序/01_文献_外部源_知识子程序.md:14`; `04_共性子程序/08_文献_外部源_知识完整任务链.md:3`; `07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md:3`.
- Reuse decision: official Crossref REST API documentation and tips were checked as the provider reference. The task reuses current Chem Compute Crossref provider metadata and normalization code, adds a narrow recorded fixture adapter, and does not adopt a live client, HTTP dependency, citation parser, source store, or legacy provider workflow.
- Scope boundary: no live provider call, no protected fulltext access, no secret value read or emitted, no new dependency, no persistent source store, no knowledge-store write, no evidence-ledger persistence, no accepted claim, no claim release, no real compute, no remote mutation, no scientific default change, no final success, and no capability promotion.
- Queue outcome: `SYS-T0027` is completed and `SYS-T0028` is released as the next same-package task.
- Validation: `TEST-0630` records the RED missing recorded fixture adapter import, GREEN focused selector, required lit package selector with 10 passed, touched Ruff, py_compile, structured queue/plan check, text checks, repository contracts, and diff check.
- Process delta: slow point: provider-adoption gates need short official-source checks even when choosing recorded fixture replay; repeated work: Crossref provider metadata and no-secret boundaries have now appeared in `SYS-T0025` through `SYS-T0027`; reusable automation: a provider replay template could help future providers, but adding a template now would broaden this provider-specific slice; proposed rule/script change: defer; apply now: no.

## SYS-T0028 claim evidence binding package

- Status: completed after adding fixture-level claim/evidence binding and closing `SYS-P007`.
- Operator: codex.
- Readiness note: this task has no hard gate and safely followed `SYS-T0027` in the same package. It stays inside `chem_compute_knowledge`, reuses existing draft-claim, evidence, eligibility-rank, and release-state contracts, and does not adopt a claim store, review workflow, graph/provenance package, or legacy manifest workflow.
- Summary: `ClaimEvidenceBindingCreate`, `ClaimEvidenceBindingModel`, and `build_claim_evidence_binding` bind draft claims to positive evidence refs, negative evidence refs, rejected source refs, knowledge-binding package refs, requested release state, maximum claim eligibility, and release blockers. Background-only metadata and rejected/negative sources remain persisted as local evidence context but cannot make an accepted or externally released claim eligible.
- Source anchors: `04_共性子程序/01_文献_外部源_知识子程序.md:14`; `04_共性子程序/08_文献_外部源_知识完整任务链.md:3`; `07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md:3`.
- Reuse decision: reused current Chem Compute `EvidenceRecordModel`, `ClaimModel`, `ClaimEligibility`, and `ClaimReleaseState` behavior. No external dependency, PROV/RDF model, RO-Crate package, graph store, claim store, review workflow, or legacy provider/manifest workflow was adopted.
- Scope boundary: no provider call, no protected fulltext access, no secret value exposure, no live ingestion, no persistent source store, no knowledge-store write, no evidence-ledger persistence, no claim-store write, no accepted claim, no claim release, no real compute, no remote mutation, no dependency adoption, no scientific default change, no final success, and no capability promotion.
- Queue outcome: `SYS-T0028` is completed and `SYS-P007` is completed. `SYS-T0053` remains blocked because it still depends on `SYS-T0037` and `SYS-P009`; available tasks are `SYS-T0029`, `SYS-T0033`, and `SYS-T0062`.
- Validation: `TEST-0631` records RED missing claim-binding module/API, GREEN focused binding selector, required evidence/claim selector with 9 passed, package selector with 12 passed, touched Ruff, py_compile, structured queue/plan check, text checks, repository contracts, and diff check.
- Process delta: slow point: SYS-P007 closeout required synchronized queue, gap ledger, interface, component, OSS, PR, test, and task-log rows; repeated work: `SYS-T0025` through `SYS-T0028` all used the same narrow source/claim closeout shape; reusable automation: a closeout-row scaffold would now save manual edits across ledgers, but adding it here would broaden a product slice; proposed rule/script change: defer to a process-only task; apply now: no.

## SYS-T0029 structure data-flow audit

- Status: completed after adding a private read-only structure data-flow audit.
- Operator: codex.
- Readiness note: this task has no hard gate and starts `SYS-P008`. It is an audit-only slice; `SYS-T0030` is the next same-package task but crosses a `public_contract_change` hard gate, so implementation stops before that boundary.
- Summary: `audit_structure_data_flow` now lists owner package, current models, implemented fields, missing fields, source anchors, and next SYS task for structure source resolution, canonical structure, conversion receipt, topology review, reference state, unit/condition consistency, and VASP structure preview. The helper is private and is not exported from `chem_compute_core.__all__`.
- Source anchors: `04_共性子程序/02_结构准备与结构转换子程序.md:14`; `04_共性子程序/03_跨程序组合与参考态校准.md:13`; `04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md:3`.
- Reuse decision: reused current Chem Compute core contracts and VASP structure preview. pymatgen, ASE, and RDKit were checked as mature official OSS candidates for future structure/model implementation, but no dependency or third-party object was adopted because this task only records current owner/gap mapping.
- Scope boundary: no public structure contract change, no source resolver, no format conversion behavior, no topology repair, no reference-state consistency decision, no engine input materialization, no provider call, no persistent write, no real compute, no remote mutation, no dependency adoption, no scientific default change, no accepted claim, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0029` is completed and `SYS-T0030` is released as the next same-package task with its `public_contract_change` hard gate preserved. Parallel `SYS-T0033` and `SYS-T0062` remain available.
- Validation: `TEST-0632` records RED missing structure-flow audit module, GREEN focused audit selector, affected core contracts selector with 15 passed, touched Ruff, py_compile, structured queue/plan check, text checks, repository contracts, and diff check.
- Process delta: slow point: audit-only slices still need synchronized queue/interface/component/OSS/PR/test/task ledger rows; repeated work: this matches prior audit closeout patterns but is the first P008 structure audit; reusable automation: no new helper now because `SYS-T0030` is a public-contract boundary and should not inherit generated ledger assumptions; proposed rule/script change: defer; apply now: no.

## SYS-T0030 shared structure model contracts

- Status: completed after adding the public shared structure model surface for `SYS-P008`.
- Operator: codex.
- Readiness note: this task crosses the `public_contract_change` hard gate and was handled as a standalone scoped task. It depends on the completed structure data-flow audit in `SYS-T0029`, stays inside `chem_compute_core`, and does not continue into `SYS-T0031` conversion receipts in the same commit.
- Summary: `CoordinateSet`, `AtomIdentityMap`, `StructureUnitConversion`, `StructureConditionSet`, and `TopologyDescriptor` now cover coordinate arrays, atom identity mapping refs, scale/offset unit conversion records, condition metadata, topology descriptors, and Pydantic serialization. `CanonicalStructure` now carries optional links for coordinate units, atom maps, topology, condition sets, periodic boundary flags, and source metadata while preserving existing required fields and backward compatibility.
- Source anchors: `04_共性子程序/02_结构准备与结构转换子程序.md:14`; `04_共性子程序/03_跨程序组合与参考态校准.md:13`; `04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md:3`.
- Reuse decision: reused current Chem Compute `DomainRef`, `Quantity`, `QuantityKind`, `CanonicalStructure`, and Pydantic DTO patterns. pymatgen, ASE, and RDKit official docs were checked as mature structure/molecule references, but no dependency or third-party runtime object was adopted because this task defines shared contracts only.
- Scope boundary: no format conversion execution, no atom identity inference, no topology repair, no reference-state consistency decision, no engine input materialization, no persistent structure store, no provider call, no real compute, no remote mutation, no dependency adoption, no scientific default change, no accepted claim, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0030` is completed and `SYS-T0031` is released as the next same-package task. Parallel `SYS-T0033` and `SYS-T0062` remain available. `SYS-T0032` remains blocked behind `SYS-T0031` and preserves its scientific-default hard gate.
- Validation: `TEST-0633` records RED missing shared structure model imports, GREEN focused structure selector, core contracts selector with 18 passed, payload index selector with 3 passed, required core package selector ending at 412 passed / 11 unrelated existing MCP failures, touched Ruff, py_compile, structured queue/plan check, text checks, repository contracts, and diff check.
- Process delta: slow point: public shared-contract slices still require synchronized queue, interface, component, OSS, PR, test, and task-log rows; repeated work: `SYS-T0029` and `SYS-T0030` both needed manual P008 closeout rows; reusable automation: a closeout-row scaffold remains useful but should be process-only, not mixed into a public-contract commit; proposed rule/script change: defer; apply now: no.

## SYS-T0031 conversion receipt contract fields

- Status: completed after extending the shared conversion receipt DTO.
- Operator: codex.
- Readiness note: this task has no hard gate and depends only on `SYS-T0030`. It stays inside `chem_compute_core` public contracts and does not implement converter adapters, topology repair, reference-state checks, persistence, or engine materialization.
- Summary: `ConversionReceipt` now records `input_format`, `output_format`, `conversion_tool_ref`, `conversion_profile_ref`, `atom_identity_map_ref`, `topology_changed`, and `topology_changes`. A topology-changing conversion must now carry warnings, so topology changes cannot be silently represented as ordinary conversions.
- Source anchors: `04_共性子程序/02_结构准备与结构转换子程序.md:14`; `04_共性子程序/03_跨程序组合与参考态校准.md:13`; `04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md:3`.
- Reuse decision: reused current Chem Compute `ConversionReceipt`, `DomainRef`, and `StructureUnitConversion` patterns. Open Babel, pymatgen, and ASE official docs were checked as mature conversion/I-O references, but no dependency, converter execution, or third-party object was adopted.
- Scope boundary: no format conversion execution, no atom mapping inference, no topology repair, no reference-state consistency decision, no persistent conversion receipt store, no engine input materialization, no provider call, no real compute, no remote mutation, no dependency adoption, no scientific default change, no accepted claim, no claim release, no final success, and no capability promotion.
- Queue outcome: `SYS-T0031` is completed and `SYS-T0032` is released as the next same-package task with its `scientific_default_or_method_profile` hard gate preserved. Parallel `SYS-T0033` and `SYS-T0062` remain available.
- Validation: `TEST-0634` records RED missing conversion receipt fields and silent topology-change guard, GREEN focused receipt selector, core contracts selector with 20 passed, required core package selector ending at 414 passed / 11 unrelated existing MCP failures, touched Ruff, py_compile, structured queue/plan check, text checks, repository contracts, and diff check.
- Process delta: slow point: P008 contract slices still require manual queue/interface/component/OSS/PR/test/task ledger synchronization; repeated work: `SYS-T0030` and `SYS-T0031` shared almost identical closeout shape; reusable automation: closeout-row scaffolding would help but must not be introduced inside this product-contract commit; proposed rule/script change: defer; apply now: no.

## SYS-T0032 reference-state consistency checks

- Status: completed as a standalone `scientific_default_or_method_profile` hard-gate task.
- Operator: codex.
- Readiness: `L2_capability_slice`; upstream `SYS-T0031` is completed. This task stays in `chem_compute_core`, consumes existing `ReferenceState`, `StructureUnitConversion`, `StructureConditionSet`, and `DomainRef` contracts, adds a local evidence-presence gate, and is implementation-allowed because it closes the registered comparison-consistency gap. It neither changes capability maturity nor treats fixture/contract evidence as scientific-result evidence.
- Summary: `ConsistencyCheck` now records compared and reference units plus condition signatures, rejects a missing or wrongly typed reference state, rejects missing or wrongly typed unit-transformation records, and requires a blocked/fail status with blockers when condition signatures differ. The structure-flow audit now records this local consistency gate as implemented.
- Source anchors: `04_共性子程序/02_结构准备与结构转换子程序.md:14`; `04_共性子程序/03_跨程序组合与参考态校准.md:13`; `04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md:3`.
- Reuse decision: reused existing Chem Compute Pydantic contracts and Pydantic validators. Official Pydantic validator documentation was reachable; installed Pydantic 2.13.4 is MIT. No new dependency, legacy code, or external conversion/scientific library was adopted.
- Scope boundary: no unit conversion execution, condition normalization, reference-state persistence, cross-engine scientific-comparability approval, method-profile change, engine input materialization, provider call, real compute, remote mutation, claim release, final success, or capability promotion.
- Queue outcome: `SYS-T0032` and `SYS-P008` are completed. `SYS-T0033` and `SYS-T0062` remain available; `SYS-T0033` is the next queue item and opens a separate runner/remote-port package.
- Validation: `TEST-0635` records RED wrong-kind reference/conversion refs accepted, GREEN focused selector passed 1 test, core contracts selector passed 21 tests, and touched Ruff/py_compile passed. The required core package selector collected 426 tests but was stopped during an unrelated local MCP catalog/runtime wait and produced no terminal pytest result.
- Process delta: slow point: the core package selector can block indefinitely in local MCP runtime tests unrelated to core DTO slices; repeated work: SYS-P008 closeouts require synchronized queue/interface/component/OSS/PR/test/task rows; reusable automation: no safe task-local change identified; proposed rule/script change: defer; apply now: no.

## SYS-T0033 runner-gap audit

- Status: completed as a standalone audit before the public runner-port contract gate.
- Operator: codex.
- Readiness: `L2_capability_slice`; dependencies `SYS-T0012`, `SYS-T0016`, and `SYS-T0020` are complete. The audit is implementation-allowed because it identifies a missing upstream production-execution capability without pretending that developer MCP tools or local no-op receipts close that gap. It changes no capability maturity and has no TaskGraph, final-input, remote, or write behavior.
- Summary: a private core audit now separates partial core runner ports, the authorization-gated in-memory `NoOpRunner`, partial ExecutionAttempt/lifecycle DTO coverage, missing ops-owned SSH/SLURM adapters, and partial cancellation/recovery planning. It records that MCP remote helpers remain developer tooling rather than product runner authority.
- Source anchors: `03_执行与数据/01_执行层.md:14`; `01_总系统/02_长期运行后台系统总流程.md:21`; `03_执行与数据/03_审批_门禁_权限_人工接管.md:14`.
- Reuse decision: reviewed Temporal, AiiDA, and NATS JetStream documentation and existing Chem Compute runner/audit patterns. Reused only current internal contracts/audit style; no dependency, legacy runner, queue runtime, scheduler adapter, or external code was adopted.
- Scope boundary: no Runner public-contract change, queue operation, SSH/SLURM probe, remote submission/cancellation/collection, authorization ticket use, local persistent write, real compute, claim release, final success, or capability promotion.
- Queue outcome: `SYS-T0033` is completed. `SYS-T0034` remains blocked and is a standalone `public_contract_change` task; `SYS-T0035` through `SYS-T0037` remain blocked behind it and their respective remote-execution gates. Parallel `SYS-T0062` remains available.
- Validation: `TEST-0636` records RED missing private audit module, GREEN focused audit selector passed 1 test, touched Ruff/py_compile passed, and repository contracts verified.
- Process delta: slow point: runner gap facts are split across core protocols, no-op fixtures, ops replay, and developer MCP audits; repeated work: the structure and runner audit tasks share a private static-audit pattern; reusable automation: defer because a generic audit framework would not reduce the next public-contract implementation complexity; apply now: no.

## SYS-T0062 storage-boundary audit

- Status: completed as a standalone audit before the database-or-storage-write gate.
- Operator: codex.
- Readiness: `L2_capability_slice`; dependencies `SYS-T0016` and `SYS-T0020` are complete. This task is implementation-allowed only as a P0 static audit: it reduces ambiguity on the storage closure path while preserving the need for a separately authorized local profile, object-store adapter, and vector-index boundary. It changes no capability maturity and performs no connection, write, or migration.
- Summary: a private core audit now separates local metadata/developer files, no-write placement planning, missing PostgreSQL profile and migration/rollback implementation, partial artifact-store contracts without S3/MinIO persistence, missing Qdrant persistence, and the implemented rule that event replay cannot be storage authority. `SOURCE_REGISTRY` now records that source metadata documentation is not a storage profile or secret store.
- Source anchors: `03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md:5`; `docs/14_REAL_COMPUTE_AUTHORIZATION.md`; `03_执行与数据/10_事件总线_队列主题_重放策略.md:14`.
- Reuse decision: reviewed PostgreSQL, MinIO, and Qdrant official documentation plus current Chem Compute contracts. Reused only existing storage-placement/audit patterns; no storage client, migration tool, object-store SDK, vector client, dependency, or legacy infrastructure was adopted.
- Scope boundary: no database profile, migration, rollback, PostgreSQL/MinIO/Qdrant connection, object/vector write, queue operation, network call, secret read, real compute, remote mutation, claim release, final success, or capability promotion.
- Queue outcome: `SYS-T0062` is completed and no `SYS-T####` task remains available. `SYS-T0063` through `SYS-T0065` remain blocked by `database_or_storage_write`; all later packages remain blocked by their declared dependencies and hard gates.
- Validation: `TEST-0637` records RED missing private audit module, GREEN focused audit selector passed 1 test, touched Ruff/py_compile passed, and repository contracts verified.
- Process delta: slow point: the prior repository verifier rejected the legitimate all-completed-or-blocked terminal queue state; repeated work: SYS-T0032, SYS-T0033, and SYS-T0062 exhausted their available tasks while preserving downstream hard gates; reusable automation: add a terminal queue consistency rule that requires every task to be completed or blocked and matches `available_task_ids` to task status; proposed rule/script change: update `tools/verify_repo_contracts.py` with `system_completion_queue_progress_error`; apply now: yes.

## SYS-T0034 runner port contracts

- Status: completed as a standalone `public_contract_change` task after explicit approval of the greenfield v1 shared execution contract.
- Readiness: `L2_capability_slice`; `SYS-T0033` is completed and authorization, artifact/provenance, and lifecycle inputs are already present. The task is implementation-allowed because it closes the registered missing shared-port contract without creating a TaskGraph node, selecting scientific methods, executing a subprocess, writing persistent state, calling SSH/SLURM, or performing remote mutation.
- Summary: `RunnerPort` is now the only formal execution protocol. Its typed request/result contracts cover submit, poll, log streaming, artifact collection, cancellation, queue states, timeout classification, and operational failure classification; every external-facing request carries `ComputeAuthorization`. `CalculationEngine` plus VASP, Gaussian, MD, and ML plugin lifecycle methods delegate through this port, while `NoOpRunner` no longer claims to implement the production contract.
- Source anchors: `03_执行与数据/01_执行层.md:14`; `01_总系统/02_长期运行后台系统总流程.md:21`; `03_执行与数据/03_审批_门禁_权限_人工接管.md:14`.
- Reuse decision: reviewed AiiDA scheduler documentation and MIT license evidence, Temporal Python SDK MIT license evidence, and existing Chem Compute `ExecutionPackage`, `CollectionPackage`, `ComputeAuthorization`, `NoOpRunner`, and Pydantic DTO patterns. Reused only current core contracts and Pydantic; no workflow engine, scheduler adapter, external dependency, legacy runner, or external code was adopted.
- Dependency and closure gates: the existing no-op runner remains explicit local/dry-run debt and the SSH/SLURM adapter remains missing behind `SYS-T0036`. This task creates no adapter and does not promote runner capability or make real execution admissible.
- Queue outcome: `SYS-T0034` is completed; `SYS-T0035` is available as the next same-package local fake-runner task. `SYS-T0036` remains a separate remote-mutation hard gate.
- Validation: RED failed on missing runner-port imports and then on missing observation authorization. GREEN task-relevant selector passed 41 tests across runner-port, runner-gap, no-op runner, core contracts, and foundation models; four-engine import/VASP delegation selector passed 8 tests; touched Ruff and py_compile passed. The required full core selector was stopped after repeated MCP-runtime waits without a terminal result and is not recorded as pass.
- Process delta: slow point: the full core selector can leave non-interruptible nested pytest processes when MCP catalog tests wait; repeated work: this is the second observed core-package selector stall after `SYS-T0032`; reusable automation: add a bounded focused-test timeout/cleanup path only as a process-only change; apply now: no.

## SYS-T0035 local fake runner

- Status: completed as the single safe follow-up after `SYS-T0034` in `INIT-0237`; `SYS-T0036` remains a separate `real_compute_or_remote_mutation` hard gate.
- Readiness: `L2_capability_slice`; it consumes the completed core `RunnerPort` contract and is implementation-allowed as a deterministic in-memory adapter for contract tests. It has no TaskGraph, scientific-default, persistence, subprocess, SSH/SLURM, remote, or capability-promotion behavior.
- Dependency and closure gates: local fake-runner state/log/artifact receipts improve contract replay only. The missing remote adapter and authorized execution path remain explicit dry-run debt and cannot be treated as production runner evidence.
- Reuse decision: reviewed AiiDA transport and Temporal Python documentation plus the current Chem Compute `RunnerPort`, `ComputeAuthorization`, and no-op runner patterns. Reused only the typed core boundary and standard-library in-memory state; no scheduler/workflow dependency, legacy runner, external code, subprocess, or remote operation was adopted.
- Validation: direct focused fallback passed 5 local fake-runner tests and the required ops package selector passed 23 tests after `tools/run_focused_tests.py` printed its plan but no pytest terminal summary. Touched Ruff, py_compile, queue structured check, text checks, repository contracts, and diff check passed at closeout.
- Queue outcome: `SYS-T0035` is completed. `SYS-T0036` and `SYS-T0037` remain blocked at the separate remote-mutation/real-compute gate; no SSH/SLURM skeleton or remote-smoke artifact was created.
- Process delta: slow point: the focused test wrapper can return without emitting its expected pytest terminal summary; repeated work: this is the third observed non-terminal wrapper result across core/ops selectors; reusable automation: add a bounded wrapper result/cleanup path only as a process-only change; apply now: no.

## SYS-T0036 SSH/SLURM adapter skeleton

- Status: claimed after the operator authorized use of available idle cluster resources through the existing MCP configuration. The task remains `L3_real_compute_or_infra`; a new task-specific authorization record is still required before any remote probe, file write, scheduler submission, collection, or cancellation.
- Readiness: the completed `SYS-T0034` shared `RunnerPort`, `SYS-T0035` local contract replay, current `yzw-cluster` MCP profile, and recorded prior smoke behavior provide the upstream contract and behavior reference. The new adapter must remain owned by `chem_compute_ops`, must not import the user-level MCP project or legacy packages, and must not bypass the shared runner port from any engine package.
- Closure and mock-debt gates: this task may add an authorization-enforcing adapter skeleton and dry-run tests. It cannot treat dry-run tests as remote validation or capability promotion; `SYS-T0037` owns the separately recorded authorized smoke path and real execution evidence.
- Verification plan: add tests proving absent/expired/wrong-profile authorization blocks before the injected remote transport sees a command; test submit, poll, logs, collection, cancellation, timeout, and failure classification through the existing `RunnerPort` contracts; then run focused ops tests, static checks, and repository contracts.
- Summary: `SshSlurmRunner` now implements the shared runner port through an injected remote-command transport. It requires an unexpired, profile/plugin/command/resource/stop-condition-scoped `ComputeAuthorization` before delegation; it covers Slurm submit, queue polling with accounting fallback, log reads, checksum receipt collection, cancellation, timeout, and failure classification without importing the user-level MCP implementation or opening a remote connection.
- Reuse decision: reviewed Python `subprocess` documentation, Paramiko documentation availability, current core runner contracts, and the configured Chem Compute MCP as a behavior reference. Selected a narrow injected transport port with no added dependency or legacy/user-level MCP import; the later deployment bridge owns actual MCP/SSH configuration.
- Validation: dedicated adapter selector passed 6 tests; required ops package selector passed 29 tests. Touched Ruff and py_compile passed. No remote command, SSH connection, scheduler operation, remote read/write, real compute, or capability promotion occurred.
- Queue outcome: `SYS-T0036` is completed in `INIT-0238`; `SYS-T0037` is released as the separately authorized current remote-smoke task.
- Process delta: slow point: non-interactive pytest output remains unreliable in this desktop shell; repeated work: terminal-mode pytest consistently returns a reliable summary; reusable automation: use terminal-mode focused pytest for affected package selectors until the wrapper is repaired; apply now: yes for this task's closeout commands.

## SYS-T0037 authorized remote smoke path

- Status: claimed after the operator authorized use of idle `yzw-cluster` resources. The smoke must use the existing Chem Compute MCP router and a newly created current ticket; expired historical tickets are not reusable authorization.
- Readiness: `L3_real_compute_or_infra`; `SYS-T0036` is completed. The real validation is limited to a single minimal scheduler lifecycle smoke, first checking node availability, then using one small owned job to prove submission, status, log read, artifact receipt, and cancellation boundary without running a scientific engine calculation.
- Current authorization scope: operator approval permits resource selection from idle nodes as needed. The task-specific ticket records the resources actually requested for this smoke, exact MCP actions, working-directory boundary, expected artifacts, and stop/rollback conditions so the run is observable and cancellable.
- Completion: current workspace source launched an independent Chem Compute MCP process, not the already-loaded installed MCP process. The first ticket was rejected by the current wildcard rule before any mutation; replacement ticket `auth.sys-t0037-slurm-runner-smoke-20260711-r2` was created from current source and passed the command, target, path, resource, artifact, and stop-condition gates.
- Real evidence: `cn7` was idle with all 52 CPUs free. Job `41293` used `compute`, 1 node, 1 task, 1 CPU, and `00:03:00` requested walltime. The scheduler verified workdir, command, stdout, and stderr paths under `/home/gengzi/yzw/chem_compute_system_smoke/20260711/SYS-T0037`; runtime observation returned `RUNNING` and the expected stdout marker. Owned-job cancellation then succeeded and `sacct` reported `CANCELLED by 1000`, elapsed `00:01:50`, node `cn7`, and 1 allocated CPU.
- Artifact and boundary record: SHA-256 receipts cover the remote submit script, stdout, and stderr. The stderr contains only the requested cancellation message. This was a non-science runner lifecycle smoke: no VASP, Gaussian, MD, or ML calculation, artifact promotion, scientific result, claim release, capability promotion, or remote cleanup/delete occurred.
- Queue outcome: `SYS-T0037` is completed in `INIT-0239`; `SYS-P009` is complete, and the next four independent package-entry audits are released. The remote runner capability remains open because the new `SshSlurmRunner` adapter is not yet bound to this real MCP/SSH transport.
- Process delta: slow point: the legacy `system_completion_plan.py` static bootstrap silently overwrote current claim state when invoked for help; repeated-risk source: a generator treated as a status command; reusable safeguard: default invocation now only displays help, and destructive bootstrap replacement requires `--write-static-bootstrap --force`; apply now: yes.
- Validation: current-source MCP protocol self-check exposed the required router tools; the real lifecycle recorded `cn7` idle state, submit receipt, scheduler workdir receipt, running status, stdout tail, cancellation, `sacct` terminal state, remote SHA-256 receipts, and authorization execution JSONL. Final local checks passed: `check_text_files.py docs/execution/COMPUTE_RUN_REGISTRY.md`, `check_structured_files.py docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.json`, `verify_repo_contracts.py`, safe queue-script help guard, and `git diff --check`.

## SYS-T0038 VASP preview-to-production audit

- Status: completed as an `L2_capability_slice` audit. Design requires VASP-owned structure/input, authorized execution preparation, output parsing/gates, and recovery; the audit exposes the current maturity without changing a method profile, default parameter, remote state, artifact store, or claim state.
- Dependency and closure gates: `SYS-T0032` shared reference-state checks and `SYS-T0037` authorized runner evidence are complete. Existing VASP capabilities remain fixture-only, preview-only, or contract-only, so no capability promotion or downstream scientific acceptance is allowed.
- Implementation: `audit_vasp_production_readiness` returns six testable entries: task-family/structure preview and input preview map to `SYS-T0039`; execution preview and runner-port delegation map to `SYS-T0040`; parser/analysis maps to `SYS-T0041`; recovery maps to `SYS-T0042`. Every entry and audit-level flag explicitly denies production readiness, scientific-result capability, and promotion.
- Reuse decision: the audit uses installed Pydantic plus current VASP modules. `pymatgen`, ASE, custodian, external workflow libraries, and legacy code were rejected because this task neither renders/parses VASP files nor adds scheduler/recovery behavior.
- Validation: RED import test failed because the audit API was absent; GREEN audit selector passed; direct VASP package suite passed 31 tests; touched Ruff and py_compile passed. No subprocess, filesystem materialization, remote operation, real compute, scientific default, dependency addition, artifact promotion, claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0038` is completed in `INIT-0240`; `SYS-T0039` is released but must remain a separate scientific-default/method-profile gate.

## SYS-T0043 Gaussian preview-to-production audit

- Status: completed as part of the `L2_capability_slice` production-readiness audit batch. The audit maps route/input, preflight/execution, parser/thermochemistry, and recovery to `SYS-T0044` through `SYS-T0047` and explicitly denies production readiness, scientific-result capability, and promotion.
- Boundary: no Gaussian method profile, route default, charge/spin policy, resource setting, input file, subprocess, remote action, artifact promotion, or capability promotion was added. `SYS-T0044` remains a separate scientific-default/method-profile gate.
- Reuse and validation: reused existing Gaussian module evidence and installed Pydantic; no external dependency or legacy code was adopted. RED imports were absent; GREEN audit selector and the direct Gaussian package suite passed, together with touched Ruff and py_compile checks.

## SYS-T0048 MD preview-to-production audit

- Status: completed as part of the `L2_capability_slice` production-readiness audit batch. The audit maps system preparation, backend/protocol execution, trajectory/analysis, and recovery to `SYS-T0049` through `SYS-T0052` and explicitly denies production readiness, scientific-result capability, and promotion.
- Boundary: no MD force field, solvent/box, constraint, backend, protocol default, trajectory generation, remote action, artifact promotion, or capability promotion was added. `SYS-T0049` remains a separate scientific-default/method-profile gate.
- Reuse and validation: reused existing MD module evidence and installed Pydantic; no external dependency or legacy code was adopted. RED imports were absent; GREEN audit selector and the direct MD package suite passed, together with touched Ruff and py_compile checks.

## SYS-T0053 ML preview-to-production audit

- Status: completed as part of the `L2_capability_slice` production-readiness audit batch. The audit maps dataset/input, training/evaluation, registry/active-learning, and external evaluation/recovery to `SYS-T0054` through `SYS-T0057` and explicitly denies production readiness, scientific-result capability, and promotion.
- Boundary: no dataset split, feature recipe, leakage threshold, model/training default, external evaluation, remote action, artifact promotion, or capability promotion was added. `SYS-T0054` remains a separate scientific-default/method-profile gate.
- Reuse and validation: reused existing ML module evidence and installed Pydantic; no external dependency or legacy code was adopted. RED imports were absent; GREEN audit selector and the direct ML package suite passed, together with touched Ruff and py_compile checks.

## SYS-T0039 deterministic VASP input renderer

- Status: completed as a separately gated `L2_capability_slice`. The renderer consumes explicit shared structure/coordinate objects, decision references, a versioned VASP method profile, caller-supplied INCAR/KPOINTS values, and a pseudopotential policy manifest; it supplies no scientific default.
- Implementation: `render_vasp_input_bundle` produces deterministic in-memory POSCAR, INCAR, KPOINTS, and `POTCAR.manifest.json` records with content hashes. It rejects missing policy, mismatched coordinates, non-periodic structures, invalid cells, ungrouped element order, unsupported method profiles, and unsafe INCAR values. The manifest retains only policy, potential references, and SHA-256 references, never POTCAR content.
- Reuse decision: existing Chem Compute contracts and preview boundaries were reused. Current-source MCP input behavior was treated as a behavior reference only. `pymatgen` is MIT and available in the managed runtime, but was not adopted because package dependency adoption is a separate gate; no legacy code was used.
- Validation: RED failed because the renderer API was absent. GREEN focused VASP selector passed 18 tests; touched Ruff, structured queue validation, repository contracts, and diff check passed. No network, subprocess, filesystem materialization, remote operation, real compute, scientific default, dependency addition, claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0039` is completed in `INIT-0242`; `SYS-T0040` is released and remains limited to preflight/submit packaging.
- Process delta: slow point: unscoped state replacement can alter a package rather than its intended task; reusable improvement: queue updates now need task/package identifiers in every patch hunk; apply now: yes.

## SYS-T0040 VASP preflight and runner submit package

- Status: completed as a no-side-effect `L2_capability_slice`. The preflight consumes the completed renderer's receipt plus caller-supplied approval, authorization, resource, and output expectations, then builds existing shared runner DTOs only when every gate passes.
- Implementation: `build_vasp_runner_submit_package` checks safe rendered input roles, materialized input roles, final-input approval, POTCAR policy, authorization expiry/plugin/profile/command scope, node/CPU/walltime budgets, and stop conditions. A blocked package contains no `RunnerSubmitRequest`; a passing one still explicitly denies runner dispatch and remote mutation.
- Reuse decision: reused current Chem Compute core runner contracts and VASP preview/preflight boundaries. Current-source MCP behavior was inspected only to prevent duplicate runner logic. No external or legacy dependency was adopted.
- Validation: RED import coverage preceded implementation. GREEN focused VASP selector passed 10 tests, including missing files, authorization command scope, resource budget, and stop-condition blockers; touched Ruff, queue structure, repository contracts, and diff check passed. No file materialization, local process, SSH/SLURM, remote action, real compute, scientific conclusion, or capability promotion occurred.
- Queue outcome: `SYS-T0040` is completed in `INIT-0243`; `SYS-T0041` is released for parser and post-processing work.
- Process delta: slow point: several VASP preflight boundaries independently require the same core request identities; repeated work: only this package currently constructs the no-dispatch handoff; reusable automation: none justified yet; proposed rule/script change: no; apply now: no.

## SYS-T0041 VASP parser and post-processing

- Status: completed as a fixture-bounded `L2_capability_slice`. The parser consumes only caller-supplied in-memory output text and existing artifact receipts, never a production workdir or remote path.
- Implementation: `parse_vasp_output_fixture_bundle` reads OUTCAR completion/energy/force markers, vasprun.xml terminal energy/forces, and CONTCAR structure summaries; it creates shared parsed-result, provenance, and evidence records. Malformed XML returns an explicit failed gate. `build_vasp_adsorption_energy_fixture_analysis` accepts explicit reference and method refs, performs arithmetic for engineering inspection, and keeps the result blocked from scientific use.
- Reuse decision: reused core result/evidence/provenance contracts, the existing OSZICAR replay boundary, and current-source MCP behavior as a reference only. The narrow standard-library parser was selected instead of a new dependency or complete VASP I/O replacement; no legacy code was used.
- Validation: RED import collection failed before the parser API existed. GREEN output selector passed 4 tests, including malformed XML and zero e_0 energy; full VASP package selector passed 43; touched Ruff, queue structure, repository contracts, and diff check passed. No collection, filesystem parsing of production workdirs, SSH/SLURM, remote action, real compute, claim release, scientific conclusion, or capability promotion occurred.
- Queue outcome: `SYS-T0041` is completed in `INIT-0244`; `SYS-T0042` is released for recovery policy work.
- Process delta: slow point: parser semantics have several independently testable format markers; repeated work: this is the first VASP output parser slice; reusable automation: none justified yet; proposed rule/script change: no; apply now: no.

## SYS-T0042 VASP recovery policy

- Status: completed as a local, review-only `L2_capability_slice`. Recovery plans classify a failure but have no authority to retry, restart, recollect, or mutate any system state.
- Implementation: `classify_vasp_failure` now distinguishes SCF/ionic nonconvergence, stale static-from-relax, missing artifact, queue/scheduler failure, parser ambiguity, reference-state absence, and unclassified terminal failure. Each recoverable branch supplies the required evidence and authorization blockers before its proposed next action; reference-state absence remains non-recoverable and science-blocked.
- Reuse decision: reused core `FailureRecord`/`RecoveryPlan`, existing VASP recovery policy, and current-source MCP behavior references. No third-party dependency or legacy code was adopted, and no engine-local runner, queue, artifact store, or authorization system was introduced.
- Validation: RED recovery coverage failed three missing classifications. GREEN recovery selector passed 5 tests; full VASP package selector passed 48; touched Ruff, queue structure, repository contracts, and diff check passed. No restart, artifact recollection, scheduler/SSH action, remote mutation, real compute, scientific conclusion, claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0042` and `SYS-P010` are completed in `INIT-0245`. The remaining VASP production gap is explicit authorized final-input, runner/collection, and real-validation evidence after cross-engine acceptance prerequisites.
- Process delta: slow point: recovery records need distinct failure semantics before they can safely share an operator workflow; repeated work: this is the first domain recovery completion slice; reusable automation: none justified yet; proposed rule/script change: no; apply now: no.

## SYS-T0044 Gaussian explicit GJF renderer

- Status: completed under the confirmed no-default policy. It renders caller-supplied method, basis, route, solvent, resources, charge/spin, and geometry as in-memory GJF text only.
- Validation: RED import then GREEN focused selector passed 7 with Ruff, queue structure, and repository contracts. No dependency, file write, runner, remote action, compute, claim release, or promotion occurred.

## SYS-T0045 Gaussian preflight and runner submit package

- Status: completed as a no-side-effect `L2_capability_slice`. The preflight consumes the completed Gaussian input preview plus caller-supplied final-input approval, materialized input manifest, authorization, resource envelope, expected artifacts, and submit command, then builds existing shared runner DTOs only when every gate passes.
- Implementation: `build_gaussian_runner_submit_package` checks input preview readiness, materialized `.gjf` presence, final approval, expected log/checkpoint/stdout/stderr roles, authorization expiry/plugin/profile/command scope, node/CPU/walltime budgets, and stop conditions. A blocked package contains no `RunnerSubmitRequest`; a passing one still explicitly denies runner dispatch and remote mutation.
- Reuse decision: reused current Chem Compute core runner contracts and Gaussian preview/preflight boundaries. Current-source MCP Gaussian runbook behavior was used only as a gate reference. No external dependency or legacy code was adopted.
- Validation: focused Gaussian domain-chain selector passed 10 tests, including missing final approval, missing `.gjf`, incomplete artifact expectations, authorization command scope, CPU budget, and stop-condition blockers; touched Ruff, queue structure, repository contracts, and diff check passed. No file materialization, local process, SSH/SLURM, remote action, real compute, scientific conclusion, claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0045` is completed in `INIT-0247`; `SYS-T0046` is released for Gaussian parser and thermochemistry work.
- Process delta: slow point: Gaussian submit gates repeat the same core request identity checks already needed by VASP; repeated work: second domain runner-submit preflight now shares the pattern; reusable automation: not yet, because parser and recovery tasks have different risk shapes; proposed rule/script change: no; apply now: no.

## SYS-T0046 Gaussian parser and thermochemistry

- Status: completed as a fixture-bounded `L2_capability_slice`. The parser consumes caller-supplied in-memory Gaussian log text and an existing artifact receipt, never a production workdir, remote path, or collected artifact store.
- Implementation: `parse_gaussian_log_fixture` now records route metadata, normal/error/incomplete termination status, SCF energy, full frequency list, imaginary-mode count, Gaussian thermochemistry corrections and sums, failure class, parser blockers, and evidence metadata. `analyze_gaussian_thermochemistry` exposes those parsed fields while keeping thermochemistry claims blocked behind authorized real-compute, reference-state, citation, and release gates.
- Reuse decision: reused the existing Gaussian toolkit parser as a base plus core parsed-result/evidence/provenance contracts. `cclib` remains an existing optional parser bridge and future deeper parser candidate, but no new dependency was adopted for this fixture-bound slice.
- Validation: RED parser selector failed on missing `route_metadata` and `termination_status`; GREEN parser selector passed 2 tests, domain-chain selector passed 10, and full Gaussian package selector passed 22. Touched Ruff, queue structure, repository contracts, and diff check passed. No artifact collection, production workdir parsing, SSH/SLURM, remote action, real compute, scientific claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0046` is completed in `INIT-0248`; `SYS-T0047` is released for Gaussian recovery policy work.
- Process delta: slow point: parser fixtures need compact but realistic thermochemistry markers; repeated work: VASP and Gaussian parsers now both use fixture-bound evidence packages; reusable automation: none justified until MD parser shape is known; proposed rule/script change: no; apply now: no.

## SYS-T0047 Gaussian recovery policy

- Status: completed as a local, review-only `L2_capability_slice`. Recovery plans classify failures and proposed next actions, but they do not authorize retry, restart, artifact transfer, queue actions, or remote mutation.
- Implementation: `classify_gaussian_failure` now maps SCF, optimization, frequency rerun, memory, walltime, malformed-output/parser, frequency-validation, evidence-gap, and unknown failures into explicit strategies: retry preparation requiring review and compute authorization, artifact recollection without rerun authority, science-blocked or negative-result handling, and manual triage.
- Reuse decision: reused existing core `FailureRecord`/`RecoveryPlan`/`GateResult` contracts and existing Gaussian toolkit recovery options where applicable. Custodian-style recovery remains a behavior reference only; no third-party dependency or legacy code was adopted.
- Validation: RED recovery selector failed 5 tests for missing policy distinctions. GREEN recovery selector passed 5 tests; full Gaussian package selector passed 27 after updating the older domain-chain strategy assertion. Touched Ruff, queue structure, repository contracts, and diff check passed. No checkpoint mutation, retry execution, artifact collection, SSH/SLURM, remote action, real compute, scientific conclusion, claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0047` and `SYS-P011` are completed in `INIT-0249`. Gaussian still needs real artifact collection/qualification, runner transport evidence, and authorized real-compute validation under `SYS-T0080` before production scientific readiness.
- Process delta: slow point: recovery-policy tasks repeat similar review-only blocker structures across engines; repeated work: VASP and Gaussian recovery classifiers now share the same local-policy shape; reusable automation: a small helper could eventually standardize recovery gate construction, but MD/ML recovery semantics are still pending; proposed rule/script change: no; apply now: no.

## SYS-T0049 MD system preparation

- Status: completed as a no-write, explicit-input `L2_capability_slice`. The system-preparation preview now requires caller-supplied method profile, topology asset, coordinate asset, solvent model, box spec, constraint profile, validation receipt, and compatible force-field refs before it can mark assets ready.
- Implementation: `MdSystemPreparationRequest` rejects force-field mismatches against topology-review metadata, rejects unsafe `auto/default` scientific refs, requires topology and coordinate asset refs to be listed in the system assets, and carries the explicit refs into `MdSystemPreparationPreview`. Missing topology evidence remains blocked and cannot be marked asset-ready.
- Reuse decision: reused existing core `ScientificSystem` and `TopologyReviewPacket` contracts plus the current MD preview boundary. OpenMM, GROMACS, LAMMPS, ParmEd, MDAnalysis, and MDTraj remain future adapter candidates; no dependency was adopted and no MD engine/tool was invoked.
- Validation: RED domain-chain selector failed 3 tests for missing explicit fields and missing force-field/default rejection. GREEN domain-chain selector passed 6 tests; full MD package selector passed 11; touched Ruff passed. No topology materialization, coordinate writing, backend execution, SSH/SLURM, remote action, real compute, scientific conclusion, claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0049` is completed in `INIT-0250`; `SYS-T0050` is released for the next MD protocol/backend package slice. ML `SYS-T0054` remains available in the queue but was not claimed.
- Process delta: slow point: scientific-default gates need explicit refs in tests before implementation; repeated work: VASP, Gaussian, and MD now all enforce caller-supplied scientific inputs at their first domain-preparation boundary; reusable automation: none yet, because MD protocol/backend still needs its own shape; proposed rule/script change: no; apply now: no.

## SYS-T0050 MD protocol and backend package

- Status: completed as a no-write, no-dispatch `L2_capability_slice`. The backend preview now exposes deterministic backend capability metadata, and protocol preview now emits a blocked runner-package preview only for compatible backend/resource/trajectory combinations.
- Implementation: added backend profiles for OpenMM, GROMACS, and LAMMPS as internal capability metadata; rejected candidate sets that cannot satisfy required features; added `MdResourceEnvelope`, `MdTrajectoryExpectation`, and `MdBackendRunnerPackage` DTOs; and blocked unsupported backend/feature, runner-profile, ensemble, and trajectory-format combinations before runner package emission.
- Reuse decision: reused existing MD preview boundaries and P0 side-effect rules. OpenMM, GROMACS, and LAMMPS remain behavior references/future adapters only; no dependency was added, no engine binary was called, and no installed MCP runtime was used for debugging.
- Validation: RED target selector failed 5 tests for missing backend capability fields, lammps feature rejection, and missing resource/trajectory runner-package DTOs. GREEN target selector passed 12 tests; full MD package selector passed 14; touched Ruff passed. No topology/protocol materialization, runner dispatch, SSH/SLURM, remote action, real compute, artifact-store write, scientific conclusion, claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0050` is completed in `INIT-0251`; `SYS-T0051` is released for trajectory ingest and analysis. ML `SYS-T0054` remains available but was not claimed.
- Process delta: slow point: protocol package tests need repeated no-dispatch boundary assertions; repeated work: VASP, Gaussian, and MD now all separate runner-package data from real runner submission; reusable automation: a later helper could standardize runner-package preview boundary checks after MD trajectory/recovery is complete; proposed rule/script change: no; apply now: no.

## SYS-T0051 MD trajectory ingest and analysis

- Status: completed as a parser-replay `L2_capability_slice`. Trajectory metrics fixtures now carry metric units, source-artifact evidence refs, provenance metric keys, and analysis summary unit/evidence metadata.
- Implementation: added MD fixture unit bindings for frame, time, sampling interval, MSD slope, candidate diffusion coefficient, replicate count, and energy drift; bound each metric to the source artifact id; recorded unit/evidence metadata in `EvidenceRecord` and `ProvenanceEvent`; and blocked unsupported unit systems in the trajectory quality gate and analysis gate.
- Reuse decision: reused existing core `ParsedResult`, `GateResult`, `EvidenceRecord`, and `ProvenanceEvent` contracts. MDAnalysis and MDTraj remain future production parser/analysis candidates; no dependency was added and no real trajectory file was read.
- Validation: RED MD package selector failed 2 tests for missing `unit_bindings` and unknown-unit blocking. GREEN MD package selector passed 15 tests; touched Ruff passed. No production-workdir read, MD engine invocation, artifact collection, SSH/SLURM, real compute, scientific conclusion, claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0051` is completed in `INIT-0252`; `SYS-T0052` is released for MD recovery policy. ML `SYS-T0054` remains available but was not claimed.
- Process delta: slow point: fixture metric tests need explicit unit/evidence assertions to avoid false science readiness; repeated work: VASP, Gaussian, and MD parser surfaces now bind parsed values to evidence metadata while preserving non-promotion; reusable automation: a small parser-evidence assertion helper could help later acceptance packs, but not yet enough repetition in MD; proposed rule/script change: no; apply now: no.

## SYS-T0052 MD recovery policy

- Status: completed as a review-only `L2_capability_slice`. MD recovery now separates stability retry preparation, missing trajectory artifact recollection, backend retry preparation, analysis rework or negative-result handling, system-preparation blockers, and operator triage.
- Implementation: added focused recovery tests and extended `classify_md_failure` with distinct strategies for unstable energy/stability failures, missing trajectory artifacts, backend/runner launch failures, analysis/parser/unit failures, topology/parameter failures, and unknown failures. All branches remain blocked by review and authorization gates before any side effect.
- Reuse decision: reused existing core `FailureRecord`, `RecoveryPlan`, and `GateResult` contracts. No recovery framework, scheduler helper, MD runtime, or dependency was added.
- Validation: RED MD package selector failed 6 recovery tests for generic strategy names and missing backend/analysis branches. GREEN MD package selector passed 21 tests; touched Ruff passed. No restart, retry, artifact recollection, queue action, SSH/SLURM, remote action, real compute, scientific conclusion, claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0052` is completed in `INIT-0253`; `SYS-P012` local MD production-chain slice is complete. Only ML `SYS-T0054` remains available, and it was not claimed because model setup is intentionally deferred.
- Process delta: slow point: recovery tasks repeat branch-specific test patterns across engines; repeated work: VASP, Gaussian, and MD now all have review-only recovery classifiers; reusable automation: not yet, because each engine's recovery semantics differ materially; proposed rule/script change: no; apply now: no.

## SYS-T0054 ML dataset and feature freeze

- Status: completed as a local `L2_capability_slice` under the scientific-default/method-profile gate. Dataset freeze now requires explicit split strategy and feature recipe refs before snapshot creation.
- Implementation: `DatasetSnapshot` now carries source SHA-256 records, split strategy, split refs with row counts, feature recipe, leakage check records, and reproducibility hashes for schema and row order. The freeze path rejects target-column leakage, split-column leakage, cross-split row-identity leakage, mutable tuple-field inputs, missing source evidence, missing columns, and unsupported split strategies. ML input preview now blocks target/feature/split specs that do not match the frozen snapshot.
- Reuse decision: reused the current Chem Compute ML preview surface and Pydantic models; inspected user-owned legacy dataset/split/DVC/MLflow provider paths as behavior references only; considered scikit-learn, DVC, MLflow, and DeepChem-style dataset/split concepts as future adapters. No legacy code, third-party code, or new dependency was adopted.
- Validation: RED dataset-freeze selector failed on missing `FeatureRecipeSpec`; GREEN dataset selector passed 6 tests and full ML package selector passed 11. Touched Ruff passed. No model download, training, benchmark execution, registry write, remote action, real compute, scientific conclusion, claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0054` is completed in `INIT-0254`; `SYS-T0055` is released for training/evaluation package work.
- Process delta: slow point: ML slices need repeated explicit method/profile refs in fixtures to avoid hidden defaults; repeated work: VASP, Gaussian, MD, and ML now all gate first production-chain objects with explicit refs; reusable automation: none yet, because training/evaluation will determine the reusable ML fixture builder shape; proposed rule/script change: no; apply now: no.

## SYS-T0055 ML training and evaluation package

- Status: completed as a local `L2_capability_slice`. The ML package now compiles a deterministic small-run training/evaluation package from the frozen input preview, explicit resource profile, stop conditions, model output contract, metric values, metric directions, and benchmark targets.
- Implementation: added ML-owned resource profile, stop-condition, model-output-contract, and metric-evidence DTOs; `compile_ml_training_evaluation_preview` now emits deterministic metric evidence, a stable determinism key, expected artifact roles, and a model-prediction `EvidenceRecord`. `analyze_ml_training_evaluation_package` reports metric evidence and keeps model registry review, external evaluation, and accepted-claim release blocked.
- Reuse decision: reused current Chem Compute ML/Pydantic and core evidence/gate contracts; inspected prior ML dataset/split/DVC/MLflow rows and legacy benchmark/provider behavior as references only; checked scikit-learn metrics, MLflow registry/dataset tracking, and DVC data/model versioning as future adapter candidates. No model was downloaded, no training framework or registry dependency was added, and no legacy code was copied.
- Validation: RED domain-chain selector failed 4 tests for missing `MlTrainingResourceProfile`, stop-condition, model-output-contract, metric-evidence, and analysis APIs. GREEN domain-chain selector passed 5 tests; full ML package selector passed 13; touched Ruff, queue structure, repository contracts, and diff check passed. No training execution, benchmark execution, model registry write, model download, remote action, real compute, artifact-store write, scientific conclusion, claim release, or capability promotion occurred.
- Queue outcome: `SYS-T0055` is completed in `INIT-0255`; `SYS-T0056` is released for model registry and active-learning bridge work.
- Process delta: slow point: ML package fixtures repeat resource/stop/metric boundary construction; repeated work: VASP, Gaussian, MD, and ML runner-adjacent packages now all separate typed execution packages from real dispatch; reusable automation: not yet, because `SYS-T0056` will decide whether metric/model-card fixture helpers should be shared; proposed rule/script change: no; apply now: no.

## SYS-T0056 ML model registry and active learning bridge

- Status: completed as a local `L2_capability_slice`. The active-learning bridge now packages a registry-review-only model card candidate plus evidence-bound campaign task proposals for ranked candidates.
- Implementation: added ML-owned selection criteria, model registry candidate, and campaign task proposal DTOs. `build_ml_active_learning_bridge` now requires explicit selection criteria, checks candidate uncertainty, binds training metric evidence to model-card and campaign-task proposals, emits side-effect-free campaign task candidates, and blocks proposal emission when uncertainty evidence is missing.
- Reuse decision: reused current Chem Compute ML training/evidence contracts and core evidence/gate models; checked MLflow model registry/model packaging docs and modAL/scikit-learn active-learning/calibration references as future adapter candidates. No MLflow, modAL, scikit-learn, BoTorch, registry dependency, training runtime, or legacy provider code was adopted.
- Validation: RED ML package selector failed 2 tests for missing `MlActiveLearningSelectionCriterion` and campaign-task/model-card outputs. GREEN ML package selector passed 14 tests; touched Ruff, queue structure, repository contracts, and diff check passed. No model registry write, model promotion, campaign task creation, external evaluation request, training execution, remote action, real compute, claim release, dependency adoption, or capability promotion occurred.
- Queue outcome: `SYS-T0056` is completed in `INIT-0256`; `SYS-T0057` is released for ML recovery policy work.
- Process delta: slow point: active-learning tests repeatedly construct the full dataset -> training -> bridge fixture chain; repeated work: ML downstream slices now need the same bounded fixture setup; reusable automation: a small ML fixture builder may be justified after `SYS-T0057` if recovery needs the same chain; proposed rule/script change: no; apply now: no.

## SYS-T0057 ML recovery policy

- Status: completed as a local `L2_capability_slice`. The ML recovery classifier now distinguishes retry-preparation from rejection for training, metric, external-evaluation, dataset-drift/leakage, registry, benchmark/feature, and unknown failures.
- Implementation: `classify_ml_failure` now maps training runtime/resource failures to authorization-gated retry preparation; external evaluation failures to traceable artifact recollection; bad metric/target failures to non-retryable benchmark review and negative/inconclusive result handling; and dataset drift/leakage to non-retryable holdout/leakage review. All branches still return `RecoveryPlan`/`GateResult` and perform no side effects.
- Reuse decision: reused current Chem Compute core recovery contracts and adjacent VASP/Gaussian/MD recovery patterns; inspected user-owned legacy ML benchmark/holdout/leakage and MLflow-provider behavior as behavior references only; checked MLflow, Ray Train, scikit-learn, DVC, and Evidently documentation as future adapter/behavior references. No dependency, vendor code, legacy code, model download, or training runtime was adopted.
- Validation: RED recovery selector failed 4 tests because training timeout, external-evaluation artifact failure, bad metrics, and dataset drift were not classified into the required retry/rejection branches. GREEN recovery selector passed 5 tests and full ML package selector passed 19 tests; touched Ruff and queue structure checks passed before ledger closeout. No training execution, benchmark execution, external evaluation request, registry write, remote action, real compute, artifact-store write, claim release, dependency adoption, or capability promotion occurred.
- Queue outcome: `SYS-T0057` is completed in `INIT-0257`; `SYS-P013` is complete and `SYS-T0058` is released for campaign orchestration gap audit.
- Process delta: slow point: recovery-policy tasks repeat branch-specific blocker/action assertions across engines; repeated work: VASP, Gaussian, MD, and ML now all use shared `RecoveryPlan` classifiers while keeping execution/retry authorization separate; reusable automation: not yet, because each engine still has materially different recovery semantics; proposed rule/script change: no; apply now: no.

## SYS-T0058 campaign orchestration gap audit

- Status: completed as a read-only `L2_capability_slice`. The campaign package now exposes a tested audit that maps hypothesis routing, multi-engine DAG scheduling, active-learning campaign admission, repair branch orchestration, and cross-engine dry-run evidence gaps to `SYS-T0059`, `SYS-T0060`, and `SYS-T0061`.
- Implementation: added `CampaignOrchestrationGap`, `CampaignOrchestrationGapAudit`, and `audit_campaign_orchestration_gaps`; exported the audit API; and kept each gap open with explicit non-goals so the audit cannot be mistaken for an implemented scheduler, repair loop, active-learning admission path, or dry-run e2e proof. During required validation, campaign no-op runner authorizations were aligned with the current VASP `RunnerPort` command preview and core `noop_runner_admission` ticket action.
- Reuse decision: reused existing campaign research-decision/task-graph/dry-run assets, ML active-learning proposals, and core repair contracts; inspected user-owned legacy mission loop/executor and ML orchestration provider behavior as references only; considered NetworkX, Dask, Prefect, and jobflow as workflow behavior references without adopting a dependency.
- Validation: RED audit selector first failed because the audit API was absent. GREEN audit selector passed 2 tests. The required campaign package selector initially failed 16 existing dry-run authorization tests, then passed 78 tests after the local no-op authorization alignment; touched Ruff, queue structure, repository contracts, and diff check passed. No scheduler implementation, proposal admission mutation, queue consumer, repair sandbox, remote action, real compute, artifact-store write, claim release, dependency adoption, or capability promotion occurred.
- Queue outcome: `SYS-T0058` is completed in `INIT-0258`; `SYS-T0059` is released for multi-engine DAG scheduler work while `SYS-P014` remains open.
- Process delta: slow point: broad package validation can expose stale local authorization fixtures unrelated to the new audit surface; repeated work: no-op runner and campaign dry-run must keep command previews and ticket actions identical across core, VASP, CLI, and tests; reusable automation: a later helper could derive runner-admission authorizations from the actual `MaterializedInputBundle`; proposed rule/script change: no; apply now: no.

## SYS-T0059 multi-engine DAG scheduler

- Status: completed as a local `L2_capability_slice`. The campaign package now has a pure scheduler surface for VASP/Gaussian/MD/ML DAG nodes that determines deterministic execution order, runnable nodes, pending dependencies, failure-blocked nodes, resource hints, and evidence refs.
- Implementation: added `CampaignDagNodeSpec`, node result/state/schedule DTOs, and `schedule_multi_engine_campaign_dag`; exported the scheduler API; retained the existing single-engine ResearchDecision task-graph compiler unchanged; and provided `to_workflow_graph()` projection back into core `WorkflowGraph`.
- Reuse decision: reused current core `WorkflowNode`/`WorkflowEdge`/`WorkflowGraph` contracts and campaign task-graph boundaries; inspected legacy mission loop/executor and ML orchestration provider status/step behavior as references only; checked NetworkX, Prefect, jobflow, and FireWorks official workflow/DAG semantics as references. No workflow runtime dependency, store, worker, queue, or legacy framework was adopted.
- Validation: RED scheduler selector failed because the scheduler API was absent. GREEN scheduler selector passed 3 tests; research-decision compatibility selector passed 30 tests; full campaign selector passed 81 tests; touched Ruff passed. No runner dispatch, queue consumer, remote action, real compute, durable store write, claim release, repair reentry, dependency adoption, or capability promotion occurred.
- Queue outcome: `SYS-T0059` is completed in `INIT-0259`; `SYS-T0060` is released for repair branch orchestration while `SYS-P014` remains open.
- Process delta: slow point: DAG state tests need explicit no-dispatch/no-promotion assertions even when they only manipulate local DTOs; repeated work: campaign and runner-adjacent slices repeatedly need actual-state enums separate from execution authority; reusable automation: not yet, because `SYS-T0060` repair branch semantics may need a different state helper; proposed rule/script change: no; apply now: no.

## SYS-T0060 repair branch orchestration

- Status: completed as a local, no-dispatch `L2_capability_slice`. The campaign package now exposes a repair-branch orchestration surface that turns repair validation evidence into explicit sandbox/verification states and mainline reentry permissions.
- Implementation: added `CampaignRepairBranchRequest`, `CampaignRepairBranchOrchestration`, and `orchestrate_campaign_repair_branch`; reused the existing core recovery-admission event plan; exported the campaign API; and added model validation that rejects manual attempts to let unverified branch results replace mainline state.
- Reuse decision: reused current Chem Compute `chem_compute_core.repair_contracts` instead of adding a new repair runtime or depending on `chem_compute_ops`; inspected legacy mission-loop/executor and ML orchestration-provider behavior as references only; checked custodian official recovery/validator workflow semantics as a behavior reference. No dependency, legacy code, sandbox runtime, patch runner, queue worker, or workflow engine was adopted.
- Validation: RED repair selector failed because the campaign repair orchestration API was absent. GREEN repair selector passed 3 tests after tightening the validation error to the high-risk mainline-state replacement field. Required campaign+ops selector passed 113 tests; touched Ruff, py_compile, queue structure, repository contracts, and diff check passed. No sandbox command execution, patch application, runner dispatch, queue consumer, remote action, real compute, durable write, claim release, dependency adoption, or capability promotion occurred.
- Queue outcome: `SYS-T0060` is completed in `INIT-0260`; `SYS-T0061` is released for campaign dry-run e2e while `SYS-P014` remains open.
- Process delta: slow point: repair orchestration tests need both result flags and model-tamper checks to avoid false mainline readiness; repeated work: campaign orchestration slices repeatedly separate local DTO state from execution authority; reusable automation: not yet, because `SYS-T0061` dry-run evidence may define a broader helper shape; proposed rule/script change: no; apply now: no.

## SYS-T0061 campaign dry-run e2e

- Status: completed as a local `L2_capability_slice` matching the task's explicit dry-run acceptance. The campaign package can now take research decision refs, a selected workflow ref, and at least two engine-family DAG nodes, run the local scheduler, and emit reportable evidence refs for a multi-engine campaign dry-run.
- Implementation: added `CampaignMultiEngineDryRunRequest`, `CampaignMultiEngineNodeEvidence`, `CampaignMultiEngineDryRunReceipt`, and `orchestrate_multi_engine_campaign_dry_run`; reused `schedule_multi_engine_campaign_dag` and core `WorkflowGraph` projection; exported the new API; and added validation that blocks single-engine dry-runs, nodes without expected evidence refs, dispatch approval, real-compute approval, persistent-write approval, and claim release.
- Reuse decision: reused existing Chem Compute campaign scheduler and core workflow contracts. Existing NetworkX, Prefect, jobflow, FireWorks, and legacy mission-loop/orchestration references remained behavior references only; no dependency, legacy code, workflow runtime, runner, queue worker, or store was adopted.
- Validation: RED dry-run e2e selector failed because the multi-engine dry-run API was absent. GREEN dry-run e2e selector passed 3 tests. Required campaign selector passed 87 tests; touched Ruff, py_compile, queue structure, repository contracts, and diff check passed. No runner dispatch, queue consumer, remote action, real compute, persistent write, claim release, dependency adoption, accepted scientific result, or capability promotion occurred because this queue item's acceptance is explicitly dry-run evidence.
- Queue outcome: `SYS-T0061` is completed in `INIT-0261`; `SYS-P014` is complete. The next queue package has no `available` task yet because `SYS-T0063` to `SYS-T0065` remain under the `database_or_storage_write` hard gate and should be handled as a separately authorized storage slice.
- Process delta: slow point: repeated local-only campaign slices can look like avoidance of real validation; repeated work: ledgers must distinguish acceptance-required dry-run from later authorized real execution; reusable automation: no new script yet; proposed rule/script change: none in this scoped commit, but the next storage/real-compute task should use an authorization record and real isolated resources by default; apply now: no.

## SYS-T0063 local metadata store profile

- Status: completed as an authorized local-storage `L2_capability_slice`. The system now has a core metadata-store profile contract and an ops-owned local SQLite adapter that can run migrations, write metadata records, roll back schema, and prove transaction failure leaves no partial records.
- Implementation: added core `MetadataStoreProfile`, `MetadataStoreMigration`, `MetadataStoreMigrationPlan`, `MetadataStoreRecord`, transaction and receipt DTOs, plus `build_local_metadata_store_profile`; added ops `apply_local_metadata_migrations`, `rollback_local_metadata_migrations`, `write_local_metadata_records`, and `read_local_metadata_record`; updated storage-boundary audit status from missing to partial for local metadata profile and local migration/rollback execution.
- Authorization: created `auth.sys-t0063-local-metadata-store-20260712` and execution JSONL. The allowed side effect is pytest temp local SQLite writes only. Shared PostgreSQL, MinIO/S3, Qdrant, NATS, Redis, SSH/SLURM, production data writes, destructive deletion, artifact promotion, claim release, and scientific-result acceptance remain blocked.
- Reuse decision: used Python standard-library `sqlite3` for the local isolated profile after checking official SQLite/Python transaction behavior and keeping production PostgreSQL as the ADR-defined target. No dependency, legacy code, object-store client, vector-store client, queue worker, or production database adapter was adopted.
- Validation: RED failed on missing metadata-store imports. GREEN local selectors passed 5 tests. Closeout selector passed 6 tests after correcting queue status; Ruff, py_compile, queue structure, and repository contracts passed. The broad requested core+ops selector ran once and produced 455 passed / 12 failed; the task-caused queue consistency failure was fixed, while remaining failures were existing Gaussian/structure/VASP MCP fixture failures outside the metadata-store implementation.
- Queue outcome: `SYS-T0063` is completed in `INIT-0262`; `SYS-T0064` and `SYS-T0065` remain blocked by storage-write gates for object-store and vector-index persistence.
- Process delta: slow point: broad core+ops validation includes unrelated MCP integration fixtures and took 34 minutes before surfacing unrelated failures; repeated work: storage tasks need a local authorized side-effect record before code; reusable automation: a future focused validation alias for storage slices would reduce noise; proposed rule/script change: no in this commit; apply now: no.

## SYS-T0064 local object store abstraction

- Status: completed as an authorized local-storage `L2_capability_slice`. The system now has a core object-store profile contract that can write bytes to content-addressed local `file://` paths only after authorization, namespace, and storage-budget checks pass.
- Implementation: added core `ObjectStoreProfile`, `ObjectStoreNamespacePolicy`, `ObjectStoreWriteRequest`, `ObjectStoreWriteReceipt`, `build_local_object_store_profile`, and `write_local_object_store_bytes`; the writer emits SHA-256 `ArtifactReceipt` metadata and denied receipts for unsafe namespace prefixes, missing tickets, or S3/shared profiles. Updated storage-boundary audit status details from protocol-only to local object-write partial coverage.
- Authorization: created `auth.sys-t0064-local-object-store-20260712` and execution JSONL. The allowed side effect is pytest temp local file writes only. MinIO/S3, shared object storage, PostgreSQL, Qdrant, NATS, Redis, SSH/SLURM, production data writes, destructive deletion, artifact promotion, claim release, and scientific-result acceptance remain blocked.
- Reuse decision: used Python standard-library `hashlib`/`pathlib` and existing Chem Compute `ArtifactReceipt` contracts; considered boto3, MinIO Python SDK, and fsspec as later adapter options but did not adopt a dependency because this task only implements the local contract and denied-write gate.
- Validation: RED failed on missing object-store imports. GREEN object-store selector passed 3 tests; storage-boundary selector passed 4 tests. Required core selector ran once and produced 427 passed / 12 failed; failures were existing Gaussian workfile indexing/remote timeout, Structure Packmol/canonical package, and VASP MCP preflight/acceptance fixture failures outside the object-store implementation. Ruff, py_compile, queue structure, and repository contracts passed.
- Queue outcome: `SYS-T0064` is completed in `INIT-0263`; `SYS-T0065` remains blocked by the storage-write gate for vector-index persistence.
- Process delta: slow point: broad core validation again spent about 24 minutes on unrelated MCP fixture failures; repeated work: storage slices repeatedly need the same authorization/test/evidence boilerplate; reusable automation: a focused storage-slice validation alias would reduce repeated command assembly; proposed rule/script change: no in this commit because adding another tool would broaden the scoped storage contract change; apply now: no.

## SYS-T0065 local vector index boundary

- Status: completed as an authorized local-storage `L2_capability_slice`. The system now has a knowledge-owned vector-index profile contract that can write/read fixture embeddings to local JSONL only after authorization, vector-count, storage-byte, and dimension checks pass.
- Implementation: added `VectorIndexProfile`, `VectorIndexRecord`, `VectorIndexWriteRequest`, `VectorIndexWriteReceipt`, `build_local_vector_index_profile`, `write_local_vector_index_records`, and `read_local_vector_index_records`; the writer emits denied receipts for missing tickets, dimension mismatch, or Qdrant/shared profiles. Updated `SOURCE_REGISTRY.md` and core storage-boundary audit from missing to partial for local vector-index coverage.
- Authorization: created `auth.sys-t0065-local-vector-index-20260712` and execution JSONL. The allowed side effect is pytest temp local JSONL writes only. Qdrant, shared vector storage, MinIO/S3, PostgreSQL, NATS, Redis, SSH/SLURM, production data writes, destructive deletion, artifact promotion, claim release, and scientific-result acceptance remain blocked.
- Reuse decision: considered Qdrant, FAISS, hnswlib, and ChromaDB. Selected a narrow local JSONL fixture index plus existing Chem Compute gates because this task only needs persistence-boundary proof and denial behavior; no dependency, model download, production vector client, or semantic ranking path was adopted.
- Validation: RED failed on missing vector-index imports. GREEN vector selector passed 4 tests; full knowledge selector passed 16 tests; storage-boundary selector passed 5 tests. Ruff, py_compile, queue structure, text checks, repository contracts, and diff check passed.
- Queue outcome: `SYS-T0065` and `SYS-P015` are completed in `INIT-0264`; `SYS-T0066` is now available.
- Process delta: slow point: none beyond normal ledger updates after the focused local tests; repeated work: storage authorization records now repeated across metadata/object/vector slices; reusable automation: a future storage-slice helper could generate authorization skeletons; proposed rule/script change: no because the storage package is now closed and the next package changes risk class; apply now: no.

## SYS-T0066 CLI/API workflow gap audit

- Status: completed as a read-only `L2_capability_slice`. The CLI package now has a structured audit surface that maps current `chem-compute` commands to required Mission creation, decision review, TaskGraph compile, submit, monitor/status, log inspect, artifact collect, cancel, evidence inspect, report preview, and repair reentry workflows.
- Implementation: added `chem_compute_cli.workflow_audit.audit_cli_workflow_gaps` with machine-readable current-command coverage, missing-command gaps, forbidden shortcut findings, and output-contract gaps. The audit explicitly keeps `SYS-T0067` public command implementation outside this task.
- Boundary: no public CLI command was registered, no Web/API server surface was added, no runner/SSH/SLURM/local subprocess path was introduced, no authorization behavior was loosened, no real compute ran, no persistent store was written, no scientific success or capability promotion was claimed.
- Reuse decision: reused the existing Typer-based CLI package and current Chem Compute command surfaces; no new CLI framework, dependency, third-party audit library, or legacy code was adopted.
- Validation: RED failed on missing `chem_compute_cli.workflow_audit`; GREEN audit selector passed 4 tests. Required CLI selector passed 17 tests after aligning stale dry-run expectations with the current formal `RunnerPort` wording.
- Queue outcome: `SYS-T0066` is completed in `INIT-0265`; `SYS-T0067` is released as available but remains gated by `public_contract_change`.
- Process delta: slow point: the CLI package test revealed stale `Runner` wording after the execution contract became `RunnerPort`; repeated work: future public-command tasks need the same workflow-gap map; reusable automation: the new audit function is the reusable map; proposed rule/script change: no separate tool is needed; apply now: no.

## SYS-T0067 mission and decision CLI commands

- Status: completed as a public-contract `L2_capability_slice`. The public `chem-compute` command family now includes `mission create` and `decision review` JSON commands.
- Implementation: added mission and decision Typer groups in `chem_compute_cli.main`. `mission create` delegates to campaign-owned `build_mission_seed`; `decision review` validates caller-supplied `ResearchDecisionPackageModel` JSON and delegates TaskGraph preview to `compile_research_decision_task_graph` only when the package is approved for TaskGraph planning. Updated the workflow audit so those surfaces are no longer reported missing.
- Boundary: this is a public CLI contract change, but it remains P0/local. The commands do not write authoritative state, compile final domain inputs, dispatch runners, call SSH/SLURM, submit jobs, mutate remote state, release claims, certify science, or promote capability.
- Reuse decision: reused existing Typer CLI wiring and existing campaign Mission/ResearchDecisionPackage/TaskGraph services. No new dependency, CLI framework, workflow runtime, schema engine, or legacy code was adopted.
- Validation: RED failed on missing `mission` and `decision` command groups. GREEN mission/decision selector passed 3 tests, workflow-audit selector passed 4 tests, and required CLI selector passed 20 tests.
- Queue outcome: `SYS-T0067` is completed in `INIT-0266`; `SYS-T0068` is released as available with `authorization_behavior` gate.
- Process delta: slow point: none after the workflow audit existed; repeated work: public CLI commands need standard JSON boundaries and no-side-effect fields; reusable automation: the command payload patterns can be reused by submit/monitor/cancel but authorization gates must be added there; proposed rule/script change: no; apply now: no.

## SYS-T0068 run CLI execution commands

- Status: completed as an authorization-gated `L2_capability_slice`. The public `chem-compute` command family now includes `run submit`, `run observe`, `run logs`, `run collect`, and `run cancel` JSON commands.
- Implementation: added the `run` Typer group in `chem_compute_cli.main`. The commands build shared core runner requests and delegate only to the existing ops `LocalFakeRunner`, with JSON receipts for missing authorization, non-local runner-profile blocking, submit, queue observation, log read, memory artifact collection, and cancellation. Updated the CLI workflow audit and CLI contract doc so submit, monitor/status, log inspect, artifact collect, and cancel are no longer reported as missing.
- Boundary: this changes authorization behavior for the CLI surface but remains local and non-production. No SSH/SLURM adapter was called, no local subprocess was started, no remote job was submitted or cancelled, no persistent state or object store was written, no real compute ran, no artifact was promoted, no scientific success was claimed, and no capability was promoted.
- Reuse decision: reused existing Typer CLI wiring, existing core `RunnerPort` request/result contracts, and existing `LocalFakeRunner`. No new dependency, scheduler client, SSH library, subprocess runner, remote adapter, or legacy code was adopted.
- Validation: RED failed on missing `run` command group and authorization behavior. GREEN run CLI selector passed 3 tests, workflow-audit selector passed 4 tests, and required CLI selector passed 23 tests.
- Queue outcome: `SYS-T0068` is completed in `INIT-0267`; `SYS-T0069` is released as available with no hard gate.
- Process delta: slow point: ledger updates remain heavier than the code slice; repeated work: public CLI slices need the same no-side-effect fields and audit updates; reusable automation: a small CLI command/audit consistency checker could reduce manual review after `SYS-P016`; proposed rule/script change: defer until the package closes; apply now: no.

## SYS-T0069 evidence and repair CLI commands

- Status: completed as a read-only `L2_capability_slice`, closing `SYS-P016`. The public `chem-compute` command family now includes evidence inspection, provenance trace, claim review, report projection coverage, and repair admission/verification/reentry receipt commands.
- Implementation: added `artifact inspect`, `provenance trace`, `claim review`, `ops repair-admit`, `ops repair-verify`, and `ops repair-reenter` in `chem_compute_cli.main`. The commands parse caller-supplied JSON into existing core evidence package, campaign-routed claim review, and ops repair contracts. Updated the workflow audit so evidence inspect, report preview, and repair reentry are no longer reported missing, and updated the CLI contract doc.
- Boundary: no evidence ledger, provenance store, claim store, report store, or authoritative state was written. No report was published, no claim was released, no patch was applied, no validation subprocess ran, no mainline state was replaced, no remote mutation occurred, no real compute ran, no accepted science was claimed, and no capability was promoted.
- Reuse decision: reused existing Typer CLI wiring, core evidence package/lineage helpers, campaign as the CLI-allowed service layer for knowledge claim-evidence binding, ops projection surface, and ops repair helpers. No new dependency, reporting framework, provenance database, workflow runtime, repair executor, validation runner, or legacy code was adopted.
- Validation: RED failed on missing `artifact`, `claim`, and repair command surfaces. GREEN evidence/repair CLI selector passed 3 tests, workflow-audit selector passed 4 tests, and required CLI selector passed 26 tests.
- Queue outcome: `SYS-T0069` and `SYS-P016` are completed in `INIT-0268`; `SYS-T0070` and `SYS-P017` are released as available.
- Process delta: slow point: repeated queue/ledger updates across adjacent CLI slices; repeated work: CLI command coverage and workflow-audit mapping must stay in sync; reusable automation: a focused CLI command/audit consistency checker is now useful after closing `SYS-P016`; proposed rule/script change: add later only if the next package repeats the same drift; apply now: no.

## SYS-T0070 projection and report gap audit

- Status: completed as a read-only `L2_capability_slice`. The ops projection surface now emits a machine-readable `projection_gap_audit` that maps current dry-run report output to result state, evidence level, claim ceiling, claim state, knowledge claim-support gate status, release-decision gaps, overclaim risks, and negative-result package field gaps.
- Implementation: added `build_projection_gap_audit` to `chem_compute_ops.projection_surface`, included its output in `build_projection_surface_from_dry_run_payload`, exported it from `chem_compute_ops`, and added the required ops package selector `packages/chem_compute_ops/tests/test_ops_projection_cli.py`.
- Boundary: no release decision gate was implemented, no negative-result package was created, no internal/external report was generated, no authoritative state or report store was written, no claim was released, no real compute ran, no remote action occurred, no dependency was adopted, and no capability was promoted.
- Reuse decision: reused the existing ops projection surface, core evidence/claim eligibility vocabulary already present in receipt payloads, and knowledge projection gate payloads already produced by the campaign dry-run path. No OSS package, report framework, policy engine, or legacy code was adopted.
- Validation: RED failed on missing `projection_gap_audit`. GREEN ops projection selector passed 1 test; existing CLI projection selector passed 1 test; touched-file Ruff and py_compile passed.
- Queue outcome: `SYS-T0070` is completed in `INIT-0269`; `SYS-T0071` is released as available.
- Process delta: slow point: design source anchors for appendix docs 39 and 41 were indexed but had no chunk bodies in the local design KB; repeated work: report tasks need the same result/evidence/release/negative-result boundary map; reusable automation: the new audit payload is the reusable map for `SYS-T0071` to `SYS-T0073`; proposed rule/script change: no separate script yet; apply now: no.

## SYS-T0071 release decision gate

- Status: completed as a local `L2_capability_slice`. The knowledge layer now has a release decision gate that classifies requested outputs as `draft`, `internal`, `publishable`, `rejected`, or `negative` from evidence level and claim eligibility, while keeping claim release as a separate non-performed action.
- Implementation: added `chem_compute_knowledge.release_decision` with `ReleaseDecisionRequest`, `ReleaseDecisionModel`, `ReleaseDecisionKind`, and `decide_release_decision`; exported the interface; and updated ops projection gap audit so a supplied release decision is consumed instead of reported missing.
- Boundary: no accepted claim object was created, no claim release was performed, no report was published, no negative-result package was created, no store was written, no real compute or remote action ran, no dependency was adopted, and no capability was promoted.
- Reuse decision: reused existing core evidence levels, claim eligibility ranks, and knowledge evidence record models. No external policy engine, rules framework, reporting framework, or legacy code was adopted.
- Validation: RED failed on missing release decision exports. GREEN knowledge+ops selector passed 53 tests; touched-file Ruff and py_compile passed.
- Queue outcome: `SYS-T0071` is completed in `INIT-0270`; `SYS-T0072` is released as available.
- Process delta: slow point: none in implementation; repeated work: release/negative/report tasks continue to need explicit no-claim-release fields; reusable automation: the release decision model becomes the reusable gate input for negative-result and final-report tasks; proposed rule/script change: no; apply now: no.

## SYS-T0072 negative result surface

- Status: completed as a read-only `L2_capability_slice`. The ops projection surface now emits a first-class `negative_result_surface` with package ID, trigger ref, negative result kind/class, reason, evidence refs, artifact refs, failure refs, recovery proposal refs, usable-output notes, forbidden claims, and next actions.
- Implementation: added `build_negative_result_surface_from_dry_run_payload`, included `negative_result_surface` in projection output, updated projection gap audit to audit the complete surface, and expanded ops projection tests for non-promotable, failed, rejected, and inconclusive outputs.
- Boundary: no report was published, no negative-result package was persisted, no recovery action was executed, no claim was released, no accepted science was claimed, no real compute or remote action ran, no dependency was adopted, and no capability was promoted.
- Reuse decision: reused the existing ops projection payload, release decision payload, evidence refs, gate/run status, and design NegativeResultPackage field shape. No external report/incident framework, rules engine, or legacy code was adopted.
- Validation: RED failed on missing `negative_result_surface` and incomplete negative-result fields. GREEN ops projection selector passed 3 tests; adjacent CLI projection selector passed 1 test; touched-file Ruff and py_compile passed.
- Queue outcome: `SYS-T0072` is completed in `INIT-0271`; `SYS-T0073` is released as available.
- Process delta: slow point: none; repeated work: report qualification fields now need one final wording guard rather than more gap scaffolding; reusable automation: the negative-result surface can feed final report projection; proposed rule/script change: no; apply now: no.

## SYS-T0073 final report projection

- Status: completed as a read-only `L2_capability_slice`. The ops projection surface now emits a `final_report_projection` object that binds authoritative refs, source citations, result wording level, claim eligibility ceiling, allowed/forbidden report sections, a negative-result ref, and a prohibited-phrase guard.
- Implementation: added an internal final-report projection builder to `chem_compute_ops.projection_surface`, included the object in dry-run projection output, and added an ops projection test proving overclaim wording is blocked when dry-run evidence tries to use accepted, scientific-conclusion, or external-release language.
- Boundary: no report was published, no report store was written, no claim release occurred, no negative-result package was persisted, no real compute or remote action ran, no dependency was adopted, no accepted science was claimed, and no capability was promoted.
- Reuse decision: reused existing ops projection payloads, result wording guard terms, evidence/gate/artifact/provenance refs, and the `SYS-T0072` negative-result surface. No external report framework, citation manager, policy engine, or legacy code was adopted.
- Validation: RED failed with `KeyError: 'final_report_projection'`. GREEN ops projection selector passed 4 tests; adjacent CLI projection selector passed 1 test; touched-file Ruff and py_compile passed.
- Queue outcome: `SYS-T0073` and `SYS-P017` are completed in `INIT-0272`; `SYS-T0074` and `SYS-P018` are released as available.
- Process delta: slow point: none; repeated work: report projection tasks now have enough tested fields for acceptance-matrix audit; reusable automation: no new script needed before `SYS-T0074`; proposed rule/script change: no; apply now: no.

## SYS-T0074 acceptance matrix gap audit

- Status: completed as an audit-only `L2_capability_slice`. `TEST_EVIDENCE.md` now lists every acceptance-matrix capability row, its current fixture/local selector, fixture-index status, and the missing production selector gap.
- Implementation: parsed the external design matrix `08_实施规格/07_ACCEPTANCE_TEST_MATRIX.yaml`, compared its 18 rows with existing test files, `fixtures/payload_library_index.json`, and current test evidence, then recorded the audit table under `SYS-T0074 acceptance matrix gap audit`.
- Boundary: no production selector was created, no fixture payload was added, no real compute or remote action ran, no persistent store was written, no claim was released, no dependency was adopted, and no capability was promoted.
- Reuse decision: reused the external design matrix, current fixture index, existing package tests, and existing `TEST_EVIDENCE` records. No external audit framework, data catalog dependency, or legacy code was adopted.
- Validation: initial repository-contract check failed while `SYS-T0074` was claimed and no task was available; after closeout queue update, repository contracts passed. Text, structured queue, and diff checks passed.
- Queue outcome: `SYS-T0074` is completed in `INIT-0273`; `SYS-T0075` is released as available.
- Process delta: slow point: acceptance-matrix audit required ad hoc parsing of the external design YAML and fixture index; repeated work: `SYS-T0075` will need the same matrix-to-selector map; reusable automation: build the selector tool in `SYS-T0075` rather than adding a temporary script here; proposed rule/script change: no separate change before the registered selector task; apply now: no.

## SYS-T0075 acceptance selector tool

- Status: completed as a local `L2_capability_slice`. The repository now has a focused acceptance selector command that lists or runs area-specific checks for core, runner, VASP, Gaussian, MD, ML, campaign, CLI, and report paths without defaulting to the full test suite.
- Implementation: added `tools/acceptance_selectors.py` with a selector registry, JSON/text listing, focused-runner command composition, and dry-run mode; added selector tests; and registered the tool in the repository contract artifact list.
- Boundary: no selector was promoted to production evidence, no fixture payload was added, no real compute or remote action ran, no persistent store was written, no claim was released, no dependency was adopted, and no capability was promoted.
- Reuse decision: reused `SYS-T0074` acceptance-matrix audit results and the existing `tools/run_focused_tests.py` entry point. No external test-management framework, fixture framework, scheduler, or legacy code was adopted.
- Validation: RED failed while the selector tool did not exist. GREEN selector tests plus the repository routing-contract selector passed 5 tests. Selector JSON listing and dry-run command output worked for the `report` area. Ruff, py_compile, structured queue check, text checks, repository contracts, and diff check passed.
- Queue outcome: `SYS-T0075` is completed in `INIT-0274`; `SYS-T0076` is released as available.
- Process delta: slow point: manual matrix-to-selector mapping has now been encoded once; repeated work: future acceptance rows can be added to the selector registry instead of re-parsing the audit by hand; reusable automation: the selector tool is the reusable automation; proposed rule/script change: no additional process change; apply now: no.

## SYS-T0076 fixture payload library completion

- Status: completed as a fixture-library `L2_capability_slice`. The root payload library now includes the 12 research-decision fixture files identified by `SYS-T0074`, and every payload index entry has explicit owner, expected behavior, validation command, authoritative refs, side-effect level, and qualification ceiling.
- Implementation: added research-question, research-context, candidate-workflow, workflow-score, method/modeling/parameter-decision, decision-package, and missing-ResearchDecisionPackage denial payloads under `fixtures/campaign/`; updated `fixtures/payload_library_index.json`; and strengthened the payload-index test to require those fixtures and verify their no-real-compute boundaries.
- Boundary: no fixture was promoted to production evidence, no real compute or remote action ran, no persistent store was written, no TaskGraph was compiled as success evidence, no claim was released, no dependency was adopted, and no capability was promoted.
- Reuse decision: generated static fixture payloads from current `chem_compute_campaign` and `chem_compute_lit` model builders, then stored the generated JSON as repository fixtures. No external fixture framework, data catalog, workflow engine, or legacy code was adopted.
- Validation: RED failed on missing `expected_behavior` and missing research-decision fixture paths. GREEN payload index selector passed 4 tests; campaign research-decision selector passed 30 tests. Structured queue, text checks, Ruff, py_compile, repository contracts, and diff check passed.
- Queue outcome: `SYS-T0076` is completed in `INIT-0275`; `SYS-T0077` is released as available.
- Process delta: slow point: creating static fixture payloads from live model builders is repeatable but still manual; repeated work: future fixture packs need the same index-entry metadata; reusable automation: no new generator is kept because this was a one-time payload-library completion; proposed rule/script change: no; apply now: no.

## SYS-T0077 acceptance evidence policy

- Status: completed as a policy/ledger `L2_capability_slice`, closing `SYS-P018`. `TEST_EVIDENCE.md` now classifies acceptance evidence into `fixture_local`, `local_contract`, `local_smoke`, `authorized_remote_smoke`, and `production_promotion_evidence`.
- Implementation: added the evidence-policy table to `TEST_EVIDENCE.md`, added a matching capability snapshot, updated queue state, and closed `GAP-017` while leaving real-compute validation in `GAP-018`.
- Boundary: no selector was executed as new scientific evidence, no fixture/local evidence was promoted, no real compute or remote action ran, no persistent store was written, no report was published, no claim was released, no dependency was adopted, and no capability was promoted.
- Reuse decision: reused the acceptance matrix, fixture index, selector tool, and completed fixture library as policy inputs. No external test-management, evidence-management, policy engine, or legacy code was adopted.
- Validation: text checks for `TEST_EVIDENCE.md` and `CAPABILITY_REGISTRY.md` passed, and closeout checks passed for queue structure, repository contracts, and diff check.
- Queue outcome: `SYS-T0077` and `SYS-P018` are completed in `INIT-0276`; `SYS-T0078` and `SYS-P019` are released as available with `real_compute_or_remote_mutation` gate.
- Process delta: slow point: evidence terminology was scattered across task rows and ledgers; repeated work: real-compute tasks must state evidence class before claiming readiness; reusable automation: no script change needed because the policy table is compact and durable; proposed rule/script change: no; apply now: no.

## SYS-T0078 real-compute authorization packets

- Status: completed as a real-compute authorization `L3_real_compute_or_infra` planning slice. Four authorization packets now cover the upcoming VASP, Gaussian, MD, and ML validation tasks in `SYS-P019`.
- Implementation: added separate authorization YAML records with purpose, operator, baseline code version, runner profile, allowed task families, allowed roots, idle-resource policy, storage limits, allowed commands, expected artifacts, stop conditions, expiration, and audit destinations; added planned authorization-only rows to `COMPUTE_RUN_REGISTRY.md`.
- Boundary: this task prepared authorization only. No SSH command, SLURM command, model download, training command, engine run, remote mutation, artifact transfer, parser/qualification run, claim release, accepted scientific result, or capability promotion occurred.
- Reuse decision: reused the existing Chem Compute authorization record shape, compute-run registry, prior real-smoke authorization examples, and the design end-to-end sample anchors. No external dependency, policy engine, workflow engine, scheduler framework, or legacy code was adopted.
- Validation: structured checks passed for the queue JSON and four YAML authorization files; text checks passed for compute-run registry, queue Markdown, and closeout ledgers; repository contracts and diff check passed.
- Queue outcome: `SYS-T0078` is completed in `INIT-0277`; `SYS-T0079` is released as available for authorized VASP validation while later Gaussian, MD, ML, and promotion tasks remain blocked by their dependencies.
- Process delta: slow point: cross-engine authorization rows are verbose but necessary before real side effects; repeated work: the same planned-row pattern will be used by `SYS-T0079` to `SYS-T0082` before execution records are appended; reusable automation: no new script yet because one batch of four packets is still manageable; proposed rule/script change: no; apply now: no.

## SYS-T0079 authorized VASP validation

- Status: completed as an authorized real-compute `L3_real_compute_or_infra` smoke. Current-source Chem Compute MCP code staged a minimal Si VASP relax bundle, submitted Slurm job `41299`, monitored scheduler plus VASP output progress, collected artifacts, parsed outputs, and recorded execution evidence.
- Implementation: updated the VASP authorization packet with current code/version and machine-checkable monitor/artifact scopes; used the scoped roots `/home/gengzi/yzw/vasp/projects/chem_compute_sys_p019/vasp/sys_t0079_si_relax_smoke` and `B:\Chem_Compute\work\SYS-P019\vasp\sys_t0079_si_relax_smoke`; recorded two execution JSONL rows, including the first no-job submit failure caused by stale partition `52cores` and the successful retry on `cn7/52cores2`.
- Outcome: job `41299` completed with `ExitCode=0:0`, `RunTime=00:00:09`, 1 node, 52 tasks, and 52 CPUs. OUTCAR, OSZICAR, CONTCAR, vasprun.xml, Slurm output, submit script, provenance, and stage manifest were collected with hashes. `vasp_acceptance_check` returned `accepted`; `vasp_acceptance_by_family` stayed `rejected` because product-level convergence/reference/evidence refs are intentionally absent.
- Boundary: this is operator smoke evidence only. It does not expose POTCAR content, approve final scientific inputs, compute adsorption/reference-state evidence, promote artifacts, release claims, publish a result, or promote capability maturity.
- Reuse decision: reused existing Chem Compute MCP staging, safe-submit, remote cluster, collection, parser, acceptance, authorization, and registry code plus the prior Si relax smoke shape as an internal behavior reference. No installed MCP runtime, external dependency, new scheduler framework, or legacy package was used.
- Validation: real remote lifecycle evidence is recorded in `examples/compute_authorizations/auth.sys-t0078-vasp-validation-20260712.execution.jsonl` and `COMPUTE_RUN_REGISTRY.md`; closeout checks are recorded in `TEST-0681`.
- Queue outcome: `SYS-T0079` is completed in `INIT-0278`; `SYS-T0080` is released as available for authorized Gaussian validation.
- Process delta: slow point: cluster partition metadata drift caused a first no-job submit failure; repeated work: real validation tasks need current partition topology before rendering submit scripts; reusable automation: prefer deriving partition from `remote_node_status.eligible_partitions` rather than CPU-count naming; proposed rule/script change: update submit helper in a later code task to prefer scheduler-reported partitions; apply now: no, because this task is a scoped VASP validation closeout and the metadata correction is recorded.

## SYS-T0080 authorized Gaussian validation

- Status: completed as an authorized real-compute `L3_real_compute_or_infra` smoke. Current-source Chem Compute MCP code staged a minimal H2 Gaussian single-point bundle, submitted Slurm job `41300`, monitored scheduler plus Gaussian log progress, collected artifacts, parsed the log, ran the single-point gate and checkpoint check, and recorded execution evidence.
- Implementation: updated the Gaussian authorization packet with current target/resource/command metadata required by the semantic authorization checks; used the scoped roots `/home/gengzi/yzw/gaussian/projects/SYS-P019/gaussian/sys_t0080_h2_sp_smoke/h2_sp` and `B:\Chem_Compute\work\SYS-P019\gaussian\sys_t0080_h2_sp_smoke`; recorded the first pre-submit naming-contract block and the successful retry with logical task `h2_sp`.
- Outcome: job `41300` completed with `ExitCode=0:0`, `RunTime=00:00:06`, 1 node, 1 task, and 52 CPUs on `cn7/52cores2`. The full collection manifest contains `h2_sp.gjf`, `h2_sp.log`, `h2_sp.chk`, stdout/stderr, submit script, and provenance hashes. `gaussian_parse_log_summary` returned `normal_termination=true`, `failure_class=none`, and `last_scf_energy_hartree=-1.11675930751`; `gaussian_gate_single_point` returned `PASS`; `gaussian_check_chk` returned `ok`.
- Boundary: this is operator smoke evidence only. It does not approve final scientific inputs, promote artifacts, release claims, publish a result, or promote capability maturity. The code graph was fully rebuilt for metadata freshness, but its `git_head_sha` field still lagged HEAD due tool metadata behavior; graph content was refreshed and did not block execution.
- Reuse decision: reused existing Chem Compute MCP staging, canonical Gaussian submit, remote cluster, collection, parser, gate, checkpoint, authorization, and registry code plus the prior H2 smoke shape as an internal behavior reference. No installed MCP runtime, external dependency, new scheduler framework, or legacy package was used.
- Validation: real remote lifecycle evidence is recorded in `examples/compute_authorizations/auth.sys-t0078-gaussian-validation-20260712.execution.jsonl`, `B:\Chem_Compute\work\SYS-P019\gaussian\sys_t0080_h2_sp_smoke\sys_t0080_artifact_manifest.json`, and `COMPUTE_RUN_REGISTRY.md`; closeout checks are recorded in `TEST-0682`.
- Queue outcome: `SYS-T0080` is completed in `INIT-0279`; `SYS-T0081` is released as available for authorized MD validation.
- Process delta: slow point: authorization metadata had to be corrected to satisfy both old Gaussian readiness actions and newer semantic scope checks; repeated work: real validation tasks need machine-readable resource and low-level action aliases in authorization packets; reusable automation: add a later authorization-packet linter that checks `validate_authorization_ticket_scope` against planned resources before execution; proposed rule/script change: no immediate script change in this scoped real-compute closeout; apply now: no.

## SYS-T0081 authorized MD validation

- Status: completed as an authorized real-compute `L3_real_compute_or_infra` smoke. Current-source Chem Compute MCP code materialized a toy GROMACS input bundle, submitted owned Slurm jobs under the MD authorization packet, monitored scheduler/log evidence, collected artifacts, generated a manifest, and recorded execution evidence.
- Implementation: updated the MD authorization packet with current code version, top-level target, machine-checkable resource/path/action metadata, and bounded retry allowance for metadata corrections. Used scoped roots `/home/gengzi/yzw/md/projects/SYS-P019/md/sys_t0081_gromacs_smoke` and `B:\Chem_Compute\work\SYS-P019\md\sys_t0081_gromacs_smoke_job_41305`.
- Outcome: jobs `41301` through `41304` exposed real metadata/script drift before successful closeout: Slurm spool cwd, `SLURM_SUBMIT_DIR` mismatch, missing module-provided `libfftw3f.so.3`, and a post-run artifact-name mismatch. Job `41305` completed on `cn7/52cores2` with `ExitCode=0:0`, `RunTime=00:00:06`, 1 node, 1 task, and 52 CPUs. GROMACS `2022.2` ran a 10-step toy Argon trajectory and collected `ar2.tpr`, `ar2.trr`, `ar2.edr`, `ar2.log`, `ar2out.gro`, version output, scheduler files, and manifest hashes.
- Boundary: this is operator MD backend scheduler smoke evidence only. It does not prove diffusion coefficient quality, sampling adequacy, production MD readiness, artifact promotion, claim release, publication readiness, or capability promotion.
- Reuse decision: reused existing Chem Compute current-source MCP authorization, remote shell, scheduler, transfer, and execution-record functions plus GROMACS installed on `yzw-cluster`. No installed MCP runtime copy, external dependency adoption, new scheduler framework, legacy package, or fake simulator was used.
- Validation: real remote lifecycle evidence is recorded in `examples/compute_authorizations/auth.sys-t0078-md-validation-20260712.execution.jsonl`, `B:\Chem_Compute\work\SYS-P019\md\sys_t0081_gromacs_smoke_job_41305\sys_t0081_artifact_manifest.json`, and `COMPUTE_RUN_REGISTRY.md`; closeout checks are recorded in `TEST-0683`.
- Queue outcome: `SYS-T0081` is completed in `INIT-0280`; `SYS-T0082` is released as available for authorized ML validation.
- Process delta: slow point: GROMACS cluster metadata needed several real scheduler attempts to converge; repeated work: real engine validation needs preflight that checks batch cwd, module initialization, dynamic libraries, and expected artifact names before consuming a full queue attempt; reusable automation: add a later MD backend preflight/linter around module initialization and artifact expectations; proposed rule/script change: no immediate script change in this scoped real-compute closeout; apply now: no.

## SYS-T0082 authorized ML validation

- Status: completed as an authorized local real-training `L3_real_compute_or_infra` smoke, closing `SYS-P019`. A current-source `chem_compute_ml` dataset snapshot/input/training-evidence chain was used with installed scikit-learn `LinearRegression` to train and evaluate a deterministic 12-row CPU smoke under the ML authorization packet.
- Implementation: wrote the run under `B:\Chem_Compute\work\SYS-P019\ml\sys_t0082_sklearn_smoke_20260712` and the model artifact under `B:\Chem_Compute\models\SYS-P019\sys_t0082_sklearn_smoke_20260712`; recorded execution JSONL in `examples/compute_authorizations/auth.sys-t0078-ml-validation-20260712.execution.jsonl`; synchronized stale package metadata so `SYS-P019` is completed and `SYS-P020`/`SYS-T0083` are available.
- Outcome: the run produced a dataset snapshot, input preview, training metric evidence object, analysis gate, model-card candidate, predictions, runtime environment file, trained `joblib` model, and artifact manifest. Validation MAE and test MAE were `2.22e-16`, test R2 was `1.0`, and resource usage was local CPU with 8 visible CPUs, 8 train rows, 2 validation rows, 2 test rows, and about 0.13s wall time.
- Boundary: this is operator local training smoke and model-prediction evidence only. It does not download public weights, write a model registry, request external evaluation, promote artifacts, release claims, prove scientific usefulness, publish a result, or promote capability maturity.
- Reuse decision: reused current Chem Compute ML contracts and the existing B-drive environment's scikit-learn `1.9.0` runtime as an execution dependency only; package metadata records `License-Expression=BSD-3-Clause`. No third-party code was copied, no production dependency was added, no legacy code was imported, and no installed Chem Compute MCP runtime was used.
- Validation: real local training evidence is recorded in the execution JSONL, `B:\Chem_Compute\work\SYS-P019\ml\sys_t0082_sklearn_smoke_20260712\sys_t0082_artifact_manifest.json`, `COMPUTE_RUN_REGISTRY.md`, and `TEST-0684`; required closeout checks passed.
- Queue outcome: `SYS-T0082` and `SYS-P019` are completed in `INIT-0281`; `SYS-T0083` and `SYS-P020` are released as available for promotion-readiness audit.
- Process delta: slow point: the ML smoke script had to correct package license metadata after first reading only the legacy `License` field; repeated work: real validation tasks need execution-environment license/version capture; reusable automation: later add a tiny environment-metadata helper that reads `License-Expression` before `License`; proposed rule/script change: no immediate repo script change in this scoped closeout; apply now: no.

## SYS-T0083 promotion readiness audit

- Status: completed as an audit-only `L2_capability_slice`. The audit compares the accepted selector policy, real-compute authorization records, VASP/Gaussian/MD/ML smoke evidence, capability registry snapshots, and open production gaps before any capability promotion is attempted.
- Implementation: added the `SYS-T0083 promotion readiness audit` table to `TEST_EVIDENCE.md`, added a matching capability-registry snapshot, updated `GAP-019`, synchronized the system-completion queue, and refreshed the plan's next-task metadata.
- Outcome: the audit identifies narrow candidates for the next hard gate: authorization/recording workflow evidence, evidence-ceiling governance, and authorized smoke evidence classifications. It also keeps VASP, Gaussian, MD, ML, storage, queue/replay, CLI/API, report, claim release, and runbook surfaces blocked until their missing production evidence and promotion records exist.
- Boundary: this task does not promote capability maturity, treat smoke runs as scientific success, release claims, publish reports, write production stores, run new compute, mutate remote infrastructure, adopt dependencies, or use the installed Chem Compute MCP runtime.
- Reuse decision: reused current `TEST_EVIDENCE.md`, `CAPABILITY_REGISTRY.md`, `PRODUCTION_GAP_LEDGER.md`, and `SYS-P019` real-validation records. No external evidence-management tool, promotion framework, legacy package, or installed runtime copy was used.
- Validation: closeout checks are recorded in `TEST-0685`.
- Queue outcome: `SYS-T0083` is completed in `INIT-0282`; `SYS-T0084` is released as available and remains a separate `capability_promotion` hard gate.
- Process delta: slow point: stale next-task metadata appeared in both the queue and plan after the prior real-compute closeout; repeated work: each queue task closeout must update machine-readable and human-readable next-task metadata together; reusable automation: existing structured and text checks catch syntax but not stale wording; proposed rule/script change: no immediate script change because this was a small metadata sync; apply now: no.

## SYS-T0084 eligible capability promotion

- Status: completed as a bounded `capability_promotion` hard-gate task. Three narrow internal capabilities are promoted: evidence-ceiling governance, real-compute authorization/execution-record workflow, and authorized smoke evidence classifications.
- Implementation: added `PROM-SYS-T0084-001` through `PROM-SYS-T0084-003` to `CAPABILITY_REGISTRY.md`; added `IF-0140` to `INTERFACE_REGISTRY.md`; added the `Capability promotion evidence gate` component row; updated `TEST_EVIDENCE.md`, `GAP-019`, queue metadata, and plan next-task metadata.
- Outcome: future tasks may cite the promoted capabilities only as internal governance and operator-lifecycle evidence. They may not use them as production scientific validation, artifact promotion, final-input approval, report publication, or claim release evidence.
- Boundary: VASP, Gaussian, MD, ML production chains, production stores, queue/replay, CLI/API workflow, reporting, claim release, and production runbook surfaces remain not promoted. No new real compute, remote mutation, production-store write, dependency adoption, installed MCP runtime use, report publication, claim release, or scientific result upgrade occurred.
- Reuse decision: reused the `SYS-T0083` audit, `SYS-P019` real validation evidence, existing registries, and current evidence-policy records. No external promotion framework, legacy package, runtime dependency, or installed MCP copy was used.
- Validation: closeout checks are recorded in `TEST-0686`.
- Queue outcome: `SYS-T0084` is completed in `INIT-0283`; `SYS-T0085` is released as available for production runbook work.
- Process delta: slow point: promotion records are verbose but needed to keep downstream use narrow; repeated work: future promotions need the same evidence/ref/rollback/downstream-use fields; reusable automation: no script change yet because this is the first promotion-record batch; proposed rule/script change: consider a later promotion-record linter only if another promotion batch repeats the same manual checks; apply now: no.

## SYS-T0085 production runbook

- Status: completed as a runbook/documentation `L2_capability_slice`. `docs/execution/PRODUCTION_RUNBOOK.md` now describes the current operator workflow after the bounded internal promotion gate.
- Implementation: created a runbook covering mission creation, decision review, authorization, submit, monitor, logs, collect, evidence inspection, report projection, recovery and reentry, cancel/shutdown, and closeout.
- Outcome: the runbook gives command shapes, expected evidence, stop conditions, and rollback notes while preserving that real remote execution remains authorization-gated and that scientific production chains remain unpromoted.
- Boundary: no code behavior changed, no real compute ran, no remote infrastructure was touched, no production store was written, no artifact was promoted, no report was published, no claim was released, no dependency was adopted, and no installed MCP runtime copy was used.
- Reuse decision: reused existing CLI command tests and the `SYS-T0084` promotion records to keep commands and evidence ceilings aligned with current implementation. No external runbook framework or legacy workflow package was adopted.
- Validation: closeout checks are recorded in `TEST-0687`.
- Queue outcome: `SYS-T0085` is completed in `INIT-0284`; `SYS-T0086` is released as available for final system-completion plan closeout.
- Process delta: slow point: existing CLI commands are usable but still need explicit boundary language around real remote execution; repeated work: future runbooks should cite command tests before listing CLI syntax; reusable automation: no immediate script change because text and contract checks cover the new runbook; proposed rule/script change: no; apply now: no.

## SYS-T0086 final system-completion closeout

- Status: completed as the final system-completion queue closeout. The detailed queue now has `20/20` packages completed, `86/86` tasks completed, no available tasks, and no blocked tasks.
- Implementation: synchronized `AGENT_SYSTEM_COMPLETION_PLAN.json/.md` from the detailed queue evidence, marked the plan `completed`, set all `SYS-P###` rows to completed with their package-level commit refs, completed `SYS-T0086`, closed `SYS-P020`, closed `GAP-019`, and updated the repository contract verifier so an all-completed system queue is a valid terminal state.
- Outcome: `AGENT_SYSTEM_COMPLETION_QUEUE` is no longer open. The final plan cites `INIT-0205` through `INIT-0285` package evidence and preserves explicit boundaries for non-promoted scientific-production and release surfaces.
- Boundary: this closes the human-curated system-completion queue only. It does not upgrade VASP/Gaussian/MD/ML scientific production chains, production stores, queue/replay, report publication, claim release, or any result beyond the evidence recorded in the registries. No new real compute, remote mutation, production-store write, artifact promotion, report publication, claim release, dependency adoption, or installed MCP runtime use occurred.
- Reuse decision: used the detailed `SYS-T####` queue as the source of truth and synchronized stale plan metadata from already recorded task evidence. No design rediscovery, external tool, legacy package, or installed runtime copy was used.
- Validation: focused repository-verifier tests and closeout checks are recorded in `TEST-0688`.
- Queue outcome: `SYS-T0086`, `SYS-P020`, and the full `AGENT_SYSTEM_COMPLETION_QUEUE` are completed in `INIT-0285`; no next available queue task remains.
- Process delta: slow point: package-level plan metadata lagged behind the detailed queue; repeated work: package closeout should be generated from the detailed queue before final closeout; reusable automation: a future metadata-sync check could compare plan batch status against queue package status; proposed rule/script change: no immediate script change because the queue is closed; apply now: no.
## TASK-0210 Persistent research-task authority

- Status: in progress as a no-real-compute `L2_capability_slice`.
- Implementation: added `chem_compute_ops.persistent_task_authority` over the existing SQLite durable-state port. ResearchDecisionPackage, TaskCenter admission, StateCenter transition, StateCenter explanation, and an atomic aggregate authority snapshot use fixed scopes/schema refs, canonical JSON payloads, nested object hashes, CAS revisions, and typed reconstruction. Aggregate snapshots require the exact ResearchDecisionPackage to be persisted first; full TaskCenter admission, TaskGraph source binding, state restrictions, and cross-object refs are revalidated before write and restore.
- Validation: focused persistent-authority, TaskCenter, StateCenter, and SQLite durable-state selectors pass (`20 passed`; independent SQLite/authority selector `7 passed`); Ruff, compileall, and `git diff --check` pass. Repository contract verification remains red on a pre-existing unrelated reverse import (`chem_compute_campaign.ssh_slurm_runner_adapter -> chem_compute_ops`); it was not changed in this slice. No remote command, credential access, scheduler, engine, claim release, or production store was used.
- Boundary: this is local engineering validation only. Shared authority, event publication/replay, runner dispatch, final-input approval, scientific qualification, claim release, and `promoted_production` remain blocked.

## TASK-0211 MCP/Skill parity and execution authority

- Status: completed as a no-real-compute `L2_capability_slice`.
- Implementation: repaired Windows/Codex `skill-stocktake` paths and PowerShell entrypoints; added source/install/new-process MCP parity tooling; aligned the 30-server catalog and `compute`/`mlip` wrappers; made `server_version` source-byte or commit traceable; marked direct domain servers diagnostic-only; generated VASP/Gaussian tool/schema references; added MD/ML runbooks; removed the campaign reverse import; and added a router gate requiring the seven persisted decision/TaskCenter/StateCenter references for execution-facing calls.
- Validation: source-backed MCP router tests `49 passed`; targeted authority tests `3 passed`; parity tests `5 passed`; Ruff, format, and compile checks passed. Read-only parity against the current local installation reports `drift` (`source_file_count=78`, `installed_file_count=72`, missing new parity/authority/wrapper files, and differing `chem_mcp_server.py`/`README.md`); no installation sync was performed.
- Boundary: authority gate validates reference shape only and does not perform shared-store readback, scientific validation, claim release, or production promotion. No Codex config, SSH, SLURM, scheduler, engine, object-store, or production database action was performed.

## TASK-0211 installation synchronization closeout

- Status: completed local installation synchronization on 2026-09-24T09:21:44+08:00.
- Installation: ran `tools/mcp/install_local_codex_mcp.ps1` with `-ConfigProfile router`, the managed B-drive protocol Python, and the existing config SHA-256 as a readback gate. Installed root: `C:\Users\yangz\.codex\mcp\chem-compute-project-mcp`; 29 domain servers and 30 wrappers installed; `config_updated=false`.
- Verification: source/install parity `match`, 78/78 MCP files byte-identical, source and installed fresh-process probes both returned `0.1.0+sha256.930458f22610`, identical 30-server catalogs and router tool lists, process-version match `true`.
- Boundary: this proves local MCP installation freshness only. It does not prove scientific success, remote execution, shared authority readback, claim release, or production promotion.
## TASK-0212 decision-bound input manifest checkpoint

- Status: completed checkpoint within the in-progress no-real-compute capability slice.
- Implementation: added a core byte-binding helper and wired the existing VASP and Gaussian in-memory renderers to issue `DecisionBoundInputManifest` only when a complete resolver-produced `ScientificDecisionContext` is present. Each manifest records exact UTF-8 bytes, byte length, per-file SHA-256, candidate hash, and manifest hash; receipt validators reject engine, candidate, or file-set drift.
- Boundary: VASP still binds only rendered POSCAR/INCAR/KPOINTS/POTCAR manifest bytes; it does not expose or invent POTCAR payload bytes. MD and ML remain preview-only and do not claim byte manifests until their materializers have actual bytes. No final-input approval, submission, parser/qualification continuity, scientific success, claim release, or promotion was added.
- Validation: focused core/Gaussian/VASP selectors passed (`31 passed`); touched Ruff check/format, compileall, and `git diff --check` passed. No remote command or real compute ran.

## TASK-0212 SQLite authority-to-router integration checkpoint

- Status: completed as a no-real-compute integration checkpoint. A temporary SQLite store now has test coverage that writes all four versioned decision records plus the persistent TaskCenter/StateCenter authority snapshot, rebuilds the resolvers from the database, and invokes the current-source MCP router.
- Outcome: a valid authority context reaches the test handler; revoking the persisted `MethodDecision` causes the same router call to fail closed before handler execution. This proves durable readback and revocation enforcement across resolver reconstruction, not merely reference-shape validation.
- Boundary: test-only evidence at engineering-validation scope. It does not prove shared production authority deployment, scientific validity, final-input byte equality, remote execution, claim release, or `promoted_production` readiness.
- Validation: `B:\Chem_Compute\.venv-main\Scripts\python.exe tools/run_focused_tests.py packages/chem_compute_core/tests/test_project_mcp_router.py -k real_sqlite_authority` (`1 passed, 67 deselected`); touched-file Ruff check/format and `git diff --check` passed.

## TASK-0212 MD parser-to-qualification chain checkpoint

- Status: completed as a fixture-only chain integration checkpoint. The MD trajectory indexing path now has a focused test that passes one `CanonicalExecutionContext` through parser receipt and qualification result construction, then binds both stages to the same RDP/TaskGraph/task/submission/run chain.
- Outcome: both receipts preserve the identical canonical context; the core chain accepts their exact refs, while qualification continues to forbid scientific claims.
- Boundary: parser replay only; this does not establish MD long-sampling statistics, real backend execution, scientific qualification, claim release, or production readiness.
- Validation: `B:\Chem_Compute\.venv-main\Scripts\python.exe tools/run_focused_tests.py packages/chem_compute_md/tests/test_domain_chain_preview.py -k canonical_execution_context` (`1 passed, 11 deselected`); Ruff check and `git diff --check` passed. The file-wide Ruff format check requests unrelated baseline reformatting and was not applied.

## TASK-0212 MD/ML authoritative parameter consumption checkpoint

- Status: completed as a no-real-compute cross-engine input contract repair. MD system preparation and protocol compilation now compare `md.force_field_ref` with the resolved parameter decision value when a full decision context is present; ML input preparation similarly compares `ml.benchmark_suite_ref`.
- Outcome: a caller-supplied force-field or benchmark reference that differs from the persisted decision consumption is rejected before preview/input manifest creation. Fixture-only calls without a resolver-produced decision context retain their existing boundary.
- Boundary: this binds selected parameter values for two preview paths; it does not prove final materialization, long MD sampling, independent ML evaluation, scientific success, claim release, or production readiness.
- Validation: affected MD/ML suites passed (`22 passed`); focused drift tests passed (`2 passed, 20 deselected`); touched Ruff and `git diff --check` passed.

## TASK-0212 ML decision-to-input byte binding checkpoint

- Status: completed as a no-real-compute ML input contract repair. Decision-bound ML input compilation now rejects a method-profile ref that differs from the resolved MethodDecision and includes the validated four-decision consumption snapshot in `ml-input-preview.json`; final-input approval recomputes the same content digest from that bound snapshot.
- Outcome: changing the ModelingDecision `ml_data_model` payload changes the compiled-input byte hash. Existing benchmark parameter drift remains rejected before manifest issuance.
- Boundary: this binds decision payloads and the declared method/benchmark values, but the design leaves `ml_data_model` as an open dictionary; dataset/feature/split subfield mapping is not claimed. No training execution entrypoint, final-input materialization, scientific validation, claim release, or production promotion was added.
- Validation: focused ML domain-chain tests and package tests, touched-file Ruff/compile checks, repository contracts, and diff check recorded in the commit.

## TASK-0212 VASP method-profile authority binding checkpoint

- Status: completed as a no-real-compute VASP input contract repair. VASP input rendering now requires the selected versioned `MethodProfile` ref to match the resolved `MethodDecision` before rendering bytes.
- Outcome: a caller cannot substitute another VASP profile while retaining the original decision-bound context and manifest.
- Boundary: VASP `ModelingDecision` structure/surface values, KPOINTS policy, complete parameter-to-INCAR mapping, POTCAR source bytes, and final materialization remain open. This does not validate a VASP calculation or science.
- Validation: `test_input_preview_compile.py` VASP suite, touched Ruff/compile, repository contracts, and diff check recorded in the commit.

## TASK-0212 VASP decision-derived input fields checkpoint

- Status: completed as a no-real-compute VASP input contract repair. Byte rendering requires resolved scientific decisions, binds the selected canonical structure to ModelingDecision, and derives supported `ENCUT`, `KPOINTS`, `IMAGES`, and `SPRING` values from the resolved ParameterDecisionSet; conflicting caller values fail, and unmapped authoritative values block compilation.
- Outcome: omitting caller INCAR/KPOINTS values allows the compiler to generate them from the decision payload. The decision-bound manifest continues to cover each exact rendered file byte and the verified decision context.
- Boundary: exchange-correlation and slab-vacuum decisions remain unmapped and are rejected. POTCAR bytes, final materialization/readback, authorized calculation, parser/qualification continuity, scientific validation, claim release, and production promotion remain open.
- Validation: VASP `test_input_preview_compile.py` (`32 passed`), touched Ruff/compile, repository contracts, and diff check recorded in the commit.

## TASK-0212 Gaussian authoritative parameter consumption checkpoint

- Status: completed as a no-real-compute input contract repair. Gaussian GJF rendering now compares declared method, basis, solvent, and job-keyword values against the resolved Gaussian parameter decision when a full decision context is present.
- Outcome: a method/basis/solvent/job-keyword drift is rejected before GJF bytes and the decision-bound manifest are issued; an unbound fixture request retains its existing explicit-input behavior.
- Boundary: this validates decision-to-GJF consistency only. It does not establish Gaussian ensemble/high-basis real validation, checkpoint execution, scientific success, claim release, or production readiness.
- Validation: Gaussian renderer suite passed (`4 passed`); touched Ruff and `git diff --check` passed.

## TASK-0212 canonical submission result binding checkpoint

- Status: completed as a no-real-compute core/runner contract checkpoint.
- Implementation: `RunnerSubmitResult` now carries the immutable canonical execution context and full chain returned by LocalFakeRunner and SSH/Slurm runner paths. Validators reject request, queue/run, context/chain, or run-handle chain mismatches.
- Validation: canonical chain, runner port, LocalFakeRunner, and SSH/Slurm selectors passed (`57 passed`); targeted Ruff, compileall, and `git diff --check` passed. Pre-existing `UP037` findings in `contracts.py` were not broadened or changed.
- Boundary: this closes one submission-result identity edge at engineering-validation level. It does not make canonical context mandatory for every legacy fixture, and does not establish parser/scientific qualification continuity, shared production authority, claim release, or `promoted_production` readiness.

## TASK-0212 parser and qualification router authority checkpoint

- Status: completed as a no-real-compute router gate repair within the in-progress capability slice.
- Implementation: classified `chem_compute_real_run_parse` and `chem_compute_real_run_qualify` as execution-chain stages, so both now require the same persistent decision and TaskCenter/StateCenter authority readback before their handlers can run.
- Validation: four focused router regression cases pass; touched Ruff, format, compile, and diff checks pass.
- Boundary: this closes only the router admission gap. It does not yet make the four engine parser APIs inherit `RunHandle` identity, bind final bytes, or establish scientific qualification, claim release, or production readiness.

## TASK-0212 parser canonical identity checkpoint

- Status: completed as a no-real-compute parser-chain contract checkpoint. VASP, Gaussian, MD, and ML parser entrypoints now resolve an optional `RunHandle` into the shared canonical execution context and reject task, handle, context, or chain drift before parser output construction; fixture replay without identity remains supported.
- Validation: `B:\Chem_Compute\.venv-main\Scripts\python.exe tools/run_focused_tests.py --no-install packages/chem_compute_core/tests/test_canonical_execution_chain.py packages/chem_compute_vasp/tests/test_output_fixture_parse.py packages/chem_compute_gaussian/tests/test_parse_thermochemistry.py packages/chem_compute_md/tests/test_domain_chain_preview.py packages/chem_compute_ml/tests/test_external_evaluation.py` (`63 passed`); touched-file Ruff import checks, format check, source compile, and `git diff --check` passed except for pre-existing `RUF022` ordering in `chem_compute_core.__init__` and pre-existing `RUF001` Chinese punctuation in ML evaluation text.
- Boundary: this binds parser identity at engineering-validation level. It does not establish persistent production authority deployment, real engine execution, scientific qualification, claim release, or `promoted_production` readiness.

## TASK-0212 router internal-scope authority boundary checkpoint

- Status: completed as a no-real-compute security contract repair. Router delegation no longer trusts caller-supplied `_internal_execution_scope`; only the process-local internal scope can bypass nested schema/authority checks, while lifecycle delegation explicitly enters that scope.
- Validation: `B:\Chem_Compute\.venv-main\Scripts\python.exe tools/run_focused_tests.py --no-install packages/chem_compute_core/tests/test_project_mcp_router.py -k "forged_internal_scope or real_persistent_composite_authority or parser_and_qualification_without_persistent_authority"` (`5 passed`); touched Ruff check/format and `git diff --check` passed.
- Boundary: this closes an authority-bypass path at engineering-validation level. It does not establish remote execution, scientific success, claim release, or production promotion.

## TASK-0212 ML data-model-to-input binding checkpoint

- Status: completed as a no-real-compute ML input contract repair. ML input compilation now requires the resolved four-decision context; ModelingDecision dataset/feature/split refs and ParameterDecisionSet dataset hash, feature/target specification, split specification, and benchmark suite must match the frozen snapshot and compiled request before bytes or a decision-bound manifest are issued.
- Validation: ML package tests passed (`65 passed`); touched Ruff and format checks, touched-source compile, repository contracts, and `git diff --check` passed.
- Boundary: this binds local preview input contracts only. It does not run ML training or independent external evaluation, prove shared production persistence, establish scientific success, release a claim, or promote capability.

## TASK-0212 decision-bound candidate identity checkpoint

- Status: completed as a no-real-compute core contract repair. `DecisionBoundInputManifest` now uses contract `v2`; its candidate hash covers the engine, candidate reference, complete scientific decision context, ordered file byte bindings, and optional POTCAR content hash, so decision or POTCAR changes cannot reuse the same candidate identity.
- Validation: `B:\Chem_Compute\.venv-main\Scripts\python.exe tools/run_focused_tests.py --no-install packages/chem_compute_core/tests/test_decision_bound_input_manifest.py packages/chem_compute_vasp/tests/test_input_preview_compile.py packages/chem_compute_gaussian/tests/test_domain_chain_preview.py packages/chem_compute_md/tests/test_domain_chain_preview.py packages/chem_compute_ml/tests/test_domain_chain_preview.py` (`63 passed`); touched compile and diff checks passed. Existing `UP037` annotations in the large core contract module remain unchanged.
- Boundary: this closes hash propagation for manifests that provide a POTCAR digest; it does not itself force every compiler to require resolved authority or prove that VASP read and hashed real POTCAR bytes.

## TASK-0212 decision integrity and authority dependency checkpoint

- Status: completed as a no-real-compute integrity and dependency-direction checkpoint within the in-progress capability slice.
- Implementation: `ScientificDecisionBinding` now recomputes the canonical decision digest from kind, reference, version, and payload; `ScientificDecisionConsumption` revalidates integrity before context or engine use. The MCP composition root injects campaign model types into the ops authority resolver, removing the ops-to-campaign runtime import.
- Validation: affected cross-engine/core/ops suites passed (`167 passed`); SQLite authority rebuild and authority-to-bytes/parser/qualification router cases passed (`2 passed`); repository contracts, Ruff format, and touched-source compile passed. Ruff reports only baseline core `RUF022` and nine `UP037` findings, confirmed against `HEAD`.
- Boundary: local engineering validation only. It does not establish shared production persistence, final-input approval or submission, scientific success, claim release, or `promoted_production`.

## TASK-0212 source authority composition through router

- Status: completed as a source-backed local integration-test checkpoint.
- Implementation: the SQLite router regression now configures the real environment composition root, reads authority from the reopened store, admits one valid invocation, then rejects the same invocation after revoking its persisted method decision without a second handler call.
- Validation: the focused integration selector passed; the full router test file passed (`72 passed`); touched-file Ruff, format, and `git diff --check` passed.
- Boundary: this proves local source composition and router admission only. It does not prove deployed production authority, parser/qualification run-identity continuity, real execution, scientific success, or promotion.

## TASK-0213 complete decision refs in decision-bound final-input approval

- Status: completed as a shared approval-gate repair with no real compute.
- Implementation: decision-bound final-input approval now requires the ResearchDecisionPackage, MethodDecision, and ModelingDecision refs to be present and match the manifest context. ParameterDecisionSet refs were already required and checked against the manifest.
- Validation: four missing-ref regressions passed; cross-engine final-input approval selectors passed (`34 passed`) across core, VASP, Gaussian, MD, and ML.
- Boundary: this closes approval-reference completeness only. It does not prove that compilers resolve authority themselves, that all engines materialize native final bytes, that parser/qualification share canonical run identity, or that scientific backends are validated.
## TASK-0215 local VASP modeling adapters

- Status: completed as a no-real-compute capability slice.
- Implementation: added decision-bound, deterministic-hash DTOs and local ASE/pymatgen adapters for slab/vacuum generation, adsorption-site enumeration and placement, supercell transforms, and NEB initial interpolation. Candidate outputs retain an `engineering_validation` ceiling and explicit scientific-review warnings.
- Validation: `TEST-0801` records `B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py packages/chem_compute_vasp/tests/test_local_modeling.py` (`3 passed`); compile passed.
- Boundary: this does not implement defect chemistry, coverage policy, path optimization, geometry relaxation, phonons, elastic tensors, formation energies, persistent artifacts, real VASP execution, scientific qualification, or promotion.

## TASK-0230 remote VASPKIT probing and POTCAR materialization

- Status: completed as a bounded remote-tool capability slice; scientific and production promotion remain separate.
- Implementation: `vaspkit_vtst_profile` now performs an explicit SSH probe when requested and reports availability source; `generate_potcar_default` now uses the shared remote-process contract, enforces the configured project root and authorization ticket, runs remote `VASPKIT/1.4.0` task 103, and returns only POTCAR size/SHA-256 metadata.
- Validation: source VASPKIT/VASP selectors passed; installed MCP synchronized (`29` servers, `30` wrappers); fresh installed-process probe on `yzw-cluster` reported `vaspkit_seen=true`, module status `0`, and `/opt/pub/softwares/vaspkit.1.4.0/bin/vaspkit`; the `zzh` ticket-authorized write completed with a `1,456,732` byte POTCAR and redacted SHA-256 recorded under the external evidence root. No scheduler or VASP submission occurred.
- Boundary: this proves remote executable availability and bounded input-file materialization only. It does not prove VASP completion, POTCAR scientific suitability for a method profile, parser qualification, claim release, or production promotion.
## TASK-0216 surface, coverage, and defect geometry candidates

- Status: completed as a no-real-compute capability slice.
- Implementation: slab generation now retains all raw terminations, shift/symmetry metadata, and broken-bond metrics; adsorption supports bounded surface supercell and site-combination coverage candidates with `StructureMatcher` deduplication; vacancy/substitution geometry candidates are generated through pymatgen structure editing.
- Validation: `TEST-0802` records 4 focused modeling tests passed; Ruff, format, compile, repository contracts, text checks, and diff checks passed.
- Boundary: coverage remains a bounded site-count proxy requiring surface-area normalization and collision/orientation review; defect formation energies, charge states, chemical potentials, finite-size corrections, persistent evidence, real VASP execution, and promotion remain open.
## TASK-0217 phonon displacement and elastic strain preparation

- Status: completed as a no-real-compute capability slice.
- Implementation: added optional `phonon` extra and a phonopy adapter for displacement supercells; added NumPy strain candidate generation with positive-volume validation. Both paths require the full VASP decision context and retain explicit downstream evidence warnings.
- Validation: `TEST-0803` records 5 focused modeling tests passed with managed-environment `phonopy 2.48.0`; Ruff, format, compile, repository contracts, text checks, and diff checks passed.
- Boundary: no force/stress calculations, force-constant fit, phonon frequencies, thermodynamic quantities, elastic tensor fit, persistent artifacts, real VASP execution, scientific qualification, or promotion.
## TASK-0218 defect formation-energy contract

- Status: completed as a no-real-compute capability slice.
- Implementation: added neutral/charged formation-energy request/result DTOs. Requests require aligned atom-count and chemical-potential terms, reference-state refs, and for charged defects Fermi/VBM values plus correction evidence refs; results carry deterministic input hashes and engineering-only ceilings.
- Validation: `TEST-0804` records 6 focused modeling tests passed; Ruff, format, compile, repository contracts, text checks, and diff checks passed.
- Boundary: this is a formula and evidence contract, not converged defect energetics; chemical-potential phase stability, charge corrections, finite-size convergence, real VASP energies, and scientific qualification remain open. The optional `pymatgen-analysis-defects` install was attempted but its image-analysis dependency download stalled and was stopped without a partial install.
## TASK-0219 ASE preoptimization and calculator registry

- Status: completed as a no-real-compute capability slice.
- Implementation: added `CalculatorSpec` and process-local registry with distribution-version verification; local ASE BFGS/LBFGS/FIRE optimization now requires an injected registered calculator and records optimizer/calculator metadata. Added deterministic candidate score ranking and optional `ml-relax`/`search` extras without installing heavyweight backends.
- Validation: `TEST-0805` records 7 focused modeling tests passed; Ruff, format, compile, repository contracts, text checks, and diff checks passed.
- Boundary: ASE/EMT output is only a preconditioner candidate; CHGNet/MACE/MatGL/pyxtal adapters, model-weight provenance, VASP re-evaluation, search generation, scientific validation, and promotion remain open.
## TASK-0220 bounded pyxtal crystal search

- Status: completed as a no-real-compute capability slice.
- Implementation: added seeded, bounded `pyxtal` candidate generation with `StructureMatcher` deduplication, composition/space-group validation, algorithm version metadata, and explicit engineering-only warnings. Installed `pyxtal 0.6.7`; pinned managed `setuptools 80.10.2` for its deprecated `pkg_resources` import.
- Validation: `TEST-0806` records 8 focused modeling tests passed; Ruff, format, compile, repository contracts, text checks, and diff checks passed.
- Boundary: generated crystals are search candidates only; no calculator optimization, VASP re-evaluation, structure stability, scientific ranking, or production promotion.
## TASK-0221 pymatgen defect generator integration

- Status: completed as a no-real-compute capability slice.
- Implementation: defect enumeration now uses `VacancyGenerator` and `SubstitutionGenerator` from `pymatgen-analysis-defects 2026.3.20`, retaining generator identity/version and defect-site metadata; a clear structure-edit fallback remains when the optional package cannot import.
- Validation: `TEST-0807` records 8 focused modeling tests passed; Ruff, format, compile, repository contracts, text checks, and diff checks passed.
- Boundary: geometry candidates do not establish charge-state energetics, chemical-potential stability, finite-size corrections, formation-energy convergence, or production readiness.

## TASK-0222 local ASE NEB path optimization candidates

- Status: completed as a no-real-compute capability slice.
- Implementation: added decision-bound endpoint interpolation plus optional `ase.mep.NEB`/`ase.optimize.BFGS` optimization. Every image receives an independent calculator instance; callers may provide a calculator factory when deep-copy is not supported. Candidate metadata records calculator identity/version, optimizer steps, method, and convergence flag.
- Validation: `TEST-0808` records 9 focused modeling tests passed; Ruff, format, compile, repository contracts, and diff checks passed.
- Boundary: this is a local preconditioning candidate only. It does not prove a transition state, barrier, VASP force convergence, endpoint consistency after relaxation, or production readiness.

## TASK-0223 phonopy force-set analysis and phonon thermodynamic candidates

- Status: completed as a no-real-compute capability slice.
- Implementation: added a decision-bound `PhononAnalysisRequest` and `PhononAnalysisResult`. The analyzer regenerates the phonopy displacement dataset, rejects force/image/atom shape drift, produces force constants and mesh frequencies through public phonopy APIs, counts negative frequencies with an explicit tolerance, and records thermal properties with phonopy units and input hash.
- Validation: `TEST-0809` records 10 focused modeling tests passed; Ruff, format, compile, repository contracts, and diff checks passed.
- Boundary: supplied force sets may be synthetic or locally collected; no VASP force execution, displacement/q-mesh convergence, ASR review, persistent evidence, stability decision, claim release, or production promotion is established.

## TASK-0224 pymatgen elastic stress-strain fitting candidates

- Status: completed as a no-real-compute capability slice.
- Implementation: added `ElasticAnalysisRequest` and `ElasticAnalysisResult`. The analyzer requires six independent strain directions, aligned symmetric stress tensors in GPa, fits `pymatgen.core.elasticity.ElasticTensor`, records the Voigt stiffness matrix, bulk/shear/Young moduli, fit RMSE, algorithm version, and input hash.
- Validation: `TEST-0810` records 11 focused modeling tests passed; Ruff, format, compile, repository contracts, and diff checks passed. Pymatgen emits its expected pseudo-inverse fitting warning.
- Boundary: stress sets may be synthetic or locally collected; no VASP stress execution, strain/volume convergence, Born stability decision, persistent evidence, claim release, or production promotion is established.

## TASK-0225 adsorption collision gates and surface-area coverage metadata

- Status: completed as a no-real-compute capability slice.
- Implementation: added periodic distance-matrix collision rejection for single and multi-adsorbate placement, a configurable minimum distance, and explicit surface area, site count, and adsorbates-per-nm2 metadata while retaining bounded `StructureMatcher` deduplication.
- Validation: `TEST-0811` records 11 focused modeling tests passed; Ruff, format, compile, repository contracts, and diff checks passed.
- Boundary: this remains a geometry candidate gate. It does not search orientations or conformers, relax structures, calculate adsorption energies, establish coverage thermodynamics, or promote a claim.

## TASK-0226 explicit defect charge-state candidate enumeration

- Status: completed as a no-real-compute capability slice.
- Implementation: vacancy and substitution requests now accept an explicit bounded, duplicate-free `charge_states` tuple. Each generated candidate carries the charge state in its deterministic structure/candidate identifier and metadata; the default neutral state preserves existing behavior.
- Validation: `TEST-0812` records 11 focused local-modeling tests passed; Ruff check/format, source compile, repository contracts, and diff checks passed.
- Boundary: charge-state labels are candidate inputs only. Fermi/VBM references, chemical-potential stability, finite-size and electrostatic corrections, charged VASP energies, persistent evidence, and scientific qualification remain open.

## TASK-0229 calculator preoptimization to VASP reevaluation

- Status: source bridge completed; real VASP execution remains blocked before transport.
- Implementation: preoptimization records now retain the resolved scientific decision context; periodic snapshots convert to canonical VASP structure/coordinate contracts; the rendering request builder consumes those same decision refs and structure hashes. Re-evaluation handoffs now validate the task graph and all decision references against the record authority before admitting downstream gates.
- Follow-up implementation: `assist`/`reproducible` MLIP short relaxation now calls the existing cluster runtime without the full authority chain, while retaining the default-target and controlled-root checks, a required distinct output path, a 20-step exploratory cap, and an explicit no-overwrite guard. `controlled` mode keeps the existing authority requirement.
- Follow-up validation: `packages/chem_compute_core/tests/test_project_mcp_mlip.py` passed `10`; the MLIP router selector passed `1`; touched Ruff, format, Python compile, repository contracts, and `git diff --check` passed. Code commit: `8c8a40f`.
- Validation: `TEST-0817` records the source `submit_canonical_vasp_task` preflight blocked by `structure_review_runtime_config_invalid` with no SSH/SLURM attempt. `TEST-0818` records `18 passed` local modeling tests, `35 passed, 1 skipped` VASP input approval/materialization tests, Ruff, format, compile, and diff checks. The skipped test requires Windows file symlink support.
- Boundary: MACE/MatGL results remain MLIP prescreen evidence. A current signed `vasp-submission-runtime` config, matching installed source/identity, fresh TaskCenter/StateCenter-backed VASP authority, final-input approval, POTCAR and full input byte hashes are still required before real submission, parsing, qualification, or any scientific claim.
- Follow-up implementation: cluster-side `yzw_mlip_relax.v1` summaries and transferred `extxyz` structures now import through a project-confined VASP MCP tool. The adapter re-reads input/output structures with ASE, checks atom order, periodic cell, input coordinates, atom count, model/model-ref, and weight identity, and emits a `PreoptimizationRecord` with readback hashes and non-promoting warnings. An unbound record is usable for engineering screening only; VASP reevaluation rendering still rejects it until a complete decision context is bound.
- Follow-up validation: `TEST-0854` records 21 VASP modeling tests, 6 VASP MCP modeling tests, 17 focused VASP/MLIP/router tests, Ruff, format, Python compile, repository contracts, and `git diff --check` passing. Code commits: `25778b3`, `6b5c530`. No cluster call, transfer, scheduler action, VASP execution, overwrite, delete, claim release, or promotion was performed in this slice.

## TASK-0212 authorization context isolation and VASP acceptance diagnostics

- Status: repaired as source-backed engineering validation; production authority and installed-runtime sync remain open.
- Implementation: authorization MCP calls now accept explicit per-project `project_root`/`evidence_root`/`ticket_root` context, resolve all ticket operations through one policy boundary, report the effective roots and configuration source, and preserve structured policy errors. VASP remote acceptance consumes the same remote metadata snapshot for metadata-only files, classifies static electronic convergence separately, and treats explicit 48-core resources as the hard request while retaining family values as recommendations.
- Validation: authorization regressions `18 passed, 1 skipped`; VASP focused metadata/convergence/resource selectors passed; full affected VASP selector had 120 passed and 3 legacy expectation failures unrelated to these changes (decision-bound input compilation, restart artifact expectation, and fixture POTCAR authorization).
- Boundary: the currently running installed MCP still reports its stale zrt environment until that runtime is synced/restarted; no remote write or scheduler submission was performed; acceptance remains separate from scientific success.

## TASK-0245 Independent cross-platform MCP paths

- Completed current-machine command/interpreter resolution shared by router and domain servers, removal of personal remote path defaults, explicit remote configuration, source/install project-root rejection for both explicit and implicit requests, and a standard-library cross-platform independent installer. Added installation guidance; no dependency or legacy code adoption.
- TEST-0855 records relocated, isolated installed MCP initialization/tool discovery and module-origin checks; transport, project/evidence, MLIP/MD and authorization regression coverage; bounded read-only SSH using current source; and relevant static/contracts checks. Windows directory layout is tested, but no live Windows install is claimed.
- Compatibility: old explicitly configured SSH-target variable remains accepted; historical audit paths no longer select executable commands. Existing tests now declare their own project/remote configuration, use platform path normalization, and isolate machine evidence settings. No global Codex config update, remote script deployment, scheduler action, scientific run, overwrite, claim release or capability promotion.

## TASK-0247 (2026-10-20)

Repaired independent-audit result defects: unrelated Gaussian family gates now block until specialized qualification exists; error termination and sampled logs block acceptance; VASP reads bounded head/tail and detects the real wrapped NELM warning before ionic success. Spectrum grids have finite positive bounds and work limits; missing reaction energies return BLOCK and zero energy remains valid. Existing optional cclib retained; no legacy reuse, dependency, method-default change, remote write or promotion. TEST-0857 records validation and pre-existing integration limitations. Task-family recovery and full streaming parsing remain follow-up boundaries.

## TASK-0248 (2026-10-20)

Closed audit operation defects: derived tickets recheck parent lease identity, revocation, scope and (for new tickets) content hash; claim/spectrum/profile writers create outputs exclusively. Downloads reject existing paths before remote probing and stage data before exclusive publication, preserving destinations created during transfer. MD no longer bypasses the reusable project lease, automatically records started/submitted outcomes, reserves a workdir atomically, refuses existing outputs and rechecks TPR hash/path at startup. No research-decision prerequisite, scientific-default change or promotion. TEST-0858 covers source tests, exact generated command on remote Linux fake scheduler and a real tiny scp transfer. Full scientific GROMACS execution and installed runtime sync remain outside scope.

## TASK-0249 (2026-10-20)

Delivered portable snapshot versions/hashes, startup integrity checking, hashed universal core requirements, optional-extra declarations and daily docs/skills without developer prompts. Ordinary run plans now use project entrypoints; controlled plans keep research prerequisites. AppleDouble sidecars no longer break repository contract checks. Existing standard-library installer and official uv reuse retained. An isolated dependency install exposed MCP 2.3.0's incompatible registration API; bounded the existing SDK to 1.x in development and portable requirements, regenerated locks, and verified fresh-environment startup with 1.30.0. TEST-0859 records 29 focused passes, contracts and isolated protocol startup. Issue-by-issue remaining boundaries are in AUDIT_REMEDIATION_20261020.md. No global config update, installed service sync, Windows acceptance, scientific run or promotion.

## TASK-0250 (2026-10-20)

Removed empty research-reference prerequisites for assist/reproducible local MD arithmetic; controlled still checks presence and explicitly does not validate refs. Retained public tool/result names, added raw-histogram and estimate-only interpretation, input-unit and fit-window metadata, finite/nonnegative/monotonic input checks and 100000 point/bin bounds. Last histogram interval ends at requested r_max. Compared official MDAnalysis RDF/MSD guidance; retained standard-library helpers without adopting a trajectory dependency or claiming normalized RDF, trajectory/PBC processing, diffusion-regime selection or uncertainty validation. TEST-0860 records 17 failing pre-repair regressions and 21 focused passes. No remote execution, scientific default/profile change or promotion; updated registry only to clarify the daily statistics boundary.

## TASK-0251 Complete log consumption and family evidence (2026-10-20)

Implemented bounded full-file consumption and byte identity/mutation receipts, final OUTCAR force/energy, streaming XML events and complete stderr scan. Gaussian family-data checks now replace blanket unimplemented gates; scan summaries exclude orbital eigenvalues, NMR checks each tensor, early invalid excited states remain blocking. Reused standard-library streaming/XML and existing toolkit; cclib/official Gaussian documentation guided formats without copied code. 121 affected tests passed, including full Gaussian package; no scientific promotion or real calculation. VASP context retention continues with TASK-0252.

## TASK-0254 Exclusive outputs and truthful helper scope (2026-10-20)

Single-file MCP writers now render into a private sibling staging directory and publish atomically without replacing a destination created during rendering. Direct Gaussian/helper manifest and structure text/byte writers use shared exclusive creation; plot/PDF/HTML child writers use exclusive streams. Existing and dangling-symlink outputs survive. Evidence validation reports schema-only and rejects empty/type-invalid fields; method advisor explicitly exposes its common-element/uncalibrated-score scope without basis recommendations or time/memory estimates. Reused standard-library file primitives; no new dependency or legacy code. Focused tests 52 passed; extra modeling checks require unavailable pymatgen. Catalog expansion 68 passed/2 unrelated old expectation failures (local runtime authority and legacy roots); no claim of full catalog green.

## TASK-0252 Durable project continuation and safe reconciliation (2026-10-20)

Daily task events now retain project/task identity, target, original input hashes/INCAR and job IDs under external evidence. Fresh-session status/collection/analysis restore context; conflicting targets and ambiguous resubmission refuse. Shared project task listing, read-only queue/lock reconciliation, indexed own-job cancellation and hash-verified recovery to a new local task directory added. Cancellation rechecks current cancel scope plus remote owner and exact WorkDir; old submit-only leases remain insufficient. VASP collection defaults include INCAR; saved INCAR/task family support local result diagnosis. Campaign stale reconciliation now queries actual runner state, never retries live/unknown jobs by age; durable hashed checkpoints and heartbeat cleanup replace placeholder success. No automatic scheduler resubmission or scientific promotion. Real held-job cancellation smoke passed; receipt and the initial missing-argument harness failure preserved outside source.

## TASK-0253 Independent releases and actual file adapters (2026-10-20)

Replaced empty unified plugin outputs with explicit-file materialization and hash-bound supported parsers for Gaussian, MD, ML and VASP, plus nonempty engineering-only summaries. Shared VASP text parsing moved from development tools into its engine package. Added serialized immutable-release diagnosis/activation/rollback, locked scientific extras, relocated protocol/CLI acceptance and an unrun six-target CI matrix. CLI project actions route the installed MCP facade; local.fake run remains visibly development-only. Daily prompts/protocol/charter now distinguish ordinary and controlled acceptance; all historical queue rows match JSON without promotion. Direct ASE writers atomically publish without replacement and QC creation preserves dangling symlinks. Reused Python standard library, existing domain parsers and official MCP/Codex behavior; no new runtime dependency or legacy import. TEST-0864: 331 passed, one pre-existing controlled fixture skipped; repository contracts and touched Ruff/format passed. Independent local smoke discovered 37 tools and exercised installed CLI, relocation, activation/rollback. Final clean-release installation/client registration follows this source commit with external receipts; Windows execution, online PostgreSQL and scientific qualification remain unclaimed.

TASK-0253 delivery follow-through: TEST-0865 records fresh hashed runtime, clean immutable release 7ed8127, 439-file diagnosis, 37-tool actual protocol/installed-CLI readback and enabled Codex registration with prior-field preservation. All configuration backups and install evidence remain external. Desktop reload discovery is explicitly unverified; no automatic current-chat restart, remote computation or science promotion.

TASK-0253 operator correction (2026-10-21): user explicitly prohibits local Mac MCP registration and requests uninstall/delete. Removed only global chem-compute entry while preserving all other current config fields, terminated its exact owned installed process (PID 16466), deleted the newly created immutable release/runtime/manager tree and empty external evidence directory. Original report, source, user .chem-compute and historical validation evidence untouched. Actual CLI readback: No MCP server named 'chem-compute' found. External receipt: `/Users/yangzhiwei/.cache/chem-compute/developer-validation/TASK-0253/uninstall-20261020T160335Z/receipt.json`. Do not automatically register or reinstall on this Mac. Audit status corrected: source fixes do not close outstanding platform/live-backend/scientific acceptance or historical failing-test investigation.

## TASK-0272 可扩展科研图能力与离线工作台

- 将 `WorkbenchFigure.figure_type` 从固定集合改为可扩展字符串，并新增版本化 figure capability registry 与 `/figure-capabilities` 查询入口；图点支持误差上下界、数据状态、导出格式和能力版本字段，未知类型仍可安全进入通用图模板。
- 前端保留现有 Plotly 增强渲染；当 CDN 或 Plotly 不可用时，自由能台阶和普通 XY/柱状图改用浏览器原生 SVG，已有 figure card、部分结果和缺失值提示继续保留，不把整块工作台替换为空状态。
- 验证：242 项相关回归通过；`node --check apps/research_workbench/app.js`、Ruff、`tools/verify_repo_contracts.py`、`git diff --check` 通过。没有安装依赖、注册 MCP、远程写入、真实计算或科学资格晋升。
- 边界：SVG 是基础离线绘制器，不替代 Plotly 的缩放、悬停和导出工具；当前仍是只读工作台投影。

## TASK-0331 / 2026-10-27

- 交付：新增 `chem_compute_core.sqlite_queue_consumer.SqliteQueueConsumer`，以单文件 SQLite 持久化 `QueueTaskRecord` 的完整 JSON、schema marker 和 SHA-256；新实例可恢复 READY/PENDING/DISPATCHED/RUNNING/terminal 状态、依赖释放、重试、取消、active tasks、metrics 和 evidence refs。
- 选择：复用现有 `QueueConsumerPort`、Pydantic 队列模型、内存/PostgreSQL 生命周期语义及 `SqliteDurableStateStore` 的完整性思路；不新增依赖，不复制 legacy/OSS 代码。
- 验证：新增 SQLite 队列测试 12 passed；core/campaign queue 回归 35 passed、2 个 PostgreSQL 配置缺失跳过；后续 closeout 还需 Ruff、format、compile、repository contracts 和 diff check。
- 边界：这是本地单用户 engineering-validation-only 恢复能力，不是共享 PostgreSQL/NATS、分布式协调、runner 接管、科学资格、claim release 或生产晋升证据；活动任务恢复保留原状态，不猜测 runner 结果。

## TASK-0332 / INIT-0439 / 2026-10-27 — Campaign 重启后活动任务状态对账

- 在 `CampaignQueueOrchestrator` 增加显式 `reconcile_active_tasks()` 入口，要求调用方提供单一 `campaign_id` 和 `graph_id`，读取恢复的活动队列任务并查询当前 runner 事实；复用既有 `_poll_task()` 的终态转换和证据覆盖门禁。
- 完成 runner 只有在收集结果非空且覆盖节点声明的 `evidence_output_refs` 时才完成；空证据/缺失证据转为不可重试失败。运行中、已提交或排队状态保持活动；未知 run、runner 查询失败、缺少节点绑定或 run ID 返回结构化 `needs_attention`，不自动重提、不把未知状态判为失败。
- RED/GREEN：重启后 SQLite 新实例对账、重复对账只收集一次、运行中保持 active、未知 run、缺少节点绑定和证据缺失边界，以及既有 campaign/core queue 回归共 **50 passed**；Ruff check/format、Python compile、`tools/verify_repo_contracts.py` 和 `git diff --check` 通过。
- 选择：复用现有 `QueueConsumerPort`、`RunnerDispatcherPort`、`CampaignQueueOrchestrator._poll_task()` 和 Pydantic/标准库模型；不引入 Temporal、Prefect、AiiDA、FireWorks 或新的数据库/队列依赖，不涉及 legacy 代码。
- 边界：保持本地单用户 engineering-validation-only / candidate；不提供 daemon、分布式接管、共享生产权威、真实 runner/SSH/SLURM、真实计算、科学资格、claim release 或生产晋升；外部执行设计在验收后删除。

## TASK-0333 / INIT-0440 / 2026-10-27 — VASP AIMD温度历史观察进入工作台

- 在现有 `stream_outcar_summary` 流式消费中增加 `chem.compute.vasp.outcar-aimd-temperature.v1`，仅接受行首明确 `T=` 或 `temperature T=` 的有限非负 Kelvin 记录，按出现顺序保存观察号；保留 `scan_text_log` 的来源 SHA-256、完整消费和来源未变事实，不从动能、恒温器设置、目标温度或平均值反推温度。
- 工作台新增来源绑定的 VASP AIMD 瞬时温度 `convergence_curve`。曲线使用 `K`、`preliminary` 和 `point_update=replace`；来源不匹配、无效值、缺少历史或空快照会清空旧曲线并标记 `unavailable`。说明明确温度观察不代表恒温器正确、热平衡、采样充分、热力学收敛、科学资格或论文结论。
- RED/GREEN 与相关回归共 **60 passed**；触及文件 Ruff/format、Python compile、`tools/verify_repo_contracts.py` 和 `git diff --check` 通过。仓库外执行设计已删除。
- 本批只关闭 OUTCAR 温度观察到工作台的工程缺口；未执行真实 AIMD、调度/远端动作、MCP 安装/同步或科学资格判断，能力仍为 candidate / engineering_validation_only；采样充分性、热平衡、热力学结论、claim release 和生产晋升继续开放。

## TASK-0334 / INIT-0441 / 2026-10-27 — CLI 插件注册表发现和检查

- 将跨引擎插件装配放入 `chem_compute_campaign.build_builtin_plugin_registry`，复用 core `PluginRegistry` 和 VASP/Gaussian/MD/ML 现有引擎对象；CLI 不直接反向依赖引擎包，保持包边界。
- `chem-compute plugin list` 保留四行文本输出，并新增 `--json` 的 `chem_compute.cli.plugin_inventory.v1`；新增 `chem-compute plugin inspect`，支持单插件或全量 JSON `chem_compute.cli.plugin_inspect.v1`。每项包含真实 ID、engine family、probe 能力和 `local_contract_only` 范围，明确 `execution_available=false`、`scientifically_qualified=false` 和 `engineering_validation` 上限；未知 ID fail-closed。
- 复用选择：现有内部 registry；未引入 Python entry points、pluggy、stevedore、legacy CLI 或新第三方依赖。锁文件仅同步新增的内部 workspace 依赖到 campaign。
- 验证：TEST-0935 的新增/CLI 回归 **25 passed, 1 skipped**；Ruff、format、compile、`tools/verify_repo_contracts.py`、`git diff --check` 通过。无 MCP 安装/同步、真实计算、远端写入、调度或授权消费。
- 边界：这是 candidate / engineering-validation-only 的本地发现能力，不代表 executable、runner、科学资格、claim release 或生产就绪。

## TASK-0335 / INIT-0442 / 2026-10-27 — Campaign 队列观察回接工作台

- 在 `CampaignQueueOrchestrator` 增加可选 `chem_compute.campaign_queue_observation.v1` sink；`submit_campaign`、`poll_and_update` 和 `reconcile_active_tasks` 后发送完整、限界、脱敏的 task 状态快照。sink 异常被隔离并记录在 `last_observation_error`，不改变 queue 事实。
- `chem_compute_ops` 新增 project-root 绑定的 fail-closed observer，校验 campaign/graph/task identity、状态、消息和 evidence refs，复用 `rebuild_project_projection_from_authority()` 原子重建 derived workbench；evidence 只进入 `WorkbenchReference(ref_type="evidence")`，资格上限固定为 `engineering_validation`。
- 选择：复用现有 `QueueConsumerPort`、`QueueTaskRecord`、workbench projection contract 和 Python 标准库 callback/JSON；参考 AiiDA/FireWorks/Temporal 的状态/provenance 语义但不引入 workflow/event framework、数据库、daemon 或新依赖，不复制 legacy 代码。
- 验证：TEST-0936 的 campaign/ops 新增与相关回归 **49 passed**；Ruff check/format、Python `compileall`、`tools/verify_repo_contracts.py`（`[OK] repository contracts verified`）和 `git diff --check` 通过。
- 边界：这是本地可选 queue observation 到 project-local derived projection 的 candidate / engineering-validation-only 桥；不提供 queue authority、runner 接管、科学解析、claim release、共享事件流、实时服务或生产就绪，不触碰 `.chem-compute/` 用户数据。
## TASK-0336 / INIT-0443 / 2026-10-27 — Campaign ready task 原子认领与重复 dispatch 防护

关闭了 campaign 编排器在 `get_ready_tasks()` 与 runner submit 之间的重复 dispatch 窗口。`QueueConsumerPort`、InMemory、SQLite 和 PostgreSQL 适配器现在保存版本化 `dispatch_claim_id`/时间；编排器在 runner 调用前原子认领，冲突返回 `dispatch_conflict` 并跳过 runner，成功回写真实 `run_id` 时清理 claim，runner 失败先释放 claim 再沿用原有 retry/failure 路径。重启对账把未绑定 run ID 的 claim 报为 `needs_attention`/`dispatch_claim_unresolved`，不会按年龄自动重投。

TEST-0937：SQLite 两实例 claim 竞争、释放与匹配 dispatch、campaign 冲突跳过 runner、重启未决 claim 共 33 项聚焦测试通过；Ruff、format、compileall、仓库契约和 diff check 通过。PostgreSQL 仅完成当前源码 SQL/协议检查，未配置真实 PostgreSQL 服务；没有计算、SSH、SLURM、远端写入或 MCP 安装/同步。共享生产队列、分布式接管、runner 幂等键和人工 claim 处置仍是开放边界。

## TASK-0337 / INIT-0444 / 2026-10-27 — 真实工作台投影统一结果状态与资格边界

- 在现有 `ResearchWorkbenchProjection` 增加向后兼容的 `result_state`，复用 operation status、stage diagnostics、stale identity、qualification ceiling 和 queue authority facts；统一区分 `running_observation`、`observed`、`needs_review`、`not_converged`、`failed`、`cancelled`、`engineering_only`、`internal_review` 和 `publication_ready`。
- 旧 projection JSON 读取时只对缺失字段做派生，显式旧值不被覆盖；authority rebuild、merge、离线报告 manifest 和前端状态栏保留同一状态。失败、取消、未收敛和过期身份优先于资格标签；投影不执行 claim/release，也不自动提升科学资格。
- RED/GREEN 聚焦回归：workbench projection/report/result-note **56 passed**；收尾扩大到 runtime/currentness/task-scope/CLI 相关工作台回归后共 **77 passed**；前端 `node --test apps/research_workbench/tests/*.test.cjs` **35 passed**；Ruff check/format、compileall、`node --check`、`tools/verify_repo_contracts.py` 和 `git diff --check` 通过。
- 选择：复用当前 Pydantic projection、状态规范化、固定诊断和 queue observer；不引入第二套可信度 authority、事件总线、数据库或外部工作流依赖。无计算、远端写入、MCP 安装/同步、科学资格、claim release 或生产晋升。
