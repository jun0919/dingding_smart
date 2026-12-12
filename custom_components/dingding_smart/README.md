# 叮叮智能 (Dingding Smart) — Home Assistant 集成

把「叮叮智能」App 里的可视门铃 / 智能门锁接入 Home Assistant：有人按门铃、有人开锁时，在 HA 里触发事件，附带开锁人、开锁方式和抓拍图。

代码基于对 `叮叮智能.apk`（包名 `com.lancens.wxdoorbell`，厂商 lancens 自研推送 SDK）的静态逆向，不依赖任何官方开放接口——这套设备本来就没有开放 API。

> **本集成不建立推送长连接，手机 App 不会被顶下线。** 同一个账号的推送通道只允许一条连接，集成不占用它，事件靠轮询云端事件历史获取。

---

## 一、能力

| 能力 | 说明 |
|---|---|
| 门铃呼叫事件 | 有人按门铃 → `event` 实体触发 `doorbell`，`binary_sensor` 置「开」并在设定秒数后复位 |
| 开锁事件 | 按 `content` 字段区分指纹 / 密码 / 刷卡 / 远程 / 钥匙 / 虹膜 / 掌纹 / 指静脉 / 人脸 |
| 开锁人 | 事件属性带 `message`（如「用户 1」） |
| 抓拍图 | 事件属性带 `image_url`（阿里云 OSS 直链，有效期约 30 天） |
| 设备状态 | 电量、信号强度 |
| 远程开锁 | 服务 `dingding_smart.unlock`（走 App 同一个云端接口） |
| 事件延迟 | 默认 3 秒，夜间可单独设（选项里配） |

### 为什么是轮询，不是长连接

原始需求是「维持长连接」。**这条链路实测走不通**，下面把证据摆清楚，省得以后再花时间试。

厂商的推送服务 `chnpush.lancens.com:11001` 确实存在，协议也逆出来了（见第六章）。我们实现了完整客户端，结果是：

| 实测项 | 结果 |
|---|---|
| TLS 握手 + 注册 | 成功，服务器返回 `cmd=2` 和 token |
| 连接保活 | 成功，服务器每 120 秒主动发心跳，连续 20 分钟不掉线 |
| 收到事件帧 `cmd=3` | **零次**。累计 4 个会话、2 个账号、40 余分钟、4 种注册载荷（含真实机型 `samsung/SM-G9910`） |
| 事件是否真实发生 | 是。同一时刻的事件在主账号的事件历史里能查到（门铃 11:59:26、指纹开锁 11:32:54 等） |

结论：服务器接受第三方注册、维持连接、发心跳，但**云端从不把事件路由给第三方连接**。它只推给手机 App 注册的那个 imei。这不是我们参数填错，是服务端的绑定关系在别处建立，逆向层面无法复制。

所以集成改为**轮询事件历史接口**：`POST /v1/api/user/device/event/new`。这条路实测可靠，数据比推送更全（有开锁人、开锁方式、抓拍图）。接口响应约 190 ms，默认 3 秒一轮，门铃延迟最多 3 秒，选项里可以改。

推送客户端代码保留在 `push.py` 里作协议存档，集成不再启用它。原因不只是收不到事件：同一个 uid 只允许一条连接，连上会把你手机 App 挤下线。

---

## 二、安装

### HACS（推荐）
1. HACS → 集成 → 右上角 ⋮ → 自定义存储库
2. 填本仓库地址，类别选「Integration」
3. 安装后重启 Home Assistant

### 手动
把 `custom_components/dingding_smart` 整个目录复制到 HA 配置目录的 `custom_components/` 下，重启。

---

## 三、配置

设置 → 设备与服务 → 添加集成 → 搜「叮叮智能」。

| 字段 | 说明 |
|---|---|
| 服务器区域 | 跟 App 登录时选的区域一致，国内选「中国 (chniot)」 |
| 账号 | App 登录用的邮箱 / 手机号 |
| 密码 | App 登录密码 |

### 主账号和分享子账号都能用

集成本身不区分账号类型。实测主账号和被分享的子账号都能登录、拉设备、读事件历史、触发远程开锁。

唯一的差别不在账号类型，而在**分享建立的时间**：分享之前的历史记录，子账号读不到。所以刚被分享的账号第一次接入时事件列表可能是空的，等有新事件就会正常出现。

REST 登录**不会**把手机 App 挤下线。只有建立推送 socket 才会抢同一个 uid 的连接——集成不建 socket，所以手机 App 不受影响。

> 凭据以明文保存在 `.storage/core.config_entries` 里，这是 HA 集成的常规做法。介意的话请自行加密磁盘。

### 选项：分时段轮询

添加集成后进「设置 → 设备与服务 → 叮叮智能 → 配置」，可以调四项：

| 选项 | 默认 | 说明 |
|---|---|---|
| 白天轮询间隔 | 3 秒 | 夜间时段之外使用，门铃延迟上限就是它 |
| 夜间开始时间 | 23:00 | 支持跨午夜 |
| 夜间结束时间 | 07:00 | 与开始时间相同则视为不启用夜间时段 |
| 夜间轮询间隔 | 5 秒 | 夜间时段内使用 |

