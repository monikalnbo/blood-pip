# blood-pip

[English](README.md) | 简体中文

给 [Blood](https://github.com/anomalyco/blood) 生态包用的 pip 式包管理器（**最低 Blood 版本：0.0.21**；已测 0.0.21 / 0.0.22 / 0.0.23 / 0.0.24 / 0.0.25 / 0.0.26 / 0.0.27 / 0.0.28 / 0.0.29，pre-alpha）。

## Blood 版本对照表

像 Minecraft 的 mod 一样，每个 Blood 版本对应一个适配包版本。
按你的 Blood 工具链版本选对应的包：

| Blood 版本 | 包版本 | 状态 |
|---|---|---|
| 0.0.21 | [v0.1.0-blood0.0.21](https://github.com/monikalnbo/blood-pip/releases/tag/v0.1.0-blood0.0.21) | ✅ 已实测（[CI](https://github.com/monikalnbo/blood-pip/actions)） |
| 0.0.22 | [v0.1.0-blood0.0.22](https://github.com/monikalnbo/blood-pip/releases/tag/v0.1.0-blood0.0.22) | ✅ 已实测（[CI](https://github.com/monikalnbo/blood-pip/actions)） |
| 0.0.23 | [v0.1.0-blood0.0.23](https://github.com/monikalnbo/blood-pip/releases/tag/v0.1.0-blood0.0.23) | ✅ 已实测 ([CI](https://github.com/monikalnbo/blood-pip/actions)) |
| 0.0.24 | [v0.1.0-blood0.0.24](https://github.com/monikalnbo/blood-pip/releases/tag/v0.1.0-blood0.0.24) | ✅ 已实测 ([CI](https://github.com/monikalnbo/blood-pip/actions)) |
| 0.0.25 | [v0.1.0-blood0.0.25](https://github.com/monikalnbo/blood-pip/releases/tag/v0.1.0-blood0.0.25) | ✅ 已实测 ([CI](https://github.com/monikalnbo/blood-pip/actions)) |
| 0.0.26 | [v0.1.0-blood0.0.26](https://github.com/monikalnbo/blood-pip/releases/tag/v0.1.0-blood0.0.26) | ✅ 已实测 ([CI](https://github.com/monikalnbo/blood-pip/actions)) |
| 0.0.27 | [v0.1.0-blood0.0.27](https://github.com/monikalnbo/blood-pip/releases/tag/v0.1.0-blood0.0.27) | ✅ 已实测 ([CI](https://github.com/monikalnbo/blood-pip/actions)) |
| 0.0.28 | [v0.1.0-blood0.0.28](https://github.com/monikalnbo/blood-pip/releases/tag/v0.1.0-blood0.0.28) | ✅ 已实测 ([CI](https://github.com/monikalnbo/blood-pip/actions)) |
| 0.0.29 | [v0.1.0-blood0.0.29](https://github.com/monikalnbo/blood-pip/releases/tag/v0.1.0-blood0.0.29) | ✅ 已实测 ([CI](https://github.com/monikalnbo/blood-pip/actions)) |

## 快速验证与宿主边界

| 项目 | 说明 |
|---|---|
| **核心入口（Entry point）** | [`blood_pip.py`](https://github.com/monikalnbo/blood-pip/blob/main/blood_pip.py)（索引：[`index.json`](https://github.com/monikalnbo/blood-pip/blob/main/index.json)） |
| **已测编译器版本** | Blood `0.0.21`、`0.0.22`、`0.0.23`、`0.0.24`、`0.0.25`、`0.0.26`、`0.0.27`、`0.0.28`、`0.0.29`（CI 矩阵 + 每日 `latest` canary） |
| **一条命令验证** | `python3 -m unittest -v test_blood_pip.py` |
| **负例测试（Negative fixtures）** | [`test_blood_pip.py`](https://github.com/monikalnbo/blood-pip/blob/main/test_blood_pip.py)：SHA-256 不匹配拒绝、`vendor/` 篡改检测（`verify`）、不支持的 `--blood-version 0.9.99`、损坏的 `package.blood`、注释里的 `Dep` 防误判、卸载不存在的包 |

**工具与宿主边界：**
- **`blood-pip` 负责：** 跳过字符串与注释的 `package.blood` 接线/卸载、`workspace.blood` 初始化、`blood_versions` 版本路由（`--blood-version` 或自动探测）、保留二进制资源的 `vendor/` 拷贝，以及 `blood-pip.lock.json` 目录树 SHA-256 校验（`verify`）。
- **宿主/用户必须负责：** 非本地 sibling 目录场景下的远程 Git 拉取、上游来源可信性审计，以及将 `blood-pip.lock.json` 提交锁定。


Blood 没有中心仓库：`blood pkg add github:owner/repo@tag` 从 Git 拉包。blood-pip 补本地/vendored 工作流：本地索引、一行命令装进 `vendor/`、自动接线 `package.blood` + `workspace.blood`（Blood 的 path 依赖必须是 workspace 成员，blood-pip 会一并设置）。

工具本身是 Python（独立于 Blood 工具链运行的构建工具）。它安装的库是纯 Blood。

## 用法

```sh
python3 blood_pip.py list
python3 blood_pip.py search render
python3 blood_pip.py info blood_kit
python3 blood_pip.py install blood_kit --target my-app
python3 blood_pip.py install blood_graphics --target my-app
cd my-app && blood run
```

实测会话（示例应用用 blood-kit 数学 + blood-graphics 渲染）：

```text
$ blood-pip install blood_kit --target example-app
installed blood_kit 0.1.0 -> .../example-app/vendor/blood-kit (wired into package.blood, created workspace.blood)
$ blood-pip install blood_graphics --target example-app
installed blood_graphics 0.1.0 -> .../example-app/vendor/blood-graphics (wired into package.blood)
$ cd example-app && blood run
sqrt(2)=1.414213562373095 sin(pi/2)=1.0000000000000002 cross_z=1.0
wrote demo.ppm (320x240)
```

## 索引

脚本旁的 `index.json`（可用 `$BLOOD_PIP_INDEX` 覆盖）列出包：名称、版本、描述、本地路径、GitHub 仓库、许可证。指向你自己的包目录即可跑私有索引。包有 GitHub 仓库时，官方 `blood pkg add github:owner/repo@tag` 同样可用。

### 前期启动激励

作为前期启动计划的一部分，面向早期贡献者：**三个 PR = 0.5 USD**。
在五个 Blood 生态包（blood-kit、blood-graphics、blood-net、
blood-agent、blood-pip）累计提交满 3 个 PR，只有通过 CI 且被合并
的才计入，凑数/刷量 PR 不计。奖励在项目一周年时由维护者 lnbo
统一发放。达标后发邮件到 3874471438@qq.com 领取、私下确认发放
渠道——请不要在 PR 或 issue 里公开支付信息。

## 限制与兼容性

- 只有本地索引：无远程仓库协议、无版本求解、无 Blood 之外的 lockfile。安装会替换已有的 `vendor/<目录>` 副本。
- 目标必须已经是 Blood 包（先 `blood new`）。
- Blood 是 pre-alpha；`workspace.blood` 接线已在 0.0.21、0.0.22、0.0.23、0.0.24、0.0.25、0.0.26、0.0.27、0.0.28 与 0.0.29（CI 矩阵）验证，按其 path 依赖规则，每个版本可能需要更新。

## 路线图

- HTTPS 远程索引、版本选择、`uninstall`、`freeze`

## 贡献

PR 合并前会审查。PR 必须通过 CI、说明改了什么为什么改、保持 `index.json` 与包同步。欢迎 AI 协助——在 PR 描述里声明即可。

## 许可证

APACHENC-1.0（Apache License 2.0 + NO CLAUDE 排除条款）——**source-available（源码可见）**，不是 OSI 开源。见 [LICENSE](LICENSE)。
