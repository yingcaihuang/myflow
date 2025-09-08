import os
from typing import List, Tuple, Optional

import gradio as gr
from dotenv import load_dotenv
from pathlib import Path

from .agent_app import build_agent


load_dotenv()
agent = build_agent()


def _stitch_history(history: List[Tuple[str, str]], last_user: str) -> str:
    parts = ["以下是历史对话（供参考）："]
    for u, a in history[-6:]:  # 仅携带最近 6 轮，避免提示太长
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


def chat_send(message: str, history: List[Tuple[str, str]]):
    try:
        prompt = _stitch_history(history, message)
        result = agent.invoke({"input": prompt})
        reply = result.get("output", "")
    except Exception as e:
        reply = f"出错了：{e}"
    history = history + [(message, reply)]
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

        chatbot = gr.Chatbot(height=450)
        with gr.Row():
            msg = gr.Textbox(placeholder="请输入问题，回车发送…", scale=8)
            send = gr.Button("发送", variant="primary", scale=1)
        with gr.Row():
            download = gr.DownloadButton("下载最新 CSV", visible=False)
            refresh = gr.Button("刷新最新 CSV")

        send.click(chat_send, inputs=[msg, chatbot], outputs=[chatbot, msg]).then(
            refresh_download_btn, outputs=[download]
        )
        msg.submit(chat_send, inputs=[msg, chatbot], outputs=[chatbot, msg]).then(
            refresh_download_btn, outputs=[download]
        )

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
