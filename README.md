# 叮叮智能 Home Assistant 集成

把「叮叮智能」App 里的可视门铃 / 智能门锁接入 Home Assistant。有人按门铃、有人开锁时，HA 里会触发事件，带开锁人、开锁方式和抓拍图。

整套实现基于对 Android App（`com.lancens.wxdoorbell`）的静态逆向，不依赖任何官方接口 —— 这设备本来就没有开放 API。

## 安装

### HACS

1. HACS → 集成 → 右上角 ⋮ → 自定义存储库
2. 仓库地址填本仓库，类别选「Integration」
3. 安装后重启 Home Assistant
4. 设置 → 设备与服务 → 添加集成 → 搜「叮叮智能」

### 手动

把 `custom_components/dingding_smart` 复制到 HA 配置目录的 `custom_components/` 下，重启。

## 注意

- **必须用主账号**。分享的子账号读不到事件历史，拿不到任何事件。
- 事件延迟最多 10 秒（轮询）。厂商的推送长连接不接受第三方接入，实测无法收到事件，细节见集成目录下的 README。

完整文档：[`custom_components/dingding_smart/README.md`](custom_components/dingding_smart/README.md)

## 支持的实体

| 实体 | 说明 |
|---|---|
| `event.*_event` | 门铃、开锁、告警等全部事件 |
| `binary_sensor.*_doorbell` | 门铃状态，按铃后保持若干秒 |
| `binary_sensor.*_online` | 设备在线状态 |
| `sensor.*_battery` | 电量 |
| `sensor.*_last_event` | 最近一次事件 |

服务 `dingding_smart.unlock` 可以远程开锁。

## 免责

逆向实现，厂商改协议就会失效。自用为主，风险自负。
