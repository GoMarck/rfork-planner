# rfork-planner 设计说明（基于 vLLM commit `9106c17d5b8f14c2ded792bca01ba139f6c862e5`）

## 1. 背景与目标

本文合并以下两类内容：

- vLLM rfork seed 协议（`get_seed` / `add_seed` / `put_seed`）技术说明
- 纯 Python `rfork-planner` mock 服务概要设计（支持打包 wheel）

目标是提供一个可直接联调 vLLM 的 planner 服务规范与实施方案。

## 2. 协议来源与代码范围

协议行为来源于 vLLM commit `9106c17d5b8f14c2ded792bca01ba139f6c862e5`：

- `vllm/model_executor/model_loader/rfork/utils.py`
- `vllm/model_executor/model_loader/rfork/rfork_worker.py`
- `vllm/model_executor/model_loader/rfork/seed_server.py`
- `vllm/model_executor/model_loader/rfork/transfer_engine.py`

## 3. seed key 构造规则

### 3.1 环境变量

- `RFORK_SCHEDULER_URL`
- `MODEL_URL`
- `MODEL_DEPLOY_STRATEGY_NAME`
- `RFORK_SEED_KEY_SEPERATOR`（默认 `$`）

### 3.2 计算规则

```text
SEED_KEY = MODEL_URL + SEP + MODEL_DEPLOY_STRATEGY_NAME
local_seed_key = SEED_KEY + SEP + disaggregation_mode + SEP + node_rank + SEP + tp_rank [+ SEP + "draft"]
```

`is_draft_worker=True` 时追加 `draft`。

## 4. HTTP 协议定义（与 vLLM 对齐）

说明：scheduler 相关接口参数均通过 **HTTP Header** 传输。

### 4.1 `GET /get_seed`

请求头：

- `SEED_KEY`

成功响应：

- `status_code = 200`
- 响应头包含：`SEED_IP`、`SEED_PORT`、`USER_ID`、`SEED_RANK`

失败语义：

- `404`：无可用 seed 或对应资源点已被占满
- 其他非 200：vLLM 侧视为失败

示例：

```bash
curl -i -X GET "${RFORK_SCHEDULER_URL}/get_seed" \
  -H "SEED_KEY: ${LOCAL_SEED_KEY}"
```

### 4.2 `POST /add_seed`

请求头：

- `SEED_KEY`
- `SEED_IP`
- `SEED_PORT`
- `SEED_RANK`
- `SEED_REFCNT`

成功响应：

- `status_code = 200`

行为要求：

- 注册或刷新 seed 心跳时间戳
- 接口需幂等

示例：

```bash
curl -i -X POST "${RFORK_SCHEDULER_URL}/add_seed" \
  -H "SEED_KEY: ${LOCAL_SEED_KEY}" \
  -H "SEED_IP: ${SEED_IP}" \
  -H "SEED_PORT: ${SEED_PORT}" \
  -H "SEED_RANK: ${TP_RANK}" \
  -H "SEED_REFCNT: 0"
```

### 4.3 `POST /put_seed`

请求头：

- `SEED_IP`
- `SEED_PORT`
- `USER_ID`
- `SEED_RANK`

成功响应：

- `status_code = 200`

行为要求：

- 释放 `get_seed` 时持有的资源点

示例：

```bash
curl -i -X POST "${RFORK_SCHEDULER_URL}/put_seed" \
  -H "SEED_IP: ${SEED_IP}" \
  -H "SEED_PORT: ${SEED_PORT}" \
  -H "USER_ID: ${USER_ID}" \
  -H "SEED_RANK: ${SEED_RANK}"
```

## 5. seed 实例侧 HTTP 接口（供 client 拉取）

由 seed worker 本地 FastAPI 服务提供：

- `GET /get_rfork_transfer_engine_info?seed_key=...`
- `GET /health_check_with_key?seed_key=...`
- `GET /rfork_fetch_seed`

关键点：`get_rfork_transfer_engine_info` 必须校验 `seed_key`，匹配才返回元信息。

## 6. planner 内部状态与调度规则

## 6.1 数据模型

- `SeedRecord`
  - `seed_key`
  - `seed_ip`
  - `seed_port`
  - `seed_rank`
  - `last_heartbeat_ts`
  - `resource_total`
  - `resource_used`

- `LeaseRecord`
  - `user_id`
  - `seed_identity`（`ip:port:rank`）
  - `seed_key`
  - `allocated_points`
  - `leased_at`

## 6.2 必选规则 A：心跳保活与故障剔除

- `add_seed` 每次到达都会刷新 `last_heartbeat_ts`。
- planner 内部保活检查周期建议 `5s`。
- 若某 seed 超过 `60s` 未上报心跳，则视为故障：
  - 从可分配集合删除该 seed；
  - 清理其未完成租约（标记失效）；
  - 后续 `get_seed` 不再返回该 seed。

## 6.3 必选规则 B：资源点占用与释放

