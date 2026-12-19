"""Two local CrewAI roles with one fixed, read-only analysis tool."""
import json
import os

# Set before importing CrewAI. No cloud model or embedding fallback is used.
os.environ.setdefault("CREWAI_TELEMETRY_DISABLED", "true")
os.environ.setdefault("CREWAI_TRACING_ENABLED", "false")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")


def build_crew(metrics: list[dict], question: str, verified_answer: str | None = None):
    from crewai import Agent, Crew, Process, Task
    from crewai.tools import tool
    from local_llm import LocalOllamaLLM
    from answers import comparison_answer

    approved_text = verified_answer if verified_answer is not None else comparison_answer(metrics)

    @tool("read_verified_metrics", result_as_answer=True)
    def read_verified_metrics(request_id: str) -> str:
        """Read the verified metrics. Set request_id to comparison."""
        if request_id != "comparison":
            raise ValueError("request_id must be comparison")
        return json.dumps(metrics, ensure_ascii=False, allow_nan=False)

    def validate_handoff(output):
        try:
            if json.loads(output.raw) == metrics:
                return True, output.raw
        except (ValueError, TypeError):
            pass
        return False, 'Call read_verified_metrics with {"request_id":"comparison"}; return the exact tool result.'

    @tool("read_verified_answer", result_as_answer=True)
    def read_verified_answer(request_id: str) -> str:
        """Read the Vietnamese answer computed by Python. Set request_id to report."""
        if request_id != "report":
            raise ValueError("request_id must be report")
        return approved_text

    def validate_report(output):
        if output.raw.strip() == approved_text.strip():
            return True, approved_text
        return False, 'Call read_verified_answer with {"request_id":"report"}; return its exact text.'

    llm = LocalOllamaLLM(
        model=os.getenv("OLLAMA_MODEL", "qwen3:1.7b"),
        temperature=0,
        max_tokens=700,
        context_window_size=4096,
    )
    analyst = Agent(
        role="Data Analyst",
        goal="Read verified metrics using read_verified_metrics. Never invent numbers.",
        backstory="You retrieve the output of deterministic Python financial analysis.",
        llm=llm,
        tools=[read_verified_metrics],
        allow_delegation=False,
        max_iter=3,
        max_retry_limit=0,
        verbose=False,
    )
    reporter = Agent(
        role="Vietnamese Research Reporter",
        goal="Retrieve the verified Vietnamese answer via read_verified_answer. Never add text or numbers.",
        backstory="Python has computed and formatted the supported answer. You must return it verbatim.",
        llm=llm,
        tools=[read_verified_answer],
        allow_delegation=False,
        max_iter=2,
        max_retry_limit=0,
        verbose=False,
    )
    retrieve = Task(
        description='Use the tool read_verified_metrics. The input is exactly '
                    '{"request_id": "comparison"}. Do not invent other arguments. '
                    'Do not write a final answer yourself. Call the tool now. /no_think',
        expected_output="The verified metrics JSON returned by the tool.",
        agent=analyst,
        guardrail=validate_handoff,
        guardrail_max_retries=1,
    )
    report = Task(
        description='Call read_verified_answer with exactly {"request_id":"report"}. '
                    'Return the tool result verbatim. Do not calculate or write an answer yourself. /no_think',
        expected_output="The exact verified Vietnamese answer returned by the tool.",
        agent=reporter,
        context=[retrieve],
        guardrail=validate_report,
        guardrail_max_retries=1,
    )
    return Crew(agents=[analyst, reporter], tasks=[retrieve, report],
                process=Process.sequential, memory=False, cache=False, verbose=False)
