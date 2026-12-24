from functools import lru_cache
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from app.config import settings

@lru_cache(maxsize=1)
def chat_model():
    return ChatOpenAI(
        base_url=settings.openrouter_base_url,
        api_key=settings.openrouter_api_key,
        model=settings.openrouter_chat_model,
        temperature=0,
    )

def respond(system, question):
    output = chat_model().invoke([SystemMessage(content=system), HumanMessage(content=question)]).content
    if isinstance(output, str):
        return output
    if isinstance(output, list):
        return ' '.join(x.get('text', '') for x in output if isinstance(x, dict)).strip()
    return str(output)