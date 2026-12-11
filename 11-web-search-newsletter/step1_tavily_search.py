from langchain_google_genai import ChatGoogleGenerativeAI
from dotenv import load_dotenv
from langchain_tavily import TavilySearch

load_dotenv()

# 1. Create the search tool
search_tool = TavilySearch(
    max_results=1,
    topic="general",
    time_range='week'
)

user_query = input("entery your query")
# 2. Invoke it directly with a dictionary containing "query"
response = search_tool.invoke({"query": user_query})
# 3. Inspect the returned results
for idx, item in enumerate(response["results"], start=1):
    print(f"[{idx}] {item['title']} (score: {item['score']:.2f})")
    print(f"    URL: {item['url']}")
    print(f"    Snippet: {item['content'][:160]}...\n")


# llm
llm = ChatGoogleGenerativeAI(model="gemini-3.8-flash")
