import os
from typing import Optional
from dotenv import load_dotenv

from langchain.agents import AgentExecutor, create_tool_calling_agent
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI

from .aliyun_cdn_tool import get_today_traffic

load_dotenv()


@tool
def aliyun_cdn_today_traffic(domain: Optional[str] = None, output_csv: bool = True, output_dir: Optional[str] = None) -> str:
    """获取今天的阿里云CDN流量（按北京时间）。
    - 可选参数 domain 指定某个加速域名；不传则聚合账户下所有域名并按域名汇总总流量。
    - 若 output_csv=True，会把分域名汇总写入 CSV（默认输出到 outputs/）。
    返回JSON字符串（时间范围含北京时间字段、分域名汇总与CSV路径等）。"""
    import json
    try:
        data = get_today_traffic(domain=domain, output_csv=output_csv, output_dir=output_dir)
        return json.dumps(data, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": str(e), "hint": "请检查阿里云 AK/SK 与权限，以及是否已开通CDN服务。"}, ensure_ascii=False)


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

    tools = [aliyun_cdn_today_traffic]

    prompt = ChatPromptTemplate.from_messages([
        ("system", "你是一个帮助用户查询阿里云CDN实时与当日流量的助手。遇到关于CDN流量的问题要调用可用工具。"),
        ("human", "{input}"),
        MessagesPlaceholder(variable_name="agent_scratchpad"),
    ])

    agent = create_tool_calling_agent(llm, tools, prompt)
    return AgentExecutor(agent=agent, tools=tools, verbose=True)


def chat_once(query: str) -> str:
    agent = build_agent()
    result = agent.invoke({"input": query})
    return result["output"]


if __name__ == "__main__":
    q = os.environ.get("QUERY", "我想获取就今天的CDN流量数据")
    print(chat_once(q))
