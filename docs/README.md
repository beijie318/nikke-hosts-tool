# 文档

NIKKE hosts 工具的文档索引。最新版本：**0.6.1**。

## 快速导航

| 文档 | 适合谁 | 内容 |
|---|---|---|
| [使用说明](使用说明.txt) | 普通用户 | 菜单、下载、写入 hosts、恢复、常见问题 |
| [变更记录](CHANGELOG.md) | 想了解版本差异 | 0.3.0 ~ 0.6.1 的功能变化 |
| [项目主页](../README.md) | 开发者 / 深入排查 | 原理、IPv6、测速、DNS、构建与发布 |
| [历史归档](archive/) | 查旧记录 | 2026-11 / 2026-12 的详细排查过程 |

## 当前版本重点

- IPv4 / IPv6 双栈，自动选最优地址
- 动态发现 CloudFront / EdgeOne 边缘，严格校验证书链、域名和有效期
- 45 台 UDP DNS + 腾讯 DoH（`doh.pub`）并行聚合
- AWS CloudFront A 记录作为额外 IPv4 候选
- 实际补包分片（`/chunk/<hash>.pak`）测速，不再只测静态表
- 单线程 / 4 线程分开测速；多线程优先排名
- 菜单 10 资源 CDN 只读诊断（补包分片 + 7 个 catalog + 最多 10 个日志资源域名）

## 目录约定

```text
docs/
├── README.md                 本索引
├── 使用说明.txt               普通用户说明
├── CHANGELOG.md              版本摘要
├── archive/                  历史详细记录
│   ├── CHANGELOG-2026-11.md
│   └── CHANGELOG-2026-12.md
├── logs/                     历史探测输出
├── results/                  历史机器可读结果
└── frames/                   历史教程关键帧
```

`logs/`、`results/`、`frames/` 是历史排查材料，不参与程序运行。

## 版本与发布

- 当前发布：[0.6.1](https://github.com/irisuare/nikke-hosts-tool/releases/tag/0.6.1)
- 历史 Release 已清理，只保留最新版本；旧版本的功能变化见 [CHANGELOG.md](CHANGELOG.md)
- 构建与自动发布见 [README.md](../README.md#自行构建)
