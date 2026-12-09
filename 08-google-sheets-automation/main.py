from dotenv import load_dotenv, find_dotenv
import os
from googleapiclient.discovery import build
from langchain.tools import tool
from langchain.chat_models import init_chat_model
from langchain.agents import create_agent
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
# from langchain_google_genai import ChatGoogleGenerativeAI

load_dotenv(find_dotenv())




sheet_google_api_key= os.getenv("SHEET_GOOGLE_KEY_API")
# gemini_api_key= os.getenv("GEMINI_API_KEY")
# print(gemini_api_key)

sheet_id = os.getenv("SPREED_SHEET_ID")
sheet_name = os.getenv("SHEET_NAME")

SENDER_EMAIL =os.getenv("SENDER_EMAIL")
RECIPIENT_EMAIL=os.getenv("RECIPIENT_EMAIL")
SMTP_SERVER=os.getenv("SMTP_SERVER")
SMTP_PORT=os.getenv("SMTP_PORT")
SENDER_PASSWORD=os.getenv("SENDER_PASSWORD")


# @tool
def read_google_sheet():
    """Reads all data from the Google Sheet."""
    service = build('sheets', 'v4', developerKey=sheet_google_api_key)
    result = service.spreadsheets().values().get(spreadsheetId=sheet_id, range=sheet_name).execute()
    values = result.get("values", [])
    with open("items.txt", "r") as file:
       content= file.read()
    last_items = int(content) if content else 0
    new_items =values[last_items:]

    return values, new_items

all_items,new_items  = read_google_sheet()

print(new_items)


with open("items.txt", "w") as file:
    file.write(str(len(all_items)))

def send_email(subject, body):
    """send email by email!"""
    msg = MIMEMultipart()

    msg['From'] = SENDER_EMAIL
    msg['To'] = RECIPIENT_EMAIL
    msg['Subject'] = subject
    msg.attach(MIMEText(body, 'plain'))
    server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
    server.starttls()
    server.login(SENDER_EMAIL, SENDER_PASSWORD)
    server.send_message(msg)
    server.quit()
    print(f"Email sent successfully to {RECIPIENT_EMAIL}")





def summerizewithai(text):
    primary_llm = init_chat_model(
        model="gemini-3.8-flash",
        model_provider="google_genai",
        max_retries=5,
        api_key=os.getenv("GEMINI_API_KEY"),
    )

    fallback_llm = init_chat_model(
        model="gemini-3.6-flash",
        model_provider="google_genai",
        max_retries=3,
        api_key=os.getenv("GEMINI_API_KEY"),
    )

    llm = primary_llm.with_fallbacks([fallback_llm])
    agent = create_agent(llm, tools=[read_google_sheet])

    response = agent.invoke({"messages": [("user", "Summarize the data in the sheet.")]})
    lastMessage=response["messages"][-1].text
    return lastMessage or "message not updated"

if __name__=="__main__":
    summerize =  summerizewithai(str(new_items))
