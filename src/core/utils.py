"""
Lab 11 — Helper Utilities
"""
from openai import AsyncOpenAI
import os


# Initialize the OpenAI client with GitHub Models
client = AsyncOpenAI(
    base_url="https://models.inference.ai.azure.com",
    api_key=os.environ.get("GITHUB_TOKEN", ""),
)


async def chat_with_agent(agent, runner, user_message: str, session_id=None):
    """Send a message to the agent and get the response.

    Args:
        agent: The AgentConfig object
        runner: Not used (kept for compatibility)
        user_message: Plain text message to send
        session_id: Optional session ID to continue a conversation (not used)

    Returns:
        Tuple of (response_text, session)
    """
    # Use the system prompt from the agent if available
    system_prompt = getattr(agent, "instruction", "You are a helpful AI assistant.")
    
    response = await client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        temperature=0.7,
    )
    
    response_text = response.choices[0].message.content
    
    # Return a mock session object for compatibility
    class MockSession:
        def __init__(self):
            self.id = session_id or "default"
    
    return response_text, MockSession()
