# Contributing

Pull requests are reviewed before merge. A PR must pass CI, explain what
changed and why, and add or update tests for new behaviour. AI
assistance is welcome — disclose it in the PR description.

## Early launch incentive / 前期启动激励

As an early launch incentive for early contributors: **three merged
PRs = $0.50**. Submit three PRs across the five Blood ecosystem
packages (blood-kit, blood-graphics, blood-net, blood-agent,
blood-pip); only PRs that pass CI and are merged count, trivial or
spam PRs do not. Rewards are paid out together by the maintainer,
lnbo, on the project's first anniversary. To claim yours, email
3874471438@qq.com and confirm the payout channel privately — please
do not post payment details in PRs or issues.

作为前期启动计划的一部分，面向早期贡献者：**三个 PR = 0.5 USD**。
在五个 Blood 生态包（blood-kit、blood-graphics、blood-net、
blood-agent、blood-pip）累计提交满 3 个 PR，只有通过 CI 且被合并
的才计入，凑数/刷量 PR 不计。奖励在项目一周年时由维护者 lnbo
统一发放。达标后发邮件到 3874471438@qq.com 领取、私下确认发放
渠道——请不要在 PR 或 issue 里公开支付信息。

## Versioned releases / 按 Blood 版本发适配包

This package follows the Minecraft-mod model: **one adapted release per
Blood version**, tagged `v<package>-blood<blood>` (e.g.
`v0.1.0-blood0.0.22`). When Blood ships a new version: add it to the CI
matrix, make the full test suite pass on that exact toolchain, then cut
the matching `-blood<version>` tag/release and update the compatibility
table in both READMEs, `manifest.json`, and the awesome-blood index.
Never release an adapted build that has not passed CI on its Blood
version.

本包按 Minecraft mod 模式发版：**每个 Blood 版本对应一个适配包**，
tag 形如 `v<包版本>-blood<Blood版本>`（如 `v0.1.0-blood0.0.22`）。
Blood 出新版时：先把新版加入 CI 矩阵、全量测试在该工具链上通过，
再打对应的 `-blood<版本>` tag/release，并同步更新中英 README 对照表、
`manifest.json` 与 awesome-blood 索引。没在对应 Blood 版本过 CI 的
适配包不许发。