改完点提交，集成会自动重载。时段判定每次轮询后重新计算，所以跨越 23:00 / 07:00 边界时无需重启。

请求量参考：3 秒 = 一天 2.88 万次，5 秒 = 1.73 万次。担心被风控就把白天也调到 5–10 秒。

---

## 四、实体

每台设备会生成：

| 实体 | 类型 | 说明 |
|---|---|---|
| `event.xxx_event` | event | 所有事件都从这里出，属性带 `alert` / `message` / `name` / `image_url` / `event_timestamp` |
| `binary_sensor.xxx_doorbell` | binary_sensor | 按门铃后置「开」，默认 30 秒后自动关（可在选项里改） |
| `binary_sensor.xxx_online` | binary_sensor | 设备在线状态 |
| `sensor.xxx_battery` | sensor | 电量 |
| `sensor.xxx_last_event` | sensor | 最近一次事件的中文名 + 全部原始属性 |

### event_type 取值

`doorbell`、`unlock_fingerprint`、`unlock_password`、`unlock_card`、`unlock_app`、`unlock_key`、`unlock_iris`、`unlock_palm`、`unlock_vein`、`unlock_face`、`unlock`、`lock`、`motion`、`alarm`、`tamper`、`emergency_call`、`indoor_call`、`low_battery`、`offline`、`online`、`bind`、`unbind`、`other`

### 自动化示例

```yaml
triggers:
  - trigger: state
    entity_id: event.dingding_men_suo_event
    to: "doorbell"
actions:
  - action: notify.mobile_app_your_phone
    data:
      title: 有人按门铃
      message: "{{ state_attr('event.dingding_men_suo_event', 'alert') }}"
      data:
        image: "{{ state_attr('event.dingding_men_suo_event', 'image_url') }}"
```

按开锁人过滤：

```yaml
conditions:
  - condition: template
    value_template: "{{ state_attr('event.dingding_men_suo_event', 'message') == '用户 1' }}"
```

---

## 五、服务

| 服务 | 说明 |
|---|---|
| `dingding_smart.unlock` | 远程开锁，参数 `device_id`（HA 设备 ID）或 `uid`（设备序列号） |

---

## 六、逆向得到的协议（供维护参考）

### 6.1 云端 REST

| 项 | 值 |
|---|---|
| 国内 API | `https://chniot.lancens.com:6448/` |
| 北美 / 欧洲 | `usaiot` / `euriot`，端口 7071 |
| 公共头 | `bundleid: com.lancens.wxdoorbell`、`baseUrl: formal`、`Token: <登录 token>` |
| 登录 | `POST /v2/api/user/login/sign`，body `{"code":"LSS001","data":RSA(json)}` |
| 登录降级 | `POST /v2/api/user/login/new`，body 为明文 json（RSA 失败时 App 走这条） |
| 设备列表 | `GET /v1/api/user/all/device/list` |
| 事件历史 | `POST /v1/api/user/device/event/new`，body `{"uuid":<设备序列号>,"type":"1"}` |
| 远程开锁 | `POST /v1/api/app/open/lock`，body `{apikey, uuid, time, sign}` |

签名算法（`r7.d.d()`）：小写十六进制 SHA-1。

```
登录:  sha1( (email + apikey + password + APP_SECRET + time).lower() )
开锁:  sha1( token + apikey + device_uid + APP_SECRET + time )
```

RSA 公钥、`apikey`、`APP_SECRET` 都硬编码在 APK 里，见 `const.py`。

**设备列表的两种结构**：自己名下的设备在 `mainList`，序列号字段是 `uid`；别人分享给你的在 `shareList`，序列号字段是 `duid`，`suid` 是分享者账号 id，名字在 `group_name`。搞混会得到序列号 `9` 这种垃圾值。

### 6.2 事件历史接口（实际使用的数据源）

响应 `resultData` 下有两个数组：`eventList`（门锁活动）和 `oneList`（门铃呼叫）。同一次门铃会在两边各出现一条，`event_guid` 相同，靠它去重。

```json
{"uid":"LSV341BOY1J6G0JE3JRF","type":"6","event_guid":"...",
 "time_stamp":1797044566,"time":"2026-12-12 11:32:54","event_user_id":"1",
 "img":"<base64 后的抓拍图 URL>","width":1920,"height":1080,
 "info":"<base64: {...}>"}
```

`info` 解开后：

```json
{"user_id":"1","user_name":"","event_type":"15","event_device":"LOCK_PUSH",
 "content":"00","other":"00","orientation":"90"}
```

| 字段 | 含义 |
|---|---|
| `type` | 外层大类：`1` 门铃呼叫，`6` 门锁活动 |
| `info.event_device` | `LOCK_PUSH` 门锁事件，`BLE_PUSH` 蓝牙直连，缺省为呼叫 |
| `info.event_type` | **十六进制**解析（`Integer.parseInt(x, 16)`）。`15`(=21) 是开锁 |
| `info.content` | **十六进制**的凭证类型，见下表 |
| `info.user_id` | 开锁人编号，`user_name` 通常为空，只能显示「用户 N」 |
| `img` | base64 后的 OSS 直链，签名有效期约 30 天 |

