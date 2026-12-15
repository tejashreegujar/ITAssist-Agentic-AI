"""Local retrieval-only diagnostic; no chat calls or business writes."""
from dotenv import load_dotenv
from app.knowledge.runtime import RetrievalRuntime, build_retriever
from app.tools.knowledge_search import knowledge_search
import json

CASES = [('My VPN password is not working','KB001'),('I cannot access my company mailbox','KB003'),('My laptop is running very slowly','KB002'),('How do I connect to the wireless network?','KB004'),('How do I repair my dishwasher?',None)]

def main():
    load_dotenv(override=True)
    settings=RetrievalRuntime.from_env()
    print(settings.model_dump_json())
    for hybrid in (False,True):
        retriever=build_retriever(settings.model_copy(update={'hybrid':hybrid}),knowledge_search)
        for query,expected in CASES:
            ids=[a['article_id'] for a in retriever.retrieve(query)]
            print(json.dumps({'method':retriever.method,'query':query,'expected':expected,'retrieved':ids,'pass':ids==[expected] if expected else not ids,'diagnostics':getattr(retriever,'last_diagnostics',{})}))

if __name__=='__main__': main()
