import os
from typing import Optional
from dotenv import load_dotenv

from langchain.agents import AgentExecutor, create_tool_calling_agent
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI

from .aliyun_cdn_tool import get_today_traffic, get_period_traffic
from .traffic_insights import analyze_traffic
from .period_utils import interpret_period, needs_insights

load_dotenv()


@tool
def aliyun_cdn_today_traffic(domain: Optional[str] = None, output_csv: bool = True, output_dir: Optional[str] = None) -> str:
    """获取今天的阿里云CDN流量（按北京时间）。
    参数:
      - domain: 指定加速域名；省略则聚合全部域名。
      - output_csv: 是否输出分域名汇总 CSV。
      - output_dir: CSV 输出目录。
    返回: JSON 字符串 (含时间范围 / points / 域名汇总 / csv_path)。"""
    import json
    try:
        data = get_today_traffic(domain=domain, output_csv=output_csv, output_dir=output_dir)
        return json.dumps(data, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": str(e), "hint": "请检查阿里云 AK/SK 与权限，以及是否已开通CDN服务。"}, ensure_ascii=False)


@tool
def aliyun_cdn_today_traffic_with_insights(domain: Optional[str] = None, output_csv: bool = True, output_dir: Optional[str] = None) -> str:
    """获取今天阿里云CDN流量并生成多维分析与优化建议。
    附加输出: stats(基础统计), distribution(小时分布/域名占比), recommendations(优化建议列表)。
    """
    import json
    try:
        base = get_today_traffic(domain=domain, output_csv=output_csv, output_dir=output_dir)
        insights = analyze_traffic(base)
        merged = {**base, "insights": insights}
        return json.dumps(merged, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": str(e), "hint": "请检查阿里云 AK/SK 与权限，以及是否已开通CDN服务。"}, ensure_ascii=False)


@tool
def aliyun_cdn_period_traffic(period: str, domain: Optional[str] = None, output_csv: bool = True, output_dir: Optional[str] = None) -> str:
    """获取指定时间范围(支持: today, yesterday, day_before_yesterday, last3days, last7days) 的阿里云CDN流量。
    参数:
      - period: 关键词
      - domain: 可选域名；不传聚合所有域名
    返回: JSON 字符串 (含 period / points / summaries)。"""
    import json
    try:
        data = get_period_traffic(period=period, domain=domain, output_csv=output_csv, output_dir=output_dir)
        return json.dumps(data, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": str(e), "hint": "period 仅支持 today/yesterday/day_before_yesterday/last3days/last7days"}, ensure_ascii=False)


@tool
def aliyun_cdn_period_traffic_with_insights(period: str, domain: Optional[str] = None, output_csv: bool = True, output_dir: Optional[str] = None) -> str:
    """获取指定时间范围 CDN 流量并附带多维分析 (stats/distribution/recommendations)。"""
    import json
    try:
        base = get_period_traffic(period=period, domain=domain, output_csv=output_csv, output_dir=output_dir)
        insights = analyze_traffic(base)
        merged = {**base, "insights": insights}
        return json.dumps(merged, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": str(e), "hint": "请确认 period 合法且账号有权限"}, ensure_ascii=False)


def _build_llm() -> ChatOpenAI:
    provider = os.getenv("LLM_PROVIDER", "openai").lower()
    if provider == "deepseek":
        # DeepSeek (OpenAI-compatible)
        model = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
        base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
        api_key = os.getenv("DEEPSEEK_API_KEY")
        if not api_key:
            raise RuntimeError("Missing DEEPSEEK_API_KEY for DeepSeek provider")
        return ChatOpenAI(model=model, temperature=0, api_key=api_key, base_url=base_url)
    else:
        # Default OpenAI (or other OpenAI-compatible with OPENAI_* envs)
        model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        # ChatOpenAI will read OPENAI_API_KEY / OPENAI_BASE_URL if provided
        return ChatOpenAI(model=model, temperature=0)


def build_agent() -> AgentExecutor:
    llm = _build_llm()
    tools = [
        aliyun_cdn_today_traffic,
        aliyun_cdn_today_traffic_with_insights,
        aliyun_cdn_period_traffic,
        aliyun_cdn_period_traffic_with_insights,
    ]

    prompt = ChatPromptTemplate.from_messages([
        ("system", "你是阿里云CDN流量智能分析助手。\n"
                    "功能: 识别中文时间范围词（今天/昨日/昨天/前天/近三天/近3天/近七天/近一周等）并映射到 period 参数; \n"
                    "支持 period: today, yesterday, day_before_yesterday, last3days, last7days。\n"
                    "当用户未明确 period 时默认 today。\n"
                    "若用户询问分析/峰值/分布/趋势/建议/优化/占比/瓶颈，调用 *with_insights 工具。\n"
                    "回答时：若返回 JSON 请概括为中文可读摘要（含总流量/峰值/高峰小时/主要域名占比及建议）。"),
        ("human", "{input}"),
        MessagesPlaceholder(variable_name="agent_scratchpad"),
    ])

    agent = create_tool_calling_agent(llm, tools, prompt)
    return AgentExecutor(agent=agent, tools=tools, verbose=True)


def chat_once(query: str) -> str:
    # Pre-interpret to gently steer model (soft injection before human message)
    period = interpret_period(query)
    want_insights = needs_insights(query)
    prefix = f"(解析: period={period}; insights={'yes' if want_insights else 'no'})\n" + query
    agent = build_agent()
    result = agent.invoke({"input": prefix})
    return result["output"]


if __name__ == "__main__":
    q = os.environ.get("QUERY", "我想获取就今天的CDN流量数据")
    print(chat_once(q))
