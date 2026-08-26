import os
from dotenv import load_dotenv

load_dotenv()

print("\n===== TESTING AZURE SERVICES =====\n")
def test_document_intelligence():
    try:
        from azure.ai.formrecognizer import DocumentAnalysisClient
        from azure.core.credentials import AzureKeyCredential

        client = DocumentAnalysisClient(
            endpoint=os.getenv("AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT"),
            credential=AzureKeyCredential(os.getenv("AZURE_DOCUMENT_INTELLIGENCE_KEY")),
        )

        print("Document Intelligence credential is correct")

    except Exception as e:
        print("Document Intelligence connection failed:", e)

def test_openai_chat():
    try:
        from openai import AzureOpenAI

        client = AzureOpenAI(
            api_key=os.getenv("AZURE_OPENAI_CHAT_KEY"),
            api_version=os.getenv("AZURE_OPENAI_CHAT_API_VERSION"),
            azure_endpoint=os.getenv("AZURE_OPENAI_CHAT_ENDPOINT"),
        )

        response = client.chat.completions.create(
            model=os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT"),
            messages=[{"role": "user", "content": "Hello"}],
            max_tokens=5
        )

        print("Azure OpenAI Chat credential is correct")

    except Exception as e:
        print("Azure OpenAI Chat failed:", e)

def test_openai_embedding():
    try:
        from openai import AzureOpenAI

        client = AzureOpenAI(
            api_key=os.getenv("AZURE_OPENAI_EMBED_KEY"),
            api_version=os.getenv("AZURE_OPENAI_EMBED_API_VERSION"),
            azure_endpoint=os.getenv("AZURE_OPENAI_EMBED_ENDPOINT"),
        )

        response = client.embeddings.create(
            model=os.getenv("AZURE_OPENAI_EMBED_DEPLOYMENT"),
            input="test embedding"
        )

        print("Azure OpenAI Embedding credential is correct")

    except Exception as e:
        print("Azure OpenAI Embedding failed:", e)

def test_ai_search():
    try:
        from azure.search.documents import SearchClient
        from azure.core.credentials import AzureKeyCredential

        client = SearchClient(
            endpoint=os.getenv("AZURE_SEARCH_ENDPOINT"),
            index_name=os.getenv("AZURE_SEARCH_RESUME_INDEX_NAME"),
            credential=AzureKeyCredential(os.getenv("AZURE_SEARCH_KEY")),
        )

        results = client.search("*", top=1)

        print("Azure AI Search credential is correct")

    except Exception as e:
        print("Azure AI Search failed:", e)

def test_blob_storage():
    try:
        from azure.storage.blob import BlobServiceClient

        client = BlobServiceClient.from_connection_string(
            os.getenv("AZURE_STORAGE_CONNECTION_STRING")
        )

        containers = list(client.list_containers())

        print("Azure Blob Storage credential is correct")

    except Exception as e:
        print("Azure Blob Storage failed:", e)

def test_cosmos():
    try:
        from azure.cosmos import CosmosClient

        client = CosmosClient(
            os.getenv("COSMOS_URL"),
            credential=os.getenv("COSMOS_KEY")
        )

        db = client.get_database_client(os.getenv("COSMOS_DB"))
        print("Azure Cosmos DB credential is correct")

    except Exception as e:
        print("Azure Cosmos DB failed:", e)

test_document_intelligence()
test_openai_chat()
test_openai_embedding()
test_ai_search()
test_blob_storage()
test_cosmos()

print("\n===== TEST COMPLETE =====\n")
