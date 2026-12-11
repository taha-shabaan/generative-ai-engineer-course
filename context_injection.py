from pathlib import Path
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain.messages import HumanMessage, AIMessage, SystemMessage
from pypdf import PdfReader

load_dotenv()




TEXT_EXTENSIONS = frozenset({".md", ".txt"})
def read_documents(directory: Path) -> list[dict[str, str]]:
    documents: list[dict[str, str]] = []

    for file_path in sorted(directory.rglob("*")):
        if not file_path.is_file():
            continue

        ext = file_path.suffix.lower()

        if ext == ".pdf":
            reader = PdfReader(str(file_path))
            text = "\n\n".join(
                (page.extract_text() or "").strip() for page in reader.pages
            )
        elif ext in TEXT_EXTENSIONS:
            text = file_path.read_text(encoding="utf-8-sig")
        else:
            continue

        if not text.strip():
            continue

        documents.append(
            {
                "path": file_path.relative_to(directory).as_posix(),
                "content": text.strip(),
            }
        )

    return documents

directory=Path("My Documents")
docs = read_documents(directory)
def create_context(docs: list[dict[str, str]]) -> str:
    sections = [
        f"------------- {doc['path']} -------------\n{doc['content'].strip()}"
        for doc in docs
        if doc.get("content", "").strip()
    ]
    return "\n\n".join(sections)



context = create_context(docs)
# print(context)



#System Prompt
system_prompt=f"""
 you are helpful assistant that answers question in theses documantion{context}.
"""

# messages
messages = [
    SystemMessage(content=system_prompt)
]



model = ChatGoogleGenerativeAI(
    model="gemini-3.8-flash"
)

# user query
while True:
    user_query = input("enter your query")
    #exit
    if user_query.lower() in ['eixt', 'quit', 'end']:
        break
    # append message to user
    messages.append(HumanMessage(content=user_query))


    res= model.invoke("how are you")
    print(res.content)
    messages.append(res)
