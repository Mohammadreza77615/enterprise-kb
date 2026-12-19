import re
import time
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from enterprise_kb.models import Citation, QueryResponse
from enterprise_kb.tickets import lookup


class State(TypedDict, total=False):
    query: str
    request_id: str
    route: str
    ticket_id: str
    response: QueryResponse
    trace: list[dict[str, Any]]


def build_workflow(retriever, provider, ticket_lookup=lookup):
    def record(state, name, started):
        return [*state.get("trace", []), {"node": name, "latency_ms": round((time.perf_counter() - started) * 1000, 2)}]

    def route(state):
        started = time.perf_counter()
        query = state["query"].strip()
        match = re.search(r"\bTKT-\d{1,10}\b", query, re.IGNORECASE)
        selected = "ticket" if match else "document"
        if re.fullmatch(r"(?:hi|hello|سلام|درود)[!؟?.\s]*", query, re.IGNORECASE):
            selected = "unsupported"
        return {"route": selected, "ticket_id": match.group().upper() if match else "", "trace": record(state, "route", started)}

    def ticket(state):
        started = time.perf_counter()
        result = ticket_lookup(state["ticket_id"])
        trace = record(state, "ticket", started)
        if result:
            response = QueryResponse(request_id=state["request_id"], route="ticket", status="answered", answer=f"{result['id']}: {result['subject']} — {result['status']}", trace=trace)
        else:
            response = QueryResponse(request_id=state["request_id"], route="ticket", status="not_found", answer="Ticket not found.", trace=trace)
        return {"response": response, "trace": trace}

    def unsupported(state):
        started = time.perf_counter()
        trace = record(state, "unsupported", started)
        return {"response": QueryResponse(request_id=state["request_id"], route="unsupported", status="refused", answer="Ask a documentation question or provide a ticket ID such as TKT-1001.", refusal_reason="unsupported_request", trace=trace), "trace": trace}

    def document(state):
        started = time.perf_counter()
        evidence = retriever.search(state["query"], mode="hybrid", limit=3)
        trace = record(state, "retrieval", started)
        if not evidence:
            return {"response": QueryResponse(request_id=state["request_id"], route="document", status="refused", answer="No supporting evidence was found.", refusal_reason="no_evidence", trace=trace), "trace": trace}
        started = time.perf_counter()
        generated, usage = provider.generate(state["query"], evidence)
        trace = record({"trace": trace}, "generation", started)
        by_id = {str(item["id"]): item for item in evidence}
        if generated.status == "refused":
            response = QueryResponse(request_id=state["request_id"], route="document", status="refused", answer=generated.answer, refusal_reason=generated.refusal_reason or "insufficient_evidence", trace=trace, token_usage=usage)
        elif not generated.answer.strip() or not generated.citation_ids or any(key not in by_id for key in generated.citation_ids):
            response = QueryResponse(request_id=state["request_id"], route="document", status="refused", answer="The response could not be verified against retrieved sources.", refusal_reason="invalid_citation", trace=trace, token_usage=usage)
        else:
            citations = [Citation(id=key, title=by_id[key].get("title", ""), source=by_id[key].get("source", ""), version=by_id[key].get("version", "")) for key in dict.fromkeys(generated.citation_ids)]
            response = QueryResponse(request_id=state["request_id"], route="document", status="answered", answer=generated.answer, citations=citations, trace=trace, token_usage=usage)
        return {"response": response, "trace": trace}

    graph = StateGraph(State)
    graph.add_node("route", route)
    graph.add_node("ticket", ticket)
    graph.add_node("document", document)
    graph.add_node("unsupported", unsupported)
    graph.add_edge(START, "route")
    graph.add_conditional_edges("route", lambda state: state["route"], {"ticket": "ticket", "document": "document", "unsupported": "unsupported"})
    for name in ("ticket", "document", "unsupported"):
        graph.add_edge(name, END)
    return graph.compile()