`content` 取值（对照 `resources.arsc` 里的字符串资源确认）：

| content | 方式 | content | 方式 |
|---|---|---|---|
| 0 | 指纹 | 5 | 虹膜 |
| 1 | 密码 | 6 | 掌纹 |
| 2 | 刷卡 | 7 | 指静脉 |
| 3 | 远程 / App | 8 | 人脸 |
| 4 | 钥匙 | | |

### 6.3 推送长连接（已实测不可用，保留备查）

```
TLS 1.2 → chnpush.lancens.com:11001
帧 = int32 cmd(小端) | int32 length(小端) | payload
```

| cmd | 方向 | 内容 |
|---|---|---|
| 1 | C→S | 注册 JSON：`{"imei":"<毫秒>_<12位随机>_<用户id>","imsi":...,"type":..,"brand":..,"bundle_id":..}` |
| 2 | S→C | `{"token":"...","status":"0"}` |
| 3 | S→C | 事件 JSON（实测从未收到） |
| 0 | 双向 | 心跳 / 应答，payload 是毫秒时间戳字符串 |

`imei` 必须是**三段**：`LibPushUtils.getRandomStringWithCache()` 生成的是 `<时间戳>_<12位随机>_<用户id>`，两段格式能注册成功但更不可能被路由。服务器按最后一段识别用户。

TLS 细节（踩过的坑）：推送服务器证书链不合法，且只接受 RSA 密钥交换的老套件。OpenSSL 3 默认安全级别会直接握手失败，必须：

```python
ctx.maximum_version = ssl.TLSVersion.TLSv1_2
ctx.set_ciphers("ALL:@SECLEVEL=0")
ctx.verify_mode = ssl.CERT_NONE
```

`push.py` 里的 `build_ssl_context()` 就是干这个的。

### 6.4 推送 type 取值（`com.lancens.libpush.model.PushInfo`）

仅作参考，事件走历史接口后不再使用。

| type | 含义 | type | 含义 |
|---|---|---|---|
| 0 | PIR 移动侦测 | 12 | 防拆告警 |
| 1 | 门铃呼叫 | 13 | 室内呼叫 |
| 2 | 指纹开锁 | 20 | 设备离线 |
| 3 | 密码开锁 | 21 | 设备上线 |
| 4 | 电量低 | 22 | 解绑 |
| 5 | UART 透传 | 23 | 绑定 |
| 6 | 上锁 | 100 | 图片转存 |
| 8/9 | 低温/高温告警 | 200/201 | 添加/拒绝 |
| 10 | 声音告警 | 300 | 服务器更新 |
| 11 | 紧急呼叫 | | |

---

## 七、已知限制

1. **没有官方支持**。协议随时可能被厂商改掉，改了就失效。
2. **事件延迟最多 10 秒**，不是实时。这是轮询的代价，推送链路拿不到。
3. **分享账号看不到分享之前的历史记录**，新事件正常。
4. **开锁人只能显示「用户 N」**。`user_name` 字段厂商一直返回空串，App 里的备注名存在本地数据库，云端不返回。
5. **`lock` 事件不代表权威门锁状态**，只是「有人上锁」的通知。
6. **离线状态**依赖设备列表里的 `online_type` 字段，不是实时推送。
7. **抓拍图 URL 30 天后失效**，需要长期保存的话自己下载归档。
8. 没有做 7×24 长时间压测。默认 3 秒轮询，一天约 2.9 万次请求；如果账号被风控，在集成选项里把「事件轮询间隔」调大。

---

## 八、排错

打开日志：

```yaml
logger:
  logs:
    custom_components.dingding_smart: debug
```

- 提示「需要重新认证」→ 账号密码在 App 里改过，或者被风控。点提示重新输入密码即可，集成会自动重载，不用删除重建。
- 卡在「无法连接叮叮智能服务器」→ 检查区域是否选对，或者账号被风控。网络类错误会自动重试，不会静默失效。
- 登录报 `no user` → 账号不存在；报 `username or password error` → 密码错。
- 连上了但收不到事件 → 用 App 触发一次门铃，看日志有没有 `event poll` 相关输出；确认设备序列号解析正确（分享设备的序列号在 `duid` 字段）。
- 事件重复触发 → 正常情况下 `event_guid` 会去重；如果重复，先看日志里同一条事件是不是被解析出两个不同的 guid。
- 手机 App 频繁掉线 → 检查有没有别的东西在用同一个账号建推送连接，集成本身不会。

---

## 九、开发与测试

纯函数部分（时段判定、事件解码）不依赖 Home Assistant，可以直接跑单元测试：

```bash
pip install pytest
python -m pytest tests -q
```

覆盖范围：

| 文件 | 内容 |
|---|---|
| `tests/test_schedule.py` | 跨午夜时段判定、边界值（07:00 整点）、非法输入降级 |
| `tests/test_events.py` | 9 种开锁方式解码、门铃行、`info` 缺失降级、guid 稳定性 |

厂商改字段时，先跑这两个测试，能快速定位是解码逻辑坏了还是接口变了。
