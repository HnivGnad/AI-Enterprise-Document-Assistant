def test_real_ollama_answers_with_a_retrieved_pdf_citation(
    rag_client, pilot_corpus, ollama_url
):
    documents, _ = pilot_corpus
    source = documents["travel"]
    response = rag_client.post(
        "/api/v1/chat",
        json={
            "question": "When must travel expense reports be submitted?",
            "filters": {"document_ids": [source["uuid"]]},
        },
    )
    assert response.status_code == 200, response.text
    answer = response.json()
    assert not answer["abstained"], answer
    assert "14 calendar days" in answer["answer"]
    (citation,) = answer["citations"]
    assert citation["document_id"] == source["uuid"]
    assert citation["filename"] == source["filename"]
    assert citation["locator"] == source["locator"]
    assert citation["excerpt"] == answer["answer"]
    assert citation["excerpt"] in source["text"]
    assert answer["latency_ms"] >= 0
