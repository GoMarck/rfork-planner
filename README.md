# rfork-planner

`rfork-planner` 是用于对接 vLLM rfork seed 协议的 planner/mock 服务项目。

## 1. 文档

- 设计文档：`docs/rfork-planner.md`

## 2. 支持的接口

- `POST /add_seed`：seed 心跳上报与注册
- `GET /get_seed`：申请 seed（分配资源点并返回 `USER_ID`）
- `POST /put_seed`：释放 seed（释放资源点）

所有接口使用 HTTP Header 传参，与 vLLM commit `9106c17d5b8f14c2ded792bca01ba139f6c862e5` 对齐。

## 3. 快速开始

```bash
# 1) 安装构建工具
python -m pip install --upgrade build

# 2) 构建 wheel
python -m build

# 3) 安装 wheel
pip install dist/rfork_planner_mock-<version>-py3-none-any.whl

# 4) 启动服务（默认 0.0.0.0:18080）
rfork-planner-mock
```

## 4. 关键配置

- `RFORK_MOCK_HOST`：监听地址，默认 `0.0.0.0`
- `RFORK_MOCK_PORT`：监听端口，默认 `18080`
- `RFORK_MOCK_HEARTBEAT_TTL_SEC`：心跳超时阈值，默认 `60`
- `RFORK_MOCK_HEARTBEAT_SWEEP_SEC`：保活扫描周期，默认 `5`
- `RFORK_MOCK_DEFAULT_RESOURCE_POINTS`：seed 默认资源点容量，默认 `1`
- `RFORK_MOCK_ALLOC_POLICY`：分配策略，`fifo` 或 `lru`

## 5. 接口联调示例

### 5.1 add_seed

```bash
curl -i -X POST "http://127.0.0.1:18080/add_seed" \
  -H "SEED_KEY: modelA\$strategyA\$kv_both\$0\$0" \
  -H "SEED_IP: 10.0.0.10" \
  -H "SEED_PORT: 19000" \
  -H "SEED_RANK: 0" \
  -H "SEED_REFCNT: 0"
```

### 5.2 get_seed

```bash
curl -i -X GET "http://127.0.0.1:18080/get_seed" \
  -H "SEED_KEY: modelA\$strategyA\$kv_both\$0\$0"
```

成功时从响应头读取：`SEED_IP`、`SEED_PORT`、`SEED_RANK`、`USER_ID`。

### 5.3 put_seed

```bash
curl -i -X POST "http://127.0.0.1:18080/put_seed" \
  -H "SEED_IP: 10.0.0.10" \
  -H "SEED_PORT: 19000" \
  -H "SEED_RANK: 0" \
  -H "USER_ID: <from-get-seed-response>"
```

## 6. 行为说明

- 若 seed 超过 `60s` 未收到 `add_seed` 心跳，将被视为故障并剔除。
- `get_seed` 会占用一个资源点；`put_seed` 释放资源点。
- 当目标 `SEED_KEY` 下全部资源点已占满，`get_seed` 返回 `404`。

## 7. 与 vLLM 对接

在 vLLM 侧设置：

- `RFORK_SCHEDULER_URL=http://<planner_host>:<planner_port>`
- `MODEL_URL`
- `MODEL_DEPLOY_STRATEGY_NAME`
- 可选：`RFORK_SEED_KEY_SEPERATOR`（默认 `$`）

vLLM 将按 Header 协议调用 planner。

## 8. 本地替代联调脚本（requests）

不依赖真实环境，可直接运行以下脚本模拟 vLLM 调用序列并自动断言协议一致性：

```bash
python3 scripts/local_protocol_e2e.py
```

脚本覆盖：

- `add_seed -> get_seed -> put_seed` 主流程
- `get_seed` 资源点占满返回 `404`
- `put_seed` 非法 `USER_ID` 返回 `404`
- 心跳超时（TTL）后 seed 被剔除，`get_seed` 返回 `404`
