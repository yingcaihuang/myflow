# LangChain 阿里云 CDN 流量 Agent

本项目提供一个最小可运行的 LangChain Agent，支持用户对话查询“今天的阿里云 CDN 流量数据”。

## 功能

- 识别用户意图如“我想获取就今天的CDN流量数据”。
- 调用阿里云 CDN 接口 DescribeDomainRealTimeTrafficData，返回当日从 UTC 零点至当前的实时流量数据点，并累计估算总字节数。
- 可选按指定加速域名过滤。

## 准备

1. Python 3.10+
2. 配置环境变量（可写入 `.env` 文件）：

- `ALIBABA_CLOUD_ACCESS_KEY_ID`
# CDN 流量智能助手（LangChain × 阿里云 CDN）

> 用自然语言查询“今天”的阿里云 CDN 流量：支持单域名或全账号聚合，一键导出 CSV，提供命令行与 Web UI 两种入口。

## 卖点与价值

- 零门槛：直接问“今天的 CDN 流量”，无需记 API 或写脚本。
- 专业可靠：阿里云官方 SDK；严格按北京时间判定“今天”。
- 高效输出：自动按域名汇总并生成 CSV，满足日常报表需求。
- 易扩展：LLM 可选 OpenAI/DeepSeek，后续可扩展请求数、命中率等指标。

## 架构图（Mermaid）

```mermaid
flowchart TD
  U[用户]
  W[Web UI - Gradio]
  CLI[CLI - python -m src.agent_app]
  A[LangChain Agent]
  T[工具 - aliyun_cdn_today_traffic]
  L[LLM - OpenAI 或 DeepSeek]
  API[Alibaba Cloud CDN API]
  P[Beijing time window and aggregation]
  O[CSV outputs - outputs/*.csv]

  U --> W
  U --> CLI
  W --> A
  CLI --> A
  A --> T
  A --> L
  T --> API
  T --> P
  T --> O
```

## 功能清单

- 按北京时间计算“今天”时间范围（北京→UTC 调 API→输出含北京/UTC）。
- 支持单域名与全账号聚合（自动枚举域名）。
- 时序点时间戳转为北京时间，保留原始 UTC。
- 返回字段：
  - `start_time`/`end_time`（UTC）、`start_time_beijing`/`end_time_beijing`（北京）。
  - `points[].timestamp`（北京）与 `points[].timestamp_utc`。
  - `total_traffic_bytes`、`domain_summaries`、`csv_path`、`aggregated_domains_count`。
- Web UI：对话查询 + “下载最新 CSV”。
- LLM 可切换：OpenAI / DeepSeek（OpenAI 兼容）。
- 多时间范围：支持中文自然语言解析“今天 / 昨天 / 前天 / 近三天 / 近一周”等（映射 period: today / yesterday / day_before_yesterday / last3days / last7days）。
- 智能分析：包含“分析/峰值/分布/趋势/建议/优化/占比/瓶颈”等关键词时自动生成多维统计与建议。

## 快速开始

### 1) 安装依赖

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2) 配置 `.env`

```bash
ALIBABA_CLOUD_ACCESS_KEY_ID=...
ALIBABA_CLOUD_ACCESS_KEY_SECRET=...
ALIBABA_CLOUD_REGION_ID=cn-hangzhou
ALIBABA_CLOUD_CDN_ENDPOINT=cdn.aliyuncs.com
CDN_TIMEZONE=Asia/Shanghai

# LLM 选择（默认 openai）
LLM_PROVIDER=openai
OPENAI_API_KEY=...
# 或选择 DeepSeek：
# LLM_PROVIDER=deepseek
# DEEPSEEK_API_KEY=...
# DEEPSEEK_BASE_URL=https://api.deepseek.com/v1
```

### 3) 命令行运行

```bash
python -m src.agent_app
# 或：
QUERY="我想获取就今天的CDN流量数据" python -m src.agent_app
```

### 4) Web UI

