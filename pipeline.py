import difflib
import importlib
import os
import shutil
import sqlite3
import sys
from typing import TypedDict

from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langgraph.graph import StateGraph, START, END 
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import interrupt, Command
import calculator  # import the calculator module to ensure it's available for testing

load_dotenv()
# Model names change over time. Current list: https://console.groq.com/docs/models
llm = ChatGroq(model="openai/gpt-oss-120b")

# The folder: every box reads from it and writes into it
class State(TypedDict):
    version: str   # input
    code: str     # build writes this (fix rewrites it)
    original:str # build writes this (fix rewrites it)
    result: int    # test writes this
    passed: bool   # test writes this
    explanation: str  # explain writes this
    tries: int    # explain writes this
    approved: bool  # deploy writes this
    status: str    # # deploy, reject or give_up writes this


# The boxes: each one gets the folder and returns only its own fields
def build(state):
    print("build: reading calculator.py")
    code = open("calculator.py").read()
    return {"code": code, "original": code}


def test(state):
    importlib.reload(calculator)   # read calculator.py again: fix may have changed it
    result = calculator.add(2, 3)
    print("test: add(2, 3) =", result)
    return {"result": result, "passed": result == 5}

def explain(state):
    code = state["code"]
    result = state["result"]
    prompt = f"""A unit test ran on this Python code:
{code}
The test was add(2, 3). It should return 5. It returned {result}.
In one or two sentences: did it pass, and why?"""
    answer = llm.invoke(prompt)
    print("explain:", answer.content)
    return {"explanation": answer.content}

def fix(state):
    code = state["code"]
    result = state["result"]
    explanation = state["explanation"]
    prompt = f"""This Python file has a bug:

    {code}
add(2, 3) returned {result}. It should return 5.
Why: {explanation}
Reply with only the corrected file. No explanation, no markdown."""
    answer = llm.invoke(prompt)
    new_code = answer.content.replace("```python", "").replace("```", "").strip() + "\n"
    open("calculator.py", "w").write(new_code)
    print("fix: the AI rewrote calculator.py")
    return {"code": new_code, "tries": state["tries"] + 1}

def reject(state):
    open("calculator.py", "w").write(state["original"])
    print("reject: put the original calculator.py back")
    return {"status": "rejected by a person"}

def deploy(state):
    os.makedirs("release", exist_ok=True)
    shutil.copy("calculator.py", "release/calculator.py")
    print("deploy: copied to release/")
    return {"status": "deployed " + state["version"]}

def give_up(state):
    print("give_up: still failing after", state["tries"], "tries")
    return {"status": "not deployed"}

def approve(state):
    # Show a person what changed, then wait. When the run is resumed, this box runs
    # again from the top, and interrupt() returns the person's answer instead of pausing.
    diff = "".join(difflib.unified_diff(
        state["original"].splitlines(keepends=True),
        state["code"].splitlines(keepends=True),
        "calculator.py (before)", "calculator.py (after)"))
    answer = interrupt({"diff": diff or "(no change: the code passed as it was)"})
    return {"approved": answer.strip().lower() == "y"}

# The fork in the road: after test, return the name of the next box
def after_test(state):
    if state["passed"]:
        return "approve"
    if state["tries"] >= 3:
        return "give_up"
    return "explain"

# After approve: the person's answer picks the road
def after_approve(state):
    if state["approved"]:
        return "deploy"
    return "reject"

# The arrows
graph = StateGraph(State)
graph.add_node("build", build)
graph.add_node("test", test)
graph.add_node("explain", explain)
graph.add_node("fix", fix)
graph.add_node("approve", approve)
graph.add_node("reject", reject)
graph.add_node("deploy", deploy)
graph.add_node("give_up", give_up)
graph.add_edge(START, "build")
graph.add_edge("build", "test")
graph.add_conditional_edges("test", after_test, ["approve", "explain", "give_up"])
graph.add_conditional_edges("approve", after_approve, ["deploy", "reject"])
graph.add_edge("explain", "fix")
graph.add_edge("fix", "test")
graph.add_edge("give_up", END)
graph.add_edge("reject", END)
saver = SqliteSaver(sqlite3.connect("checkpoints.db", check_same_thread=False))
app = graph.compile(checkpointer=saver)

# One thread per release: the saved folder for v1.0 lives under this name in checkpoints.db
config = {"configurable": {"thread_id": "release-v1.0"}}
waiting = app.get_state(config).interrupts     # questions a paused run is still waiting on


if len(sys.argv) > 1:                          # python pipeline.py y   (or n)
    result = app.invoke(Command(resume=sys.argv[1]), config)
elif waiting:                                  # already paused: do not start a second run
    result = {"__interrupt__": waiting}
else:
    result = app.invoke({"version": "v1.0", "tries": 0}, config)

if "__interrupt__" in result:
    print(result["__interrupt__"][0].value["diff"])
    print("Waiting for a person. Answer with: python pipeline.py y   (or n)")
else:
    print(result["status"])
    
# Save a picture of the graph as graph.png (drawn by the mermaid.ink web service: needs internet)
open("graph.png", "wb").write(app.get_graph().draw_mermaid_png())
