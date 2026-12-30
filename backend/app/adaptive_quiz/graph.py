"""LangGraph orchestration for the adaptive quiz workflow."""

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.adaptive_quiz.nodes import (
    collect_student_response,
    evaluate_answer,
    generate_question,
    initialize_mastery,
    save_result,
    select_difficulty,
    update_mastery,
)
from app.adaptive_quiz.state import AdaptiveQuizState


def build_adaptive_quiz_graph(checkpointer: BaseCheckpointSaver) -> CompiledStateGraph:
    """Build the quiz graph, which pauses at each question until the student answers."""
    workflow = StateGraph(AdaptiveQuizState)
    for node in (
        initialize_mastery,
        select_difficulty,
        generate_question,
        collect_student_response,
        evaluate_answer,
        update_mastery,
        save_result,
    ):
        workflow.add_node(node.__name__, node)

    workflow.add_edge(START, "initialize_mastery")
    workflow.add_edge("initialize_mastery", "select_difficulty")
    workflow.add_edge("select_difficulty", "generate_question")
    _add_exits(workflow, "generate_question", next_node="collect_student_response")
    workflow.add_edge("collect_student_response", "evaluate_answer")
    workflow.add_edge("evaluate_answer", "update_mastery")
    _add_exits(workflow, "update_mastery", next_node="select_difficulty")
    workflow.add_edge("save_result", END)
    return workflow.compile(checkpointer=checkpointer)


def _add_exits(workflow: StateGraph, node: str, next_node: str) -> None:
    """Continue from a node to the next one, unless the quiz is complete or has failed."""
    workflow.add_conditional_edges(
        node,
        lambda state: state.get("next_action", "continue"),
        {"continue": next_node, "complete": "save_result", "error": END},
    )
