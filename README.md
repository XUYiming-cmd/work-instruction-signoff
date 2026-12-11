# Electronic Work Instruction Sign-off

## 电子作业指导书签核台

Open a production PDF, confirm that it has been read, sign by hand and route a copy by employee ID. The signed copy retains the source pages and appends a receipt with the signature, timestamps, revision and original file digest.

签署人打开生产文件 PDF，确认已阅读后手写签名，按工号选择抄送人。下载的签署副本保留原始各页，并附有记录笔迹、签署时间、文件版本与原件摘要的回执页。

**Yiming Xu (Ian)** · Personal project using simulated production data.

个人作品。所有产线、工号、业务记录与演示笔迹均用于模拟验收。

**[Illustrated walkthrough · 完整双语操作图解](docs/WALKTHROUGH.md)** · [Diagrams · 使用流程图](docs/diagrams/README.md) · [Screenshots · 截图目录](docs/screenshots/)

Signer 1002 adds demo ink and selects line lead 2001 to receive the signed copy.

![Signer 1002 adds demo ink and selects line lead 2001 to receive the signed copy.](docs/screenshots/06-copy-by-id-en.png)

签署人 1002 写下演示笔迹，并按工号选中组长 2001 接收签署副本。

![签署人 1002 写下演示笔迹，并按工号选中组长 2001 接收签署副本。](docs/screenshots/06-copy-by-id-zh.png)

## Case record · 案例记录

| Workflow | Route | 角色与操作 |
|---|---|---|
| Shift handover | 1001 issues → 1002 reads and signs → 2001 downloads the signed PDF | 1001 指定 1002 签署，2001 获抄送 |
| Abandoned signature | Discard ink → document remains in the signer's inbox | 放弃本次笔迹，文件仍待签 |
| Controlled WI-017 V1.1 | 3001 submits → 2001 reviews → 4001 releases → 1001 acknowledges | 技术发起、组长审核、管理批准、作业员签收 |

## Run locally · 在本机运行

On macOS, double-click **start.command** inside this repository and keep the terminal window open. The default local-only address is `http://127.0.0.1:8776/`. Select a demo role or enter an employee ID. The seeded demo accounts use `LineDemo26!`.

在 Mac 上双击本仓库的 **start.command**，使用自动打开的本机页面。保留终端窗口，按 Control+C 停止。登录页可选择演示身份，也可直接填工号。默认本机端口为 8776，以启动窗口显示的实际地址为准。

Python 3.10+ · Install the pinned dependencies and start the service from the repository root. Run the test command in another terminal or after stopping the service.