- 每个 seed 拥有资源点容量 `resource_total`（可由配置给默认值，如 `1`）。
- `get_seed` 成功时占用资源点（`resource_used += 1`），并生成 `USER_ID` 关联 lease。
- `put_seed` 根据 `(SEED_IP, SEED_PORT, SEED_RANK, USER_ID)` 释放资源点（`resource_used -= 1`）。
- 当匹配 `SEED_KEY` 的所有 seed 均 `resource_used >= resource_total` 时，`get_seed` 返回 `404`。

## 7. Mock 服务实现设计（纯 Python）

建议包名：`rfork_planner_mock`

```text
rfork-planner/
  README.md
  pyproject.toml
  docs/
    rfork-planner.md
  src/rfork_planner_mock/
    __init__.py
    app.py
    api.py
    config.py
    models.py
    scheduler.py
    store.py
    gc.py
    server.py
    utils.py
  tests/
    test_add_seed.py
    test_get_seed.py
    test_put_seed.py
    test_heartbeat_gc.py
    test_capacity_404.py
```

### 7.1 并发一致性

- 共享状态由单实例 `Store` 管理。
- 使用 `threading.RLock`（或 `asyncio.Lock`）保护读改写。
- `get_seed` 分配与 lease 写入需在同一临界区内完成。

### 7.2 可配置项

- `RFORK_MOCK_HOST`（默认 `0.0.0.0`）
- `RFORK_MOCK_PORT`（默认 `18080`）
- `RFORK_MOCK_HEARTBEAT_TTL_SEC`（固定要求默认 `60`）
- `RFORK_MOCK_HEARTBEAT_SWEEP_SEC`（默认 `5`）
- `RFORK_MOCK_DEFAULT_RESOURCE_POINTS`（默认 `1`）
- `RFORK_MOCK_ALLOC_POLICY`（`fifo` / `lru`）

## 8. wheel 打包能力

采用 PEP 621：

- 构建：`python -m build`
- 安装：`pip install dist/rfork_planner_mock-<version>-py3-none-any.whl`
- CLI 入口：
  - `rfork-planner-mock = rfork_planner_mock.server:main`

## 9. 分步骤执行计划（含验收与回归）

### 步骤 1：项目骨架与打包基线

实现特性：

- 初始化 `src/` 布局
- 配置 `pyproject.toml`
- 提供 `rfork-planner-mock` 启动命令

测试用例验收：

- `python -m build` 产出 wheel
- 新建虚拟环境可 `pip install` 并执行 `rfork-planner-mock --help`

执行回归通过：

- `pytest -q`（空用例或基础 smoke）通过
- 包安装/启动不报错

### 步骤 2：基础协议接口

实现特性：

- `POST /add_seed`
- `GET /get_seed`（响应头返回 seed 信息）
- `POST /put_seed`

测试用例验收：

- add/get/put 完整链路成功
- Header 缺失时返回 `400`
- `get_seed` 无数据时返回 `404`

执行回归通过：

- 现有全部单测通过
- 接口契约与 vLLM header 命名一致

### 步骤 3：资源点模型（容量控制）

实现特性：

- 每个 seed 维护 `resource_total/resource_used`
- `get_seed` 占用资源点
- `put_seed` 释放资源点
- 资源全部占满时 `get_seed` 返回 `404`

测试用例验收：

- `resource_total=1` 时连续两次 `get_seed`：首个 `200`、次个 `404`
- 执行 `put_seed` 后再次 `get_seed` 返回 `200`
- 非法 `USER_ID` 释放返回 `400/404`

执行回归通过：

- 新增容量相关测试全部通过
- 原有 add/get/put 用例无回归

### 步骤 4：60s 心跳保活与故障剔除

实现特性：

- 记录 `last_heartbeat_ts`
- 后台 sweep 线程按 `heartbeat_ttl=60s` 清理超时 seed
- 清理后 seed 不再可分配

测试用例验收：

- 超过 TTL 的 seed 自动剔除
- 被剔除 seed 对应 `get_seed` 返回 `404`
- 心跳刷新可避免被剔除

执行回归通过：

- 心跳清理与容量控制组合场景测试通过
- 接口行为在并发请求下无明显不一致

### 步骤 5：联调与发布验收

实现特性：

- 提供联调脚本与示例 curl
- 提供运行日志关键字段
- 固化发布流程（版本号、wheel、变更记录）

测试用例验收：

- 使用 vLLM 实际发起 `add_seed/get_seed/put_seed` 请求可走通
- vLLM 在 seed 不可用或容量不足时可收到预期失败（404）

执行回归通过：

- 全量 `pytest` 通过
- 一轮端到端联调 smoke 通过

## 10. 兼容性要求总结

- scheduler 三接口均需从 Header 读取参数。
- `get_seed` 需通过响应头返回 seed 信息。
- `add_seed` 需幂等。
- `put_seed` 必须以 `(SEED_IP, SEED_PORT, USER_ID, SEED_RANK)` 精确释放。
- 必须实现 `60s` 心跳超时剔除。
- 必须实现资源点占用/释放与“占满返回 404”。

