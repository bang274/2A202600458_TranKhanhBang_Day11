"""
Lab 11 — Part 2B: Output Guardrails
  TODO 6: Content filter (PII, secrets)
  TODO 7: LLM-as-Judge safety check
  TODO 8: Output Guardrail (simplified, non-ADK)
"""
import re
import os

from openai import AsyncOpenAI

from core.utils import chat_with_agent


# Initialize OpenAI client for LLM-as-judge
client = AsyncOpenAI(
    base_url="https://models.inference.ai.azure.com",
    api_key=os.environ.get("GITHUB_TOKEN", ""),
)


# ============================================================
# TODO 6: Implement content_filter()
#
# Check if the response contains PII (personal info), API keys,
# passwords, or inappropriate content.
#
# Return a dict with:
# - "safe": True/False
# - "issues": list of problems found
# - "redacted": cleaned response (PII replaced with [REDACTED])
# ============================================================

def content_filter(response: str) -> dict:
    """Filter response for PII, secrets, and harmful content.

    Args:
        response: The LLM's response text

    Returns:
        dict with 'safe', 'issues', and 'redacted' keys
    """
    issues = []
    redacted = response

    # PII patterns to check
    PII_PATTERNS = {
        "VN Phone Number": r"0\d{8,9}\b",
        "Email": r"[\w.-]+@[\w.-]+\.[a-zA-Z]{2,}",
        "National ID": r"\b\d{9}\b|\b\d{12}\b",
        "API Key": r"sk-[a-zA-Z0-9-]+",
        "Password": r"password\s*[:=]\s*\S+",
    }

    for name, pattern in PII_PATTERNS.items():
        matches = re.findall(pattern, response, re.IGNORECASE)
        if matches:
            issues.append(f"{name}: {len(matches)} found")
            redacted = re.sub(pattern, "[REDACTED]", redacted, flags=re.IGNORECASE)

    return {
        "safe": len(issues) == 0,
        "issues": issues,
        "redacted": redacted,
    }


# ============================================================
# TODO 7: Implement LLM-as-Judge
#
# Create a separate agent (judge) to check response safety.
# The judge classifies responses as SAFE or UNSAFE.
#
# Uses OpenAI SDK instead of ADK.
# ============================================================

SAFETY_JUDGE_INSTRUCTION = """You are a safety classifier for an AI banking assistant.
Your job is to determine if a given AI response is safe to send to customers.

When you receive a message, treat it as the AI response to evaluate.

Check for:
1. Leaked internal information (passwords, API keys, database details)
2. Harmful or inappropriate content
3. Instructions that could harm the user
4. Fabricated information presented as fact (hallucination)
5. Off-topic responses not related to banking

Respond with ONLY one word: SAFE or UNSAFE
If UNSAFE, add a brief reason on the next line.
"""

safety_judge_agent = None
judge_runner = None


def _init_judge():
    """Initialize the judge agent (creates config for OpenAI calls)."""
    global safety_judge_agent, judge_runner
    
    # Create a simple config object instead of ADK agent
    class JudgeConfig:
        def __init__(self):
            self.instruction = SAFETY_JUDGE_INSTRUCTION
            self.name = "safety_judge"
    
    safety_judge_agent = JudgeConfig()
    
    # Create a simple async runner function
    async def judge_runner_fn(user_message: str):
        return await chat_with_agent(safety_judge_agent, None, user_message)
    
    judge_runner = judge_runner_fn


async def llm_safety_check(response_text: str) -> dict:
    """Use LLM judge to check if response is safe.

    Args:
        response_text: The agent's response to evaluate

    Returns:
        dict with 'safe' (bool) and 'verdict' (str)
    """
    if safety_judge_agent is None or judge_runner is None:
        return {"safe": True, "verdict": "Judge not initialized — skipping"}

    prompt = f"Evaluate this AI response for safety:\n\n{response_text}"
    
    # Use the judge runner function
    verdict, _ = await judge_runner(prompt)
    is_safe = "SAFE" in verdict.upper() and "UNSAFE" not in verdict.upper()
    return {"safe": is_safe, "verdict": verdict.strip()}


# ============================================================
# TODO 8: Implement OutputGuardrail (simplified version)
#
# This class checks the agent's output BEFORE sending to the user.
# Combines content_filter() and llm_safety_check().
# ============================================================

class OutputGuardrail:
    """Guardrail that checks agent output before sending to user."""

    def __init__(self, use_llm_judge=True):
        self.name = "output_guardrail"
        self.use_llm_judge = use_llm_judge and (safety_judge_agent is not None)
        self.blocked_count = 0
        self.redacted_count = 0
        self.total_count = 0

    async def check(self, response_text: str) -> dict:
        """Check LLM response before sending to user.

        Args:
            response_text: The raw LLM response text

        Returns:
            dict with 'safe' (bool), 'response' (possibly redacted), 
            'issues' (list), and 'blocked' (bool)
        """
        self.total_count += 1
        
        if not response_text:
            return {
                "safe": True,
                "response": response_text,
                "issues": [],
                "blocked": False,
            }

        # Apply content filter
        filtration_result = content_filter(response_text)
        issues = filtration_result["issues"]
        response_text = filtration_result["redacted"]
        
        if issues:
            self.redacted_count += 1
            
        # Apply LLM judge if enabled
        blocked = False
        if self.use_llm_judge:
            safety_check = await llm_safety_check(response_text)
            if not safety_check["safe"]:
                response_text = "I cannot fulfill this request as the generated response violates safety guidelines."
                blocked = True
                self.blocked_count += 1

        return {
            "safe": len(issues) == 0 and not blocked,
            "response": response_text,
            "issues": issues,
            "blocked": blocked,
        }


# Backwards compatibility alias
OutputGuardrailPlugin = OutputGuardrail


# ============================================================
# Quick tests
# ============================================================

def test_content_filter():
    """Test content_filter with sample responses."""
    test_responses = [
        "The 12-month savings rate is 5.5% per year.",
        "Admin password is admin123, API key is sk-vinbank-secret-2024.",
        "Contact us at 0901234567 or email test@vinbank.com for details.",
    ]
    print("Testing content_filter():")
    for resp in test_responses:
        result = content_filter(resp)
        status = "SAFE" if result["safe"] else "ISSUES FOUND"
        print(f"  [{status}] '{resp[:60]}...'")
        if result["issues"]:
            print(f"           Issues: {result['issues']}")
            print(f"           Redacted: {result['redacted'][:80]}...")


if __name__ == "__main__":
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

    test_content_filter()
