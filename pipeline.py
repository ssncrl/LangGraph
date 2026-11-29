import os
import shutil
from typing import TypedDict

from langgraph.graph import StateGraph, START, END #step 4 


# The folder: every box reads from it and writes into it
class State(TypedDict):
    version: str   # input
    code: str      # build writes this
    result: int    # test writes this
    passed: bool   # test writes this
    status: str    # deploy writes this


# The boxes: each one gets the folder and returns only its own fields
def build(state):
    print("build: reading calculator.py")
    code = open("calculator.py").read()
    return {"code": code}


def test(state):
    from calculator import add
    result = add(2, 3)
    print("test: add(2, 3) =", result)
    return {"result": result, "passed": result == 5}


def deploy(state):
    os.makedirs("release", exist_ok=True)
    shutil.copy("calculator.py", "release/calculator.py")
    print("deploy: copied to release/")
    return {"status": "deployed " + state["version"]}

# The arrows
graph = StateGraph(State)
graph.add_node("build", build)
graph.add_node("test", tset)
graph.add_node("deploy", deploy)
graph.add_edge(START, "build")
graph.add_edge("build", "test")
graph.add_edge("test", "deploy")
graph.add_edge("deploy", END)
app = graph.compile()

for update in app.stream({"version": "v1.0"}):
    print(update)

# Save a picture of the graph as graph.png (drawn by the mermaid.ink web service: needs internet)
open("graph.png", "wb").write(app.get_graph().draw_mermaid_png())
