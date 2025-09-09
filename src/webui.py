import os
from typing import List, Tuple, Optional

import gradio as gr
from dotenv import load_dotenv
from pathlib import Path

from .agent_app import build_agent
from .period_utils import interpret_period, needs_insights


load_dotenv()
agent = None  # lazy init

def _get_agent():
    global agent
    if agent is None:
        agent = build_agent()
    return agent


def _normalize_history(history):
    """Accept either Chatbot tuples or messages list and return list of (user, assistant)."""
    if not history:
        return []
    if isinstance(history, list) and history and isinstance(history[0], dict):
        # messages style: [{'role':'user','content':...}, {'role':'assistant','content':...}, ...]
        pairs = []
        current_user = None
        for item in history:
            role = item.get("role")
            content = item.get("content")
            if role == "user":
                current_user = content
            elif role == "assistant":
                pairs.append((current_user, content))
                current_user = None
        return pairs
    # assume tuples
    return history


def _stitch_history(history, last_user: str) -> str:
    pairs = _normalize_history(history)
    parts = ["以下是历史对话（供参考）："]
    for u, a in pairs[-6:]:  # 仅携带最近 6 轮，避免提示太长
        if u:
            parts.append(f"用户: {u}")
        if a:
            parts.append(f"助手: {a}")
    parts.append("")
    parts.append("现在的问题：")
    parts.append(last_user)
    return "\n".join(parts)


def _find_latest_csv(output_dir: str = "outputs") -> Optional[str]:
    p = Path(output_dir)
    if not p.exists():
        return None
    candidates = list(p.glob("cdn_traffic_summary_*_beijing.csv"))
    if not candidates:
        return None
    candidates.sort(key=lambda x: x.stat().st_mtime, reverse=True)
    return str(candidates[0])


def chat_send(message: str, history, period_choice: str):  # history 可为 messages list 或 tuple list
    # 统一 messages 格式：[{role, content}, ...]
    if not history:
        history = []
    if history and isinstance(history[0], tuple):
        # 旧格式 -> 转换
        new_hist = []
        for u, a in history:
            if u:
                new_hist.append({"role": "user", "content": u})
            if a:
                new_hist.append({"role": "assistant", "content": a})
        history = new_hist

    user_msg = message
    try:
        if period_choice and period_choice != "auto":
            inferred = interpret_period(user_msg)
            if inferred != period_choice:
                user_msg += f" (时间范围: {period_choice})"
        prompt = _stitch_history(history, user_msg)
        result = _get_agent().invoke({"input": prompt})
        reply = result.get("output", "")
    except Exception as e:
        reply = f"出错了：{e}"

    # 追加到 messages 历史
    history = history + [
        {"role": "user", "content": user_msg},
        {"role": "assistant", "content": reply},
    ]

    def _ensure_messages(h):
        cleaned = []
        for item in h:
            if isinstance(item, dict) and set(["role", "content"]).issubset(item.keys()):
                # 只保留需要的两个字段，避免未知键导致格式校验失败
                cleaned.append({"role": item["role"], "content": item["content"]})
            elif isinstance(item, (tuple, list)) and len(item) == 2:
                u, a = item
                if u:
                    cleaned.append({"role": "user", "content": str(u)})
                if a:
                    cleaned.append({"role": "assistant", "content": str(a)})
        return cleaned

    history = _ensure_messages(history)
    return history, ""


def refresh_download_btn():
    latest = _find_latest_csv()
    if latest:
        return gr.update(value=latest, visible=True)
    return gr.update(value=None, visible=False)


def main():
    with gr.Blocks(title="CDN 流量助手（阿里云）") as demo:
        gr.Markdown(
            """
            # CDN 流量助手（阿里云）
            用自然语言查询阿里云 CDN 当日流量：
            - 我想获取就今天的CDN流量数据
            - 查询域名 example.com 今天的流量并导出CSV
            """
        )

        chatbot = gr.Chatbot(height=450, type="messages")
        with gr.Row():
            period_select = gr.Dropdown(
                label="时间范围 (可选)",
                choices=["auto", "today", "yesterday", "day_before_yesterday", "last3days", "last7days"],
                value="auto",
                scale=2,
            )
            msg = gr.Textbox(placeholder="例：获取近三天CDN流量并给出优化建议", scale=7)
            send = gr.Button("发送", variant="primary", scale=1)
        with gr.Row():
            download = gr.DownloadButton("下载最新 CSV", visible=False)
            refresh = gr.Button("刷新最新 CSV")
        # 事件绑定（需保持在 Blocks 上下文内）
        send.click(
            chat_send,
            inputs=[msg, chatbot, period_select],
            outputs=[chatbot, msg],
        ).then(refresh_download_btn, outputs=[download])

        msg.submit(
            chat_send,
            inputs=[msg, chatbot, period_select],
            outputs=[chatbot, msg],
        ).then(refresh_download_btn, outputs=[download])

        refresh.click(refresh_download_btn, outputs=[download])

    host = os.getenv("WEBUI_HOST", "127.0.0.1")
    port_env = os.getenv("WEBUI_PORT")
    try:
        port = int(port_env) if port_env else 7860
    except Exception:
        port = 7860
    share = os.getenv("WEBUI_SHARE", "false").lower() == "true"
    demo.launch(server_name=host, server_port=port, share=share)


if __name__ == "__main__":
    main()
