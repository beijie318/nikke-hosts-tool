# 变更记录

最新版本 **0.6.1**。历史 Release 已清理，只保留最新版本；本文件保留功能变化摘要。

## 0.6.1

- 下载测速同时测单线程（2MB×2）和 4 线程（Range 512KB×4）
- 单/多线程分开显示，多线程优先排名，单线程作次关键字
- 避免单线程快但并发差的节点被误选

## 0.6.0

- 新增腾讯 DNSPod DoH：`https://doh.pub/dns-query`
- 新增 AWS CloudFront A 记录作为 cloud 的 IPv4 候选
- 说明 AWS 无公开递归 DNS、COS 不是 DNS

## 0.5.2

- 完整测速从约 3 条增加到 8~10 条
- 256KB 粗测每族前 5 条；完整测总榜前 8 + 每族最快 + 种子

## 0.5.1

- 菜单 10 改测当前实际补包分片 + 7 个 catalog + 最多 10 个日志资源域名

## 0.5.0

- 使用实际补包分片 `/chunk/<hash>.pak` 做 cloud 测速
- 自动扫描本地 `core\chunk\ranges\*.pak_*` 拼地址
- cloud hosts 选择直接反映 29.8GB 补包通道

## 0.4.9

- 新增菜单 10：资源 CDN 只读诊断
- 比较系统 DNS / hosts / 其它 A 记录，512KB 抽样

## 0.4.8

- GitHub 配置拉取增加镜像：gh-proxy、xsadwsd、ednovas、tvv、imciel、fastgit
- 最后回退 raw.githubusercontent.com

## 0.4.7

- 自动读取 EpinelPS 最新 `gameconfig.json`，缓存 12 小时
- 自动获取当前 StaticData 地址

## 0.4.6

- 内置测速地址从 153 catalog 换成 154 StaticData.pack
- 旧缓存自动升级

## 0.4.5

- 修复 IPv6 不参与下载测速的问题
- 历史路径只作参考，不再参与最终排序

## 0.4.4

- 修复满屏「← 当前 DNS」标记
- 只标 hosts / 系统 DNS，聚合结果不再重复标记

## 0.4.3

- 候选变多后的性能优化：TCP 预检、证书并发、延迟 top N、两段测速
- DNS / IPv6 动态发现并行预取

## 0.4.2

- 45 台 IPv4 / IPv6 公共 DNS 全量并行聚合
- 每个地址族限制候选数量，避免检测过慢

## 0.4.1

- 自动寻找 cloud 测速路径，不再让用户输入
- 菜单 9 → 5 可选手动设置

## 0.4.0

- 所有游戏域名尝试动态 IPv6 匹配
- CloudFront / EdgeOne 分域名校验证书
- 主域名暂无证书匹配的 IPv6，继续 IPv4

## 0.3.0

- 首个完整 IPv4 / IPv6 双栈版本
- hosts 写入支持 A + AAAA、旧地址清理、备份恢复
- GitHub Actions 自动测试、打包和发布

## 历史详细记录

- [2026-11 排查与变更](archive/CHANGELOG-2026-11.md)
- [2026-12 IPv6 / 双栈详细记录](archive/CHANGELOG-2026-12.md)
