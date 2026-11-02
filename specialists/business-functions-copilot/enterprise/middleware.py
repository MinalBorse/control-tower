"""
middleware.py
=============
Middleware = "checkpoints" inside the agent loop where OUR code can
inspect, change or block what happens. Course link: Sprint 3 Part 2.

The 6 hooks from the course, and which ones we use:
    before_agent    -> input_guard          (block prompt injection before anything runs)
    before_model    -> (built-in) summarisation of long chats
    wrap_model_call -> pick_model           (cheap or strong model per question)
    wrap_tool_call  -> audit_and_loop_guard (log every tool call, stop doom loops, catch errors)
    after_model     -> number_check         (warn if the answer has numbers no tool gave)
    after_agent     -> (not needed here)

Plus built-in middleware from LangChain:
    PIIMiddleware            -> hides e-mail addresses (personal data)
    ToolCallLimitMiddleware  -> max tool calls per answer (runaway loop protection)
    ModelCallLimitMiddleware -> max LLM calls per answer
    SummarizationMiddleware  -> summarises old messages when the chat gets long

Execution order (course: "before_* first-to-last, wrap_* nested, after_* last-to-first"):
the order of the list in `build_middleware()` matters.
"""

import json
import re

from langchain.agents.middleware import (
    ModelCallLimitMiddleware,
    PIIMiddleware,
    SummarizationMiddleware,
    ToolCallLimitMiddleware,
    after_model,
    before_agent,
    wrap_model_call,
    wrap_tool_call,
)
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from enterprise import config, memory
from enterprise.llm import get_chat_model
from enterprise.security import validate_user_input

# Words that suggest a HARD question -> use the strong model.
HARD_QUESTION_WORDS = ["why", "cause", "root cause", "explain", "compare", "should we", "investigate", "variance", "bias"]


def _last_human_text(messages) -> str:
    """Find the newest message written by the user."""
    for message in reversed(messages):
        if isinstance(message, HumanMessage):
            return str(message.content)
    return ""


# ---------------------------------------------------------------------------
# 1. before_agent: security guard
# ---------------------------------------------------------------------------
@before_agent(can_jump_to=["end"])
def input_guard(state, runtime):
    """
    Runs ONCE before the agent starts. If the newest user message looks like
    a prompt injection (or is too long), we answer with a polite refusal and
    JUMP TO THE END. The LLM is never called, so it costs nothing.
    """
    text = _last_human_text(state["messages"])
    is_ok, reason = validate_user_input(text)
    if is_ok:
        return None                      # None = "no change, continue normally"

    memory.log_event("blocked_input", text)
    return {"messages": [AIMessage(content=reason)], "jump_to": "end"}


# ---------------------------------------------------------------------------
# 2. wrap_model_call: dynamic model choice
# ---------------------------------------------------------------------------
@wrap_model_call
def pick_model(request, handler):
    """
    Wraps EVERY model call. Easy questions go to the cheap model (default),
    hard "why / diagnose" questions are switched to the strong model.
    """
    question = _last_human_text(request.messages).lower()
    if any(word in question for word in HARD_QUESTION_WORDS):
        strong = get_chat_model("strong")
        if strong is not None:
            request = request.override(model=strong)
    return handler(request)


