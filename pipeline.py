import importlib
import os
import shutil
from typing import TypedDict

from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langgraph.graph import StateGraph, START, END #step 4 

import calculator  # import the calculator module to ensure it's available for testing

load_dotenv()
# Model names change over time. Current list: https://console.groq.com/docs/models
llm = ChatGroq(model="openai/gpt-oss-120b")

# The folder: every box reads from it and writes into it
class State(TypedDict):
    version: str   # input
    code: str     # build writes this (fix rewrites it)
    result: int    # test writes this
    passed: bool   # test writes this
    explanation: str  # explain writes this
    tries: int    # explain writes this
    status: str    # deploy writes this


# The boxes: each one gets the folder and returns only its own fields
def build(state):
    print("build: reading calculator.py")
    code = open("calculator.py").read()
    return {"code": code}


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
    new_code = "def add(a, b):\n    return 5\n"   # PRETEND: a lazy AI that only makes the test pass 
    open("calculator.py", "w").write(new_code)
    print("fix: the AI rewrote calculator.py")
    return {"code": new_code, "tries": state["tries"] + 1}

def deploy(state):
    os.makedirs("release", exist_ok=True)
    shutil.copy("calculator.py", "release/calculator.py")
    print("deploy: copied to release/")
    return {"status": "deployed " + state["version"]}

def give_up(state):
    print("give_up: still failing after", state["tries"], "tries")
    return {"status": "not deployed"}

# The fork in the road: after test, return the name of the next box
def after_test(state):
    if state["passed"]:
        return "deploy"
    if state["tries"] >= 3:
        return "give_up"
    return "explain"

# The arrows
graph = StateGraph(State)
graph.add_node("build", build)
graph.add_node("test", test)
graph.add_node("explain", explain)
graph.add_node("fix", fix)
graph.add_node("deploy", deploy)
graph.add_node("give_up", give_up)
graph.add_edge(START, "build")
graph.add_edge("build", "test")
graph.add_conditional_edges("test", after_test, ["deploy", "explain", "give_up"])
graph.add_edge("explain", "fix")
graph.add_edge("fix", "test")
graph.add_edge("give_up", END)
graph.add_edge("deploy", END)
app = graph.compile()

final = app.invoke({"version": "v1.0", "tries": 0})
print(final)

# Save a picture of the graph as graph.png (drawn by the mermaid.ink web service: needs internet)
open("graph.png", "wb").write(app.get_graph().draw_mermaid_png())
