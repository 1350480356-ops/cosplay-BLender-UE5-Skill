"""Model selection and model attestations shared by the client and the isolated service."""
import re

import blind_rules as rules

MODE = "codex-paired-2"


def model_name(value):
    rules.require(isinstance(value, str) and
                  re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,94}", value) and
                  value.lower() not in {"auto", "default", "latest", "unknown", "none"},
                  "无法确认具体模型。请在 Codex 选择可看图的模型后重试。")
    return value


def session_choice(reply, thread_id):
    """Extract only the current model. Never return user text, identifiers, paths or history."""
    row = reply["thread"]
    rules.require(row["id"] == thread_id and not row.get("turns") and
                  row.get("modelProvider") == "openai", "需要当前 OpenAI Codex 会话的无历史元数据")
    return model_name(row.get("model"))


def verify_pair(row, model):
    rules.require(row.get("verified") is True and row.get("model") == row.get("approval_model") == model,
                  "视觉判读与复核必须同时使用选定模型")
    rules.require(isinstance(row.get("reader"), str) and isinstance(row.get("checker"), str)
                  and row["reader"] and row["checker"] and row["reader"] != row["checker"]
                  and type(row.get("rows")) is int and row["rows"] > 0,
                  "独立会话标识或复核行数无效")


def signed_run(case, model, reviews, count):
    """The existing signed decision's run field binds the two actual model IDs and batch evidence."""
    model_name(model)
    rules.require(isinstance(reviews, list) and reviews and type(count) is int and count > 0,
                  "缺少双会话审片证据")
    seen = set()
    for row in reviews:
        verify_pair(row, model)
        for actor in ("reader", "checker"):
            rules.require(row[actor] not in seen, "不同判读批次不能复用会话")
            seen.add(row[actor])
    rules.require(sum(x["rows"] for x in reviews) == count, "有未复核的条目")
    return "paired2_" + rules.fingerprint([MODE, case, model, reviews, count])
