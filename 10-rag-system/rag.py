from pathlib import Path

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain.messages import HumanMessage, AIMessage, SystemMessage
from collections.abc import Sequence
from langchain_huggingface import HuggingFaceEndpointEmbeddings
from langchain_core.vectorstores import InMemoryVectorStore
from langchain_community.document_loaders import (
    DirectoryLoader,
    PyPDFLoader,
    TextLoader,
)
load_dotenv()


from langchain_core.documents import Document


def read_documents(directory: Path) -> list[Document]:
    if not directory.is_dir():
        raise FileNotFoundError(f"Directory not found: '{directory}'")

    text_loader = DirectoryLoader(
        path=str(directory),
        glob="**/*.txt",
        loader_cls=TextLoader,
        loader_kwargs={"encoding": "utf-8", "autodetect_encoding": True},
        silent_errors=True,
    )
    text_docs = text_loader.load()

    pdf_loader = DirectoryLoader(
        path=str(directory),
        glob="**/*.pdf",
        loader_cls=PyPDFLoader,
        silent_errors=True,
    )
    pdf_docs = pdf_loader.load()

    return text_docs + pdf_docs

directory=Path("My Documents")
docs = read_documents(directory)
#chunk_documents
def chunk_documents():
    """chunk_documents"""


# embed_texts
def embed_texts():
    """embed_texts"""
    model = "sentence-transformers/all-MiniLM-L6-v2"
    embeddings = HuggingFaceEndpointEmbeddings(
        model=model,
        task="feature-extraction",
        huggingfacehub_api_token="my-api-key",
    )
    return embeddings

# Vector Index
embeddings=embed_texts()
vector_store =InMemoryVectorStore(embeddings)
vector_store.add_documents(docs)





model = ChatGoogleGenerativeAI(
    model="gemini-3.8-flash"
)


# user query
# messages=[]
while True:

    user_query = input("enter your query")
    #exit
    # # ONLINE (Every user question):
    # user_query ──► embed_query() ──► search_vectors(top_k=3) ──► create_context(top_chunks) ──► LLM
    retrieved_docs = vector_store.similarity_search(user_query, k=2)
    context = "\n\n".join(doc.page_content.strip() for doc in retrieved_docs if doc.page_content.strip())


    #System Prompt
    system_prompt=f"""
     you are helpful assistant that answers question in theses documantion{context}.
    """


    # messages
    messages = [
        SystemMessage(content=system_prompt)
    ]

    if user_query.lower() in ['eixt', 'quit', 'end']:
        break
    # append message to user
    messages.append(HumanMessage(content=user_query))


    res= model.invoke(messages)
    print(res)
    messages.append(res)
