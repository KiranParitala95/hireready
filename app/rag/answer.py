"""Answers a question from the stored documents, with its sources."""

from app.agents.llm import AgentResult, StructuredModel
from app.core.guardrails import DATA_BOUNDARY_RULE, as_data
from app.rag.models import QueryRequest, QueryResponse, RagAnswer, SourceCitation
from app.rag.store import DocumentStore, Match

MAX_BLOCK_CHARS = 1500
EXCERPT_CHARS = 300
NO_CONTEXT_ANSWER = (
    "I could not find this in the uploaded documents. "
    "Please upload the resume or job description first."
)

RAG_SYSTEM = """You answer questions about a candidate's resume and about job
descriptions, using only the numbered sources given to you.

Rules:
1. Use only the sources. Never add facts, dates, employers or skills of your own.
2. List in used_sources the numbers of the sources you relied on.
3. If the sources do not contain the answer, set answered_from_documents to
   false and say plainly that the documents do not cover it.
4. Keep the answer short, factual and professional. No invented numbers.

Example question: "Which databases has the candidate used?"
Example answer: "PostgreSQL and MongoDB, both in the Backend Engineer role."
with used_sources [2].

""" + DATA_BOUNDARY_RULE


def build_context(matches: list[Match], store: DocumentStore) -> list[str]:
    """One text block per match. An entry is pulled in whole, not half a job."""
    blocks = []
    for number, match in enumerate(matches, start=1):
        body = match.text
        if match.entry_id:
            siblings = store.entry_chunks(match.document_id, match.entry_id)
            if len(siblings) > 1:
                body = "\n".join(sibling.text for sibling in siblings)
        label = f"[{number}] {match.filename} ({match.doc_type} / {match.section})"
        blocks.append(f"{label}\n{body[:MAX_BLOCK_CHARS]}")
    return blocks


def citations(matches: list[Match], used: list[int]) -> list[SourceCitation]:
    """Returns the cited sources, or all of them when the model cited none."""
    wanted = set(used) or set(range(1, len(matches) + 1))
    return [
        SourceCitation(
            source=number,
            document_id=match.document_id,
            filename=match.filename,
            doc_type=match.doc_type,
            section=match.section,
            entry_title=match.entry_title,
            score=match.score,
            excerpt=match.text[:EXCERPT_CHARS],
        )
        for number, match in enumerate(matches, start=1)
        if number in wanted
    ]


async def answer_question(
    request: QueryRequest, store: DocumentStore, model: StructuredModel
) -> QueryResponse:
    matches = store.search(request.question, request.top_k, request.doc_type)
    if not matches:
        return QueryResponse(
            question=request.question,
            answer=NO_CONTEXT_ANSWER,
            answered_from_documents=False,
            sources=[],
        )

    context = "\n\n".join(build_context(matches, store))
    user_prompt = (
        "Sources:\n"
        + as_data("documents", context)
        + f"\n\nQuestion: {request.question}"
    )
    result: AgentResult = await model.call(RagAnswer, RAG_SYSTEM, user_prompt)
    answer: RagAnswer = result.output

    return QueryResponse(
        question=request.question,
        answer=answer.answer,
        answered_from_documents=answer.answered_from_documents,
        sources=citations(matches, answer.used_sources),
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
    )
