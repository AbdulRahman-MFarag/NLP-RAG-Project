# Generated LangGraph workflow

This diagram is generated from `build_graph().get_graph().draw_mermaid()` in `src/agentic_rag/graph/builder.py`. Regenerate it after changing graph nodes or edges so the documented workflow stays aligned with the implementation.

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	router(router)
	chat(chat)
	make_clarifying_question(make_clarifying_question)
	ask_user(ask_user)
	solution_gate(solution_gate)
	retrieve(retrieve)
	grade_docs(grade_docs)
	rewrite(rewrite)
	generate(generate)
	check_code(check_code)
	grade_answer(grade_answer)
	review(review)
	deliver(deliver)
	__end__([<p>__end__</p>]):::last
	__start__ --> router;
	ask_user --> router;
	chat --> __end__;
	check_code --> grade_answer;
	deliver --> __end__;
	generate --> check_code;
	make_clarifying_question --> ask_user;
	retrieve --> grade_docs;
	rewrite --> retrieve;
	solution_gate --> retrieve;
	router -.-> chat;
	router -.-> make_clarifying_question;
	router -.-> ask_user;
	router -.-> solution_gate;
	router -.-> retrieve;
	router -.-> grade_docs;
	router -.-> rewrite;
	router -.-> generate;
	router -.-> check_code;
	router -.-> grade_answer;
	router -.-> review;
	router -.-> deliver;
	router -.-> __end__;
	grade_docs -.-> router;
	grade_docs -.-> chat;
	grade_docs -.-> make_clarifying_question;
	grade_docs -.-> ask_user;
	grade_docs -.-> solution_gate;
	grade_docs -.-> retrieve;
	grade_docs -.-> rewrite;
	grade_docs -.-> generate;
	grade_docs -.-> check_code;
	grade_docs -.-> grade_answer;
	grade_docs -.-> review;
	grade_docs -.-> deliver;
	grade_docs -.-> __end__;
	grade_answer -.-> router;
	grade_answer -.-> chat;
	grade_answer -.-> make_clarifying_question;
	grade_answer -.-> ask_user;
	grade_answer -.-> solution_gate;
	grade_answer -.-> retrieve;
	grade_answer -.-> grade_docs;
	grade_answer -.-> rewrite;
	grade_answer -.-> generate;
	grade_answer -.-> check_code;
	grade_answer -.-> review;
	grade_answer -.-> deliver;
	grade_answer -.-> __end__;
	review -.-> router;
	review -.-> chat;
	review -.-> make_clarifying_question;
	review -.-> ask_user;
	review -.-> solution_gate;
	review -.-> retrieve;
	review -.-> grade_docs;
	review -.-> rewrite;
	review -.-> generate;
	review -.-> check_code;
	review -.-> grade_answer;
	review -.-> deliver;
	review -.-> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```