```bash
# 默认 127.0.0.1:7860
python -m src.webui

# 可选：
export WEBUI_HOST=0.0.0.0
export WEBUI_PORT=9000
export WEBUI_SHARE=true
python -m src.webui
```

## 数据模型

- 顶层：`start_time`/`end_time`（UTC）、`start_time_beijing`/`end_time_beijing`（北京）、`timezone`、`points`、`total_traffic_bytes`、`domain_summaries`、`aggregated_domains_count`、`csv_path`。
- points：`[{ timestamp(北京), timestamp_utc, value, unit }]`。
- CSV：`domain,total_traffic_bytes,start_time_beijing,end_time_beijing`。

## 自然语言使用示例（时间范围 + 分析触发）

| 示例输入 | 解析 period | 是否分析 | 可能使用工具 |
|----------|------------|----------|--------------|
| 今天的CDN流量 | today | 否 | aliyun_cdn_today_traffic |
| 昨天的CDN流量情况 | yesterday | 否 | aliyun_cdn_period_traffic |
| 前天的流量分析 | day_before_yesterday | 是 | aliyun_cdn_period_traffic_with_insights |
| 查看近三天的流量分布和峰值 | last3days | 是 | aliyun_cdn_period_traffic_with_insights |
| 近一周各域名占比与优化建议 | last7days | 是 | aliyun_cdn_period_traffic_with_insights |
| 给我今天的CDN峰值与建议 | today | 是 | aliyun_cdn_today_traffic_with_insights |

说明：

1. 未识别到特定范围默认 today。
2. 出现分析类关键词自动选择 *with_insights 工具。
3. period 英文关键词也可直接输入（如 last7days）。

## 代码结构

- `src/aliyun_cdn_tool.py`：CDN 实时流量工具（时区、聚合、CSV）。
- `src/agent_app.py`：Agent 构建、工具暴露、CLI 入口。
- `src/webui.py`：Gradio Web UI（带“下载最新 CSV”按钮）。
- `tests/`：冒烟测试。
- `outputs/`：CSV 导出目录。

## 专业细节

- API：DescribeDomainRealTimeTrafficData（实时流量）、DescribeUserDomains（域名列表）。
- 聚合：多域名逐域请求并按时间戳求和；提供 `aggregated_domains_count`。
- 时区：“今天”以北京时区取本地起止，再转 UTC 调 API；输出含北京/UTC。
- LLM：LangChain 工具代理；支持 OpenAI/DeepSeek。

## 权限与安全

- 最小权限 RAM：
  - `cdn:DescribeDomainRealTimeTrafficData`
  - `cdn:DescribeUserDomains`
- 支持 STS：`ALIBABA_CLOUD_SECURITY_TOKEN`。
- `.env` 不要提交到版本库。

## 常见问题

- “MissingDomainName”？不传域名时已自动枚举聚合；如仍报错，请检查是否开通 CDN 与权限。
- CSV 按钮不出现？先发起一次查询再“刷新最新 CSV”，或检查 `outputs/` 是否生成文件。

## 路线图

- 更多指标：请求数、命中率、带宽峰值。
- 历史与自定义时间窗口（DescribeDomainTrafficData）。
- 缓存、重试与限流。
- Web UI 图表化与域名筛选。

> 若需扩展企业级看板/报表，我们可以在此基础上快速对接更多阿里云产品能力。

---

## 版本控制规范（避免把 .env 等私有文件提交）

- 已添加 `.gitignore`，默认忽略：`.env`、`*.env`、`.venv/`、编辑器与缓存目录、`outputs/*.csv` 等。
- 推荐使用 pre-commit 在提交前自动检查：

```bash
pip install pre-commit
pre-commit install
# 可选：首次运行全量扫描
pre-commit run --all-files
```

- 已集成的钩子：
  - 基础代码与文本规范检查（换行、结尾空行、尾随空格等）
  - markdownlint（禁用 MD013 长行限制）
  - detect-secrets（基于 `.secrets.baseline` 基线，避免提交敏感信息）

如需在 CI 上执行，可在流水线中运行 `pre-commit run --all-files`。
