from dotenv import load_dotenv, find_dotenv
import os
from googleapiclient.discovery import build
from langchain.tools import tool
# from langchain.chat_models import init_chat_model
# from langchain.agents import create_agent
# from langchain_google_genai import ChatGoogleGenerativeAI

load_dotenv(find_dotenv())


sheet_google_api_key= os.getenv("SHEET_GOOGLE_KEY_API")
# gemini_api_key= os.getenv("GEMINI_API_KEY")
# print(gemini_api_key)

sheet_id = os.getenv("SPREED_SHEET_ID")
sheet_name = os.getenv("SHEET_NAME")

@tool
def read_google_sheet() -> str:
    """Reads all data from the Google Sheet."""
    service = build('sheets', 'v4', developerKey=sheet_google_api_key)
    result = service.spreadsheets().values().get(spreadsheetId=sheet_id, range=sheet_name).execute()
    values = result.get("values", [])
    return "\n".join([", ".join(row) for row in values])

# print(read_google_sheet())

#
# llm = init_chat_model(
#     model="gemini-3.8-flash",
#     model_provider="google_genai",
#     api_key=gemini_api_key
# )

# llm = ChatGoogleGenerativeAI(
#     model="gemini-3.6-flash",
#     # api_key=os.getenv("GEMINI_API_KEY"),  # Make sure GEMINI_API_KEY is in your .env file!
#     max_retries=2,
# )


# agent = create_agent(llm, tools=[read_google_sheet])
#
#
# response = agent.invoke({"messages": [("user", "Summarize the data in the sheet.")]})
# print(response["messages"][-1])
