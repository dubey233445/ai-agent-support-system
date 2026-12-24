from app.config import settings
from app.services.llm import respond

def main():
    print(f"Using model: {settings.openrouter_chat_model}")
    print(f"Base URL:    {settings.openrouter_base_url}")

    if not settings.openrouter_api_key:
        print("ERROR: OPENROUTER_API_KEY is missing in your .env file.")
        return

    system_prompt = "You are a helpful, concise assistant."
    question = "What is the capital of India?"

    print(f"\nSending question: {question}")
    try:
        output = respond(system_prompt, question)
        print("\nResponse:")
        print(output)
    except Exception as e:
        print(f"\nFAILED: {type(e).__name__}: {e}")

if __name__ == "__main__":
    main()