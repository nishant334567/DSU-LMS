import asyncio
import importlib


def test_update_mastery_tracks_cumulative_correct_answers(monkeypatch):
    update_mastery_module = importlib.import_module(
        "app.adaptive_quiz.nodes.update_mastery"
    )

    class FakeBKTService:
        async def update_mastery(self, *args):
            return 0.6

    monkeypatch.setattr(update_mastery_module, "BKTService", FakeBKTService)
    state = {
        "student_id": "student-1",
        "topic_id": "Loops",
        "mastery_probability": 0.4,
        "bkt_parameters": {},
        "question_count": 0,
        "correct_answer_count": 0,
        "maximum_questions": 3,
        "is_correct": True,
    }

    correct_result = asyncio.run(update_mastery_module.update_mastery(state))
    assert correct_result["correct_answer_count"] == 1

    incorrect_result = asyncio.run(
        update_mastery_module.update_mastery(
            {
                **state,
                "is_correct": False,
                "question_count": 1,
                "correct_answer_count": 1,
            }
        )
    )
    assert incorrect_result["correct_answer_count"] == 1
