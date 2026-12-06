import pytest

from routes.giangvien.confusion_summary import advice_evidence, build_heatmap, generate_recommendations, validate_advice


def test_heatmap_and_totals_use_the_same_counts_including_ungrouped_questions():
    cells = [
        {"topicId": "topic:x", "title": "Indexes", "sessionId": "one", "total": 3, "answered": 1},
        {"topicId": "topic:x", "title": "Indexes", "sessionId": "two", "total": 7, "answered": 3},
        {"topicId": "ungrouped", "title": None, "sessionId": "two", "total": 2, "answered": 0},
    ]
    ranking, totals = build_heatmap(cells)
    assert totals == {"total": 12, "answered": 4, "unanswered": 8, "rate": 33.3}
    assert ranking[0]["cells"]["two"] == {"total": 7, "answered": 3}
    assert [item["id"] for item in ranking] == ["topic:x", "ungrouped"]
    assert build_heatmap([]) == ([], {"total": 0, "answered": 0, "unanswered": 0, "rate": 0})


def test_advice_excludes_names_and_contact_details_and_prioritizes_pending_topics():
    topics = [
        {"title": "Indexes", "total": 10, "answered": 10},
        {"title": "Joins", "total": 4, "answered": 0},
        {"title": "Question from Example Student", "total": 12, "answered": 0},
        {"title": "Contact test@example.test", "total": 11, "answered": 0},
        {"title": None, "total": 5, "answered": 0},
    ]
    assert advice_evidence(topics, ["Example Student"]) == [
        {"title": "Joins", "total": 4, "unanswered": 4},
        {"title": "Indexes", "total": 10, "unanswered": 0},
    ]


def test_unrecognized_recommendation_topics_are_rejected():
    sample = {"items": [{"topic": 0, "text": "Compare the outcomes with a worked example."}]}
    assert validate_advice(sample, 1) == [sample["items"][0]["text"]]
    with pytest.raises(ValueError):
        validate_advice({"items": [{"topic": 1, "text": "Unsupported topic."}]}, 1)


def test_recommendations_return_the_original_topic_label():
    class Provider:
        def _with_models(self, generate):
            return generate("model")

        def _request(self, *args, validate):
            result = {"items": [{"topic": 0, "text": "Show a worked example."}]}
            validate(result)
            return result

    result = generate_recommendations(Provider(), {}, {"topics": [{"title": "Joins"}]})
    assert result == [{"topic": "Joins", "text": "Show a worked example."}]
