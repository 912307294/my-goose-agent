# Goose 票务 · 网上订票系统（MVP）

通用票务演示应用（演出 / 电影 / 景区），跑通「浏览列表 → 票务详情 → 选择票档 → 订单确认 → 模拟支付 → 订单查询」完整闭环。

- **不做**：登录、后台管理、选座、真实支付、AI 助手、联网检索。
- **模拟支付页常驻声明**：本页面为演示用模拟支付，不产生真实扣款。
- 金额一律以**整数分**存储；时间以 **UTC ISO-8601** 存储，展示统一转换为 **Asia/Shanghai**。

## 技术栈

| 层 | 说明 |
| --- | --- |
| 界面 | Streamlit（`st.navigation` 路由，6 个视图） |
| 存储 | 标准库 `sqlite3`，单文件 `data/booking.db`（WAL + `busy_timeout`，写事务 `BEGIN IMMEDIATE`） |
| 分层 | `app.py` → `src/ui` → `src/services` → `src/repositories` → `src/db`；services / repositories 不 import streamlit |
| 测试 | pytest（仅 service / repository 层） |

> `openai`、`duckduckgo-search` 仅在依赖中保留版本，本期主流程不调用。

## 目录结构

```
app.py                     # 入口：初始化 + st.navigation 路由，无业务逻辑
requirements.txt           # 运行依赖（已锁定版本）
requirements-dev.txt       # 开发依赖（pytest）
.env.example               # 配置样例，复制为 .env 使用
.streamlit/config.toml     # Streamlit 配置
src/
  config.py                # 环境变量配置
  models.py                # 领域模型
  errors.py                # 业务异常
  formatting.py            # 金额 / 手机号格式化
  timeutils.py             # UTC / Asia-Shanghai 时间工具
  db/
    connection.py          # 连接、WAL、BEGIN IMMEDIATE 事务
    schema.py              # 5 张表 DDL
    seed.py                # 幂等种子数据 + CLI（--reset）
  repositories/
    events.py              # 票务 / 场次 / 票档查询
    orders.py              # 订单、库存条件扣减 / 释放、状态 CAS
  services/
    catalog.py             # 浏览与详情
    booking.py             # 下单、取消、模拟支付、超时过期
  ui/
    bootstrap.py           # 启动时建库 / 种子（只执行一次）
    router.py              # 页面注册与跳转
    common.py              # 视图共用工具
    views/                 # 6 个视图
tests/                     # pytest 用例
```

## 快速开始

```bash
python3 --version            # 本项目在 Python 3.13 下开发，要求 3.10+
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env         # OPENAI_API_KEY 可留空
python -m src.db.seed --reset   # 建库并写入种子数据（可省略，首次启动会自动建库）
streamlit run app.py
```

浏览器访问 `http://localhost:8501`。首次启动时若 `SEED_ON_START=true` 会自动建表并幂等写入种子数据。

### 常用命令

```bash
# 幂等初始化（重复执行不会产生重复数据）
python -m src.db.seed

# 清空业务数据后重建种子数据
python -m src.db.seed --reset

# 指定数据库路径
python -m src.db.seed --reset --db /tmp/booking.db

# 运行测试
pytest -q
```

## 配置项（.env）

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `OPENAI_API_KEY` | 空 | 本期不使用，仅保留 |
| `DB_PATH` | `data/booking.db` | SQLite 文件路径，相对路径基于仓库根目录 |
| `ORDER_PENDING_TTL_MINUTES` | `15` | 待支付订单有效期；读取订单时批量置为 `expired` 并释放库存 |
| `MAX_QTY_PER_TIER` | `3` | 单笔订单单个票档的最大购买数量 |
| `SEED_ON_START` | `true` | 启动时是否执行幂等种子初始化 |

`.env`、`data/` 已在 `.gitignore` 中排除。

## 数据模型（5 张表）

- `events`：标题、品类、城市、场馆、简介、购票须知、状态（`on_sale` / `upcoming` / `ended`）。
- `showtimes`：`event_id`、UTC 开始时间、场馆。
- `ticket_tiers`：`showtime_id`、票档名、单价分、总库存、已售数量、每人限购。
- `orders`：订单号（唯一）、幂等键（唯一）、购买人姓名 / 手机号、状态、总额分、各时间戳。
- `order_items`：`tier_id`、数量、单价与小计快照，并冗余条目标题、场次时间、票档名、场馆快照。

