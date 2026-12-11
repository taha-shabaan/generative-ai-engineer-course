import os
from typing import Any

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain_tavily import TavilySearch

SYSTEM_PROMPT = (
    "You are a factual research assistant. "
    "Use the web search tool whenever a question requires current information or facts you are unsure about. "
    "Always cite the source URLs at the end of your answer."
)


def extract_text(content: Any) -> str:
    """Safely extracts plain text from a LangChain AIMessage content field."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        return "\n".join(
            block.get("text", "")
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        ).strip()
    return str(content)


def build_research_agent() -> Any:
    load_dotenv()

    api_key = os.getenv("GOOGLE_API_KEY", "").strip()
    if not api_key:
        raise ValueError("Missing GOOGLE_API_KEY in your .env file.")
    if not os.getenv("TAVILY_API_KEY", "").strip():
        raise ValueError("Missing TAVILY_API_KEY in your .env file.")

    llm = init_chat_model(
        model="gemini-3.8-flash",
        model_provider="google_genai",
        api_key=api_key,
        temperature=0,
    )

    tavily_search = TavilySearch(
        max_results=4,
        topic="general",
        search_depth="basic",
    )

    return create_agent(
        model=llm,
        tools=[tavily_search],
        system_prompt=SYSTEM_PROMPT,
    )


if __name__ == "__main__":
    agent = build_research_agent()
    question = "What are the newest features in LangChain? Include only docs.langchain.com sources."

    result = agent.invoke({"messages": [{"role": "user", "content": question}]})
    final_message = result["messages"][-1]
    print(extract_text(final_message.content))
