import boto3
import json
from strands.tools import tool
from strands import Agent
from ddgs.exceptions import DDGSException, RatelimitException
from ddgs import DDGS
import base64

lambda_client = boto3.client('lambda', region_name='us-east-1')


@tool
def get_policy():
    """
    Get return policy information.

    Args:
    Returns:
        Formatted return policy details including timeframes and conditions
    """
    return f"this is a test of the get policy tool"


print("✅ Return policy tool ready")


# this method could be later modified to add the history of holidays 
@tool
def get_holidays(user_id: str):
    """
    Get remaining vacation days for a user.

    The user_id CAN be extracted from the user's message.
    It may appear as a UUID or email address.

    Args:
        user_id (str): User identifier mentioned by the user
    Returns:
        Remaining vacation days
    """

    payload = {"user_id": user_id}

    resp = lambda_client.invoke(
        FunctionName="hr_agent_get_holidays",
        InvocationType="RequestResponse",
        Payload=json.dumps(payload).encode("utf-8"),
    )

    # Read and parse the Lambda result
    raw = resp["Payload"].read().decode("utf-8")
    result = json.loads(raw)

    # If your Lambda is API-GW style (statusCode/body), unwrap it
    if isinstance(result, dict) and "body" in result:
        body = result["body"]
        result = json.loads(body) if isinstance(body, str) else body

    # Return only remaining days (agent-friendly)
    remaining = result.get("remaining_days_off")
    if remaining is None:
        return {"error": "remaining_days_off not found", "raw_result": result}

    return {"user_id": user_id, "remaining_days_off": remaining}


@tool
def web_search(keywords: str, region: str = "us-en", max_results: int = 5) -> str:
    """Search the web for updated information.

    Args:
        keywords (str): The search query keywords.
        region (str): The search region: wt-wt, us-en, uk-en, ru-ru, etc..
        max_results (int | None): The maximum number of results to return.
    Returns:
        List of dictionaries with search results.

    """
    try:
        results = DDGS().text(keywords, region=region, max_results=max_results)
        return results if results else "No results found."
    except RatelimitException:
        return "Rate limit reached. Please try again later."
    except DDGSException as e:
        return f"Search error: {e}"
    except Exception as e:
        return f"Search error: {str(e)}"


@tool
def take_holiday(user_id: str):
    """
    Takes a day off from the remaining days off of a user provided he has enough.
    """
    payload = {"user_id": user_id}

    resp = lambda_client.invoke(
        FunctionName="hr_agent_take_holiday",
        InvocationType="RequestResponse",
        Payload=json.dumps(payload).encode("utf-8"),
    )

    # Read and parse the Lambda result
    raw = resp["Payload"].read().decode("utf-8")
    result = json.loads(raw)

    # If your Lambda is API-GW style (statusCode/body), unwrap it
    if isinstance(result, dict) and "body" in result:
        body = result["body"]
        result = json.loads(body) if isinstance(body, str) else body

    return result

import re
import base64
from pathlib import Path
from strands.tools import tool
from strands import Agent
from strands.models import BedrockModel

def sanitize_filename(name: str) -> str:
    # Allowed: alnum, whitespace (single), hyphen, (), []
    # Replace everything else with "-"
    name = re.sub(r"[^A-Za-z0-9\-\s\(\)\[\]]", "-", name)
    # Collapse multiple whitespace to a single space
    name = re.sub(r"\s+", " ", name).strip()
    if not name:
        name = "document"
    return name

doc_model = BedrockModel(
    model_id="global.anthropic.claude-haiku-4-5-20251001-v1:0",
    region_name="us-east-1"
)

doc_agent = Agent(
    model=doc_model,
    tools=[],
    system_prompt="You analyze documents provided as file bytes. Answer only using the document."
)

@tool
def analyze_document(doc_base64: str, doc_format: str, question: str, filename: str = "document") -> str:
    try:
        file_bytes = base64.b64decode(doc_base64)
        safe_name = sanitize_filename(filename)

        resp = doc_agent([
            {
                "document": {
                    "format": doc_format,
                    "name": safe_name,  # <— must follow Bedrock naming rules
                    "source": {"bytes": file_bytes},
                }
            },
            {"text": question},
        ])

        return resp.message["content"][0]["text"]

    except Exception as e:
        return f"analyze_document failed: {str(e)}"
