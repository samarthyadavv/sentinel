"""Check which passages reach generation, independently of citation filtering."""

import json

import pytest

from app.db import Chunk, Document, Session


@pytest.mark.parametrize(
    "foreign_document,foreign_chunk,status",
    [
        pytest.param(True, False, "ready", id="foreign-parent"),
        pytest.param(False, True, "ready", id="foreign-chunk"),
        pytest.param(True, True, "ready", id="other-workspace"),
        pytest.param(False, False, "queued", id="pending-ingestion"),
        pytest.param(False, False, "failed", id="failed-ingestion"),
    ],
)
def test_filter_before_top_four(
    client, identities, monkeypatch, foreign_document, foreign_chunk, status
):
    _, _, workspace, other = identities
    query = [1.0, 0.0] + [0.0] * 1534
    near = [0.8, 0.6] + [0.0] * 1534  # cosine distance 0.2

    with Session.begin() as session:
        allowed = Document(
            workspace_id=workspace,
            name="visible.md",
            digest="visible",
            content="Allowed evidence",
            status="ready",
        )
        excluded = Document(
            workspace_id=other if foreign_document else workspace,
            name="excluded.md",
            digest="excluded",
            content="Excluded evidence",
            status=status,
        )
        session.add_all([allowed, excluded])
        session.flush()
        session.add(
            Chunk(
                document_id=allowed.id,
                workspace_id=workspace,
                position=0,
                text=allowed.content,
                embedding=near,
            )
        )
        # Four exact matches would occupy every slot if LIMIT ran first.
        for position in range(4):
            session.add(
                Chunk(
                    document_id=excluded.id,
                    workspace_id=other if foreign_chunk else workspace,
                    position=position,
                    text=excluded.content,
                    embedding=query,
                )
            )
        allowed_id = allowed.id

    inputs = []

    async def capture(question, passages):
        inputs.append([(p["document_id"], p["text"]) for p in passages])
        yield {"type": "delta", "text": "Answer [1]"}
        yield {"type": "usage", "tokens": 0, "measured": True}

    monkeypatch.setattr("app.main.embed", lambda question: query)
    monkeypatch.setattr("app.main.stream_answer", capture)
    response = client.post(
        f"/api/w/{workspace}/ask", json={"question": "What evidence is available?"}
    )

    assert response.status_code == 200
    assert inputs == [[(allowed_id, "Allowed evidence")]]
    events = [json.loads(line) for line in response.text.splitlines()]
    assert events[-1]["type"] == "done"
    citations = [p for event in events for p in event.get("sources", [])]
    assert [(p["number"], p["document_id"]) for p in citations] == [(1, allowed_id)]