也可在仓库根目录用 Python 3.10 或更新版本安装依赖、启动和测试。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python server.py --open
# Run the tests / 执行测试
.venv/bin/python -m unittest discover -s tests -v
```

## Use both repositories · 两个作品联动

Clone both repositories into the same parent directory using their original names. Launch the parameter checker **once**. It serves the sign-off desk at `/signoff/` on the same local port. The two desks keep separate login sessions and share employee and lot-linked document records.

在同一父目录执行以下命令。两个仓库并排放置后，只启动核查台即可。核查台内的签字入口会打开同一本机服务下的签核台。两个工作台可分别登录不同工号。

```bash
git clone https://github.com/XUYiming-cmd/production-parameter-checker.git
git clone https://github.com/XUYiming-cmd/work-instruction-signoff.git
cd production-parameter-checker
./start.command --both
```

To rehearse with fresh synthetic records, set `LINEWORK_DATA` to an empty directory before launching. 默认运行数据保存在忽略的 `.local-data/` 下。需要从头演示时，在启动前执行 `export LINEWORK_DATA="$(mktemp -d)"`。

## Workflow · 使用流程图

### From PDF to signed copy · 从原始 PDF 到签署回执

![From PDF to signed copy · 从原始 PDF 到签署回执](docs/diagrams/signoff-workflow.svg)

[Editable Mermaid · 可编辑源文件](docs/diagrams/signoff-workflow.mmd) · [SVG](docs/diagrams/signoff-workflow.svg)

### Controlled instruction approval · 受控指导书审核与批准

![Controlled instruction approval · 受控指导书审核与批准](docs/diagrams/controlled-instruction.svg)

[Editable Mermaid · 可编辑源文件](docs/diagrams/controlled-instruction.mmd) · [SVG](docs/diagrams/controlled-instruction.svg)

## 从已有待签文件开始

首次演示用工号 **1001** 登录。收件箱的“待我签字”列出分配给本人的文件。点 **WI-017 V1.0** 旁的 **去签字**，阅读自动打开的 PDF，再点 **在线签名 → 已阅读，开始签名**。如果已经签过，可在“全部可见”中查看个人签收记录。

## 三分钟体验网签

1. 作业人员 **1001** 发起“交接单”，选择 LOT-A-001，填写交接事项，勾选签署人 **1002**。上传自己的 PDF 或使用模拟 PDF。
2. 以 **1002** 登录，在“待我处理”打开文件和 PDF 原件。点“在线签名”，可以返回阅读，也可以确认已读并进入手写板。
3. 用鼠标按住拖动或直接触屏签名。先选择“放弃本次签名”再重新进入，验证文件仍待签。用工号 **2001** 搜索产线组长，加入常用联系人，勾选抄送，提交签名结果。
4. **2001** 从“抄送我的”下载带手写签名的 PDF。每份签署副本保留原件各页，并追加该次签名回执。可核对笔迹、员工工号、阅读确认时间、签署时间、原文件 SHA-256 与抄送工号。删除常用联系人后，历史抄送关系仍可查询。
5. 对已签资料可以追加更正说明。系统保留签名原记录。普通会签在所有指定人员签齐后显示“已全部签署”。

## 受控文件

初始 A 线 WI-017 V1.0 与 B 线 WI-018 V1.0 已发布。A 线 V1.0 保留一条早期的账号签收记录，早期记录单独展示，对应历史上采用的确认方式。演示新版可依次用 **3001 提交 → 2001 审核签字 → 4001 批准签字 → 1001 阅读签字**。

- 可比较 [A 线 V1.0](samples/WI-017_v1.0.pdf) 和 [A 线 V1.1](samples/WI-017_v1.1.pdf)。新版第 1 页增加批次编号和第二人核对，第 2 页有修订说明。
- 自定义受控 PDF 首页须有可提取字段，例如 `Document: WI-017   Revision: 1.1   Line: A`。系统检查三个字段与表单的一致性、文件是否加密、页数（1–60）和大小（最多 8 MB）。普通会签支持一般 PDF。
- 五类业务人员均可发起文件。组长审核与管理批准独立于发起人。新受控版本发布时，生成该线在岗作业人员的签收名单，旧版及其记录可追溯。
- 收件箱支持待办、我发起、抄送和全部可见四个视图，可按文号、批次、版本、工号或人员检索。抄送仅产生知会；签署名单由发起或发布流程确定。
- 常用联系人由每位用户维护。工号检索展示姓名、岗位与所属产线，提交时服务端再次校验接收范围。手写笔迹、签收状态和抄送在同一事务保存。重复提交相同签署请求返回原回执。
- 回执是本地账号的手写签署记录。此演示未接入身份认证机构或 CA 证书签名。

## 演示身份

| 身份 | 工号与账号 |
|---|---|
| A 线作业员 | 1001 / operator；1002 / operator2 |
| A 线组长 | 2001 / lead；2003 / leadA2 |
| B 线作业员、组长 | 1003 / operatorB；2002 / leadB |
| 技术、质量人员 | 3001 / tech；5001 / qa |
| 产线管理人员 | 4001 / manager；4002 / manager2 |
| 账号管理员 | 9001 / admin |

登录页可申请工号、申报账号异常或查询受理结果。账号管理员有独立工作台。
