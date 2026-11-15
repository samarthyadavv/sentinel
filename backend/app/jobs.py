from sqlalchemy import select, delete
from .db import Session, Document, Chunk
from .provider import embed


def ingest(document_id):
    # Lock the document for the transaction: duplicate jobs serialize, and deletion waits.
    with Session.begin() as s:
        doc = s.scalar(
            select(Document).where(Document.id == document_id).with_for_update()
        )
        if not doc or doc.status == "ready":
            return
        try:
            with s.begin_nested():
                s.execute(delete(Chunk).where(Chunk.document_id == doc.id))
                for position, start in enumerate(range(0, len(doc.content), 1000)):
                    text = doc.content[start : start + 1200]
                    s.add(
                        Chunk(
                            document_id=doc.id,
                            workspace_id=doc.workspace_id,
                            position=position,
                            text=text,
                            embedding=embed(text),
                        )
                    )
                doc.status, doc.error = "ready", None
        except Exception:
            doc.status, doc.error = "failed", "Processing failed; retry the document."
            # Persist failure status, then let RQ retry outside this transaction.
            failed = True
        else:
            failed = False
    if failed:
        raise RuntimeError("Document processing failed")
