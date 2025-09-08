# CDN 流量智能助手

> 用自然语言查询“今天”的阿里云 CDN 流量｜单域名/全账号聚合｜一键导出 CSV｜Web UI 即开即用

- 专业可信：阿里云官方 SDK，严格按北京时间计算“今天”。
- 高效输出：自动分域名汇总与 CSV 导出，日常报表一步到位。
- 快速上手：命令行与 Web UI 双入口，开箱即用，可切换 OpenAI/DeepSeek。

---

## 架构一图看懂

```mermaid
flowchart LR
  U[用户]
  W[Web UI (Gradio)]
  CLI[CLI (python -m src.agent_app)]
  A[LangChain Agent]
  T[aliyun_cdn_today_traffic]
  API[阿里云 CDN API\nDescribeDomainRealTimeTrafficData / DescribeUserDomains]
  P[北京时间窗口\n域名聚合 / 时序合并]
  CSV[CSV 导出\noutputs/*.csv]
  L[LLM\nOpenAI / DeepSeek]

  U --> W
  U --> CLI
  W --> A
  CLI --> A
  A --> T
  A --> L
  T --> API
  T --> P
  P --> CSV
```

---

## 关键能力

- 按北京时间计算“今天”时间范围（北京→UTC 调用 API→结果含北京/UTC）。
- 单域名或“全账号”自动枚举并聚合，按域名输出总流量。
- 时序点时间戳自动转换为北京时间，同时保留原始 UTC。
- 导出分域名汇总 CSV：`outputs/cdn_traffic_summary_YYYYMMDD_beijing.csv`。
- Web UI 支持对话查询与“下载最新 CSV”。
- LLM 可选 OpenAI / DeepSeek（OpenAI 兼容接口）。

---

## 3 分钟快速开始

1. 安装依赖

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

1. 配置环境变量（.env 文件示例）

```bash
ALIBABA_CLOUD_ACCESS_KEY_ID=...
ALIBABA_CLOUD_ACCESS_KEY_SECRET=...
ALIBABA_CLOUD_REGION_ID=cn-hangzhou
ALIBABA_CLOUD_CDN_ENDPOINT=cdn.aliyuncs.com
CDN_TIMEZONE=Asia/Shanghai

# LLM（二选一，默认 OpenAI）
LLM_PROVIDER=openai
OPENAI_API_KEY=...
# 或：
# LLM_PROVIDER=deepseek
# DEEPSEEK_API_KEY=...
# DEEPSEEK_BASE_URL=https://api.deepseek.com/v1
```

1. 运行

- 命令行：

```bash
python -m src.agent_app
# 或：
QUERY="我想获取就今天的CDN流量数据" python -m src.agent_app
```

- Web UI：

```bash
python -m src.webui
# 可选配置
export WEBUI_HOST=0.0.0.0
export WEBUI_PORT=9000
export WEBUI_SHARE=true
python -m src.webui
```

---

## 返回数据一览

- 顶层：`start_time`/`end_time`（UTC）、`start_time_beijing`/`end_time_beijing`（北京）、`timezone`、`points`、`total_traffic_bytes`、`domain_summaries`、`aggregated_domains_count`、`csv_path`。
- 时序点：`[{ timestamp(北京), timestamp_utc, value, unit }]`。
- CSV 列：`domain,total_traffic_bytes,start_time_beijing,end_time_beijing`。

---

## 安全与权限

- 最小权限 RAM：
  - `cdn:DescribeDomainRealTimeTrafficData`
  - `cdn:DescribeUserDomains`
- 支持 STS：`ALIBABA_CLOUD_SECURITY_TOKEN`
- 请勿将 `.env` 提交到版本库。

---

## 常见问题

- “MissingDomainName”？
  - 不传域名时工具会自动枚举聚合，仍报错请检查是否已开通 CDN 与权限是否充足。
- CSV 没出现下载按钮？
  - 在 Web UI 触发一次查询后点击“刷新最新 CSV”，或到 `outputs/` 查找。

---

## 下一步规划

- 更多指标：请求数、命中率、带宽峰值。
- 历史与自定义时间窗口（DescribeDomainTrafficData）。
- 缓存、限流与重试。
- Web UI 图表化与域名筛选。

> 想把它做成企业级的报表/看板？我们可以在此基础上快速扩展并集成更多阿里云能力。
