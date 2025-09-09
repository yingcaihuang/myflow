import sys, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.webui import chat_send  # type: ignore


def test_chat_send_format(monkeypatch):
    # mock _get_agent to avoid real LLM/network
    import src.webui as w

    class DummyAgent:
        def invoke(self, payload):
            return {"output": "模拟回复"}

    monkeypatch.setattr(w, '_get_agent', lambda: DummyAgent())

    history = []
    new_hist, _ = chat_send("测试消息", history, "auto")
    assert isinstance(new_hist, list)
    assert all(isinstance(m, dict) and set(m.keys()) == {"role", "content"} for m in new_hist)
    # second round
    newer_hist, _ = chat_send("再次查询", new_hist, "today")
    assert len(newer_hist) == len(new_hist) + 2