# ---------------------------------------------------------------------------
# 3. wrap_tool_call: audit log + doom-loop detection + error handling
# ---------------------------------------------------------------------------
@wrap_tool_call
def audit_and_loop_guard(request, handler):
    """
    Wraps EVERY tool call.
    a) Count how often the SAME tool was called with the SAME input in this chat.
       If it reaches LOOP_REPEAT_LIMIT, we do not run it again ("doom loop").
       (Idea from the OpenCode case study in Current Technologies.)
    b) Write the call to the audit log (observability).
    c) If the tool crashes, return a clear error message instead of crashing the app.
    """
    name = request.tool_call["name"]
    args = request.tool_call.get("args", {})
    signature = (name, json.dumps(args, sort_keys=True))

    # a) Count identical calls in all earlier AI messages (the current one is included).
    repeats = 0
    for message in request.state["messages"]:
        for call in getattr(message, "tool_calls", None) or []:
            if (call["name"], json.dumps(call.get("args", {}), sort_keys=True)) == signature:
                repeats += 1

    if repeats >= config.LOOP_REPEAT_LIMIT:
        memory.log_event("loop_detected", f"{name} {args} called {repeats} times")
        return ToolMessage(
            content=(
                f"Loop detected: {name} was already called {repeats - 1} times with the same input. "
                "Do not call it again. Use the results you already have, or tell the user you could not find it."
            ),
            tool_call_id=request.tool_call["id"],
        )

    # b) Audit log.
    memory.log_event("tool_call", f"{name} {args}")

    # c) Run the real tool, but catch errors.
    try:
        return handler(request)
    except Exception as error:          # noqa: BLE001 (we really want to catch everything here)
        memory.log_event("tool_error", f"{name}: {error}")
        return ToolMessage(
            content=f"The tool {name} failed with an error: {error}. Try a different input or tell the user.",
            tool_call_id=request.tool_call["id"],
        )


# ---------------------------------------------------------------------------
# 4. after_model: number grounding check
# ---------------------------------------------------------------------------
_NUMBER = re.compile(r"(?<![A-Za-z\-#])\d+(?:\.\d+)?")


def find_ungrounded_numbers(answer: str, evidence_texts: list[str]) -> list[str]:
    """
    Return numbers in `answer` that appear in NONE of the evidence texts.
    Small whole numbers (0-10) are ignored, they are usually list numbers.
    Ids like M-05, C-12, P-B, L2 and source ids (#3) are skipped by the regex.
    """
    evidence = " ".join(evidence_texts)
    suspicious = []
    for number in _NUMBER.findall(answer):
        if "." not in number and int(number) <= 10:
            continue
        if number not in evidence:
            suspicious.append(number)
    return sorted(set(suspicious))


@after_model
def number_check(state, runtime):
    """
    After each model call: if this is the FINAL answer (no more tool calls),
    check that every number in it also appears in a tool result or the question.
    If not, we add a visible warning. This follows the project rule:
    "numbers come from code, the LLM only explains them."
    """
    last = state["messages"][-1]
    if not isinstance(last, AIMessage) or last.tool_calls:
        return None                       # not the final answer yet

    evidence = [str(m.content) for m in state["messages"] if isinstance(m, (ToolMessage, HumanMessage))]
    suspicious = find_ungrounded_numbers(str(last.content), evidence)
    if not suspicious:
        return None

    memory.log_event("ungrounded_numbers", ", ".join(suspicious))
    warning = (
        f"\n\n⚠️ Check these numbers before using them, no tool result confirms them: {', '.join(suspicious)}"
    )
    # Same id = the add_messages reducer REPLACES the message instead of adding a new one.
    return {"messages": [AIMessage(content=str(last.content) + warning, id=last.id)]}


# ---------------------------------------------------------------------------
# Put it all together
# ---------------------------------------------------------------------------
def build_middleware() -> list:
    """The full middleware list for the chat agent. Order matters!"""
    middleware = [
        input_guard,                                                  # security first
        PIIMiddleware("email", strategy="redact", apply_to_input=True),
        ToolCallLimitMiddleware(run_limit=config.MAX_TOOL_CALLS_PER_RUN),
        ModelCallLimitMiddleware(run_limit=config.MAX_MODEL_CALLS_PER_RUN, exit_behavior="end"),
        pick_model,
        audit_and_loop_guard,
        number_check,
    ]

    # Summarise old messages in long chats (needs a real model, so only with an API key).
    cheap = get_chat_model("cheap")
    if cheap is not None:
        middleware.insert(
            1, SummarizationMiddleware(model=cheap, trigger=("messages", 40), keep=("messages", 20))
        )
    return middleware
