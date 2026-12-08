import asyncio
from typing import Annotated, Literal, TypedDict

from langchain_core.messages import AnyMessage, SystemMessage, HumanMessage, AIMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import START, END, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from langgraph.types import Command, interrupt

@tool
def get_patient_ehr(patient_id: str) -> dict:
    """Look up a patient's electronic health record (labs, allergies) by patient ID."""
    print(f"[TOOL] get_patient_ehr(patient_id={patient_id!r})")
    records={
        "PT-101":{"name": "Ramesh Patel", "egfr": 28.5, "allergies": ["Sulfa"]}
    }
    result = records.get(patient_id, {"error":" Patient not found"})
    print(f"[TOOL] get_patient_ehr -> {result}")
    return result

@tool
def query_formulary_rules(drug: str) -> str:
    """Look up hospital formulary safety and renal dosing limits for a medication."""
    print(f"[TOOL] query_formulary_rules(drug={drug!r})")
    if "metformin" in drug.lower():
        result = "RULE [Formulary p.2]: Contraindicated if eGFR < 30 mL/min. Safe alternative: Linagliptin 5 mg."
    else:
        result = "Standard adult dosing applies."
    print(f"[TOOL] query_formulary_rules -> {result}")
    return result

@tool
def log_ehr_contraindication_alert(patient_id: str, drug: str, reason: str) -> str:
    """Request human approval to log a drug contraindication alert to the patient's permanent EHR."""
    print(f"[TOOL] log_ehr_contraindication_alert(patient_id={patient_id!r}, drug={drug!r}, reason={reason!r})")
    print("[TOOL] log_ehr_contraindication_alert -> calling interrupt(), graph will PAUSE here")
    human_decision = interrupt({
        "action": "LOG_EHR_CONTRAINDICATION",
        "patient_id": patient_id,
        "drug": drug,
        "reason": reason,
        "question": "Approve writing this contraindication alert to the patient's permanent EHR?",
    })
    print(f"[TOOL] log_ehr_contraindication_alert -> resumed with human_decision={human_decision}")

    if human_decision.get("approved"):
        result = f"CONFIRMED: Alert logged in EHR for {patient_id} blocking {drug} ({reason})."
    else:
        result = f"CANCELLED: Clinician declined EHR alert for {patient_id}."
    print(f"[TOOL] log_ehr_contraindication_alert -> {result}")
    return result

tools = [get_patient_ehr, query_formulary_rules, log_ehr_contraindication_alert]

class PharmacistAgentState(TypedDict):
    messages: Annotated[list[AnyMessage],add_messages]
    step_count: int

llm = ChatOpenAI(
    base_url="http://localhost:11434/v1",
    api_key="ollama",
    model="qwen2.5:7b",
    temperature=0.0,
).bind_tools(tools)

async def reasoning_node(state: PharmacistAgentState) -> dict:
    print(f"\n[NODE] agent (reasoning_node) | entering | step_count={state.get('step_count', 0)} | "
          f"messages_so_far={len(state['messages'])}")

    sys_msg= SystemMessage(
        content=(
            "You are MediVault Autonomous Clinical Pharmacist. "
            "Always check both the patient's EHR labs and the hospital formulary before deciding. "
            "If a contraindication exists, call log_ehr_contraindication_alert."
        )
    )

    response = await llm.ainvoke([sys_msg] + state["messages"])

    if getattr(response, "tool_calls", None):
        print(f"[NODE] agent -> LLM requested {len(response.tool_calls)} tool call(s): "
              f"{[tc['name'] for tc in response.tool_calls]}")
    else:
        print(f"[NODE] agent -> LLM answered directly (no tool calls): {response.content!r}")

    return{
        "messages": [response],
        "step_count": state.get("step_count", 0) + 1
    }

def route_after_reasoning(state: PharmacistAgentState) -> Literal["tools", "__end__"]:
    """Conditional edge: if the LLM emitted tool_calls, loop to ToolNode; otherwise finish."""
    last_message = state["messages"][-1]
    decision = "tools" if getattr(last_message, "tool_calls", None) else "__end__"
    print(f"[EDGE] route_after_reasoning -> {decision!r}")
    return decision

builder = StateGraph(PharmacistAgentState)

builder.add_node("agent", reasoning_node)
builder.add_node("tools", ToolNode(tools))

builder.add_edge(START, "agent")
builder.add_conditional_edges("agent", route_after_reasoning, {"tools": "tools", "__end__": END})
builder.add_edge("tools", "agent")

checkpointer = InMemorySaver()
pharmacist_graph = builder.compile(checkpointer=checkpointer)

async def main():
    config = {"configurable": {"thread_id": "consult-PT101-session1"}}

    print("--- 1. Starting Autonomous Agent ---")
    result = await pharmacist_graph.ainvoke(
        {
            "messages": [HumanMessage(content="Can we prescribe Metformin 500mg to patient PT-101?")],
            "step_count": 0,
        },
        config=config,
    )
    print(f"[MAIN] first ainvoke() returned | step_count={result['step_count']}")

    snapshot = await pharmacist_graph.aget_state(config)
    print(f"[MAIN] snapshot.next={snapshot.next!r} (non-empty means the graph is PAUSED, not finished)")

    if snapshot.next:
        interrupt_payload = snapshot.tasks[0].interrupts[0].value
        print("\n[PAUSED FOR HUMAN APPROVAL]:", interrupt_payload)

        # Ask a REAL human (you, in the terminal) for the decision instead of hardcoding it.
        answer = input(f"\n{interrupt_payload['question']} [y/n]: ").strip().lower()
        approved = answer in ("y", "yes")

        print(f"\n--- 2. Clinician {'Approves' if approved else 'Declines'} -> Resuming Graph ---")
        result = await pharmacist_graph.ainvoke(
            Command(resume={"approved": approved}),
            config=config,
        )
        print(f"[MAIN] resumed ainvoke() returned | step_count={result['step_count']}")

    print("\n--- Final Grounded Clinical Report ---")
    print(result["messages"][-1].content)
    print(f"Total reasoning loops executed: {result['step_count']}")

if __name__ == "__main__":
    asyncio.run(main())