订单状态：`pending → paid | failed | cancelled | expired`。

关键一致性策略：

- 下单即占库存：`UPDATE ... SET stock_sold = stock_sold + ? WHERE id = ? AND stock_sold + ? <= stock_total`，以 `rowcount` 判断成功；任一票档失败整单回滚。
- 多票档按下单顺序按 `tier_id` 升序加锁 / 扣减。
- 支付 / 取消 / 过期均使用状态 CAS（`WHERE status = 'pending'`），保证重复支付只成功一次、库存不重复扣减 / 释放。
- 订单号格式：`TB + YYYYMMDD（上海时区） + "-" + 6 位大写字母数字`，如 `TB20261214-8F3K2Q`，全局唯一。

## 种子数据

8 个条目，覆盖演出 / 电影 / 景区三类与上海 / 北京 / 杭州三城；每个 2~3 个未来场次（按当天 +3 / +7 / +14 天生成），每场 3 个票档（单场次条目除外）。故意包含：

- 单场次条目：《深海来信》IMAX 特别放映
- 多场次条目：星河回声、午夜列车、城市之光、西湖夜游等
- 部分票档售罄：星河回声「看台 A 区」、长城晨光徒步「学生票」
- 整场售罄：《城市之光》首场（三个票档全部售罄，按钮置灰）
- 即将开售：云端观景台·日落场（可预览、不可下单）
- 已结束：冬日回声·室内乐专场

种子数据依赖自然键唯一约束 + `INSERT OR IGNORE` 实现幂等；`--reset` 会清空订单与票务数据后重建。

## 验收步骤

1. **票务列表**：访问 `http://localhost:8501`，确认 8 个条目；输入关键词 / 切换品类 / 城市 / 排序；输入不存在的关键词，确认空态与「清空筛选」。
2. **票务详情**：点「查看详情」，确认条目信息、场次选择（单场次条目无选择器）、票档价格与剩余、数量步进上限、实时小计；售罄票档置灰；《城市之光》首场整场售罄时按钮禁用；「云端观景台」为即将开售，票档仅供预览。
3. **订单确认**：点「立即购买」，直接提交空表单确认出现就地校验提示且已填内容不丢失；填写姓名与 11 位手机号、勾选须知后提交，生成待支付订单并跳转支付页。
4. **模拟支付**：确认页面常驻「本页面为演示用模拟支付，不产生真实扣款」；点「模拟支付成功」进入订单详情，状态为「已支付」，手机号脱敏显示。
5. **失败 / 取消路径**：重新下单后点「模拟支付失败」，订单状态为「支付失败」且库存释放；另一笔待支付订单可点「暂不支付，查看订单详情」后取消，状态变为「已取消」。
6. **我的订单**：在侧栏进入「我的订单」，确认本会话订单列表；分别验证初始空态、订单号格式错误、手机号格式错误、查无订单、查询成功五种反馈。

## 测试覆盖（pytest）

- 库存条件扣减不超卖（含 `rowcount` 条件更新断言）
- 任一票档库存不足时整单回滚，库存不变
- 幂等键重复提交只创建一单、只扣一次库存
- 取消订单释放库存且重复取消不重复释放
- 过期订单在读取时自动过期并释放库存，不产生负库存
- 重复支付只成功一次、`paid_at` 不变；支付失败释放库存
- 订单号格式、手机号匹配查询、查无订单
- 种子数据幂等、场景覆盖、`--reset` 重建

当前结果：`16 passed`。

## 已知限制

- 无登录 / 权限 / 后台管理；「我的订单」的本会话列表保存在 `st.session_state`，刷新浏览器会清空（仍可用订单号 + 手机号查询）。
- 不选座、不出票、不接真实支付；支付结果完全由两个模拟按钮决定。
- AI 助手与联网检索未启用，`openai`、`duckduckgo-search` 仅保留依赖。
- 单进程 SQLite，适合演示与单机；高并发或多实例部署需改用服务型数据库。
- 种子场次按「运行当天」相对生成，隔天重新执行 `--reset` 会得到新的场次日期。
- 依赖版本按 Python 3.10+ 锁定（streamlit 1.57.0 / openai 2.54.0 / python-dotenv 1.2.2 / duckduckgo-search 8.1.1）；若必须运行在 Python 3.9，请按约定的降级组合替换为 streamlit 1.50.0、openai 1.109.1、python-dotenv 1.2.0。
